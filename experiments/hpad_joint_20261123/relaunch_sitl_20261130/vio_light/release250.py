"""Build the private v2.5.0 SITL components without changing the upstream ORB library."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import shlex
import shutil
import subprocess

ASSETS = Path(__file__).resolve().parent / "v250"
PROFILE = ("stage2/continuous.py", "stage2/continuous_sitl.sh", "stage2/continuous_tag.py",
           "stage2/continuous_flare_height.py", "test_continuous_flare_height.py")


def patch(file):
    subprocess.run(["patch", "--batch", "--forward", "--fuzz=0", file,
                    ASSETS / (file.name + ".patch")], check=True)


def build_gray(out):
    for name in ("gray_input.hpp", "gray_cache.cc", "gray_client.py"):
        shutil.copy2(ASSETS / name, out / name)
    lib = out / "libgray_cache.so"
    cv = shlex.split(subprocess.check_output(["pkg-config", "--cflags", "opencv4"], text=True))
    subprocess.run(["c++", "-std=c++17", "-O3", "-shared", "-fPIC", *cv,
                    out / "gray_cache.cc", "-o", lib, "-lopencv_imgproc", "-lopencv_core",
                    "-lxxhash", "-Wl,-z,defs"], check=True)
    return [str(lib), "-Wl,-rpath," + str(out)]


def build_orb(runtime, dest, orb):
    """Rebuild the five affected translation units and retain the b04 link layout."""
    exp = runtime.parent
    base = orb / "build"
    meta = base / "CMakeFiles/ORB_SLAM3.dir"
    old = runtime / "build/orb_viba2_excitation_b04"
    out = dest / "build/orb_viba2_g980"
    out.mkdir()
    sources = {
        "G2oTypes": orb / "src/G2oTypes.cc",
        "System": orb / "src/System.cc",
        "LocalMapping": old / "LocalMapping.cc",
        "Tracking": exp / "tracking_handoff/Tracking.cc",
        "Optimizer": runtime / "build/orb_frame_bias_b03/Optimizer.cc",
    }
    original = orb / "include/ImuTypes.h"
    header = out / original.name
    inputs = [*sources.values(), original, orb / "include/G2oTypes.h",
              orb / "config/RM27_Harrier_IMU_Stereo_baseline.yaml",
              exp.parents[1] / "rm27_sim/models/drone_harrier/model.sdf"]
    expected = {name: sha for sha, name in
                (line.split() for line in (ASSETS / "orb_sources.sha256").read_text().splitlines())}
    for file in inputs:
        if hashlib.sha256(file.read_bytes()).hexdigest() != expected[file.name]:
            raise ValueError(f"v2.5.0 source does not match the SITL baseline: {file}")
    # Pre-include the private header so every gravity user sees the same constant.
    shutil.copy2(original, header)
    patch(header)
    for key in ("G2oTypes", "LocalMapping"):
        path = out / sources[key].name
        shutil.copy2(sources[key], path)
        patch(path)
        sources[key] = path

    flags = meta / "flags.make"
    args = [f for line in flags.read_text().splitlines() if line.startswith("CXX_")
            for f in shlex.split(line.split("=", 1)[1])]

    def compile_one(key):
        obj = out / (key + ".cc.o")
        subprocess.run(["c++", *args, "-I" + str(dest / "stage2"), "-include", header,
                        "-c", sources[key], "-o", obj], cwd=base, check=True)
        return obj

    with ThreadPoolExecutor(max_workers=2) as pool:
        objects = dict(zip(sources, pool.map(compile_one, sources)))
    objects["Viewer"] = exp / "viewer_forward_20261127/Viewer.cc.o"
    mapping = {f"CMakeFiles/ORB_SLAM3.dir/src/{k}.cc.o": obj for k, obj in objects.items()}
    mapping["lib/libORB_SLAM3.so"] = out / "libORB_SLAM3.so"
    recipe = meta / "link.txt"
    link = shlex.split(recipe.read_text())
    if any(link.count(k) != 1 for k in mapping):
        raise ValueError("unexpected ORB link layout")
    cmd = [str(mapping.get(k, k)) for k in link if "--dependency-file=" not in k]
    subprocess.run(cmd, cwd=base, check=True)
    mode = out / "frame_bias_mode.txt"
    mode.write_text("frame\n")
    inputs.extend([old / "orb_inputs.sha256", mode, header, *sources.values(), flags, recipe,
                   *sorted((dest / "stage2").glob("continuous_*.hpp"))])
    inputs.extend(base / k for k in cmd if k.endswith((".o", ".so")) and (base / k).is_file())
    manifest = out / "orb_inputs.sha256"
    manifest.write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p}\n"
                                for p in sorted(set(inputs))))
    subprocess.run(["sha256sum", "--strict", "--quiet", "-c", manifest], check=True)
    return manifest
