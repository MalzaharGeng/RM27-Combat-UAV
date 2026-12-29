"""One-slot asynchronous preview. Never wait on JPEG or the workstation."""
import base64
import json
import queue
import threading
import time
import cv2
import numpy as np
import f04_armor_config as cfg


def render(image, eye):
    points = eye.get("observed", eye.get("guess", [[480,360]]))
    center = np.mean(points, axis=0)
    side = cfg.ZOOM
    x,y = np.clip(np.int32(center-side/2),0,[960-side,720-side])
    tile = image[y:y+side,x:x+side]
    if tile.ndim==2:
        tile=cv2.cvtColor(tile,cv2.COLOR_GRAY2BGR)
    tile=cv2.resize(tile,(400,400),interpolation=cv2.INTER_LINEAR)
    # Draw all overlays on the workstation canvas, not in the JPEG.
    return tile


class Preview:
    def __init__(self,directory):
        self.path=directory/"armor_preview.json"
        self.frames=queue.Queue(1)
        self.next=0.
        if cfg.VIEW_HZ:
            threading.Thread(target=self.run,daemon=True).start()

    def due(self):
        return cfg.VIEW_HZ and time.monotonic()>=self.next and not self.frames.full()

    def push(self,images,traces,row):
        self.next=time.monotonic()+1/cfg.VIEW_HZ
        self.frames.put_nowait((images,traces,row))

    def run(self):
        while True:
            images,traces,row=self.frames.get()
            try:
                tiles=np.hstack([render(im,tr) for im,tr in zip(images,traces)])
                ok,data=cv2.imencode(".jpg",tiles,[cv2.IMWRITE_JPEG_QUALITY,cfg.QUALITY])
                if ok:
                    record=dict(row,eyes=traces,zoom=cfg.ZOOM,clean=True,frame=base64.b64encode(data).decode("ascii"))
                    tmp=self.path.with_suffix(".tmp")
                    tmp.write_text(json.dumps(record,allow_nan=False))
                    tmp.replace(self.path)
                    if row["result"]:
                        best=self.path.with_name("armor_last_valid.json")
                        temp=best.with_suffix(".tmp")
                        temp.write_bytes(self.path.read_bytes())
                        temp.replace(best)
            except (ValueError,cv2.error,OSError) as exc:
                print("Preview unavailable:",exc,flush=True)
