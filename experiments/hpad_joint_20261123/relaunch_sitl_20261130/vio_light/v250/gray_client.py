"""SITL only. Never shares an array across callbacks; each reader owns its copy."""
import ctypes as c
import os
import json
import sys
from pathlib import Path

lib=c.CDLL(os.environ['RM27_GRAY_LIB'])
lib.gray_frame.argtypes=[c.c_int,c.c_int,c.c_uint64,c.c_char_p,c.c_size_t,c.c_void_p,c.c_size_t]
lib.gray_frame.restype=c.c_int
lib.gray_bytes.restype=c.c_size_t
lib.gray_metric.argtypes=[c.c_int,c.c_int]
lib.gray_metric.restype=c.c_uint64

def front(eye,stamp,raw):
    import numpy as np
    im=np.empty((720,960),dtype=np.uint8)
    rc=lib.gray_frame(2,eye,stamp,raw,len(raw),im.ctypes.data,im.nbytes)
    if rc<0:
        import cv2
        return cv2.cvtColor(np.frombuffer(raw,np.uint8).reshape((720,960,3)),cv2.COLOR_RGB2GRAY)
    return im

if __name__=='__main__':
    p=Path(os.environ['RM27_GRAY_CACHE'])
    if sys.argv[1]=='init':
        with p.open('xb') as f:
            os.posix_fallocate(f.fileno(),0,lib.gray_bytes())
    elif sys.argv[1]=='stats':
        assert p.stat().st_size==lib.gray_bytes()
        metrics=('hit','fill','busy','uncached','conflict','pool_new','pool_reuse')
        print(json.dumps({name:{k:lib.gray_metric(i,j) for j,k in enumerate(metrics)}
                          for i,name in enumerate(('vio','stereo','tag'))},indent=2))
    else:raise SystemExit(2)
