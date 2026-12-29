from engine import *
def tail(p,n=32000):
 try:
  with p.open('rb') as f:
   f.seek(max(0,p.stat().st_size-n))
   return f.read().decode(errors='replace')
 except OSError:return ''
def events(p):
 result={}
 for line in tail(p,96000).splitlines():
  try:
   e=json.loads(line);result[e['event']]=e
  except (KeyError,TypeError,ValueError):pass
 return result
def age(p):
 try:return round(max(0,time.time()-p.stat().st_mtime),2)
 except OSError:return None
def lastcsv(p):
 try:
  for row in reversed(list(csv.reader(tail(p,12000).splitlines()))):
   if row and row[0].isdigit():return row
 except csv.Error:pass
 return []
def safe(x):
 if isinstance(x,dict):return {k:safe(v) for k,v in x.items()}
 if isinstance(x,(list,tuple)):return [safe(v) for v in x]
 if isinstance(x,float) and not math.isfinite(x):return None
 return x
def truth(p):
 pts=[]
 if not p.exists():return pts
 with p.open(errors='replace') as f:
  for r in csv.reader(f):
   try:
    if len(r)>=14 and r[2].isdigit():pts.append([int(r[2])*1e-6,*map(float,r[4:7]),int(r[0])/1e6])
   except ValueError:pass
 if len(pts)>500:pts=pts[:-1:math.ceil(len(pts)/500)]+pts[-1:]
 return pts
def status(d=None,which='auto'):
 running=busy()
 d=d or current()
 out=dict(busy=running,cpu=psutil.cpu_percent(),mem=psutil.virtual_memory().percent,space=round(shutil.disk_usage(D).free/2**30,1))
 if not d:return out
 m=load(d/'meta.json',{});live=running and d==current()
 if not live and m.get('status')=='运行中':m['status']='中断'
 stage=which if which in ('dry','live') else ('live' if evidence(d,'live').exists() else 'dry')
 p=evidence(d,stage)
 a=load(evidence(d,'dry')/'flight_audit.json',{});b=load(evidence(d,'live')/'continuous_audit.json',{})
 timeline=events(p/'timeline.jsonl');feed=events(p/'feedback.jsonl')
 pos=feed.get('local_position',{});vio=feed.get('vio',{}).get('health',{})
 state=timeline.get('status',{});ctrl=timeline.get('control',{})
 last=max(timeline.values(),key=lambda e:e.get('mono_s',0),default={})
 perf=re.findall(r'\[VIO_PERF\] pairs_hz=([\d.]+) ok_hz=([\d.]+) imu_hz=([\d.]+) features=(\d+) tracking=(\d+) map=(\d+).*?valid=(\d) init=(\d) ba2=(\d)',tail(p/'vio.log',40000))
 perf=dict(zip('pairs hz imu features tracking map valid init ba2'.split(),map(float,perf[-1]))) if perf else {}
 tof=lastcsv(p/'tof_observations.csv');tag=lastcsv(p/'tag_localizer.csv')
 path=truth(p/'truth.csv')
 stages=[{'phase':e.get('phase'),'t':e.get('sim_s')} for e in jsonlines(p/'timeline.jsonl') if e.get('event')=='stage']
 if len(path)>=2:
  y=path[-1];x=next((z for z in reversed(path) if y[4]-z[4]>=2),path[0])
  if y[4]>x[4]:out['rtf']=(y[0]-x[0])/(y[4]-x[4])
 out.update(meta=m,active=live,stage=stage,elapsed=round(m.get('end',time.time())-m.get('start',time.time())),
  dry=a.get('verdict'),final=b.get('verdict'),pad=b.get('pad_error_m'),failure=b.get('first_failure') or timeline.get('stage',{}).get('first_failure') or m.get('error'),
  phase=last.get('phase'),sim=last.get('sim_s'),stages=stages,position=pos.get('ned'),velocity=pos.get('velocity'),ev=feed.get('vision',{}).get('ned'),
  arm=state.get('armed'),failsafe=state.get('failsafe'),offboard=ctrl.get('offboard'),fusion=feed.get('estimator_status_flags',{}).get('fusion'),
  perf=perf,health=vio,truth=path,tag=tag[3:7] if len(tag)>=7 else [],tof=tof[2:6] if len(tof)>=6 else [],
  ages={k:age(p/v) for k,v in dict(truth='truth.csv',timeline='timeline.jsonl',vio='vio.log',tof='tof_observations.csv',tag='tag_localizer.csv',feed='feedback.jsonl',px4='px4.log',gz='gazebo.log').items()},
  viewer=(p/'viewer_window.txt').is_file(),started=(p/'start.accepted').exists(),test=tail(d/'console.log',1400))
 return safe(out)
def jsonlines(p):
 if not p.exists():return
 with p.open(errors='replace') as f:
  for s in f:
   if '"stage"' not in s:continue
   try:yield json.loads(s)
   except ValueError:pass
