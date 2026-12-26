"""Offline SE(3) alignment; no scaling or correction fed back to the board."""
import json,sys,csv,math
import numpy as np
from pathlib import Path
def read(name):return list(csv.DictReader(open(name)))
def rotation(q):
 x,y,z,w=np.array(q)/np.linalg.norm(q)
 return np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],
  [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])
def vec(x,keys):return np.array([float(x[k]) for k in keys])
if len(sys.argv)!=3: raise SystemExit('usage: quality.py EVALUATION_DIR RUN_DIR')
evaluation=Path(sys.argv[1])
truth=read(evaluation/'truth.csv')
gt=np.array([int(x['sim_us']) for x in truth])
gpos=np.array([vec(x,'xyz')+rotation(vec(x,['qx','qy','qz','qw']))@np.array([.0485,.025,-.0057]) for x in truth])
assert np.all(np.diff(gt)>=0)
def score(seq):
 t=np.array(sorted(seq))
 if len(t)<5:return {'n':len(t)}
 xyz=np.stack([seq[x] for x in t])
 ref=np.column_stack([np.interp(t,gt,c) for c in gpos.T])
 x=xyz-xyz.mean(0);y=ref-ref.mean(0)
 u,_,vh=np.linalg.svd(x.T@y)
 rot=u@np.diag([1.,1.,np.sign(np.linalg.det(u@vh))])@vh
 e=x@rot-y
 diffs=[]
 for i,v in enumerate(t):
  j=int(np.searchsorted(t,v+1000000))
  j=min((max(j-1,0),min(j,len(t)-1)),key=lambda k:abs(t[k]-v-1000000))
  if abs(t[j]-v-1000000)<=50000:diffs.append(e[j]-e[i])
 def rms(a):return round(float(np.sqrt(np.mean(np.sum(np.square(a),axis=1)))*1000),3)
 return dict(n=len(t),span_s=(t[-1]-t[0])/1e6,ate_mm=rms(e),displacement_error_1s_mm=rms(diffs) if diffs else None)
wsl={int(x['src_sim_us']):vec(x,['raw_px','raw_py','raw_pz']) for x in read(evaluation/'vio_gate_snapshot.csv') if x['valid']=='1' and x['ba2']=='1'}
def trajectory(name):
 p=Path(Path(name)/'final.tum')
 if not p.is_file() or not p.stat().st_size:return {},{}
 x=np.atleast_2d(np.loadtxt(p))
 return {int(round(y[0]*1e6)):y[1:4] for y in x},{int(round(y[0]*1e6)):rotation(y[4:8]) for y in x}
def rpe(x,r):
 # Relative translation at 1 s in the local optical frame.
 t=np.array(sorted(x));errors=[]
 for u in t:
  j=np.searchsorted(t,u+1000000)
  v=min((t[min(j,len(t)-1)],t[max(j-1,0)]),key=lambda w:abs(w-u-1000000))
  if abs(v-u-1000000)>50000:continue
  q=[np.interp(u,gt,[float(row[k]) for row in truth]) for k in ('qx','qy','qz','qw')]
  g=rotation(q)@np.array([[0.,0.,1.],[-1.,0.,0.],[0.,-1.,0.]])
  delta=np.array([np.interp(v,gt,c)-np.interp(u,gt,c) for c in gpos.T])
  errors.append(np.linalg.norm(r[u].T@(x[v]-x[u])-g.T@delta))
 return dict(pairs=len(errors),translation_rmse_mm=round(float(np.sqrt(np.mean(np.square(errors)))*1000),3) if errors else None)
def jumps(seq):
 t=sorted(seq)
 return [{'at_s':b/1e6,'distance_m':round(math.dist(seq[a],seq[b]),3)} for a,b in zip(t,t[1:]) if math.dist(seq[a],seq[b])>.3]
d={}
for name in sys.argv[2:]:
 seq={int(row['source_ns'])//1000:vec(row,'xyz') for row in read(Path(name)/'poses.csv')}
 x,r=trajectory(name)
 result={'raw_jumps_over_30cm':jumps(seq),'final_map':score(x),'relative_1s':rpe(x,r)}
 p=Path(Path(name)/'nav.csv')
 if p.exists():
  nav=read(p)
  ok=[v for v in nav if v['valid']=='1' and v['ba2']=='1' and v['epoch']==nav[-1]['epoch'] and v['map']==nav[-1]['map']] if nav else []
  stable={int(v['source_us']):vec(v,['cx','cy','cz']) for v in ok}
  result.update(ba2_final_epoch=score(stable),nav_jumps_after_ba2=jumps(stable))
  common=set(stable)&set(wsl)
  result['matched_ba2_board']=score({t:stable[t] for t in common})
  result['matched_ba2_original_recording']=score({t:wsl[t] for t in common})
 d[name]=result
print(json.dumps(d,indent=2))
