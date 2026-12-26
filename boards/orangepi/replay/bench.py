from pathlib import Path
import signal,subprocess as sp,time,sys,os,json
import subprocess
# The algorithm wrapper selects the package's Python path. Restore Humble for the replay publisher.
ros=subprocess.check_output(['bash','-c','source /opt/ros/humble/setup.bash && echo "$PYTHONPATH"'],text=True).strip()
base=Path(__file__).resolve().parents[2]
a=base/'algorithms-v2.5.0'
os.environ['PYTHONPATH']=str(a/'ros')+':'+ros
d=Path.cwd()
p=Path(__file__).resolve().parent
params=json.load(open(base/'tuning/params.json'))
(d/'params.json').write_text(json.dumps(params,indent=2))
jobs={}
mode=sys.argv[2]
layout=os.environ.get('RM27_LAYOUT','dedicated')
native=mode!='rgb'
bind=os.environ.get('RM27_BIND','1')=='1'
os.environ.update(RM27_CONTINUOUS_PROFILE='full_nested_tag',RM27_PIN=str(int(bind)))
(p/'att.csv').resolve(strict=True)
(d/'att.csv').symlink_to(p/'att.csv')
(d/'test.json').write_text(json.dumps(dict(layout=layout,mode=mode,rate=float(sys.argv[1]),bind=bind)))

os.environ.update(HAR_NATIVE_RX=str(d/'rx.csv'), RM27_PAIR_TRACE=str(d/'pairs.csv'),RM27_QUEUE_DROPS=str(d/'drops.csv'))
def start(name,*args):
 print('starting',name,time.ctime(),flush=True)
 with open(name+'.log','w') as f:
  jobs[name]=sp.Popen(['taskset','-c',{'vio':'4-7','stereo':'2,3,6' if layout in ('balanced','split','isolate','dedicated') else '2,3','tag':'1,2,4','player':'0,1'}[name] if bind else '0-7',*args],stdout=f,stderr=sp.STDOUT,start_new_session=True)
def check():
 for k,v in jobs.items():
  if k!='player' and v.poll() is not None:raise RuntimeError((k,v.returncode))
 zones=[int(Path('/sys/class/thermal/thermal_zone'+str(i)+'/temp').read_text())/1000 for i in (0,3,7)]
 mem=int(Path('/proc/meminfo').read_text().split('MemAvailable:')[1].split()[0])//1024
 caps=[int(Path('/sys/devices/system/cpu/cpufreq/policy'+str(i)+'/scaling_max_freq').read_text()) for i in (0,6)]
 with open('thermal.jsonl','a') as f:print(json.dumps([time.time(),*zones,mem,*caps]),file=f)
 if max(zones[:2])>=97 or zones[-1]>=47 or mem<400:raise RuntimeError(('resource stop',zones,mem))
 time.sleep(.5)
def wait(name,token):
 for _ in range(135):
  check()
  if token in Path(name+'.log').read_text(errors='replace'):return
 raise TimeoutError(name)
def stop(*args):raise KeyboardInterrupt
signal.signal(signal.SIGTERM,stop)
try:
 for k,token in [('vio','ROS 2 stereo/IMU'),('stereo','/rm27/bootstrap/stereo_pose')]:
  args=[a/'bin'/('rm27-vio-a09' if k=='vio' else 'rm27-bootstrap-stereo'),'--ros-args']
  opts=dict(settings_file=a/'config/sitl/RM27_Harrier_IMU_Stereo_baseline.yaml',vocab_file=a/'data/ORBvoc.txt',left_topic=params['left'],right_topic=params['right'],sync_tolerance=0.005,use_viewer='false')
  if k=='vio':opts.update(imu_topic=params['imu'],clock_topic=params['clock'],init_gate='"off"',sim_nav_guard='false')
  else:opts.update(post_handoff_hz=5)
  for key,value in opts.items():args+=['-p',f'{key}:={value}']
  start(k,*args)
  wait(k,token)
  if k=='vio' and layout in ('balanced','split','dedicated') and bind:
   for task in Path('/proc',str(jobs[k].pid),'task').glob('*'):
    try:
     if (task/'comm').read_text().strip()=='rm27-backend':
      os.sched_setaffinity(int(task.name),{4,5,6,7} if layout=='balanced' else ({4,5,7} if layout=='split' else {4,5}))
    except ProcessLookupError:pass
 os.environ['PYTHONPATH']=f"{a}/python:{a}/python/stage2:"+os.environ['PYTHONPATH']
 start('tag',sys.executable,'-Bu',a/'python/tag_observer.py',d,'--ros-args','-p','left_topic:='+params['left'],'-p','right_topic:='+params['right'],'-p','clock_topic:=/rm27/input/tag/time_reference')
 wait('tag','tag bootstrap observation enabled')
 if layout in ('balanced','split','isolate','dedicated') and bind:
  for task in Path('/proc',str(jobs['stereo'].pid),'task').glob('*'):
   try:os.sched_setaffinity(int(task.name),{2,3})
   except ProcessLookupError:pass
 start('player',a/'bin/play',base/'data/replay',sys.argv[1],mode)
 end=time.monotonic()+110+29/float(sys.argv[1])
 while jobs['player'].poll() is None:
  check()
  if time.monotonic()>end:raise TimeoutError('playback')
 with open('affinity.txt','w') as out:
  for k,v in jobs.items():
   for task in Path('/proc',str(v.pid),'task').glob('*'):
    try:print(k,task.name,(task/'comm').read_text().strip(),sorted(os.sched_getaffinity(int(task.name))),file=out)
    except OSError:pass
 for k in ('vio','stereo','tag'):
  if jobs[k].poll()!=None:raise RuntimeError(k+' terminated')
 print('player',jobs['player'].returncode)
 sys.exit(jobs['player'].returncode)
finally:
 for k,v in reversed(list(jobs.items())):
  if v.poll() is None:os.killpg(v.pid,signal.SIGINT if k!='tag' else signal.SIGTERM)
 for k,v in jobs.items():
  try:v.wait(12)
  except sp.TimeoutExpired:os.killpg(v.pid,signal.SIGKILL);v.wait()
  print(k,v.returncode)
  (d/(k+'.exit')).write_text(str(v.returncode))
 sp.run([sys.executable,'-B',a/'python/gray_client.py','stats'],stdout=open('gray.json','w'),check=True)
 print('stopped',time.ctime())
