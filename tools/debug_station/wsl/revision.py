from tuning import *
import datetime,contextlib,tempfile
PATHS={str(f.point.path.relative_to(SIM)):f.point.path for f in FIELDS.values()}
PENDING=D/'pending.json'
def snapshot():
 return {k:p.read_text() for k,p in PATHS.items() if p.resolve()==p}
def signature(data):
 return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()
def syncwrite(p,raw):
 with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
  f.write(raw.encode());f.flush();os.fsync(f.fileno());tmp=Path(f.name)
 if p.exists():tmp.chmod(p.stat().st_mode&0o777)
 tmp.replace(p)
 fd=os.open(p.parent,os.O_DIRECTORY)
 try:os.fsync(fd)
 finally:os.close(fd)
def stamp():return datetime.datetime.now().strftime('v%Y%m%d_%H%M%S_%f')
def backup(label,job):
 data=snapshot()
 if data.keys()!=PATHS.keys():raise ValueError('调试文件缺失或指向外部路径')
 v=stamp()
 syncwrite(VER/(v+'.json'),json.dumps(dict(id=v,label=label,time=time.time(),job=job,hash=signature(data),files=data,values=values()),ensure_ascii=False))
 return v
def files(v):
 if not re.fullmatch('v[0-9_]+',v):raise ValueError('版本编号无效')
 m=load(VER/(v+'.json'))
 if not m or signature(m['files'])!=m['hash']:raise ValueError('版本不完整')
 if set(PATHS)-set(m['files'])=={'f04_armor_config.py'}:
  m['files']['f04_armor_config.py']=read(SIM/'f04_armor_config.py')
 if m['files'].keys()!=PATHS.keys():raise ValueError('版本不兼容')
 return m['files']
def apply(data):
 for k,s in data.items():
  p=PATHS[k]
  if p.resolve()!=p:raise ValueError('请先检查软链接')
  if read(p)!=s:syncwrite(p,s)
 if signature(snapshot())!=signature(data):raise RuntimeError('文件核对失败')
def recover():
 if PENDING.exists():
  v=load(PENDING)['before'];apply(files(v));PENDING.unlink()
  return v
def preview(req):
 old=snapshot()
 if signature(old)!=req['expected']:raise ValueError('参数已更新，请刷新后再修改')
 if 'version' in req:new=files(req['version'])
 else:
  new=dict(old)
  for p,s in changes(req['draft']).items():new[str(p.relative_to(SIM))]=s
 delta=''.join(''.join(difflib.unified_diff(old[k].splitlines(True),s.splitlines(True),'原值/'+k,'目标/'+k,n=1)) for k,s in new.items() if old[k]!=s)
 if not delta:raise ValueError('没有需要写入的差异')
 return new,delta
def update(d,execute,state):
 req=load(d/'request.json');data,delta=preview(req)
 if shutil.disk_usage(D).free<2*1024**3:raise RuntimeError('剩余空间不足 2 GiB')
 for k,s in data.items():compile(s,k,'exec')
 syncwrite(d/'changes.diff',delta)
 v=backup('修改前 · '+req['label'],d.name)
 if signature(snapshot())!=req['expected']:raise ValueError('备份期间文件发生变化')
 syncwrite(PENDING,json.dumps(dict(before=v,job=d.name)))
 state(phase='test',before=v)
 try:
  apply(data)
  save(d/'parameters.json',values())
  execute(['bash','verify.sh','all'],160)
  if (d/'STOP').exists():raise InterruptedError('已停止')
  if signature(snapshot())!=signature(data):raise RuntimeError('测试过程中源码有变化')
  after=backup('已保存 · '+req['label'],d.name)
  state(after=after);PENDING.unlink()
 except BaseException:
  state(rollback=recover());raise
def list_versions():
 return [{k:v for k,v in m.items() if k!='files'} for p in sorted(VER.glob('v*.json'),reverse=True) if (m:=load(p))]
