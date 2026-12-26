#!/usr/bin/env python3
"""Inspect the frozen SITL Tag geometry from images and supplied pose metadata."""
import argparse
import json
import time
from pathlib import Path
import apriltag
import cv2
import numpy as np
from continuous_nested_tag import NestedTag
from pose_geometry import FRONT, FRONT_K, DOWN, pixels, select

def load_image(path, shape):
    if path is None:
        raise ValueError("both required camera paths must be supplied")
    image=cv2.imread(str(path),cv2.IMREAD_GRAYSCALE)
    if image is None or image.shape!=shape:
        raise ValueError(f"{path}: expected grayscale dimensions {shape[::-1]}")
    return image

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("front","down"))
    parser.add_argument("image",type=Path)
    parser.add_argument("--right",type=Path)
    parser.add_argument("--metadata",required=True,type=Path,
        help="JSON: source stamp_us, survey prior_rotation (3x3), down camera_matrix (3x3) and optional distortion")
    a=parser.parse_args()
    meta=json.loads(a.metadata.read_text())
    rotation=np.asarray(meta["prior_rotation"],dtype=float).reshape(3,3)
    if not np.isfinite(rotation).all() or not np.allclose(rotation.T@rotation,np.eye(3),atol=.005) or np.linalg.det(rotation)<.995:
        raise ValueError("prior_rotation must be a measured proper rotation")
    stamp=int(meta["stamp_us"])
    if stamp<=0:
        raise ValueError("positive source stamp_us required")
    cv2.setNumThreads(1)
    result=dict(camera=a.mode,source_stamp_us=stamp,frame="frozen_hpad_survey_ENU")
    if a.mode=="front":
        l,r=(load_image(p,(720,960)) for p in (a.image,a.right))
        det=apriltag.apriltag("tag36h11",threads=1,maxhamming=0,decimate=1.)
        started=time.monotonic_ns()
        hits=[next((x for x in det.detect(im) if x["id"]==1 and x["hamming"]==0),None) for im in (l,r)]
        lp,rp=[pixels(x,960,720) for x in hits]
        decision,options,pose=select(FRONT,lp,FRONT_K,None,rotation,rp) if lp is not None and rp is not None else ("no_qualified_stereo_tag",[],None)
        result.update(detected=[x is not None for x in hits],decision=decision,candidates=options,
                      pose=None if pose is None else dict(position=pose[0].tolist(),rotation=pose[1].tolist()))
    else:
        im=load_image(a.image,(800,1280))
        k=np.asarray(meta["camera_matrix"],dtype=float).reshape(3,3)
        d=np.asarray(meta["distortion"],dtype=float) if meta.get("distortion") else None
        if not np.isfinite(k).all() or k[0,0]<=0 or k[1,1]<=0 or (d is not None and not np.isfinite(d).all()):
            raise ValueError("valid recorded down-camera intrinsics required")
        engine=NestedTag(apriltag.apriltag)
        started=time.monotonic_ns()
        choice,options,detected=engine.solve(im.tobytes(),DOWN,(k,d),rotation,stamp,pixels)
        result.update(detected=detected,decision="accepted" if choice else "no_qualified_pose",
                      pose=None if choice is None else
                      dict(layer=choice.layer,position=choice.pose.position.tolist(),rotation=choice.pose.rotation.tolist(),
                           reprojection_px=choice.pose.reprojection_px))
    result["processing_us"]=(time.monotonic_ns()-started)//1000
    print(json.dumps(result,allow_nan=False))

if __name__=="__main__":
    main()
