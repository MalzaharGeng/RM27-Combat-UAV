"""Discrete candidates for offline checks, in display units. No writes to baseline YAML."""
import re
def extend(field,sections,ST,PY,VIO,AUX):
 def add(group,k,name,path,anchor,pattern,choices,unit,help,scale=1,mode='verify'):
  field(k,name,path,anchor,pattern,choices,unit,mode,help,scale)
  sections.setdefault(group,[]).append(k)
 def const(group,module,rows,mode='verify'):
  for symbol,name,choices,unit,scale,help in rows:
   add(group,module+'_'+symbol,name,ST/('continuous_'+module+'.py'),symbol+' =',r'=\s*([.\d_]+)',choices,unit,help,scale,mode)
 const('姿态配对','tag_timing',[
 ('WAIT_US','等待姿态上限',(60000,65000,70000,75000),'μs',1,'等待配对的截止时间。缩短可能增加缺失率。'),
 ('BRACKET_SIDE_US','插值单侧跨度',(40000,42000,45000),'μs',1,'插值前后每侧最大距离，单位为微秒。'),
 ('BRACKET_SPAN_US','插值总跨度',(60000,65000,70000,75000),'μs',1,'前后样本间的最大跨度。过短会令插值失败。')])
 const('下视时序','nested_timing',[
 ('MAX_SOURCE_AGE_US','曝光年龄上限',(160000,180000,200000),'μs',1,'按仿真曝光时间判定。缩短会拒绝更多旧观测。'),
 ('MAX_PIPELINE_US','识别流水线时限',(280000,300000,320000),'μs',1,'板端从图像接收到位姿写出的时间。'),
 ('MAX_MAILBOX_US','结果交付时限',(80000,100000,120000),'μs',1,'控制端读取已发布位姿允许的等待时间。'),
 ('MAX_TOTAL_US','总耗时上限',(320000,350000,380000),'μs',1,'从收到图像到使用结果的本机时长。')])
 const('定位保护','vio_guard',[
 ('QUARANTINE_S','异常隔离时长',(620,635,650),'ms',1000,'异常持续超过该值将锁定。只允许收紧，核对 HOLD 与 LOCKED。'),
 ('MAX_REFERENCE_GAP_S','参考帧最大间隔',(650,700,750,780),'ms',1000,'超过该曝光间隔不再使用原位置作预测。'),
 ('RESUME_MIN_US','恢复最短观察',(90000,95000,100000),'μs',1,'要求连续可信样本至少覆盖此时长，另需满足帧数。')],'guard')
 add('定位保护','jump_cap','位置残差上限',ST/'continuous_vio_guard.py','limit = min(',r'min\(([\d.]+),',(100,110,115,120),'mm','动态残差门限的上界，实际门限还与曝光间隔有关。',1000,'guard')
 add('定位保护','jump_base','位置残差基数',ST/'continuous_vio_guard.py','limit = min(',r',([\d.]+)\+', (55,60,65),'mm','动态残差半径的常数项。越小，跳变拒绝越严格。',1000,'guard')
 const('ToF 门限','tof_height',[
 ('MAX_ATTITUDE_DELTA_US','姿态配对上限',(45000,50000,55000),'μs',1,'测距与姿态时间差上限。冻结的测距时效和最大修正不变。')],'tof')
 add('ToF 门限','tof_disagree','测距残差上限',ST/'continuous_tof_height.py','if abs(residual)>',r'>([\d.]+)',(85,90,95),'mm','高于上限时报告 disagrees 并回退。',1000,'tof')
 add('ToF 门限','tof_tilt','测距倾角上限',ST/'continuous_tof_height.py','if beam[2]<math.cos',r'radians\(([\d.]+)\)',(12,13,14,15),'°','只缩小投影有效角度，过大倾角时不用测距修正。',mode='tof')
 add('任务初始化','heading','初始航向收敛误差',ST/'continuous_bootstrap_yaw.py','HEADING_SETTLED_RAD=',r'radians\(([\d.]+)\)',(2,3),'°','扫动结束后判断航向是否回到起点。与 BA2 独立。')
 const('返航观察','tag_guide',[
 ('FRONT_MAX_AGE_US','前视观测时效',(200000,220000,240000),'μs',1,'前视引导使用的仿真时效，与主机收包耗时不同。'),
 ('STATIONARY_MAX_OFFSET_M','静止校准偏差上限',(450,480,500,520),'mm',1000,'静止重配准前允许的偏差。超限不采纳。'),
 ('STATIONARY_MAX_SPEED_M_S','静止判断速度上限',(80,90,100),'mm/s',1000,'运动过快时不进行静止重配准。')])
 const('掉头恢复','turn_recovery',[
 ('CAMERA_GAP_US','相机中断上限',(200000,220000,240000),'μs',1,'帧间隔超过上限会进入等待。核对恢复测试。'),
 ('RESUME_RADIUS_M','恢复位置半径',(48,49,50),'mm',1000,'位置误差必须回到此半径内才允许恢复。'),
 ('RESUME_DWELL_US','稳定观察时长',(450000,460000,480000),'μs',1,'持续收到稳定观测后才恢复。')])
 const('下降与接地','tag_descent',[
 ('FRAME_FRESH_US','下降观测有效期',(180000,190000,200000),'μs',1,'有效帧时效，旧观测不能延续下降窗口。'),
 ('LOSS_TIMEOUT_US','连续丢失超时',(500000,525000,550000),'μs',1,'距最后一次有效观测的最长等待。'),
 ('DESCENT_TIMEOUT_US','下降观察总时限',(28000000,29000000,30000000),'μs',1,'持续观察的总超时，不随新帧重置。')],'tof')
 const('下降与接地','contact_wait',[
 ('MAX_SAMPLE_GAP_S','接地采样间隔上限',(130,140,150),'ms',1000,'采样不连续时重置接地观察。'),
 ('ENTRY_DWELL_S','接地进入稳定时长',(350,360,370),'ms',1000,'进入接地判断前需要连续稳定。')])
 add('终端识别','tag_err','下视重投影误差',ST/'acceptance.py','DOWN_TAG_MAX_REPROJECTION_PX =',r'=\s*([.\d]+)',(12,13,14,15),'0.1 px','15 表示 1.5 像素。只允许收紧下视终端判定。',10)
 for k,name,anchor,choices,unit,scale in [
 ('margin','最小识别置信裕量','tag.margin>=',(35,38,40,45),'分',1),
 ('border','角点离边最小距离','tag.minimum_corner_border_px>=',(20,22,24,26),'px',1),
 ('center','终端中心误差上限','tag.center_error_m<=',(70,75,79),'mm',1000),
 ('speed_xy','终端水平速度上限','tag.horizontal_speed_m_s<=',(130,140,150),'mm/s',1000),
 ('speed_z','终端垂直速度上限','abs(tag.vertical_speed_m_s)<=',(150,160,170),'mm/s',1000)]:
  add('终端识别','terminal_'+k,name,ST/'acceptance.py',anchor,re.escape(anchor)+r'([.\d]+)',choices,unit,'终端连续合格窗口的判定条件。仅允许保持或收紧，检查下降时序测试。',scale)
