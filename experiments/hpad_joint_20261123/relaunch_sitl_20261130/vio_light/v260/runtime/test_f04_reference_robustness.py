import json
from pathlib import Path
import unittest

import cv2
import numpy as np

from bootstrap_reference import yaw_matrix
from f04_board_anchor import body_pose
from f04_board_feedback import BoardFeedback
from f04_fusion_edge import FusionEdge


class FusionReferenceTest(unittest.TestCase):
    def test_callbacks_on_different_sides_of_first_fusion(self):
        t=32_748_000
        before=(t-1000,t-4000,(0.,0.,0.),0.,(3,1,1,3,1),False)
        edge=FusionEdge()
        self.assertEqual(edge.step(t,True,before),(False,None))
        same_valid_cache=(*before[:-1],True)
        self.assertEqual(edge.step(t,True,same_valid_cache),(False,None))
        after=(t,t-4000,(.071,-.441,0.),0.,(4,2,1,4,2),True)
        self.assertEqual(edge.step(t,True,after),(True,None))
        self.assertEqual(edge.step(t+20_000,False,after)[1],"px4_visual_fusion_interrupted")

    def test_pre_lock_extra_jump_and_post_lock_reference_change_rejected(self):
        edge=FusionEdge()
        t=10_000_000
        epoch=(1,1,1,1,1)
        self.assertEqual(edge.step(t,True,(t,t,(0,0,0),0,epoch,True)),(True,None))
        jump=(t+1000,t+1000,(.45,0,0),0,(2,1,1,2,1),True)
        self.assertEqual(edge.step(t,True,jump)[1],"px4_position_or_heading_jump")
        self.assertEqual(edge.step(t,True,jump,epoch)[1],"px4_reference_reset_after_registration")


class BoardReferenceTest(unittest.TestCase):
    root = Path(__file__).resolve().parent/"evidence/armor_stereo_20261228"

    def fixtures(self, engine="ogre"):
        # Lossless sensor crops; restore the calibrated full-frame coordinates.
        poses=json.loads((self.root/"poses.json").read_text())
        for key,p in poses.items():
            r,q,y=p[3:]
            cx,sx,cy,sy=np.cos(r),np.sin(r),np.cos(q),np.sin(q)
            body=yaw_matrix(y)@np.array([[cy,sy*sx,sy*cx],[0,cx,-sx],[-sy,cy*sx,cy*cx]])
            frames=[]
            for eye in ("left","right"):
                image=np.zeros((720,960,3),np.uint8)
                image[185:707,255:725]=cv2.imread(str(self.root/f"{engine}_{key}_{eye}.png"))
                frames.append(image)
            yield key,np.asarray(p[:3]),body,frames

    def test_rendered_stereo_with_prior_bias_and_lost_hint(self):
        for engine in ("ogre","ogre2"):
            for key,p,body,frames in self.fixtures(engine):
                if key=="blue":
                    continue
                for shift in ((.075,.03,-.11),(-.06,-.025,.075)):
                    with self.subTest(engine=engine,pose=key,shift=shift):
                        fix=body_pose(frames,p+shift,body)
                        self.assertIsNotNone(fix)
                        self.assertLess(np.linalg.norm(fix["enu"]-p),.008)
                        retry=body_pose(frames,p+shift,body,p+[0,.185,.01])
                        self.assertIsNotNone(retry)
                        self.assertLess(np.linalg.norm(retry["enu"]-p),.008)

    def test_gray_fallback_and_bgr_order(self):
        for key,p,body,frames in self.fixtures():
            if key=="blue":
                continue
            gray=[cv2.cvtColor(im,cv2.COLOR_BGR2GRAY) for im in frames]
            fix=body_pose(gray,p,body,p)
            self.assertIsNotNone(fix,key)
            self.assertLess(np.linalg.norm(fix["enu"]-p),.008,key)
            self.assertIsNone(body_pose([im[:,:,::-1] for im in frames],p,body),key)

    def test_reject_partial_mismatched_and_glyphless_armor(self):
        _,p,r,frames=next(f for f in self.fixtures() if f[0]=="hover_a")
        left,right=frames
        self.assertIsNone(body_pose([left,np.zeros_like(right)],p,r,p))
        self.assertIsNone(body_pose([left,np.roll(right,65,axis=1)],p,r))
        # Cover the complete front plate and keep the second, upper one.
        top_only=[im.copy() for im in frames]
        for im in top_only:
            im[506:]=0
        self.assertIsNone(body_pose(top_only,p,r))
        lights_only=[im.copy() for im in frames]
        for im in lights_only:
            im[im[:,:,1]>100]=0
        self.assertIsNone(body_pose(lights_only,p,r))
        left[540:615,420:450]=0
        self.assertIsNone(body_pose([left,right],p,r,p))

    def test_requires_fresh_same_reference_coherent_samples_and_smoothes_correction(self):
        f=BoardFeedback()
        for i in range(5):
            r=dict(exposure_us=1_000_000+i*35_000,mono=2.,
                   epoch=[1],prior_enu=(25,8,1.6),result={"enu":(24.93,8.,1.70)})
            self.assertFalse(f.ingest(r,1.14,2.1,[0]))
            self.assertTrue(f.ingest(r,1.14,2.1,[1]))
        self.assertFalse(f.ingest(r,1.14,2.1,[1]))
        self.assertIsNone(f.correction(1.35))
        c=f.correction(1.15)
        self.assertFalse(f.track(c,.05))
        for _ in range(30):
            f.track(c,.05)
        self.assertTrue(f.track(c,.05))
        self.assertAlmostEqual(f.offset[2],.10)
