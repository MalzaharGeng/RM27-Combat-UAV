#!/usr/bin/env bash
# Produce a fresh disarmed proof for the local geometry, controller and paths.
set -euo pipefail
cd "$(realpath "$1")"
[[ $(cat .rm27-sitl-version) == v2.6.0 ]]
id=direct_f04_stage1_dry_armor_v260
[[ ! -e evidence/$id ]] || { echo "Already checked: evidence/$id. Use a new runtime to requalify." >&2; exit 2; }
bash run_f04_stage1.sh "$id" stage1_check
python3 -B audit_f04_run.py "evidence/$id"
python3 -B - "$id" <<'PY'
import json,sys
from pathlib import Path
from f04_cruise3 import CruiseRoute
folder=Path("evidence")/sys.argv[1]
audit=json.loads((folder/"flight_audit.json").read_text())
if (audit["verdict"]!="PASS" or not audit["checks"]["all_motors_zero"]
        or not CruiseRoute.read().site_clear(folder)):
    raise SystemExit("stop-check failed")
PY
