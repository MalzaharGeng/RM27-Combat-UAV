"""Board-local tuning of standalone algorithm stages, no vehicle control."""
import os,sys,math,subprocess as sp,tempfile,json,time,re,shutil,fcntl
from pathlib import Path
here=Path(__file__).resolve().parent
a=here.parent/'algorithms-v2.5.0'
cfg=here/'params.json'
prev=here/'previous.json'
defaults={'features':1000,'fast_initial':20,'fast_min':7,'levels':8,'scale':1.2,'sync_ms':5.0,
          'tof_max_age_ms':120,'tof_max_correction_mm':25,
          'left':'/rm27/input/stereo/left/image','right':'/rm27/input/stereo/right/image',
          'imu':'/rm27/input/imu','down':'/rm27/input/tag/down/image','tof':'/rm27/input/tof','pressure':'/rm27/input/pressure','clock':'/rm27/input/time_reference'}
limits={'features':(200,2500),'fast_initial':(1,100),'fast_min':(1,100),'levels':(2,12),'scale':(1.05,1.6),'sync_ms':(.1,10.),'tof_max_age_ms':(10,120),'tof_max_correction_mm':(0,25)}
def require(test,reason):
    if not test:raise ValueError(reason)
def validate(d):
    require(d.keys()==defaults.keys(),'参数名不匹配')
    for k,v in d.items():
        if k in limits:
            lo,hi=limits[k]
            require(type(v) in (float,int) and (type(defaults[k])==float or type(v)==int) and lo<=v<=hi,f'{k}: {lo}..{hi}')
        else:
            require(isinstance(v,str) and re.fullmatch(r'(/[a-zA-Z_][a-zA-Z_0-9]*)+',v),k+' 需要完整 ROS 话题')
    require(d['fast_min']<=d['fast_initial'],'fast_min 超过 fast_initial')
    require(d['left']!=d['right'],'左右目不能相同')
    return d
def save(target,d):
    with tempfile.NamedTemporaryFile('w',dir=here,delete=False) as f:
        json.dump(d,f,indent=2)
        f.write('\n')
    os.replace(f.name,target)
def read(p):return validate(json.loads(p.read_text()))
def settings(d,path):
    t=(a/'config/sitl/RM27_Harrier_IMU_Stereo_baseline.yaml').read_text()
    for key,field in [('features','nFeatures'),('levels','nLevels'),('scale','scaleFactor'),('fast_initial','iniThFAST'),('fast_min','minThFAST')]:
        value=float(d[key]) if key=='scale' else d[key]
        t,n=re.subn('^ORBextractor\\.'+field+':.*$',f'ORBextractor.{field}: {value}',t,flags=re.M)
        require(n==1,field)
    path.write_text(t)
def run():
    cmd,*args=sys.argv[1:] or ['help']
    if cmd=='help':
        print("rm27-tune show | set 参数 值 | undo | reset | sensors [left right imu down tof pressure clock] | vio | stereo | tag | route | guard | checkout | landing")
        return
    with (here/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if not cfg.exists():save(cfg,defaults)
        d=read(cfg)
        if cmd in ('set','undo','reset'):
            if cmd=='set':
                require(len(args)==2 and args[0] in d,'set 参数 值；用 show 查看可用参数')
                k,v=args
                new=validate({**d,k:type(defaults[k])(v)})
            else:new=read(prev) if cmd=='undo' else defaults
            if d!=new:
                save(prev,d)
                save(cfg,new)
            d=new
        if cmd in ('show','set','undo','reset'):
            print(cfg,json.dumps(d,indent=2),sep='\n')
            return
    if cmd=='sensors':
        from sensor_probe import probe
        return probe(d,args)
    if cmd in ('vio','stereo'):
        require(not args,'仅使用已保存的回放配置')
        out=here/'runs'/(cmd+'-'+str(time.time_ns()))
        out.mkdir(parents=True)
        save(out/'params.json',d)
        settings(d,out/'settings.yaml')
        print('回放参数快照:',out,flush=True)
        os.chdir(out)
        os.environ.update(RMW_IMPLEMENTATION='rmw_fastrtps_cpp',FASTRTPS_DEFAULT_PROFILES_FILE=str(a/'config/loopback.xml'))
        exe=a/'bin'/('rm27-vio-a09' if cmd=='vio' else 'rm27-bootstrap-stereo')
        opts={'vocab_file':a/'data/ORBvoc.txt','settings_file':out/'settings.yaml','use_viewer':'false','sync_tolerance':d['sync_ms']/1000.0,
              'left_topic':d['left'],'right_topic':d['right']}
        if cmd=='vio':opts.update(imu_topic=d['imu'],clock_topic=d['clock'],init_gate='"off"',sim_nav_guard='false')
        else:opts.update(post_handoff_hz=5)
        os.execv(exe,[str(exe),'--ros-args',*[x for k,v in opts.items() for x in ('-p',f'{k}:={v}')]])
    if cmd=='landing':
        import continuous_tof_height as tof
        tof.MAX_AGE_US=d['tof_max_age_ms']*1000
        tof.MAX_CORRECTION_M=d['tof_max_correction_mm']/1000.
        import landing_check
        sys.argv=['landing',*args]
        return landing_check.main()
    if cmd in ('tag','route','guard','checkout'):
        os.execv(a/'rm27-algo',['rm27-algo',cmd,*args])
    raise ValueError('未知命令；请用 help')
if __name__=='__main__':
    try:sys.exit(run())
    except (ValueError,OSError) as e:sys.exit(str(e))
