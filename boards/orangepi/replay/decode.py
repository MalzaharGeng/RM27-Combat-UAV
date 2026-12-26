from pathlib import Path
import numpy as np, cv2, csv, hashlib, json, os, time, sys
from concurrent.futures import ThreadPoolExecutor
d=(Path(sys.argv[1]) if len(sys.argv)>1 else Path.home()/'rm27/data/replay')/'viba2yaw01'
base=Path(__file__).resolve().parent
if not __debug__: raise SystemExit('Use Python without -O: integrity checks are required')
checks={Path(name).name:digest for digest,name in (line.split() for line in (base/'inputs.sha256').read_text().splitlines() if line.strip())}
for name in ('stereo.csv','imu.csv','settings.yaml'):
 assert hashlib.sha256((d/name).read_bytes()).hexdigest()==checks[name],name
out=d.parent/'viba2yaw01-mono8'
idx=json.loads((base/'images.json').read_text())
rows=list(csv.DictReader((d/'stereo.csv').open()))
assert len(rows)==869 and len(idx)==1738
out.mkdir(exist_ok=False)
def decode(f):
 raw=(d/f).read_bytes()
 assert hashlib.sha256(raw).hexdigest()==idx[f]
 im=cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_GRAYSCALE)
 assert im.shape==(720,960)
 return im
cv2.setNumThreads(1)
digest=hashlib.sha256()
with (out/'images.raw.partial').open('xb') as h,ThreadPoolExecutor(2) as pool:
 for i,pair in enumerate(rows):
  for im in pool.map(decode,[pair['left'],pair['right']]):
   digest.update(im)
   h.write(im)
  if i%100==0:print(i,time.ctime())
 h.flush()
 os.fsync(h.fileno())
 assert h.tell()==869*2*960*720
assert digest.hexdigest()==checks['images.raw']
(out/'images.raw.partial').rename(out/'images.raw')
(out/'index.json').write_text(json.dumps(dict(sha256=digest.hexdigest(),pairs=869,layout='[pair, left/right, y, x] uint8',shape=[869,2,720,960],stereo_sha256=hashlib.sha256((d/'stereo.csv').read_bytes()).hexdigest()),indent=2))
print('ready',digest.hexdigest())
