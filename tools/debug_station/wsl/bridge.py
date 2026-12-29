"""Line-delimited requests over local stdin; no network service inside WSL."""
from telemetry import *
import revision as rev,catalog
import dataclasses
MODES=('check','full','all','tag','tof','turn','guard','change')
LOGS=['console.log','timeline.jsonl','controller.log','vio.log','feedback.jsonl','stereo.log','tag_localizer.csv','tof_observations.csv','px4.log','gazebo.log','bridge.log','vio_guard.log','continuous_audit.json','flight_audit.json','changes.diff','parameters.json','board_camera.log','board_camera_observations.jsonl','nested_observations.jsonl']
def item(x):
 t=dataclasses.asdict(x);t['path']=str(x.path);t['file']=x.path.name
 if x.key:t['options']=rev.FIELDS[x.key].values
 return t
def presets():
 return [load(p) for p in sorted((D/'profiles').glob('v*.json'),reverse=True)]
def rpc(a):
 op=a['op'];d=rundir(a['id']) if a.get('id') else current()
 if op=='armor_sample':return load(D/'armor_example.json')
 if op=='projection':
  if not d:return None
  p=evidence(d,'live')
  f=p/'armor_preview.json'
  if a.get('last_valid') or (not busy() and (p/'armor_last_valid.json').exists()):
   f=p/'armor_last_valid.json'
  record=load(f)
  if record:
   if 'zoom' not in record:
    zoom=re.search(r'^ZOOM = (\d+)',read(p/'armor_settings.py'),re.M)
    record['zoom']=int(zoom[1]) if zoom else 240
   record.update(age=age(f),id=d.name,validOnly=f.name=='armor_last_valid.json')
  return record
 if op=='status':return status(d,a.get('stage'))
 if op=='history':return [m for p in sorted(RUNS.glob('studio_*/meta.json'),reverse=True) if (m:=load(p))]
 if op=='start':
  mode=a['mode']
  if mode not in MODES or type(a.get('viewer',False))!=bool:raise ValueError('无效运行模式')
  if busy():raise ValueError('当前任务尚未结束')
  if mode=='change':
   req=a['request'];rev.preview(req)
   req['label']=('回退 '+req['version']) if 'version' in req else '、'.join(rev.FIELDS[k].name for k in req['draft'])
  fov=a.get('down_fov',90)
  if type(fov)!=int or fov not in (75,90,100,160):raise ValueError('视场角不支持')
  d=create(mode,a.get('viewer',False),down_fov=fov)
  if mode=='change':save(d/'request.json',req)
  with (d/'supervisor.log').open('w') as f:
   child=sp.Popen([sys.executable,'-B','engine.py',d.name],cwd=D,start_new_session=True,stdin=sp.DEVNULL,stdout=f,stderr=f)
  for i in range(60):
   if current()==d and busy():break
   if child.poll()!=None:break
   time.sleep(.05)
  if current()!=d:raise ValueError('启动失败，请查看 '+str(d/'supervisor.log'))
  return d.name
 if op=='stop':
  if not d or d!=current() or not busy():raise ValueError('本轮已结束')
  (d/'STOP').touch()
  return True
 if op=='catalog':
  return dict(items=[item(x) for x in catalog.build()],values=rev.values(),expected=rev.signature(rev.snapshot()),versions=rev.list_versions(),profiles=presets())
 if op=='source':
  x=catalog.build()[int(a['index'])]
  if str(x.path)!=a['path']:raise ValueError('文件变化，请刷新')
  return dict(text=read(x.path),line=x.line)
 if op=='preview':return rev.preview(a['request'])[1]
 if op=='profile':
  name=a['name'].strip()
  if not name or len(name)>40:raise ValueError('请填写 1 至 40 字方案名称')
  val=a['values']
  if val.keys()!=rev.FIELDS.keys() or any(type(n)!=int or n not in rev.FIELDS[k].values for k,n in val.items()):raise ValueError('参数不兼容')
  save(D/'profiles'/(rev.stamp()+'.json'),dict(name=name,values=val));return presets()
 if op in ('log','folder','export'):
  if not d or not d.is_dir():raise ValueError('还没有运行记录')
  st=a.get('stage','auto')
  if st=='auto':st='live' if evidence(d,'live').exists() else 'dry'
  p=evidence(d,st)
  if op=='folder':return str(p if p.is_dir() and not a.get('root') else d)
  if op=='log':
   fn=a['file']
   if fn not in LOGS:raise ValueError('不可读取')
   text=tail((d if fn in ('console.log','changes.diff','parameters.json','board_camera.log','board_camera_observations.jsonl','nested_observations.jsonl') else p)/fn,65000)
   return re.sub(r'\x1b\[[0-9;]*m','',text)
  report=status(d,st);report.pop('truth',None)
  report['logs']={fn:tail((d if fn=='console.log' else p)/fn,3500) for fn in ('console.log','controller.log','vio.log','px4.log','gazebo.log')}
  report['params']=load(d/'parameters.json')
  report['audit']=load(p/('continuous_audit.json' if st=='live' else 'flight_audit.json'))
  save(d/('diagnosis_'+st+'.json'),report);return str(d)
 raise ValueError('未知操作')
if not busy():
 with LOCK.open('a') as f:
  try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BlockingIOError:pass
  else:
   rev.recover()
   if not any(VER.glob('v*.json')):rev.backup('初始版本 · WSL v2.6.0','')
for line in sys.stdin:
 try:
  res=rpc(json.loads(line));print(json.dumps({'result':res},allow_nan=False),flush=True)
 except Exception as e:
  traceback.print_exc(file=sys.stderr);print(json.dumps({'error':str(e)}),flush=True)
