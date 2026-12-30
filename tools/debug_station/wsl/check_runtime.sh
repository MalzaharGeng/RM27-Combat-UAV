#!/usr/bin/env bash
set -euo pipefail
cd "$(realpath "$(dirname "$0")/sim")"
[[ $(cat .rm27-sitl-version) == v2.6.0 ]]
sha256sum --strict --quiet -c build/direct_vio_a09/inputs.sha256
if [[ -e harrier_v2.sha256 || -e stage2/harrier_orb_v2.sha256 ]]; then
    # Harrier V2 uses the same ORB build with a separately qualified model.
    python3 -B - <<'MANIFEST'
from pathlib import Path
base = Path("build/orb_viba2_g980/orb_inputs.sha256").read_text().splitlines()
active = Path("stage2/harrier_orb_v2.sha256").read_text().splitlines()
def inputs(lines):
    return [line for line in lines if not line.endswith("/drone_harrier/model.sdf")]
if inputs(base) != inputs(active) or len(active) != len(base) or len(active) != len(inputs(active)) + 1:
    raise SystemExit("Harrier V2 manifest does not match the ORB build")
MANIFEST
    sha256sum --strict --quiet -c harrier_v2.sha256
    sha256sum --strict --quiet -c stage2/harrier_orb_v2.sha256
else
    sha256sum --strict --quiet -c build/orb_viba2_g980/orb_inputs.sha256
fi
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
