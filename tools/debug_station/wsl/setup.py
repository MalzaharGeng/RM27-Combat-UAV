"""Install the local WSL bridge for one already-qualified simulation runtime."""
import argparse
import fcntl
import tempfile
import os
import json
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[2] / "experiments/hpad_joint_20261123/relaunch_sitl_20261130/vio_light"


def upgrade(dest):
    """Replace application code only; the runtime and user data stay in place."""
    if dest.is_symlink() or not (dest / "bridge.py").is_file():
        raise ValueError("install the station first")
    with (dest / "station.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if (dest / "pending.json").exists():
            raise ValueError("finish pending parameter changes before upgrading")
        files = [HERE / name for name in ("review.py", "engine.py", "bridge.py", "check_runtime.sh")]
        backup = Path(tempfile.mkdtemp(prefix="before-flightlab-", dir=dest))
        with tempfile.TemporaryDirectory(dir=dest) as td:
            staged = Path(td)
            for source in files:
                target = dest / source.name
                if target.is_symlink():
                    raise ValueError(f"unexpected symlink: {target}")
                if target.exists():
                    shutil.copy2(target, backup / target.name)
                shutil.copy2(source, staged / source.name)
            installed = []
            try:
                for source in files:
                    target = dest / source.name
                    os.replace(staged / source.name, target)
                    installed.append(target)
                subprocess.run(["bash", "check_runtime.sh"], check=True, cwd=dest)
                subprocess.run(["python3", "-B", "-c",
                                "import review,revision,catalog; revision.values(); catalog.build()"],
                               check=True, cwd=dest)
            except BaseException:
                for target in reversed(installed):
                    original = backup / target.name
                    if original.exists():
                        shutil.copy2(original, target)
                    else:
                        target.unlink()
                raise
        print("Flight Lab upgraded; backup:", backup)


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
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("runtime", type=Path, nargs="?")
    mode.add_argument("--upgrade", action="store_true", help="upgrade an existing WSL installation")
    opts = cli.parse_args()
    dest = Path.home() / "rm27-station-v260"
    if opts.upgrade:
        upgrade(dest)
    else:
        setup(opts.runtime.resolve(strict=True), dest)
