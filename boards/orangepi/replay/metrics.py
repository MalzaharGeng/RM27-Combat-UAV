from pathlib import Path
import csv,json,math,statistics,sys,re,collections
def rows(p):return list(csv.DictReader(p.open())) if p.exists() else []
def stats(xs):
 vals=list(xs)
 if len(vals)<2:return None
 return dict(n=len(vals),p50=round(statistics.median(vals),3),p95=round(statistics.quantiles(vals,n=100,method='inclusive')[94],3),max=round(max(vals),3))
def run(d):
 pub=rows(d/'pub.csv')
 imu=rows(d/'imu.csv')
 times={int(x['source_ns'])//1000:int(x['start_wall_us']) for x in pub}
 poses=rows(d/'poses.csv')
 aux=rows(d/'aux.csv')
 pairs=rows(d/'pairs.csv')
 tags=rows(d/'tag_localizer.csv')
 trace=(d/'vio.log').read_text(errors='replace')
 rx=rows(d/'rx.csv')
 t=[json.loads(line) for line in (d/'thermal.jsonl').read_text().splitlines()]
 irx=list(csv.reader((d/'imu_rx.csv').open())) if (d/'imu_rx.csv').exists() else []
 it={int(x['source_ns'])//1000:int(x['start_wall_us']) for x in imu}
 lookup={int(x['source_ns']):x for x in pub}
 dates=[int(x['source_ns']) for x in poses]
 mp=re.findall(r'\bmap_kfs=(\d+) map_points=(\d+)',trace)
 first={}
 for x in rx:
  key=(int(x['source_sim_us']),x['eye'])
  if key[0] in times:first.setdefault(key,int(x['callback_wall_us']))
 lates=[(v-times[t])/1e3 for (t,eye),v in first.items()]
 received={t for t,e in first if (t,'left') in first and (t,'right') in first}
 proc=[int(x['src_sim_us']) for x in pairs if x['reason']=='track']

 return dict(discarded=collections.Counter(x['reason'] for x in rows(d/'drops.csv')),name=d.name,
   hz_full=round(len(poses)/28.644,6),
   start_gap_ms=(dates[0]-int(pub[0]['source_ns']))/1e6 if dates and pub else None,
   end_gap_ms=(int(pub[-1]['source_ns'])-dates[-1])/1e6 if dates and pub else None,
   process_rc=int((d/'status').read_text()),player=(d/'player.log').read_text().splitlines()[-1],pairs_sent=len(pub),imu_sent=len(imu),image_pairs_rx=len(received),track_pairs=len(proc),imu_rx=len(irx) if irx else None,imu_accepted=sum(int(x[2]) for x in irx) if irx else None,imu_order=([int(x[0]) for x in irx]==list(it) if irx else None),
   tracker_resets=trace.count('TRACK: Reset map'),e2e_ms=stats((int(x['rx_mono_ns'])-int(p['due_ns']))/1e6 for x in poses for p in [lookup[int(x['source_ns'])]]),poses=len(poses),pose_hz=round((len(poses)-1)*1e9/(dates[-1]-dates[0]),3) if len(poses)>1 else 0,finite=all(math.isfinite(float(x[f])) for x in poses for f in ('x','y','z','qx','qy','qz','qw')),timestamps=dates==sorted(set(dates)) and all(t//1000 in times for t in dates),aux=len(aux),tag=collections.Counter(x['decision'] for x in tags),ba2='ba2=1' in trace,resets=trace.count('resetting active map'),map_end=mp[-1] if mp else None,pose_gap_ms=stats((b-a)/1e6 for a,b in zip(dates,dates[1:])),pairs=collections.Counter(x['reason'] for x in pairs),
   pub_late_ms=stats(float(x['late_ms']) for x in pub),imu_late_ms=stats(float(x['late_ms']) for x in imu),publish_ms=stats(float(x['publish_ms']) for x in pub),image_rx_ms=stats(lates),imu_rx_ms=stats((int(r[1])-it[int(r[0])])/1e3 for r in irx if int(r[0]) in it),track_ms=stats((int(x['track_end_mono_us'])-int(x['track_start_mono_us']))/1e3 for x in pairs if x['reason']=='track'),peak_C=max(max(x[1:3]) for x in t),min_available_MB=min(x[4] for x in t))
single=len(sys.argv)==3 and sys.argv[1]=='--single'
res={n:run(Path('logs')/n) for n in (sys.argv[2:] if single else sys.argv[1:])}
if single:
 (Path('logs')/sys.argv[2]/'summary.json').write_text(json.dumps(res[sys.argv[2]],indent=2))
else:
 Path('results.json').write_text(json.dumps(res,indent=2))
for k,v in res.items():print(k,v['player'],v['ba2'],v['resets'],v['imu_rx'],v['imu_accepted'],v['map_end'],v['track_ms'],v['peak_C'])
