"""Flight Lab. Post-run analysis only. Never imported by the flight controller."""
import collections, csv, hashlib, json, math, os, re, statistics, tarfile, tempfile
from pathlib import Path
import xml.etree.ElementTree as ET
from engine import evidence, load, read, RUNS, LOCK, fcntl
try:
    from orjson import loads
except ImportError:
    loads=json.loads

VERSION="1.5.0"
SCHEMA=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
ROOT_LOGS=('console.log','parameters.json','changes.diff','sources.json','meta.json','supervisor.log')
EVENTS=('timeline.jsonl','feedback.jsonl','setpoints.jsonl','board_camera_observations.jsonl',
        'nested_observations.jsonl','stereo_delivery.jsonl','down_tag_quality.jsonl','vio_continuity.jsonl')
TABLES=('truth.csv','raw_pressure.csv','tag_localizer.csv','tof_observations.csv','vio_local_map.csv',
        'vio_pair_profile.csv','native_stereo_rx.csv')
OTHER=('controller.log','vio.log','stereo.log','px4.log','gazebo.log','bridge.log','vio_guard.log','board_camera.log',
       'continuous_audit.json','flight_audit.json','control_result.json','continuous_result.json','tof_scene.sha256',
       'tof_world.sdf','continuous_source.tar','continuous_profile.txt','down_fov_deg.txt','tof_sim_source.sha256')
LOGS=ROOT_LOGS+EVENTS+TABLES+tuple(f for f in OTHER if f.endswith(('.json','.log','.txt')))
ANSI=re.compile(r'\x1b\[[\d;]*m')
def num(v):
    try:
        x=float(v)
        if math.isfinite(x):return x
    except (ValueError,TypeError,OverflowError): pass

def med(a):
    return statistics.median(a) if a else None

def span(a):
    return max(a)-min(a) if a else None

def obj(p):
    o=load(p,{})
    return o if isinstance(o,dict) else {}

def stamp(x):
    for k,scale in [('sim_s',1),('sim_us',1e6),('exposure_us',1e6),('src_sim_us',1e6),('source_sim_us',1e6),('t',1)]:
        v=num(x.get(k))
        if v is not None:return round(v/scale,6)

def rows(p,issues):
    if not p.is_file():return
    with p.open(errors='replace') as f:
        if p.suffix=='.csv':
            yield from csv.DictReader(f)
        else:
            for line in f:
                try:
                    x=loads(line)
                    if isinstance(x,dict):yield x
                    else:issues[p.name]+=1
                except ValueError:issues[p.name]+=1

def config(p):
    try:
        with tarfile.open(p/'continuous_source.tar','r:') as archive:
            member=next(x for x in archive if x.name.endswith('/f04_acceptance.json') and x.isfile() and x.size<100000)
            return loads(archive.extractfile(member).read())
    except (OSError,ValueError,StopIteration,tarfile.TarError):return {}

def identity(d,p):
    m=obj(d/'meta.json')
    model=next((l.split()[0] for l in read(p/'tof_scene.sha256').splitlines() if l.endswith('/drone_harrier/model.sdf')),None)
    return [m.get('mode'),m.get('release'),m.get('airframe'),m.get('viewer'),m.get('down_fov') or 90,
            read(p/'continuous_profile.txt').strip(),model]

def choose(d,stage):
    if stage=='auto':
        stage='live' if evidence(d,'live').is_dir() else 'dry'
    return stage,evidence(d,stage)

def fingerprint(d,p):
    data=[SCHEMA]
    for f in [*(d/k for k in ROOT_LOGS),*(p/k for k in EVENTS+TABLES+OTHER),*sorted((p/'px4').glob('log/*/*.ulg'))]:
        try:s=f.stat()
        except OSError:continue
        data.append((f.name,s.st_mtime_ns,s.st_size))
    return hashlib.sha256(str(data).encode()).hexdigest()

def dump(p,x):
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False,mode='w') as f:
        tmp=Path(f.name)
        try:json.dump(x,f,ensure_ascii=False,allow_nan=False,separators=(',',':'))
        except Exception:
            tmp.unlink(missing_ok=True)
            raise
    tmp.replace(p)

def series():
    return collections.defaultdict(list)

def add(data,key,t,v):
    v=num(v)
    if v is not None and t is not None and t>=0:data[key].append([round(t,5),round(v,7)])

def read_ulg(p,data,issues):
    files=list((p/'px4').glob('log/*/*.ulg'))
    if len(files)!=1:
        if files:issues['ULog 数量不唯一']+=1
        return
    try:
        from pyulog import ULog
        u=ULog(str(files[0]),message_name_filter_list=['actuator_outputs','vehicle_attitude'])
        for rec in u.data_list:
            if rec.multi_id:continue
            a=rec.data
            if rec.name=='actuator_outputs':
                for j in range(4):
                    key='motor'+str(j)
                    for t,v in zip(a['timestamp'],a['output[%d]'%j]):
                        add(data,key,float(t)/1e6,v)
    except Exception as e:
        issues['ULog 读取失败：'+type(e).__name__]+=1

def reduce_points(points,budget=2200):
    if len(points)<=budget:return points
    w=math.ceil(len(points)/(budget//2))
    out=[points[0]]
    for k in range(1,len(points)-1,w):
        part=points[k:min(k+w,len(points)-1)]
        if part:
            lo=min(part,key=lambda v:v[1]);hi=max(part,key=lambda v:v[1])
            out.extend(sorted([lo,hi]) if lo!=hi else [lo])
    return out+[points[-1]]

def extract(p,timeline,issues):
    data=series()
    frame=next((e for e in timeline if e.get('event')=='hpad_position_frame_registered'),None)
    reg=frame and frame.get('px4_pad_ned') and frame.get('enu_pad')
    def world(prefix,t,v):
        if not reg or t<stamp(frame) or len(v)!=3:return
        orig=frame['px4_pad_ned'];base=frame['enu_pad']
        c,s=math.cos(frame['yaw_delta']),math.sin(frame['yaw_delta'])
        if None not in v[:2]:
            n,e=v[0]-orig[0],v[1]-orig[1]
            add(data,prefix+'X',t,base[0]-s*n+c*e)
            add(data,prefix+'Y',t,base[1]+c*n+s*e)
        if v[2] is not None:add(data,prefix+'Z',t,base[2]+orig[2]-v[2])
    wall=[];samples={}
    for a in rows(p/'truth.csv',issues):
        t=stamp(a)
        for k in 'xyz':add(data,'truth'+k.upper(),t,a.get(k))
        if t is not None and num(a.get('recv_wall_us')):wall.append((float(a['recv_wall_us'])/1e6,t))
    if wall:
        import bisect
        last=0
        for i,(ts,t) in enumerate(wall):
            if ts-wall[last][0]>=1:
                add(data,'rtf',t,(t-wall[last][1])/(ts-wall[last][0]));last=i
        for l in read(p/'vio.log').splitlines():
            m=re.search(r'\[(\d+\.\d+)\].*\[VIO_PERF\] pairs_hz=([\d.]+) ok_hz=([\d.]+) imu_hz=([\d.]+)',l)
            if not m:continue
            ts,cam,vio,imu=map(float,m.groups())
            i=bisect.bisect_left(wall,(ts,))
            if i>=len(wall) or abs(wall[i][0]-ts)>.35:continue
            for k,v in [('camera',cam),('vio',vio),('imu',imu)]:add(data,k,wall[i][1],v)
    for a in rows(p/'feedback.jsonl',issues):
        t=stamp(a);kind=a.get('event')
        if t is None:continue
        if kind in ('vision','local_position'):
            name='ev' if kind=='vision' else 'px'
            v=a.get('ned') or []
            if len(v)==3 and all(num(x)!=None for x in v):
                world(name,t,v)
                if v[2]!=None:add(data,name+'Up',t,-v[2])
            if kind=='local_position' and a.get('velocity') and None not in a['velocity']:
                add(data,'speed',t,math.hypot(*a['velocity']))
        elif kind=='stereo':
            for k,v in zip('XYZ',a.get('enu') or []):add(data,'stereo'+k,t,v)
        elif kind=='attitude' and len(a.get('q') or [])==4 and all(num(x)!=None for x in a['q']):
            w,x,y,z=a['q']
            angles=[math.atan2(2*(w*x+y*z),1-2*(x*x+y*y)),math.asin(max(-1,min(1,2*(w*y-z*x)))),
                    math.atan2(2*(w*z+x*y),1-2*(y*y+z*z))]
            for k,v in zip(('roll','pitch','yaw'),angles):add(data,k,t,math.degrees(v))
        elif kind=='vio':
            h=a.get('health') or {}
            for k in ('tracking_valid','imu_initialized','inertial_ba2','navigation_ready'):add(data,k,t,h.get(k))
        elif kind=='bootstrap':
            for k in ['imu_age_s','pressure_age_s','stereo_age_s']:
                if num(a.get(k)) is not None:add(data,k,t,a[k]*1000)
        elif kind=='launch_height_check':
            add(data,'baro',t,a.get('pressure_only_m'));add(data,'stereoH',t,a.get('stereo_m'))
        elif kind in ('tof_relaunch','tof_terminal'):
            for key in ('tof_up_m','fused_up_m','bias_m'):add(data,key,t,a.get(key))
        elif kind=='down_tag_flare_setpoint' and num(a.get('body_error_m')) is not None:add(data,'tagError',t,a['body_error_m']*1000)
        elif kind=='return_turn':add(data,'turnOffset',t,a.get('off_center_m'))
        elif kind=='return_route_motion':
            for key,v in zip(('corridorXY','corridorZ'),a.get('corridor_error') or []):add(data,key,t,v)
        elif kind=='route_motion' and a.get('actual_enu') and a.get('point'):
            add(data,'routeError',t,math.dist(a['actual_enu'][:2],a['point'][:2]))
        elif kind=='flare_checkout':
            add(data,'flareDiff',t,a.get('pressure_tag_disagreement_m'))
        elif kind=='estimator_status_flags' and a.get('fusion'):add(data,'fusion',t,a['fusion'][0])
    for a in rows(p/'stereo_delivery.jsonl',issues):
        t=stamp(a)
        pub,rx=num(a.get('publish_wall_ns')),num(a.get('dds_rx_wall_ns'))
        if pub and rx and rx>=pub:add(data,'dds',t,(rx-pub)/1e6)
        if t and num(a.get('exposure_us')):add(data,'age',t,(t-a['exposure_us']/1e6)*1000)
    for a in rows(p/'setpoints.jsonl',issues):
        t=stamp(a)
        if t is None:continue
        if a.get('event')=='position':
            v=a.get('ned') or []
            world('cmd',t,v)
            if len(v)==3 and v[2] is not None:add(data,'cmdUp',t,-v[2])
        if a.get('motion_target'):add(data,'targetH',t,a['motion_target'][0])
        add(data,'thrust',t,a.get('thrust'))
    for a in rows(p/'tof_observations.csv',issues):
        t=stamp(a);ok=a.get('valid')=='1'
        add(data,'tofValid',t,ok)
        if ok:add(data,'tof',t,a.get('range_m'))
    for a in rows(p/'tag_localizer.csv',issues):
        add(data,'tag'+str(a.get('camera')),stamp(a),a.get('detected'))
    for a in rows(p/'down_tag_quality.jsonl',issues):add(data,'tagPx',stamp(a),a.get('reprojection_px'))
    for a in rows(p/'board_camera_observations.jsonl',issues):
        t=stamp(a);r=a.get('result') or {}
        add(data,'board',t,bool(r))
        rms=r.get('reprojection_px')
        if rms:add(data,'boardPx',t,max((v for v in rms if num(v)!=None),default=None) if isinstance(rms,list) else rms)
        if num(r.get('eye_gap_m')) is not None:add(data,'gap',t,r['eye_gap_m']*1000)
    for a in rows(p/'vio_local_map.csv',issues):add(data,'features',stamp(a),a.get('features'))
    for a in rows(p/'native_stereo_rx.csv',issues):
        if stamp(a)!=None:samples.setdefault(a.get('eye'),set()).add(stamp(a))
    for e in timeline:
        t=stamp(e)
        if e.get('event')=='land':add(data,'contact',t,e.get('contact'))
        if e.get('event')=='status':
            add(data,'armed',t,e.get('armed')==2);add(data,'offboard',t,e.get('nav')==14)
    read_ulg(p,data,issues)
    for v in data.values():v.sort(key=lambda pt:pt[0])
    return data,samples

RULES=[
 ('tof|rangefinder','ToF 测高','测距辅助条件未满足','核对量程、表面基准、时间差和斜距修正。','tof','tof_observations.csv'),
 ('tag|flare|pad_contact','AprilTag','进近或精降未达到条件','检查前下视交接、重投影和近地测距。','tag','tag_localizer.csv'),
 ('armor|board_|terminal_','装甲板','板前定位或悬停被中断','核对左右目观测、先验搜索区和悬停窗口。','board','board_camera_observations.jsonl'),
 ('imu|stereo|gyro','惯性与相机','采样或运动检查未通过','检查双目配对、IMU 时效和姿态变化。','perf','vio.log'),
 ('vio|mapping|fusion|feedback|epoch','视觉定位','定位连续性或融合检查未通过','对齐位姿更新时间，检查地图重置和融合状态。','tracking','feedback.jsonl'),
 ('turn|yaw','航线控制','掉头阶段未满足控制条件','核对航向、横向偏移与姿态变化。','angles','feedback.jsonl'),
 ('corridor|route|column|clearance','航线控制','未满足航线或净空约束','对照目标轨迹、估计位置和实际运动。','path','feedback.jsonl'),
 ('clock|writer|dds|publisher|transport','通信','时钟或消息发布异常','检查时钟、发布源和消息间隔。','age','bridge.log'),
 ('offboard|arm|mode|authority|preflight','飞控','飞控状态或控制权未确认','检查命令回执、飞行模式、位置有效性及接地反馈。','state','timeline.jsonl'),
 ('land|contact|ground','地面接触','落地或接触确认未完成','对照接地标志、速度与电机输出。','state','timeline.jsonl')]
def vals(data,key,a=-math.inf,b=math.inf):
    return [v for t,v in data.get(key,[]) if a<=t<=b]

def analyze(d,p,stage):
    meta=obj(d/'meta.json')
    issues=collections.Counter()
    auditfile='continuous_audit.json' if stage=='live' else 'flight_audit.json'
    audit=obj(p/auditfile)
    control=obj(p/'continuous_result.json') or obj(p/'control_result.json')
    timeline=[e for e in rows(p/'timeline.jsonl',issues) if stamp(e)!=None]
    stages=[{'t':stamp(x),'name':x.get('phase')} for x in timeline if x.get('event')=='stage']
    raw=audit.get('first_failure') or control.get('first_failure') or next((x['first_failure'] for x in timeline if x.get('first_failure')),None)
    if not raw and stage=='live':raw=meta.get('failure')
    fault=raw if isinstance(raw,dict) else {}
    reason=str(fault.get('reason') or raw or '')
    phase=fault.get('phase') or next((e['name'] for e in reversed(stages) if e['name'] not in ('WITHDRAW','COMPLETE','HUMAN_STOP')),None)
    when=num(fault.get('sim_s'))
    if when==None:when=next((s['t'] for s in stages if s['name']=='WITHDRAW'),None)
    flight=meta.get('mode') in ('full','check')
    passed=audit.get('verdict')=='PASS' if flight else meta.get('status')=='通过'
    state='pass' if passed else 'stop' if meta.get('status')=='已停止' else 'fail' if (raw or meta.get('status')=='失败' or audit.get('verdict') in ('FAIL','NOT_PASSED')) else 'unknown'
    if not p.exists() and stage=='live':
        raise ValueError('本轮没有完整任务数据，请切换至无动力阶段。')
    cfg=config(p)
    try:
        data,eyes=extract(p,timeline,issues)
    except (ValueError,TypeError,IndexError,KeyError,AttributeError,ArithmeticError,csv.Error,OSError) as exc:
        issues['采样格式异常，已退回审计和时间线：'+type(exc).__name__]+=1
        data,eyes={},{}
    def event(name,ph=None):
        return next((e for e in reversed(timeline) if e.get('event')==name and (not ph or e.get('phase')==ph)
                     and (when==None or stamp(e)<=when+.001)),{})
    def start(ph):
        return next((s['t'] for s in stages if s['name']==ph),None)
    info=dict(module='任务流程',chart='height',confidence='证据不足',query='',cause='',facts=[],chain=[],next='',source='timeline.jsonl')
    def setinfo(module,title,cause,advice,chart='height',source='timeline.jsonl',level='已确认',query=''):
        info.update(module=module,title=title,cause=cause,next=advice,chart=chart,source=source,confidence=level,query=query)
    def fact(title,value,file,at=None):
        info['facts'].append(dict(label=title,value=value,file=file,time=at))
    chain=info['chain']
    u=audit.get('ulog') or {}
    summary=read(p/'controller.log')[-16000:]+'\n'+read(d/'console.log')[-20000:]
    geom=re.search(r'(?:geometry resource changed: |survey resource changed: |H-pad yaw clearance input changed: |f04 scene or vehicle changed: |)([^\s:]+(?:\.sdf|\.stl|\.json|\.so|\.py))(?:: FAILED|(?<=\.sdf)\s*$)',summary,re.M)
    checks=audit.get('checks') or {}
    failchecks=[k for k,v in checks.items() if v is False]
    if not flight:
        setinfo('本地检查',{'pass':'模块检查通过','stop':'检查已停止','fail':'模块检查失败'}.get(state,'未找到检查结论'),
                '本轮执行的是参数验证或模块测试，没有飞行轨迹。','查看控制台输出和变更记录。','', 'console.log')
    elif state=='pass':
        if stage=='live':
            setinfo('完整任务','往返任务通过','本轮完整任务审计通过，已确认返航接地和停桨。','可在对比页查看参数变化，或点击时间线复查任一阶段。','height',auditfile)
            if num(audit.get('pad_error_m'))!=None:fact('H 台水平落点误差',f"{audit['pad_error_m']*1000:.2f} mm",auditfile)
            stops=audit.get('motors_after_each_disarm') or []
            if stops:fact('停桨后四路归零帧',' · '.join(f"{s['four_zero']}/{s['frames']}" for s in stops),auditfile)
            z=audit.get('tof_height_aid',{})
            if z:fact('ToF 修正帧',f"复飞 {z.get('relaunch_applied_frames','—')} · 精降 {z.get('hpad_applied_frames','—')}",auditfile)
        else:
            setinfo('无动力检查','无动力预检通过','仅代表本阶段通过，不代表有动力飞行结果。','选择完整任务查看后续阶段。','state',auditfile)
            fact('通过的审计项',str(sum(v is True for v in checks.values())),auditfile)
            if checks.get('all_motors_zero'):fact('电机输出','四路全零',auditfile)
    elif state=='stop':
        setinfo('任务流程','本轮由操作员停止','任务未走完，不按飞行故障归类。','如需定位停止前状态，可检查事件时间线。',source='console.log')
    elif not timeline and geom and ('changed:' in summary or ': FAILED' in summary):
        file='controller.log' if geom[1] in read(p/'controller.log') else 'console.log'
        setinfo('仿真环境','场景或依赖校验失败','当前资源与任务要求的校验记录不一致，启动被阻止。','核对变更文件与工作目录，再重新生成并验证对应场景。','',file)
        fact('校验对象',Path(geom[1]).name,file)
        chain+=['资源不匹配','预检中止','未进入飞行']
    else:
        setinfo('任务流程','任务未完成' if state=='fail' else '缺少完整审计',
                '现有证据不足以确定根因。','查看控制器输出与首个失败事件，核对日志是否完整。','height','controller.log' if (p/'controller.log').exists() else 'console.log','证据不足')
        if not reason and failchecks:reason=', '.join(failchecks)
        for pattern,module,title,action,chart,source in RULES:
            if re.search(pattern,reason,re.I):
                setinfo(module,title,'审计记录了退出条件，尚不能确认更早的原因。',action,chart,source,'触发项已知',
                        {'tag':'Tag','tof':'ToF','board':'装甲板','tracking':'VIO','angles':'掉头'}.get(chart,''))
                break
        if not reason and not timeline:
            err=next((s for s in ANSI.sub('',summary).splitlines() if re.search(r'(?:Error:|No such file|not found|校验失败|超时|检查失败)',s) and not s.startswith('RuntimeError: 进程退出码')),None)
            if err:fact('启动异常',err[:180],info['source'])
        if phase in ('EXCITE','CLIMB','SHIFT_RIGHT','SETTLE') and event('guard').get('clear') is False and when is not None:
            setinfo('起飞定位','初始化保护触发','定位或净空条件不满足，程序退出控制。','检查双目位置、姿态、气压和高度一致性。','boundary','feedback.jsonl','触发项已知','任务初始化')
            for axis,limits in zip('XY',cfg.get('bootstrap_body_center_xy_enu_m',[])):
                lo,hi=limits
                recent=[(t,v) for t,v in data.get('stereo'+axis,[]) if when-.26<=t<=when]
                if not recent:continue
                t,v=recent[-1]
                if lo<=v<=hi:continue
                edge=hi if v>hi else lo
                setinfo('起飞定位','双目估计位置越过起飞区边界',
                        '起飞区检查未通过，随后控制权释放。越界量来自双目估计，不能直接当作真实位移。',
                        '对照双目位置与 Gazebo 真值，检查起飞时的前后摆动幅度和坐标对齐。','boundary'+axis,'feedback.jsonl','已确认','任务初始化')
                data['edge'+axis]=[[a,edge] for a,_ in data['stereo'+axis]]
                fact('双目估计 · '+axis,f'{v:.6f} m', 'feedback.jsonl',t)
                fact('本轮边界',f'{lo:.3f} – {hi:.3f} m','f04_acceptance.json')
                fact('越界量',f'{abs(v-edge)*1000:.3f} mm','feedback.jsonl',t)
                chain+=['双目位置越界','净空检查未通过','释放控制权']
                break
        elif phase=='RETURN_ACQUIRE' and 'arm' in reason and when is not None:
            ack=next((e for e in reversed(timeline) if e.get('phase')==phase and e.get('event')=='ack' and e.get('action')=='ARM' and stamp(e)<=when),{})
            land=event('land')
            ok=ack.get('result')==0
            setinfo('复飞接管','二次解锁后的地面确认失败' if ok else '二次解锁未获确认',
                    ('PX4 已接受解锁请求，但复飞所需的模式、接地和姿态联合检查未通过。' if ok else '退出前没有找到成功的解锁回执。')+
                    '仅凭合并错误码无法断定具体是哪一项。',
                    '核对命令回执与解锁状态的到达顺序，再查接地信号、角速度窗口及电机怠速时的机体晃动。','state','timeline.jsonl','触发项已知','接地')
            fact('解锁回执','已接受' if ok else str(ack.get('result','缺失')),'timeline.jsonl',stamp(ack))
            if land:fact('最后接地反馈','仍在地面' if land.get('contact') and land.get('landed') else '未同时确认','timeline.jsonl',stamp(land))
            armed=next((e for e in timeline if e.get('event')=='status' and e.get('armed')==2 and stamp(e)>=(stamp(ack) or when)),None)
            if armed and stamp(armed)>when:
                fact('解锁状态晚于退出',f'{(stamp(armed)-when)*1000:.0f} ms','timeline.jsonl',stamp(armed))
            chain+=['请求二次解锁','收到接受回执' if ok else '未确认接受','复飞前检查中断']

        elif phase=='RELAUNCH' and when and start('RELAUNCH') is not None:
            t0=start('RELAUNCH')
            cmd=vals(data,'cmdUp',t0,when)
            heights=vals(data,'truthZ',t0,when)
            guard=event('vertical_relaunch_guard')
            motors=[vals(data,'motor'+str(i),max(t0,when-4),when) for i in range(4)]
            strong=all(len(x)>20 and med(x)>600 for x in motors)
            observed=[t for t,_ in data.get('truthZ',[]) if t0<=t<=when]
            if len(observed)>=10 and span(observed)>.85*(when-t0) and cmd and span(cmd)>.30 and span(heights)<.03 and when-t0>3:
                setinfo('地面接触','复飞有输出，机体未离地' if strong else '目标上升，机体未离地',
                        '高度指令持续上升，Gazebo 真值几乎不变。'+('四路输出持续较高，疑似地面接触卡滞；输出指令不能证明实际推力。' if strong else '缺少持续高输出的证据，不能确定是接触还是动力问题。'),
                        '核对底框与落点接缝、碰撞体穿入及电机实际推力。可在相同落点复现接触，再与平面试验对比。','rise','timeline.jsonl','原因待验证','复飞')
                fact('复飞目标变化',f'{span(cmd):.3f} m','setpoints.jsonl',when-.2)
                fact('真值高度波动',f'{span(heights)*1000:.2f} mm','truth.csv',when)
                if strong:fact('末段四路输出中位数',' / '.join(str(round(med(x))) for x in motors),'电机曲线',when-1)
                fact('复飞持续',f'{when-t0:.3f} s','timeline.jsonl',when)
                chain+=['目标高度上升','四路高输出' if strong else '动力待核实','机体未离地','复飞保护退出']
            elif guard:
                if guard.get('horizontal_m',0)>guard.get('max_horizontal_m',math.inf):
                    info.update(title='复飞横向偏差超限',cause='水平偏差超出本轮复飞走廊。',confidence='已确认')
                elif guard.get('pressure_height') is None:
                    info.update(title='复飞缺少有效气压高度',cause='退出时气压高度不可用。',chart='pressure')
        if reason:fact('首个退出条件',reason,'timeline.jsonl' if timeline else auditfile,when)
        if when is not None and not chain:
            recent=[e for e in timeline if when-3<=stamp(e)<=when]
            denied=next((e for e in reversed(recent) if e.get('event')=='ack' and e.get('result') in [1,2,3,4,6]),None)
            lost=next((e for e in recent if e.get('event')=='status' and e.get('failsafe')),None)
            if denied:
                fact('PX4 回执',str(denied.get('action'))+' · result='+str(denied['result']),'timeline.jsonl',stamp(denied))
                chain.append('飞控未接受指令')
            if lost:
                fact('保护状态',f"{stamp(lost):.3f} s 已触发",'timeline.jsonl',stamp(lost))
                chain.append('PX4 保护已触发')
            guard=event('guard')
            if guard and 0<=when-stamp(guard)<.25:
                for k,name in [('stereo_age','双目'),('pressure_age','气压'),('imu_age','IMU')]:
                    if num(guard.get(k)) is not None:
                        fact(name+'数据时龄',f'{guard[k]*1000:.1f} ms','timeline.jsonl',stamp(guard))
                        if k!='imu_age' and guard[k]>.20 and phase in ('EXCITE','SHIFT_RIGHT','CLIMB'):
                            chain.append(name+'数据超过 200 ms')
                            info.update(title=name+'数据过期',module='通信',cause='起飞定位所需的数据未在时限内更新。',confidence='触发项已知',chart='age')
            for k,label,file,pattern in [
                ('tracking_valid','有效跟踪占比','feedback.jsonl','vio|stereo|fusion|position'),
                ('tofValid','有效测距占比','tof_observations.csv','tof|height|range|flare'),
                ('board','装甲板解算占比','board_camera_observations.jsonl','board|armor|terminal'),
                ('tagdown','下视检出占比','tag_localizer.csv','tag|flare')]:
                if not re.search(pattern,reason,re.I):continue
                window=vals(data,k,when-2,when)
                if len(window)>=3:fact('退出前 2 秒 · '+label,f'{sum(window)*100/len(window):.0f}%（{len(window)} 帧）',file,when)
            if reason:chain.append('任务中止')
        if any(x.get('reason')=='withdrawn_and_ground_confirmed' for x in timeline):
            if not chain:chain.append('任务退出')
            chain.append('接地停桨已确认')
    for item in stages:
        if item['name']=='RELAUNCH' and item.get('t') is not None:
            t0=item['t'];t1=next((s['t'] for s in stages if s['t']>t0),when or t0+24)
            for key in ('cmdUp','pxUp','truthZ','tof'):
                v=[(t,x) for t,x in data.get(key,[]) if t0<=t<=t1]
                if v:data[key+'Rise']=[[t,round(x-v[0][1],7)] for t,x in v]
    metrics={};modules=[]
    def mod(k,msg,grade='ok'):
        if k==info['module'] and state=='fail':grade='bad'
        modules.append([k,grade,msg])
    def metric(k,v,digits=2):
        if v is not None:metrics[k]=round(v,digits)
    def report(k,key,fmt,unit='',warn=False):
        a=vals(data,key)
        mod(k,fmt.format(med(a))+unit if a else '无有效样本',('warn' if warn else 'ok') if a else 'none')
    if flight:
        known=bool(timeline) or passed
        mod('仿真环境','已记录仿真时钟' if data.get('truthZ') else '无真值记录','ok' if data.get('truthZ') else 'none')
        report('飞控','offboard','有模式反馈',warn=not any(vals(data,'offboard')) and known)
        if data.get('motor0'):
            peak=max(max(vals(data,'motor'+str(i)) or [0]) for i in range(4))
            metric('四路输出峰值',peak,0)
            mod('动力输出',f'峰值 {peak:.0f} · ULog','warn' if stage=='dry' and peak>0 else 'ok')
        else:mod('动力输出','无电机记录','none')
        ba=any(vals(data,'inertial_ba2'))
        mod('视觉定位','BA2 已完成' if ba else 'BA2 未完成' if data.get('inertial_ba2') else '无定位记录','ok' if ba else 'warn' if stage=='live' and start('CLIMB')!=None else 'none')
        if eyes:
            left=eyes.get('left',set());right=eyes.get('right',set())
            mod('双目相机',f'{len(left&right)} 对同曝光图像','ok' if len(left&right)>=.98*len(left|right) else 'warn')
        else:mod('双目相机','无曝光记录','none')
        report('IMU','imu','中位 {:.0f}',' Hz',warn=med(vals(data,'imu'))==0)
        report('航线控制','cmdX','已记录位置目标')
        board=vals(data,'board')
        mod('装甲板',f'{int(sum(board))} 帧有解算' if board else '无观测记录','ok' if any(board) else 'warn' if start('BOARD_HOVER') else 'none')
        tag=vals(data,'tagdown')
        front=vals(data,'tagfront')
        mod('AprilTag',f'前视 {int(sum(front))} · 下视 {int(sum(tag))} 帧' if tag or front else '无观测记录','warn' if start('TAG_DESCEND') and not any(tag) else 'ok' if any(tag) or any(front) else 'none')
        tof=vals(data,'tofValid')
        mod('ToF 测高',f'{int(sum(tof))} 帧有效测距' if tof else '无测距记录','ok' if any(tof) else 'warn' if tof else 'none')
        report('地面接触','contact','有接地反馈')
        report('实时率','rtf','中位 {:.2f}',' ×')
        delays=vals(data,'stereo_age_s')
        mod('通信',f'初始化双目最大时龄 {max(delays):.0f} ms' if delays else '无时龄记录','warn' if delays and max(delays)>250 else 'ok' if delays else 'none')
        if state=='fail' and not any(x[1]=='bad' for x in modules):mod(info['module'],info['title'],'bad')
        for key,name in [('vio','VIO 跟踪中位数 · Hz'),('camera','双目接收中位数 · Hz'),('imu','IMU 接收中位数 · Hz'),('rtf','仿真实时率中位数'),('features','特征点中位数'),('boardPx','装甲板重投影中位数 · px'),('tagPx','下视重投影中位数 · px')]:
            metric(name,med(vals(data,key)))
        if start('CLIMB') and start('HPAD_HOLD'):metric('起飞至位置接管 · s',start('HPAD_HOLD')-start('CLIMB'))
        if num(audit.get('pad_error_m'))!=None:metric('水平落点误差 · mm',audit['pad_error_m']*1000)
        if num(cfg.get('bootstrap_forward_excitation_m'))!=None:metric('初始化前后摆幅 · mm',cfg['bootstrap_forward_excitation_m']*1000)
        if vals(data,'turnOffset'):metric('掉头最大水平偏移 · mm',max(vals(data,'turnOffset'))*1000)
        if vals(data,'corridorXY'):metric('返航最大水平偏差 · mm',max(map(abs,vals(data,'corridorXY')))*1000)
        if vals(data,'tagError'):metric('近地最大对中误差 · mm',max(vals(data,'tagError')))
        if vals(data,'gap'):metric('装甲板双目位置差中位数 · mm',med(vals(data,'gap')))
        if eyes:metric('双目未匹配曝光数',len(left^right),0)
        metric('辅助双目 DDS 传输中位数 · ms',med(vals(data,'dds')))
        if u.get('dropouts'):mod('ULog',f"日志丢包 {u['dropouts']} 次",'warn')
        for k,grade,msg in modules:
            if grade=='bad' and k==info['module']:modules[modules.index([k,grade,msg])][2]=info['title']
    if issues:mod('日志完整性','；'.join(f'{k} × {v}' for k,v in issues.items()),'warn')
    if flight and not audit and stage=='dry' and meta.get('mode')=='full' and not p.exists():
        info['cause']='未生成无动力阶段数据。请先检查启动和环境校验输出。'
    output=dict(id=d.name,stage=stage,state=state,mode=meta.get('mode'),phase=phase,time=when,
        status=meta.get('status'),verdict=audit.get('verdict'),flight=flight,stages=stages,metrics=metrics,
        modules=modules,info=info,version=VERSION,identity=identity(d,p),
        detail={k:cfg[k] for k in ('bootstrap_body_center_xy_enu_m','bootstrap_forward_excitation_m') if k in cfg})
    return output,{k:reduce_points(v) for k,v in data.items() if v}

def cached(d,stage,include=False):
    stage,p=choose(d,stage)
    path=d/('offline_'+stage+'.json')
    plots=d/('series_'+stage+'.json')
    key=fingerprint(d,p)
    out=obj(path)
    if out.get('key')!=key or not plots.is_file():
        out,lines=analyze(d,p,stage)
        out['key']=key
        dump(plots,lines)
        dump(path,out)
    if include:out['series']=obj(plots)
    return out

def comparison(d,stage):
    r=cached(d,stage)
    if not r['flight'] or not r['identity'][-1]:return {}
    candidates=[]
    for folder in RUNS.glob('studio_*'):
        if folder==d:continue
        m=obj(folder/'meta.json')
        if m.get('status')!='通过' or not m.get('end'):continue
        p=evidence(folder,r['stage'])
        if not p.is_dir() or r['identity']!=identity(folder,p):continue
        if obj(p/('continuous_audit.json' if r['stage']=='live' else 'flight_audit.json')).get('verdict')!='PASS':continue
        candidates.append(folder)
    if not candidates:return {}
    b=max(candidates)
    base=cached(b,r['stage'])
    def diff(file):
        a,c=obj(d/file),obj(b/file)
        if not a or not c:return []
        return [[k,c.get(k),a.get(k)] for k in sorted(set(a)|set(c)) if c.get(k)!=a.get(k)]
    p=evidence(d,r['stage']);pb=evidence(b,r['stage'])
    def contacts(p):
        try:
            m=ET.parse(p/'tof_world.sdf').find(".//model[@name='Drone-Harrier']")
            if m is not None:return hashlib.sha256(b''.join(ET.tostring(c) for c in m.findall('.//collision'))).hexdigest()
        except (ET.ParseError,OSError):pass
    x,y=contacts(p),contacts(pb)
    return dict(id=b.name,metrics=base['metrics'],params=diff('parameters.json'),sources=[v[0] for v in diff('sources.json')],
                geometry=(x!=y if x and y else None),config=base['detail'])

def excerpt(path,t):
    if not path.is_file():return ''
    if t is None or path.suffix not in ('.csv','.jsonl'):
        with path.open('rb') as f:
            f.seek(max(0,path.stat().st_size-64000))
            return ANSI.sub('',f.read().decode(errors='replace'))
    matches=[]
    with path.open(errors='replace') as f:
        header=f.readline() if path.suffix=='.csv' else ''
        keys=next(csv.reader([header])) if header else []
        for line in f:
            try:x=dict(zip(keys,next(csv.reader([line])))) if keys else loads(line)
            except (ValueError,csv.Error):continue
            if not isinstance(x,dict):continue
            ts=stamp(x)
            if ts!=None and abs(ts-t)<=4:matches.append((abs(ts-t),ts,line[:3500]))
    near=sorted(matches)[:50]
    return header+''.join(l for _,_,l in sorted(near,key=lambda v:v[1]))

def handle(d,op,stage,request):
    if not d or not d.is_dir():raise ValueError('请选择已有运行记录')
    with LOCK.open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
        except BlockingIOError:raise ValueError('本轮结束后可查看离线诊断')
        stage,p=choose(d,stage)
        if op=='log':
            name=request.get('file')
            if name=='f04_acceptance.json':
                snap=config(p)
                return json.dumps(snap,ensure_ascii=False,indent=2) if snap else '未找到本轮配置快照'
            if name not in LOGS:raise ValueError('日志文件不可用')
            return excerpt((d if name in ROOT_LOGS else p)/name,num(request.get('time')))
        if op=='compare':return comparison(d,stage)
        out=cached(d,stage,op=='curves')
        if op=='export':
            out['baseline']=comparison(d,stage)
            out['audit']=obj(p/('continuous_audit.json' if stage=='live' else 'flight_audit.json'))
            out['params']=obj(d/'parameters.json')
            out['logs']={n:excerpt((d if n in ROOT_LOGS else p)/n,None)[-3500:] for n in ('console.log','controller.log','vio.log','px4.log','gazebo.log')}
            dump(d/('diagnosis_'+stage+'.json'),out)
            return str(d)
        return out
