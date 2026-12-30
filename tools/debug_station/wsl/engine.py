from pathlib import Path
import csv,sys,os,json,time,math,signal,shutil,hashlib,re,subprocess as sp,fcntl,traceback
import psutil
D=Path(__file__).resolve().parent
BASE=D
SIM=(D/'sim').resolve(strict=True)
if (SIM/'.rm27-sitl-version').read_text().strip()!='v2.6.0':
 raise RuntimeError('需要经过预检的 v2.6.0 运行目录')
ORIG=Path((SIM/'.v250-source').read_text().strip()).resolve(strict=True)
RUNS=D/'runs'
VER=D/'versions'
LOCK=D/'station.lock'
def read(p):
 try:return p.read_text(errors='replace')
 except OSError:return ''
def load(p,default=None):
 try:return json.loads(read(p))
 except ValueError:return default
def save(p,data):
 tmp=p.with_name(p.name+str(os.getpid())+'.new')
 tmp.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2));tmp.replace(p)
def busy():
 with LOCK.open('a') as f:
  try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);return False
  except BlockingIOError:return True
def rundir(name):
 if not re.fullmatch(r'studio_\d{8}_\d{6}_\d{6}',name):raise ValueError('运行号无效')
 return RUNS/name
def current():
 n=load(D/'current.json')
 return rundir(n) if n else None
def evidence(d,stage):
 if stage not in ('dry','live'):raise ValueError('无效阶段')
 return SIM/'evidence'/('direct_f04_continuous_'+stage+'_'+d.name)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def manifest():
 return {str(p.relative_to(SIM)):sha(p) for pattern in ('*.py','*.sh','stage2/*.py','stage2/*.sh','stage2/*.json','build/direct_vio_a09/stereo*node') for p in sorted(SIM.glob(pattern)) if p.is_file()}
def stop_job(proc):
 # Let the original SITL EXIT trap reap the private sessions before removing the waiting shells.
 try:tree=psutil.Process(proc.pid).children(recursive=True)
 except psutil.Error:tree=[]
 for child in tree:
  try:
   if str(SIM/'stage2/continuous_sitl.sh') in child.cmdline():child.terminate()
  except psutil.Error:pass
 try:proc.wait(10)
 except sp.TimeoutExpired:
  for child in reversed(tree):
   try:child.terminate()
   except psutil.Error:pass
  try:os.killpg(proc.pid,signal.SIGTERM)
  except ProcessLookupError:pass
  try:proc.wait(4)
  except sp.TimeoutExpired:proc.kill();proc.wait()
 for child in tree:
  try:
   if child.is_running() and child.status()!=psutil.STATUS_ZOMBIE:child.kill()
  except psutil.Error:pass
def run(d):
 m=load(d/'meta.json');mode=m['mode']
 with LOCK.open('a') as lock,(d/'console.log').open('w',buffering=1) as log:
  try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BlockingIOError:
   m.update(status='失败',error='已有任务');save(d/'meta.json',m);return
  save(D/'current.json',d.name)
  def state(**kw):
   m.update(kw);save(d/'meta.json',m)
  def execute(cmd,limit,cwd=D):
   if (d/'STOP').exists():raise InterruptedError('手动停止')
   env={k:v for k,v in os.environ.items() if not k.startswith(('RM27_','ROS_','HAR_','GZ_','PX4_'))}
   env.update(RM27_VIO_DEBUG_VIEWER=str(int(m.get('viewer',False))),PYTHONDONTWRITEBYTECODE='1')
   if m.get('mode')=='full' or m.get('mode')=='check':
    deg=m.get('down_fov',90)
    if deg not in (75,90,100,160):raise ValueError('下视水平视场角不支持')
    env['RM27_DOWN_FOV']=str(deg)
   p=sp.Popen(cmd,env=env,cwd=cwd,start_new_session=True,stdout=log,stderr=sp.STDOUT,stdin=sp.DEVNULL)
   end=time.monotonic()+limit
   try:
    while p.poll() is None:
     if (d/'STOP').exists():raise InterruptedError('手动停止')
     if time.monotonic()>end:raise TimeoutError('运行超时')
     if mode in ('full','check') and evidence(d,'live').exists() and m['phase']!='live':state(phase='live')
     try:p.wait(.45)
     except sp.TimeoutExpired:pass
    if p.returncode:raise RuntimeError('进程退出码 '+str(p.returncode))
   finally:
    if p.poll() is None:stop_job(p)
  state(status='运行中',phase='preflight',start=time.time(),pid=os.getpid())
  try:
   import revision
   revision.recover()
   execute(['bash','check_runtime.sh'],90,BASE)
   save(d/'sources.json',manifest())
   save(d/'parameters.json',revision.values())
   if mode in ('check','full'):
    state(phase='dry')
    execute(['bash',BASE/'run_debug.sh',SIM,d.name]+(['--check'] if mode=='check' else []),780)
    for stage,file in [('dry','flight_audit.json')]+([('live','continuous_audit.json')] if mode=='full' else []):
     a=load(evidence(d,stage)/file,{})
     if a.get('verdict')!='PASS':raise RuntimeError(stage+' 审计未通过')
   elif mode=='change':
    revision.update(d,execute,state)
   elif mode in ('all','tag','tof','turn','guard'):
    state(phase='test');execute(['bash','verify.sh',mode],120)
   else:raise ValueError('未知模式')
   state(status='通过',end=time.time())
  except Exception as e:
   traceback.print_exc(file=log);state(status='已停止' if isinstance(e,InterruptedError) else '失败',error=str(e),end=time.time())
  finally:
   audit=load(evidence(d,'live')/'continuous_audit.json',{})
   state(dry=load(evidence(d,'dry')/'flight_audit.json',{}).get('verdict'),live=audit.get('verdict'),failure=audit.get('first_failure'),pad=audit.get('pad_error_m'))
  # Only after flight processes exit, before releasing the station lock.
  # Analysis errors must not alter the flight verdict.
  if mode in ('full','check'):
   for stage in ('dry','live'):
    if stage=='live' and not evidence(d,stage).is_dir():continue
    try:
     import review
     review.cached(d,stage)
    except Exception:
     (d/('review_error_'+stage+'.log')).write_text(traceback.format_exc())

def airframe_name():
 # Only label a custom model when the selected runtime has its manifest.
 if (SIM/'harrier_v2.sha256').is_file():
  path=SIM.parents[2]/'rm27_sim/models/drone_harrier/hardware.json'
  data=load(path,{})
  if isinstance(data,dict) and data.get('revision')=='Harrier-v2' and data.get('mass_kg')==.19:
   return 'Harrier V2 / 190 g'
 return 'Drone-Harrier'

def create(mode,viewer=False,**kw):
 import datetime
 if busy():raise ValueError('当前有任务正在运行')
 d=RUNS/datetime.datetime.now().strftime('studio_%Y%m%d_%H%M%S_%f')
 d.mkdir()
 save(d/'meta.json',dict(id=d.name,studio='1.5.0',release='v2.6.0',airframe=airframe_name(),mode=mode,viewer=viewer,status='启动中',start=time.time(),**kw))
 return d
if __name__=='__main__':
 run(rundir(sys.argv[1]))
