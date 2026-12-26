import json,math,tempfile,subprocess as sp,sys
from resources import ROOT
from pathlib import Path
import attitude_initialization,bootstrap_reference,direct_mission,f04_board_anchor,f04_board_feedback
import f04_fusion_edge,mission_control,gray_client
app=ROOT/'rm27-algo'
d=ROOT/'data/tag'
def check(ok,label):
    if not ok:raise RuntimeError(label)
for side,image,expected in [('front','front_left.png','accepted'),('down','down_nested.png','accepted'),('down','down_blank.png','no_qualified_pose')]:
    args=[app,'tag',side,d/image,'--metadata',d/(side+'.json')]
    if side=='front':args+=['--right',d/'front_right.png']
    data=json.loads(sp.check_output(args))
    check(data['decision']==expected,image)
    print(image,data['decision'],flush=True)
def stream(cmd,rows):
    output=sp.check_output([app,cmd],input=''.join(json.dumps(x)+'\n' for x in rows),text=True)
    return [json.loads(x) for x in output.splitlines()]
rows=[dict(sample=dict(stamp=1000000+50000*i,epoch=0,position=[v,0,0],velocity=[0,0,0]),mono_s=1+.05*i,active=i>0) for i,v in enumerate((0,.002,3))]
check([d['action'] for d in stream('guard',rows)]==['PASS','PASS','HOLD'],'EV discontinuity')
samples=[dict(exposure_us=1000000+i*100000,tag_up_m=.2,pressure_pa=101325.,xy_ned=[0,0],local_down_m=-.2) for i in range(6)]
cases=[dict(sim_s=1.5,samples=samples,pressures=[[1500000-20000*i,pa] for i in reversed(range(40))]) for pa in [101325.,101330.]]
check([d['consistent'] for d in stream('checkout',cases)]==[True,False],'dual pressure veto')
print('PASS: EV discontinuity and pressure change rejection',flush=True)
with tempfile.TemporaryDirectory() as temp:
    sp.run([sys.executable,'-B',ROOT/'python/landing_cases.py',temp],cwd=ROOT,check=True)
