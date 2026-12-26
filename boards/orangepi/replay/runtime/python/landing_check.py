#!/usr/bin/env python3
"""Re-evaluate Tag freshness, flare-height checks and ToF aid on ordered JSONL."""
import argparse
from dataclasses import asdict
import json
import sys

from continuous_tag_descent import DescentWatch
from continuous_flare_height import PadHeightAnchor, check_height
from continuous_tof_height import HeightAid, project

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("anchors",help="JSON with start_us, initial_tag_us, pad_anchor and optional tof_contact_m")
    args=ap.parse_args()
    with open(args.anchors) as stream:
        start=json.load(stream)
    watch=DescentWatch(start_us=start["start_us"],exposure_us=start["initial_tag_us"])
    anchor=PadHeightAnchor(**start["pad_anchor"])
    aid=HeightAid()
    previous=None
    for line in sys.stdin:
        record=json.loads(line)
        now=record["now_us"]
        if previous is not None and now<=previous:
            raise ValueError("now_us must be strictly increasing")
        tag=watch.check(now_us=now,exposure_us=record.get("tag_exposure_us"))
        heights=dict(record["height"])
        if not tag.use_tag:
            heights["tag_up_m"]=None
        height=check_height(anchor,**heights)
        ray=project(now_us=now,**record["tof"]) if record.get("tof") is not None else None
        correction,reason,measured=aid.update(
            dt=0. if previous is None else (now-previous)*1e-6,
            anchor=start.get("tof_contact_m"),ray=ray,height=height.fused_m,
            surface_ok=record["surface_ok"])
        print(json.dumps(dict(now_us=now,tag=asdict(tag),height=asdict(height),near_contact=height.near_contact,
                              tof=dict(correction_m=correction,reason=reason,measured_m=measured)),
                         allow_nan=False))
        previous=now

if __name__=="__main__":
    main()
