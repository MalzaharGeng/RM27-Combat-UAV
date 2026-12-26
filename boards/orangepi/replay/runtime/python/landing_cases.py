#!/usr/bin/env python3
"""Exercise the installed offline landing decision entry with labelled fixtures."""
import json, math, subprocess, sys
from pathlib import Path
root=Path.cwd()
out=Path(sys.argv[1])
assert root == Path(__file__).resolve().parents[1]
s=1_000_000
anchor={"start_us":s,"initial_tag_us":s,
        "pad_anchor":{"contact_down_m":0.0,"pressure_pa":101325.0,"pressure_anchor_up_m":.18},
        "tof_contact_m":.03615}
def row(t,h=.18,tag=True,vision=.18,tag_h=None,distance=None,age=0,surface=True,att_age=0):
    now=s+t
    if distance is None: distance=h+.03615-.009+.02
    return dict(now_us=now,tag_exposure_us=now if tag else None,
                height=dict(local_down_m=-h, vision_down_m=None if vision is None else -vision,
                            tag_up_m=h if tag_h is None else tag_h,pressure_pa=None),
                tof=dict(stamp=now-age,attitude_sim_us=now-age-att_age,q=[1.,0.,0.,0.],
                         ned=[0.,0.,-h],distance=distance,lower=.02,upper=3.),
                surface_ok=surface)
def want(tag=True,reset=False,fail=None,height="",near=False,tof="qualifying"):
    return {"tag":{"use_tag":tag,"reset_window":reset,"failure":fail},
            "height_reason":height,"near_contact":near,"tof_reason":tof}
def write(path, value):
    path.write_text(json.dumps(value,indent=2)+"\n")
def run(name,cases):
    p=out/name
    p.mkdir()
    write(p/"anchors.json",anchor)
    (p/"input.jsonl").write_text("".join(json.dumps(r)+"\n" for _,r,_ in cases))
    write(p/"expected.json",{n:w for n,_,w in cases})
    with (p/"input.jsonl").open() as inp, (p/"output.jsonl").open("w") as o, (p/"stderr.log").open("w") as e:
        proc=subprocess.run([str(root/"rm27-algo"),"landing",str(p/"anchors.json")],
                           stdin=inp,stdout=o,stderr=e,timeout=12)
    if proc.returncode:
        raise RuntimeError(f"offline entry returned {proc.returncode}: {(p/'stderr.log').read_text()}")
    records=[json.loads(line) for line in (p/"output.jsonl").read_text().splitlines()]
    assert len(records)==len(cases)
    results={}
    for (case,_,expected),r in zip(cases,records):
        actual=dict(tag=r["tag"],height_reason=r["height"]["reason"],near_contact=r["near_contact"],tof_reason=r["tof"]["reason"])
        assert actual==expected,(case,expected,actual)
        assert math.isfinite(r["tof"]["correction_m"]) and abs(r["tof"]["correction_m"])<=.025
        results[case]=dict(**actual,correction_m=r["tof"]["correction_m"])
    return results

normal=run("height_and_range",[
    ("fresh_first",row(0),want()),
    ("fresh_50ms",row(50_000),want()),
    ("qualified_100ms",row(100_000),want(tof="aided")),
    ("cross_pad_boundary",row(150_000,surface=False),want(tof="unavailable")),
    ("stale_range_121ms",row(200_000,age=121_000),want(tof="unavailable")),
    ("attitude_mismatch_56ms",row(250_000,att_age=56_000),want(tof="unavailable")),
    ("out_of_range",row(300_000,distance=3.01),want(tof="unavailable")),
    ("ToF_disagrees",row(350_000,distance=.4),want(tof="disagrees")),
    ("vision_disagrees",row(400_000,vision=.32),want(height="vision_and_fused_height_disagree")),
    ("tag_disagrees",row(450_000,tag_h=.32),want(height="tag_and_fused_height_disagree")),
    ("near_contact",row(500_000,h=.055,vision=.055),want(near=True,tof="aided")),
    ("ToF_near_blind",row(550_000,h=.002,vision=.002),want(near=True,tof="near_blind_or_out_of_range")),
])
assert 0<normal["qualified_100ms"]["correction_m"]<=.025
assert abs(normal["cross_pad_boundary"]["correction_m"])<abs(normal["qualified_100ms"]["correction_m"])
freshness=run("tag_freshness",[
    ("fresh",row(0),want()),
    ("tag_missing_hold",row(100_000,tag=False,surface=False),want(tag=False,tof="unavailable")),
    ("tag_out_of_date_reset",dict(row(220_000,surface=False),tag_exposure_us=s),want(tag=False,reset=True,tof="unavailable")),
    ("new_exposure_recovers",row(300_000,surface=False),want(reset=True,tof="unavailable")),
    ("loss_timeout",row(851_000,tag=False,surface=False),want(tag=False,fail="down_tag_observation_missing_or_stale",tof="unavailable")),
    ("descent_timeout",row(30_100_000,tag=False,surface=False),want(tag=False,fail="tag_flare_qualification_timeout",tof="unavailable")),
])
summary=dict(status="PASS",sample_source="synthetic timestamped Tag, ToF and altitude fixtures; no ROS or flight controller",
             cases=len(normal)+len(freshness),height_and_range=normal,tag_freshness=freshness)
write(out/"verification.json",summary)
print("PASS",summary["cases"],"offline decision scenarios")
