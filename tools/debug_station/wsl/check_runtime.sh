#!/usr/bin/env bash
set -euo pipefail
cd "$(realpath "$(dirname "$0")/sim")"
[[ $(cat .rm27-sitl-version) == v2.6.0 ]]
sha256sum --strict --quiet -c build/direct_vio_a09/inputs.sha256
sha256sum --strict --quiet -c build/orb_viba2_g980/orb_inputs.sha256
sha256sum --strict --quiet -c stage1_scene.sha256
python3 -B - <<'PY'
import json
from pathlib import Path
from f04_cruise3 import CruiseRoute
proof = Path('evidence/direct_f04_stage1_dry_armor_v260')
audit = json.loads((proof / 'flight_audit.json').read_text())
if audit['verdict'] != 'PASS' or not audit['checks']['all_motors_zero'] or not CruiseRoute.read().site_clear(proof):
    raise SystemExit('missing matching stop check or stale scene assets')
PY
