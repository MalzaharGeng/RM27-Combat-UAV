"""Read the workspace as text. Do not import or run edited algorithm modules."""
from tuning import *
import ast
@dataclass(frozen=True)
class Item:
 group:str
 symbol:str
 name:str
 value:str
 default:str
 unit:str
 path:Path
 line:int
 note:str
 key:str=''
 @property
 def search(self):
  return ' '.join([self.group,self.symbol,self.name,self.path.name,self.note,self.key]).lower()
def unit(k):
 for s,u in (('_M_S2','m/s²'),('_M_S','m/s'),('_US','μs'),('_MS','ms'),('_PX','px'),('_S','s'),('_M','m'),('_DEG','°'),('_RAD','rad')):
  if k.upper().endswith(s):return u
 return '—'
def build():
 result=[];cache={}
 def orig(p):return LAST/p.relative_to(W) if p.is_relative_to(W) else p
 def txt(p):
  if p not in cache:cache[p]=read(p)
  return cache[p]
 def emit(group,sym,name,val,baseline,u,p,n,note,key=''):
  if name==sym:name=EXPLAIN.get(sym,sym)
  result.append(Item(group,sym,name,str(val),str(baseline),u,p,n,note,key))
 for group,ks in SECTIONS.items():
  for k in ks:
   f=FIELDS[k];p=f.point.path
   try:value,n=f.match(p)
   except ValueError:value,n='定位失败',0
   sym=f.point.anchor.split(' =')[0] if ' = ' in f.point.anchor+' ' else k
   emit(group,sym,f.name,value,ARMOR_DEFAULTS[k] if k in ARMOR_DEFAULTS else f.match(orig(p))[0],f.unit,p,n,f.help,k)
 names={
 'Camera1.fx':'水平焦距','Camera1.fy':'垂直焦距','Camera1.cx':'水平主点','Camera1.cy':'垂直主点','Stereo.b':'左右相机基线','Camera.type':'相机模型','Camera.width':'图像宽度','Camera.height':'图像高度','Camera.fps':'相机帧率','Camera.RGB':'通道顺序','Stereo.ThDepth':'远近点深度分界','IMU.T_b_c1':'左相机到 IMU 外参矩阵',
 'IMU.NoiseGyro':'陀螺仪噪声密度','IMU.NoiseAcc':'加速度计噪声密度','IMU.GyroWalk':'陀螺仪零偏随机游走','IMU.AccWalk':'加速度计零偏随机游走','IMU.Frequency':'IMU 采样频率','IMU.fastInit':'快速初始化','IMU.InsertKFsWhenLost':'失跟时插入关键帧','IMU.VIBA1Time':'BA1 初始化时间','IMU.VIBA2Time':'BA2 初始化时间',
 'ORBextractor.nFeatures':'特征点数','ORBextractor.nLevels':'金字塔层数','ORBextractor.scaleFactor':'金字塔缩放系数','ORBextractor.iniThFAST':'FAST 初始阈值','ORBextractor.minThFAST':'FAST 最小阈值','loopClosing':'回环检测',
 'Tracking.preserve_mature_map':'保留成熟地图','Tracking.map_recovery_seconds':'重定位时限','Tracking.retain_without_ba2':'未完成 BA2 时保图','Tracking.never_reset_map':'禁用地图重置','Tracking.viba2_recovery_seconds':'BA2 恢复窗口'}
 def yaml(p):
  s=txt(p);out={}
  for m in re.finditer(r'^([\w.]+):[ \t]*([^\n#]+)',s,re.M):
   k,v=m.groups()
   if 'opencv-matrix' in v:
    a=re.search(r'data:\s*(\[[^]]+\])',s[m.end():]);v=' '.join(a[1].split()) if a else '格式异常'
   out[k]=(v.strip(),s.count('\n',0,m.start())+1)
  return out
 old=yaml(orig(CAL))
 for k,(v,n) in yaml(CAL).items():
  g='视觉核心' if k.startswith(('Tracking','ORB')) or k=='loopClosing' else 'IMU 标定' if k.startswith('IMU.') else '双目标定'
  if k.startswith('Viewer.'):g='显示设置'
  u='px' if k.startswith('Camera1.') or k in ('Camera.width','Camera.height') else 'Hz' if k in ('Camera.fps','IMU.Frequency') else 's' if k.endswith(('Time','seconds')) else 'm' if k=='Stereo.b' else '—'
  note='WSL 仿真读取的固定配置。'
  if 'VIBA' in k:note+=' 以有效惯性累计时间 mTinit 判断，不能按启动墙钟时间推算。'
  if g=='显示设置':note='仅启动时选中 ORB Viewer 才会显示。'
  if 'Walk' in k:note+=' 描述零偏的随机变化，不是运行中估计出的零偏。'
  emit(g,k,names.get(k,k),v,old.get(k,('—',))[0],u,CAL,n,note)
 # Resolve ROS launch-time overrides separately from node defaults.

 def declarations(path):
  s=txt(path)
  return {m[1]:(m[2].strip(),s.count('\n',0,m.start())+1) for m in re.finditer(r'declare_parameter<[^>]+>\(\s*"([^"]+)",\s*([^)]+)\)',s)}
 ros_names={'sync_tolerance':'左右目同步容差','post_handoff_hz':'交接后限频','init_gate':'初始化门控','init_gate_min_img_hz':'门控最小帧率','init_gate_airborne_hold':'门控离地等待','init_gate_health_window':'门控健康检查窗','init_gate_max_first_age_ms':'首帧年龄上限','offset_window_seconds':'时钟偏移窗口','require_imu':'需要惯性数据','max_imu_buffer':'IMU 融合缓冲上限','sim_nav_guard':'仿真导航保护','use_viewer':'启动可视化','vocab_file':'词典文件','settings_file':'标定文件'}

 for p,g in [(VIO,'主 VIO 启动'),(AUX,'辅助双目启动')]:
  before=declarations(orig(p))
  for k,(default,n) in declarations(p).items():
   v=default;note='节点声明的默认值。'
   overrides={'sync_tolerance':'0.005','post_handoff_hz':'5','init_gate':'off','sim_nav_guard':'false','clock_topic':'/clock','left_topic':'bridge_topics.json → left','right_topic':'bridge_topics.json → right','imu_topic':'bridge_topics.json → imu','settings_file':str(CAL)}
   if p==VIO:overrides.update(use_viewer='启动时选择',px4_config='本轮 vio_preflight.yaml',vocab_file='~/ORB_SLAM3/Vocabulary/ORBvoc.txt')
   else:overrides.update(pose_topic='/rm27/bootstrap/stereo_pose')
   if k in overrides:
    v=overrides[k];note='由 '+('direct_vio_entry.sh' if p==VIO else 'continuous_sitl.sh')+' 传入，覆盖节点默认值。'
   if k=='post_handoff_hz':note+=' 交接标记出现后才限频。'
   if k.startswith('init_gate_'):note+=' 当前启动方式关闭门控。'
   u='s' if k in ('sync_tolerance','offset_window_seconds','init_gate_airborne_hold','init_gate_health_window') else 'Hz' if k.endswith('_hz') else unit(k)
   emit(g,k,ros_names.get(k,k),v,before.get(k,('—',))[0],u,p,n,note)
 aliases={'continuous_vio_guard':'定位保护','continuous_nested_tag':'嵌套 Tag','continuous_tag_timing':'姿态配对','continuous_nested_timing':'下视时序','continuous_tof_height':'ToF 门限','continuous_tag_descent':'下降与接地','continuous_turn_recovery':'掉头恢复','continuous_contact_wait':'下降与接地','continuous_feedback':'反馈时效','continuous_flare_height':'高度一致性','continuous_corridor':'通道恢复','continuous_all_routes':'航段衔接','continuous_bootstrap_yaw':'任务初始化','continuous_tag_guide':'返航观察','continuous_turn_clearance':'掉头净空','continuous_tag_geometry':'Tag 几何','acceptance':'终端识别','land_feedback':'降落反馈','offboard_lease':'仿真控制状态','f04_board_anchor':'基地板定位','f04_cruise3':'去程巡航','continuous_route40_speed':'航段限速','continuous_down_hold':'下视外参','pose_geometry':'Tag 几何','bootstrap_reference':'初始化外参','continuous_nested_world':'嵌套标记尺寸','direct_mission':'任务初始化'}
 def constants(p):
  body=txt(p);out={}
  for node in ast.parse(body).body:
   if isinstance(node,ast.ClassDef) and node.name=='Mission':nodes=node.body
   else:nodes=[node]
   for s in nodes:
    if not isinstance(s,ast.Assign) or not isinstance(s.targets[0],ast.Name):continue
    k=s.targets[0].id
    if not k.isupper() or k in ('CONFIG','HERE','SURVEY','ROOT','INDEX','TERMINAL','ACTIVE'):continue
    value=ast.unparse(s.value)
    if k in ('OUTER','INNER') and p.stem=='continuous_nested_world':continue
    if isinstance(s.value,ast.Dict):
     for kk,vv in zip(s.value.keys,s.value.values):
      out[k+'.'+str(ast.literal_eval(kk))]=(ast.unparse(vv),vv.lineno)
    else:out[k]=(value,s.lineno)
  return out
 indexed={(x.path,x.line) for x in result if x.key}
 for module,g in aliases.items():
  p=(ST if module.startswith('continuous_') or module=='acceptance' else PY)/(module+'.py')
  if not p.is_file():continue
  defaults=constants(orig(p))
  try:current=constants(p)
  except SyntaxError:continue
  for k,(value,n) in current.items():
   if (p,n) in indexed:continue
   desc=EXPLAIN.get(k,k)
   emit(g,k,desc,value,defaults.get(k,('—',))[0],'s' if k.startswith('TIMEOUT.') else unit(k),p,n,'任务或离线逻辑中的定义；当前模块未必调用此分支。')
 for p in [PY/'return_acceptance.json']:
  base=load(orig(p),{})
  for k,v in load(p,{}).items():
   n=next((i for i,l in enumerate(txt(p).splitlines(),1) if '"'+k+'"' in l),0)
   emit('冻结输入' if p.name=='params.json' else '返航验收',k,EXPLAIN.get(k,k),v,base.get(k,'—'),unit(k),p,n,'输入契约或验收文件。不是动态调参入口。')
 for path,group,specs in [
  (PY/'direct_mission.py','任务初始化',[
   ('lift_m','起飞高度默认值',r'lift_m=([\d.]+)','m'),('max_recoveries','最大恢复次数',r'max_recoveries=(\d+)','次'),('max_flip_attempts','翻转尝试上限',r'max_flip_attempts=(\d+)','次')]),
  (PY/'relaunch_readiness.py','复飞检查',[
   ('flip_entry_deg','翻转判定角度',r'flip_entry_deg=([\d.]+)','°'),('upright','直立倾角上限',r'if g.tilt_deg <= ([\d.]+)','°'),('ground_rate','地面角速度上限',r'angle_rate_deg_s <= ([\d.]+)','°/s'),('lift_min','离地确认下界',r'([\d.]+) <= ground_down-down','m'),('lift_max','离地确认上界',r'ground_down-down <= ([\d.]+)','m')]),
  (ST/'acceptance.py','终端识别',[
   ('hamming','最大汉明距离',r'tag.hamming==(\d+)','位'),('samples','最少合格帧数',r'self.count>=(\d+)','帧'),('dwell','合格窗口时长',r'self.last-self.started>=([\d_]+)','μs'),('host_age','主机接收时效',r'tag.received_mono_s<=([\d.]+)','s'),('exposure_age','曝光时效',r'now_us-tag.exposure_us <=([\d_]+)','μs')]),
  (PY/'pose_geometry.py','Tag 几何',[('front_err','前视重投影误差',r'if err<=([\d.]+)','px'),('front_angle','前视姿态偏差',r'and angle<=([\d.]+)','°')]),
  (TAG,'Tag 识别',[('down_period','下视取样时间格',r'bucket=t//\(([\d_]+)','μs'),('front_period','前视取样时间格',r'if k=="down" else ([\d_]+)\)','μs'),('attitude','曝光姿态配对时差',r'elif a is None or abs\(dt\)>([\d_]+)','μs')])]:
  for k,name,rx,u in specs:
   m=re.search(rx,txt(path));om=re.search(rx,txt(orig(path)))
   if m:emit(group,k,name,m[1],om[1] if om else '—',u,path,txt(path).count('\n',0,m.start())+1,'源码中的判定或默认值。具体运行还取决于输入和所处阶段。')
 return result
EXPLAIN={
 'MAX_AGE_US':'测距有效期','MAX_CORRECTION_M':'测高修正上限','SITL_PAD_CONTACT_M':'仿真接触高度','SITL_OFFSET_FRD':'测距传感器安装偏移','KNOTS':'初始化航向扫动节点','DURATION_S':'扫动总时长','MIN_START_Z_M':'初始高度下限','CENTER_Z_M':'中心高度区间','MAX_SIM_AGE':'观测仿真时效','MAX_PRIOR_DIFFERENCE_M':'先验位置偏差上限','NEAREST_US':'最近姿态配对上限','STRAIGHT_CAP':'直段限速','OUT_PASS':'去程衔接速度','RETURN_PASS':'返航衔接速度','TRIM_OUT':'去程裁剪距离','TRIM_RETURN':'返程裁剪距离','YAW_BASE':'基础航向速率','YAW_FAST':'快速航向速率','CONTACT_WAIT_S':'接地等待时限','SETTLED_DWELL_S':'接地稳定时长','AIRBORNE_FLARE_S':'空中拉平时长','AGREEMENT_M':'高度一致性上限','BARO_GROSS_M':'气压粗差上限','NEAR_CONTACT_M':'近地高度','MIN_HEIGHT_M':'最小高度','MAX_HEIGHT_M':'最大高度','DISAGREEMENT_S':'不一致持续时间','REJOIN_LIMIT_S':'重入时限','RESUME_DWELL_S':'恢复等待时间','CAMERA_BRAKE_GAIN':'相机制动增益','MAX_RECOVERY_S':'恢复超时','START_DRIFT_M':'漂移触发距离','PREDICT_DRIFT_M':'预测漂移阈值','features':'特征点数','fast_initial':'初始 FAST','fast_min':'最小 FAST','levels':'金字塔层数','scale':'缩放系数','sync_ms':'同步容差','tof_max_age_ms':'ToF 最大时效','tof_max_correction_mm':'ToF 最大修正','relaunch_timeout_s':'复飞超时','yaw_error_deg':'航向误差','height_error_m':'高度误差','hold_s':'保持时长','max_speed_m_s':'速度上限'}
EXPLAIN.update(dict(
 px4_config='桥接配置路径',left_topic='左目输入话题',right_topic='右目输入话题',imu_topic='惯性输入话题',clock_topic='时钟输入话题',pose_topic='位姿输出话题',state_topic='跟踪状态话题',record_dir='录制目录',latency_csv='延迟记录路径',trace_csv='跟踪记录路径',land_topic='落地状态话题',dump_dir='图像转储目录',
 left='左目图像话题',right='右目图像话题',imu='IMU 话题',clock='参考时钟话题',pressure='气压话题',tof='测距话题',down='下视图像话题',
 RAW_BASE='原始定位话题前缀',STATUS_TOPIC='保护状态话题',GUARD_NODE='保护节点名称',OUTER='外层标签族与编号',INNER='内层标签族与编号',CODES='嵌套标签尺寸定义',
 LEGACY_DRIFT_M='原漂移边界',OUTWARD_SPEED_M_S='向外运动速度',LOCK_STEP_M='锁定步长',RECENTER_STEP_M='回中步长',REGISTRATION_RESERVE_M='配准余量',BASE_STOP_RESERVE_M='基础停车余量',BRAKING_DECEL_M_S2='制动减速度',RESPONSE_S='响应时长',UNKNOWN_SPEED_M_S='未知速度假设值',MAX_FEEDFORWARD_M_S='前馈上限',LOCK_FLOW_BLEND='锁定光流混合比例',MAX_LOCK_FEEDFORWARD_M_S='锁定前馈上限',FLOOR_VELOCITY_DISAGREEMENT_M_S='地面速度差异限值',FLOOR_DISAGREEMENT_DRIFT_M='地面漂移差异限值',
 FLAG_RECEIPT_LIMIT_S='状态接收时限',FLAG_SIM_LIMIT_S='状态仿真时限',HEALTH_RECEIPT_LIMIT_S='健康消息接收时限',HEALTH_FRAME_LIMIT_US='健康帧有效期',EV_FRAME_LIMIT_US='外部视觉帧有效期',PAIR_SLACK_S='配对时间余量',RECOVERY_MARGIN_M='恢复余量',RESUME_MARGIN_M='重新接入余量',RECENTER_SETPOINT_M='回中参考距离',SOURCE_WAIT_S='等待信号源时长',SOURCE_WINDOW_US='信号源观察窗口',MID_CLIMB='中段爬升限值',BASE_CLIMB='基地段爬升限值',
 REAR_IDENTITY='后向标记身份',STATIONARY_WAIT_S='静止等待时限',STATIONARY_RATE_M_S='静止配准变化率',STATIONARY_TOLERANCE_M='静止配准容差',CENTER_HALF_M='中心区半尺寸',AIRFRAME_M='机体尺寸',AIRFRAME_TILT_DEG='机体倾角',REAR_CENTER='后向标记中心',REAR_AXES='后向标记坐标轴',BASELINE='基线向量',CORNERS='角点几何',
 LAND_SIM_AGE_S='降落状态仿真时效',LAND_WALL_CAP_S='降落墙钟时限',AIR_ROUTE_WALL_CAP_S='空中航段墙钟时限',CLOCK_WALL_CAP_S='时钟墙钟时限',MAX_INITIAL_TRANSPORT_AGE_S='首次传输时效',AUTHORITY_AGE_S='控制权时效',PRESTREAM_S='预发送时长',REQUEST_TIMEOUT_S='请求超时',NAV_OFFBOARD='外部控制模式编号',
 BOARD='基地板中心',K='相机内参矩阵',LEVER='相机杠杆臂',TILT='倾斜角',R_BOARD='基地板旋转矩阵',BOARD_POINTS='基地板几何点',CELL_POINTS='网格坐标',DARK='暗格索引',PIX_FLAGS='棋盘格检测选项',NODES='航段名称',MAX_XY='水平速度上限',MAX_Z='垂直速度上限',SWEEPS='各段扫掠范围',ENTRY_FOOTPRINT='入口覆盖范围',STOP_TOLERANCE_XY='停止水平容差',STOP_TOLERANCE_Z='停止高度容差',STOP_TOLERANCE_V='停止速度容差',
 DOWN_R='下视安装旋转',DOWN_ARM='下视安装偏移',FLU_FRD='机体轴系变换',FRONT_K='前视相机内参',FRONT='前视标签与相机几何',DOWN='下视标签与相机几何',LEFT_OPTICAL_TO_FLU='左目光学轴变换',LEFT_IN_BODY_FLU='左目安装位置',OUTER_PITCH='外层格距',INNER_PITCH='内层格距',INNER_START='内层起点',SIZE_SCALE='尺寸缩放',WIDTH='标记宽度',SURROUND='标记边缘留白',
 distance_m='返航距离',along_error_m='纵向误差',cross_error_m='横向误差',airborne_settle_s='空中稳定时长',face_s='朝向保持时长',max_sample_gap_s='最大采样间隔',face_timeout_s='朝向超时',translation_timeout_s='移动超时'))
for prefix,labels in [
 ('Viewer','KeyFrameSize:关键帧大小 KeyFrameLineWidth:关键帧线宽 GraphLineWidth:图线宽度 PointSize:地图点大小 CameraSize:相机大小 CameraLineWidth:相机线宽 ViewpointX:视点X ViewpointY:视点Y ViewpointZ:视点Z ViewpointF:视点焦距'),
 ('TIMEOUT','PREFLIGHT:预检 ACQUIRE:接管 ARMING:解锁 LIFT:起飞 OUTBOUND:去程 LAND:降落 GROUND:地面 FLIP:翻转 RECOVER_POSITION:重定位 FAULT_WAIT_GROUND:故障等待落地'),
 ('SPEEDS','outbound:去程速度对照 return:返航速度对照'),
 ('TRACKING_CONTROL','profile:跟踪配置 lookahead_time_s:前瞻时间 lookahead_base_m:基础前瞻距离 lookahead_max_m:最大前瞻距离 brake_delay_s:制动延迟 brake_accel_m_s2:制动加速度 terminal_position_gain_s_inv:末端位置增益 px4_position_gain_xy_s_inv:水平位置增益 px4_position_gain_z_s_inv:垂直位置增益'),
 ('TERMINAL_SPEED_MARGIN','cruise_top:巡航顶点余量 descent_start:下降起始余量 terminal_gate:末端入口余量 hover:悬停余量')]:
 for item in labels.split():
  k,label=item.split(':');EXPLAIN[prefix+'.'+k]=label+('阶段超时' if prefix=='TIMEOUT' else '')
EXPLAIN['File.version']='配置版本'
