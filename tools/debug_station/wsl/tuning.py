from engine import *
from dataclasses import dataclass
import difflib
W=PY=SIM
ST=PY/'stage2'
SRC=SIM/'build/direct_vio_a09'
VIO=SRC/'stereo_inertial_sim_node.cpp'
AUX=SRC/'stereo_slam_node.cpp'
TAG=ST/'continuous_tag.py'
LAST=ORIG
CAL=Path.home()/'ORB_SLAM3/config/RM27_Harrier_IMU_Stereo_baseline.yaml'
@dataclass(frozen=True)
class Point:
 name:str
 path:Path
 anchor:str
def pt(*a):return Point(*a)
@dataclass(frozen=True)
class Field:
 key:str
 name:str
 point:Point
 expr:str
 values:tuple
 unit:str
 mode:str
 help:str
 scale:int=1
 def match(self,path):
  if path.is_symlink() or path.resolve()!=path:raise ValueError('不接受外部链接：'+path.name)
  text=read(path)
  lines=[(i,s) for i,s in enumerate(text.splitlines(keepends=True)) if self.point.anchor in s]
  if len(lines)!=1:raise ValueError('定位失败：'+self.name)
  i,s=lines[0];m=re.search(self.expr,s)
  if m is None:raise ValueError('格式已改变：'+self.name)
  value=float(m[1].replace('_',''))*self.scale
  if not math.isfinite(value) or abs(round(value)-value)>1e-7:raise ValueError('数值不兼容：'+self.name)
  return int(round(value)),i+1
 def change(self,source,value):
  if type(value)!=int or value not in self.values:raise ValueError('超出可选范围：'+self.name)
  lines=source.splitlines(True)
  i,= [j for j,line in enumerate(lines) if self.point.anchor in line]
  line=lines[i];m=re.search(self.expr,line)
  if not m:raise ValueError(self.name+' 无法写入')
  v=str(value) if self.scale==1 else format(value/self.scale,'.9g')
  if self.key=='height_blind':v=format(value/self.scale,'.3f')
  if m[1].endswith('.') and '.' not in v:v+='.'
  if self.key in ('tag_guide_STATIONARY_MAX_SPEED_M_S',):v=format(value/self.scale,'.2f')
  if v.startswith('0.') and m[1].startswith('.'):v=v[1:]
  if '_' in m[1]:v=format(value,'_')
  lines[i]=line[:m.start(1)]+v+line[m.end(1):]
  return ''.join(lines)
FIELDS={}
def field(key,name,path,anchor,expr,values,unit,mode,help,scale=1):
 FIELDS[key]=Field(key,name,pt('源码',path,anchor),expr,tuple(values),unit,mode,help,scale)
field('tag_thr','前视检测线程',TAG,'self.det = apriltag.apriltag(',r'threads=(\d+)',(1,2,3,4),'线程','tag','保持图像尺寸、采样时间格和识别门限，比较 Tag 检出和耗时。')
field('nested_thr','下视嵌套识别线程',ST/'continuous_nested_tag.py','self.detect = [factory(',r'threads=(\d+)',(1,2,3,4),'线程','down','内外两层检测器各使用此线程数。复测下视识别和空白图拒识。')
field('tag_poll','Tag 处理轮询',TAG,'time.sleep(',r'time.sleep\(([\d.]+)\)',(1,2,3,4,5,8,10),'ms','tag','缩短休眠可降低排队时间；观察 tag_processing.csv 的排队与处理耗时。',1000)
field('tag_history','Tag 姿态历史长度',TAG,'self.imu = deque(',r'maxlen=(\d+)',(300,360,450,600),'条','tag','姿态匹配会搜索历史。保留时间窗要求，对比缺姿态次数和计算耗时。')
field('tag_clock','Tag 时钟历史长度',TAG,'self.clock = deque(',r'maxlen=(\d+)',(300,360,450,600),'条','tag','只控制时钟映射的缓存容量；过长会增加最近时间戳查找成本。')

TOF=ST/'continuous_tof_height.py'
field('height_gain','ToF 残差增益',TOF,'*residual)) if self.ready',r'([.\d]+)\*residual\)\)',(32,33,34,35,36,38,40),'%', 'tof','仅离线融合。增益越大，测距残差影响越大。比较 correction_m；保留原始限幅。',100)
field('height_slew','高度修正变化率',TOF,'*max(0.,dt)',r'limit=([.\d]+)\*max',(106,110,115,120),'mm/s','tof','只允许保持或收紧原修正速率，减少突变也会增加响应时间。',1000)
field('height_wait','连续有效等待',TOF,'if ray.stamp-self.good_since>=',r'>=([0-9_]+)',(90000,95000,100000),'μs','tof','要求测距连续有效才启用修正。检查 qualifying 到 aided 的切换。')
field('height_blind','盲区附加余量',TOF,'BLIND_MARGIN_M =',r'= ([.\d]+)',(10,12,15,20),'mm','tof','在量程下界预留距离；只能维持或增加，检查 near_blind_or_out_of_range。',1000)
SECTIONS={'Tag 识别':['tag_thr','nested_thr','tag_poll','tag_history','tag_clock'],'测高融合':['height_gain','height_slew','height_wait','height_blind']}
from extra_fields import extend
extend(field,SECTIONS,ST,PY,VIO,AUX)
ARMOR_DEFAULTS={}
for group,key,name,value,options,unit,scale,tip in json.loads((D/'armor_fields.json').read_text()):
 k='armor_'+key
 field(k,name,SIM/'f04_armor_config.py',key+' = ',r'^'+key+r' = ([.0-9]+)',map(int,options.split()),unit,'armor',tip,float(scale))
 ARMOR_DEFAULTS[k]=int(value)
 SECTIONS.setdefault('装甲板 · '+group,[]).append(k)
def values(original=False):
 out={}
 for k,f in FIELDS.items():
  path=f.point.path
  out[k]=ARMOR_DEFAULTS[k] if original and k in ARMOR_DEFAULTS else f.match(LAST/path.relative_to(W) if original else path)[0]
 return out
def changes(draft):
 result={}
 for k,value in draft.items():
  f=FIELDS[k];p=f.point.path
  if value==f.match(p)[0]:continue
  result[p]=f.change(result.get(p,read(p)),value)
 return result
