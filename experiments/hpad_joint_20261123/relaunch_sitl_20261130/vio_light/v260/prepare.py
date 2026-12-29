"""Prepare v2.6.0 next to a verified v2.5.0 installation, without modifying it."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
WORLD = "rm27_hangar_front_tag.sdf"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def survey(dest):
    def run(script, *arguments):
        subprocess.run([sys.executable, "-B", dest / script, *arguments], cwd=dest, check=True)

    evidence = dest / "evidence"
    clearance = evidence / "direct_f04_geometry_armor"
    clearance.mkdir()
    run("check_f04_clearance.py", clearance / "clearance.json")
    if not json.loads((clearance / "clearance.json").read_text())["passed"]:
        raise ValueError("base collision check failed")

    design = evidence / "direct_f04_cruise3_design_armor"
    run(design / "survey_cruise3.py")
    config = dest / "f04_cruise3.json"
    cfg = json.loads(config.read_text())
    cfg["survey_files_sha256"] = {n: digest(design / n) for n in cfg["survey_files_sha256"]}
    config.write_text(json.dumps(cfg, indent=2) + "\n")

    stage = dest / "stage2"
    reference = stage / "continuous_return_armor.json"
    run(stage / "survey_return.py", reference)
    for check, name in (("continuous_turn_clearance", "continuous_turn_geometry"),
                        ("continuous_front_clearance", "front_handoff_geometry"),
                        ("continuous_all_routes_survey", "continuous_all_routes_geometry")):
        target = stage / (name + ".json")
        tmp = target.with_suffix(".new")
        run(stage / (check + ".py"), reference, tmp)
        tmp.replace(target)
    tmp = stage / "continuous_viba2_geometry.new"
    run(stage / "continuous_viba2_clearance.py", tmp)
    tmp.replace(tmp.with_suffix(".json"))


def install(base, dest):
    if sys.flags.optimize:
        raise ValueError("survey checks require assertions; use python3 without -O")
    if base.parent != dest.parent or dest.exists() or dest.is_symlink():
        raise ValueError("choose a new sibling of the v2.5.0 runtime")
    if (base / ".rm27-sitl-version").read_text().strip() != "v2.5.0":
        raise ValueError("expected the v2.5.0 build from vio_light/install.py")
    for manifest in ("build/direct_vio_a09/inputs.sha256", "build/orb_viba2_g980/orb_inputs.sha256",
                     "stage1_scene.sha256"):
        subprocess.run(["sha256sum", "--quiet", "-c", base / manifest], cwd=base, check=True)
    exp = base.parent
    source = exp / "hangar_front_tag"
    prior = json.loads((base / "evidence/direct_f04_diagonal_20261202/route.json").read_text())
    expected = prior["hashes"][str(source / WORLD)]
    baseline = next((p for p in (source / WORLD, source / (WORLD + ".before_base_armor_20261228"),
                                  HERE.parents[2] / "hangar_front_tag" / WORLD)
                     if p.is_file() and digest(p) == expected), None)
    if baseline is None:
        raise ValueError("the original f04 survey world is missing")

    dest.mkdir()
    for path in base.iterdir():
        if path.is_file() and (path.suffix in {".py", ".sh", ".json", ".sha256", ".inc"}
                               or path.name == ".rm27-vio-light"):
            shutil.copy2(path, dest / path.name)
    for sub in ("stage2", "analysis"):
        shutil.copytree(base / sub, dest / sub, ignore=shutil.ignore_patterns("__pycache__"))
    # Separate run directories; link only existing build inputs and frozen evidence.
    for sub in ("build", "evidence"):
        folder = dest / sub
        folder.mkdir()
        for p in (base / sub).iterdir():
            if sub == "evidence" and not p.is_dir():
                continue
            (folder / p.name).symlink_to(p.resolve(), target_is_directory=p.is_dir())
    subprocess.run(["patch", "--batch", "--forward", "--fuzz=0", "-p1", "-i", HERE / "armor.patch"],
                   cwd=dest, check=True)
    shutil.copytree(HERE / "runtime", dest, dirs_exist_ok=True)
    scene = dest / "hangar_front_tag"
    (scene / "meshes").mkdir()
    net = "meshes/arena_safety_net.obj"
    shutil.copy2(source / net, scene / net)
    shutil.copy2(baseline, scene / "baseline.sdf")
    (scene / WORLD).write_text((HERE / "world.sdf.in").read_text().replace("@SCENE@", scene.as_uri()))
    # Match the validated original PX4 launcher, changing only its allowed world.
    launcher = exp / "start_px4.sh"
    if digest(launcher) != "c53fe57c9616d6bd1bd604642cbeac99b318b796b67c4a51c1a41f4b4905a48d":
        raise ValueError("unexpected PX4 starter")
    script = launcher.read_text().replace('"$EXP/hangar_front_tag/', '"$(dirname "$0")/hangar_front_tag/')
    (dest / "armor_start_px4.sh").write_text(script)
    for p in (dest / "armor_start_px4.sh", dest / "stage2/continuous_sitl.sh"):
        subprocess.run(["bash", "-n", p], check=True)
    survey(dest)
    (dest / ".v250-source").write_text(str(base) + "\n")
    (dest / ".rm27-sitl-version").write_text("v2.6.0\n")
    print("v2.6.0 scene and flight geometry verified:", dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    install(args.base.resolve(strict=True), args.output.absolute())
