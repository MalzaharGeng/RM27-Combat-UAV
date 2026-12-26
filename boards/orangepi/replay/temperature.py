"""Summarize equal-duration, 1x runs; one vote per run, not per frame."""
import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean

base = Path(__file__).resolve().parent
groups = defaultdict(list)
with (base / 'results.csv').open() as stream:
    for row in csv.DictReader(stream):
        version = row['version']
        temp = float(row['avg_c'])
        band = '<85' if temp < 85 else '85-<90' if temp < 90 else '>=90'
        groups[version, band].append(row)

print('version,avg_temp_band_C,n,mean_C,mean_Hz,min_Hz,max_Hz,BA2,mean_little_limit_GHz')
for (version, band), runs in groups.items():
    hz = [int(r['poses']) / 28.644 for r in runs]
    t = mean(float(r['avg_c']) for r in runs)
    limit = mean(float(r['cap_l_ghz']) for r in runs)
    ba2 = sum(int(r['ba2']) for r in runs)
    print(f'{version},{band},{len(runs)},{t:.2f},{mean(hz):.2f},{min(hz):.2f},{max(hz):.2f},{ba2},{limit:.3f}')
