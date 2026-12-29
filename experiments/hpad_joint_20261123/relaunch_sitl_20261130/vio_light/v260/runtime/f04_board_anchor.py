"""Stereo localization from the front red base armor, with an attitude prior."""

import json
import math
import f04_armor_config as C
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from bootstrap_reference import LEFT_OPTICAL_TO_FLU  # noqa: F401 - survey_return re-export
from bootstrap_reference import rotation
from f04_armor import BOARD_POINTS, LEVER, K, eye_pose  # noqa: F401


def body_rotation(q, yaw_delta):
    c, s = math.cos(yaw_delta), math.sin(yaw_delta)
    return np.array([[-s, c, 0], [c, s, 0], [0, 0, -1]]) @ rotation(q) @ np.diag([1, -1, -1])


def body_pose(images, prior, r_body, search_prior=None, traces=None):
    if len(images) != 2 or not np.isfinite(prior).all():
        return None
    out = [
        eye_pose(image, np.asarray(prior), r_body, i, search_prior, None if traces is None else traces[i])
        for i, image in enumerate(images)
    ]
    if any(x is None for x in out):
        return None
    err = [q[0] for q in out]
    x, y = (q[1] for q in out)
    gap = math.dist(x, y)
    if gap > C.EYE_MAX:
        return None
    return {"enu": ((x + y) / 2).tolist(), "eye_gap_m": gap, "reprojection_px": err}


def atomic_json(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, allow_nan=False))
    tmp.replace(path)


def load_json(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def worker(directory):
    from collections import deque

    from gz.msgs.image_pb2 import Image
    from gz.transport import Node

    cv2.setNumThreads(1)
    formats = Image.DESCRIPTOR.fields_by_name["pixel_format_type"].enum_type.values_by_name
    rgb_format = formats["RGB_INT8"].number
    bgr_format = formats["BGR_INT8"].number
    node = Node()
    frames = [deque(maxlen=3), deque(maxlen=3)]
    seen = [deque(maxlen=6), deque(maxlen=6)]
    base = "/world/rm27_world/model/Drone-Harrier/link/cam_"
    topics = [f"{base}{s}_link/sensor/cam_{s}/image" for s in ("left", "right")]

    def recv(i, msg):
        stamp = msg.header.stamp.sec * 1_000_000 + msg.header.stamp.nsec // 1000
        if stamp <= 0 or not (msg.width == 960 and msg.height == 720 and msg.step in (960, 2880)):
            return
        seen[i].append(stamp)
        if not (directory / "board_prior.json").exists():
            return
        if len(msg.data) != msg.height * msg.step:
            return
        raw = np.frombuffer(msg.data, dtype=np.uint8).reshape(msg.height, msg.step)
        if msg.step == msg.width:
            image = raw
        elif msg.step == 3 * msg.width:
            image = raw.reshape(720, 960, 3)
            if msg.pixel_format_type == rgb_format:
                image = image[:, :, ::-1]
            elif msg.pixel_format_type != bgr_format:
                return
        else:
            return
        frames[i].append((stamp, image, time.monotonic()))

    for i, topic in enumerate(topics):
        if not node.subscribe(Image, topic, lambda m, i=i: recv(i, m)):
            raise RuntimeError(f"camera unavailable: {topic}")
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        both = set(tuple(seen[0])) & set(tuple(seen[1]))  # noqa: C414 - snapshot callback queues
        if both:
            with (directory / "board_camera_ready").open("x") as f:
                f.write(f"{max(both)} paired exposure us, 960x720\n")
            break
        time.sleep(0.04)
    else:
        raise RuntimeError("no same-exposure left/right calibration-size images")
    last = 0
    search = None
    from f04_projection import Preview
    preview = Preview(directory)
    samples_saved = set()
    with (directory / "board_camera_observations.jsonl").open("x", buffering=1) as log:
        while True:
            time.sleep(C.POLL)
            prior = load_json(directory / "board_prior.json")
            if not prior or not prior.get("active"):
                continue
            if not 0 <= time.monotonic() - prior["mono"] <= C.PRIOR_AGE:
                continue
            left = tuple(frames[0])
            right = {f[0]: f for f in tuple(frames[1])}
            pair = next(
                ((a, right[a[0]]) for a in reversed(left) if a[0] in right and a[0] > last), None
            )
            if not pair:
                continue
            sim_us = pair[0][0]
            if not -C.LEAD <= sim_us - prior["sim_us"] <= C.LAG:
                continue
            if time.monotonic() - max(p[2] for p in pair) > C.FRAME_AGE:
                continue
            last = sim_us
            dt = (sim_us - prior["sim_us"]) * 1e-6
            p0 = [a + dt * b for a, b in zip(prior["enu"], prior["velocity"])]
            rotation_enu = body_rotation(prior["q"], prior["delta"])
            images = [p[1] for p in pair]
            hint = (
                np.asarray(p0) + search[2]
                if search and search[0] == prior["epoch"] and 0 < sim_us - search[1] <= C.HINT
                else None
            )
            traces = [{}, {}] if preview.due() else None
            tick = time.perf_counter()
            result = body_pose(images, p0, rotation_enu, hint, traces)
            elapsed = (time.perf_counter()-tick)*1000
            if result:
                search = (prior["epoch"], sim_us, np.asarray(result["enu"]) - p0)
            elif p0[0] > 24.1:
                bucket = sim_us // 1_000_000
                if bucket not in samples_saved and len(samples_saved) < C.REJECT_N:
                    samples_saved.add(bucket)
                    for eye, img in zip(("left", "right"), images):
                        cv2.imwrite(str(directory / f"board_rejected_{sim_us}_{eye}.png"), img)
            row = {
                "exposure_us": sim_us,
                "prior_us": prior["sim_us"],
                "prior_enu": p0,
                "epoch": prior["epoch"],
                "hinted": hint is not None,
                "solve_ms": elapsed,
                "mono": time.monotonic(),
                "result": result,
            }
            log.write(json.dumps(row, allow_nan=False) + "\n")
            if result:
                atomic_json(directory / "board_observation.json", row)
            if traces is not None:
                preview.push(images, traces, row)


if __name__ == "__main__":
    worker(Path(sys.argv[1]))
