"""Check archived flight summaries against the selected frame records."""
import csv
import gzip
import json
import math
from pathlib import Path

root = Path(__file__).resolve().parent
with (root / 'flights.csv').open(encoding='utf-8-sig') as f:
    flights = list(csv.DictReader(f))
for filename in ("flight_audit.json", "continuous_audit.json"):
    assert json.loads((root / "release_check" / filename).read_text())["verdict"] == "PASS"
assert len(flights) == 5
for row in flights:
    run = root / 'runs' / row['工作站运行编号']
    dry = json.loads((run / 'dry_check.json').read_text())
    audit = json.loads((run / 'continuous_audit.json').read_text())
    assert dry['verdict'] == audit['verdict'] == 'PASS'
    assert dry['checks']['all_motors_zero'] and dry['checks']['tof_preflight']
    assert audit['start_count'] == 1 and audit['first_failure'] is None
    assert abs(1000 * audit['pad_error_m'] - float(row['最终落点误差mm'])) < .00051
    with gzip.open(run / 'observations.csv.gz', 'rt') as f:
        frames = list(csv.DictReader(f))
    fixes = [r for r in frames if r['x']]
    assert len(fixes) == int(row['装甲板有效对数'])
    assert len(frames) - frames.index(fixes[0]) == int(row['首次检出后记录数'])
    a, b = [audit['phases'][s]['sim_s'] for s in ('BOARD_HOVER', 'BOARD_RETREAT')]
    hover = [r for r in frames if a <= int(r['exposure_us']) / 1e6 < b]
    assert len(hover) == int(row['悬停总计'])
    assert sum(bool(r['x']) for r in hover) == int(row['悬停有效'])
    assert all(math.isfinite(float(f[k])) for f in fixes for k in ('x', 'y', 'z'))
    print(run.name, len(fixes), 'stereo fixes, PASS')
