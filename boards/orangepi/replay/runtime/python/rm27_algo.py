"""Local algorithm entry points. All time values ending in _us are source microseconds."""
from dataclasses import asdict
from pathlib import Path
import json,math,sys
from resources import ROOT,digest,verify_scene
from f04_cruise3 import CruiseRoute
from return_path import return_legs
from continuous_all_routes import outbound,inbound
from continuous_route40_speed import route40_speed
from continuous_vio_guard import Continuity,Sample
from continuous_flare_height import recent_pressure,short_pressure,pressure_change_error,CheckoutSample,PadHeightAnchor
from pressure_height import pressure_height_m

def require(ok,msg):
    if not ok:raise ValueError(msg)

def routes():
    d=ROOT/'snapshot'
    def read(n):return json.loads((d/(n+'.json')).read_text())
    counts=verify_scene()
    route=CruiseRoute.read(directory=d,snapshot=True)
    survey=read('return_geometry')
    new,join=outbound(tuple(route40_speed(leg,'outbound') for leg in route.legs))
    ret=inbound([route40_speed(leg,'return') for leg in return_legs(survey)])
    plan=read('continuous_all_routes_geometry')
    front=read('front_handoff_geometry')
    turn=read('continuous_turn_geometry')
    stage=ROOT/'python/stage2'
    for p in (front,turn,plan):
        require(p['reference_sha256']==digest(d/'return_geometry.json'),'geometry reference mismatch')
    for n,h in plan['code_sha256'].items():require(digest(stage/n)==h,n)
    for n,p in [('front',front),('turn',turn)]:
        require(p['survey_sha256']==digest(stage/('continuous_'+n+'_clearance.py')) and not p['mesh_hits'],n)
    require(not any(survey['mesh_hits'][k] for k in ('board_lift_16','board_turn_16','pad_approach')),'return clearance')
    west=next(leg for leg in ret if leg.name=='west_cruise')
    require(front['segment']==west.name and max(west.error(front['start_enu']))<=.001 and tuple(front['end_enu'])==west.end and tuple(front['swept_radii_m'])==(.36,.36,.23),'front corridor')
    require(turn['geometry_checked'] and 0<float(turn['max_tilt_deg'])<=20 and all(math.isfinite(a) and math.isfinite(b) and a<c<b for a,b,c in zip(turn['center_low_enu'],turn['center_high_enu'],survey['segments_enu']['board_turn_16'][0],strict=True)),'turn geometry')
    known={leg.name:[list(leg.start),list(leg.end),leg.limit,leg.vertical_limit] for leg in (*new[:3],join,new[3],*ret[1:4])}
    require(known==plan['cases'] and set(known)==set(plan['mesh_hits']) and not any(plan['mesh_hits'].values()) and min(plan['terrain_min_gaps_m'].values())>=.25,'combined route')
    return {'frame':'field_ENU','units':'m','verified_inputs':counts,'outbound':[asdict(x) for x in (*new[:3],join,*new[3:])],'return':[asdict(x) for x in ret]}

def checkout(samples,pressures,sim):
    """Evaluate one already selected stationary checkout window, not a landing authorization."""
    require(all(t<u for (t,_),(u,_) in zip(pressures,pressures[1:])) and all(math.isfinite(p) and p>0 for t,p in pressures),'pressure series')
    require(all(0<b.exposure_us-a.exposure_us<=200000 for a,b in zip(samples,samples[1:])),'invalid exposure sequence')
    require(all(len(x.xy_ned)==2 and all(math.isfinite(v) for v in (*x.xy_ned,x.local_down_m,x.tag_up_m,x.pressure_pa)) and x.pressure_pa>0 for x in samples),'invalid sample')
    if len(samples)<6 or samples[-1].exposure_us-samples[0].exposure_us<450000 or not 0<=sim*1e6-samples[-1].exposure_us<=200000:
        return {'consistent':False,'reason':'incomplete_or_stale_window'}
    readings=recent_pressure(pressures,sim),short_pressure(pressures,sim)
    if None in readings or recent_pressure(pressures,sim,checkout=True) is None:
        return {'consistent':False,'reason':'pressure_unavailable'}
    anchor=PadHeightAnchor.from_checkout(samples)
    agree=max(abs(pressure_height_m(q.pressure_pa,anchor.pressure_pa)-(q.tag_up_m-anchor.pressure_anchor_up_m)) for q in samples)
    scatter=max(math.dist(q.xy_ned,samples[-1].xy_ned) for q in samples)
    change=max(pressure_change_error(samples,v) for v in readings)
    return dict(consistent=agree<=.10 and change<=.10 and scatter<=.025,pressure_tag_disagreement_m=agree,pressure_change_error_m=change,xy_scatter_m=scatter,anchor=asdict(anchor))

def main():
    cmd=sys.argv[1]
    if cmd=='route':
        print(json.dumps(routes(),allow_nan=False,indent=2))
        return
    guard=Continuity()
    prev=-1
    for line in sys.stdin:
        row=json.loads(line)
        if cmd=='guard':
            s=Sample(**row['sample'])
            now=row['mono_s']
            require(type(s.stamp)==int and s.stamp>0 and type(s.epoch)==int and len(s.position)==len(s.velocity)==3 and all(math.isfinite(x) for x in (*s.position,*s.velocity)) and type(row['active'])==bool and math.isfinite(now) and now>=prev,'invalid pose sample')
            prev=now
            out=asdict(guard.step(s,now,active=row['active']))
        elif cmd=='checkout':
            out=checkout([CheckoutSample(**x) for x in row['samples']],row['pressures'],row['sim_s'])
        else:raise ValueError(cmd)
        print(json.dumps(out,allow_nan=False),flush=True)
if __name__=='__main__':main()
