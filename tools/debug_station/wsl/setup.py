"""Install the local WSL bridge for one already-qualified simulation runtime."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[2] / "experiments/hpad_joint_20261123/relaunch_sitl_20261130/vio_light"


def setup(runtime, dest):
    if (runtime / ".rm27-sitl-version").read_text().strip() != "v2.6.0":
        raise ValueError("prepare the v2.6.0 runtime first")
    proof = runtime / "evidence/direct_f04_stage1_dry_armor_v260/flight_audit.json"
    if not proof.exists() or json.loads(proof.read_text())["verdict"] != "PASS":
        raise ValueError("run v260/qualify.sh first")
    if dest.is_symlink() or dest.exists():
        raise FileExistsError(f"choose an unused installation directory: {dest}")
    dest.mkdir(mode=0o700)
    for p in HERE.iterdir():
        if p.suffix in (".py", ".sh", ".json") and p.name != "setup.py":
            shutil.copy2(p, dest / p.name)
    shutil.copy2(TOOLS / "run_debug.sh", dest / "run_debug.sh")
    (dest / "sim").symlink_to(runtime, target_is_directory=True)
    for name in ("profiles", "versions", "runs"):
        (dest / name).mkdir()
    subprocess.run(["bash", "check_runtime.sh"], check=True, cwd=dest)
    subprocess.run(["python3", "-B", "-c",
                    "import catalog,revision; print(len(catalog.build()), 'items,', "
                    "len(revision.values()), 'adjustable'); revision.backup('v2.6.0', '')"],
                   cwd=dest, check=True)
    print("WSL station ready:", dest)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("runtime", type=Path)
    opts = cli.parse_args()
    setup(opts.runtime.resolve(strict=True), Path.home() / "rm27-station-v260")
