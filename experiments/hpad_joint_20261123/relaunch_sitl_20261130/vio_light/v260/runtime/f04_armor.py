"""Classical base plate detection. Inputs are uint8 BGR or monochrome.
Coordinates: left top/bottom, right top/bottom. No network or training needed.
"""

import f04_armor_config as C
import math
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from bootstrap_reference import LEFT_OPTICAL_TO_FLU

MAX_PRIOR_DIFFERENCE_M = C.PRIOR_MAX


# The simulated rectangular lights have symmetric sides (axis fraction 0.5).
def _endpoints(mask, score, rect):
    _, (w, h), angle = rect
    length = max(w, h)
    theta = np.deg2rad(angle if h >= w else angle - 90.0)
    initial = -np.tan(theta)
    # Fit the middle half, excluding the two end faces. Keep the small
    # scan local even for long contours; no rotation of the full image.
    x, y, width, height = cv2.boundingRect(cv2.boxPoints(rect))
    if x < 1 or y < 1 or x + width >= mask.shape[1] or y + height >= mask.shape[0]:
        return None
    roi = mask[y : y + height, x : x + width]
    trim = int(height * C.TRIM)
    rows = np.arange(trim, height - trim)
    strip = roi[rows]
    if len(rows) < 3 or not strip.any(axis=1).all():
        return None
    # Linearize OGRE antialiased edges and weight central row centroids.
    weights = np.square(score[y : y + height, x : x + width][rows], dtype=np.float32)
    mid = (weights @ np.arange(width, dtype=np.float32)) / weights.sum(1)
    level = C.EDGE * weights.max()
    dy = rows - rows.mean()
    slope = dy @ mid / (dy @ dy)
    if abs(slope - initial) > C.SLOPE_ERR:
        return None
    # Blend with the full contour orientation when few rows are visible.
    if len(rows) < C.SHORT_ROWS:
        slope = C.FIT_WEIGHT * slope + (1-C.FIT_WEIGHT) * initial
    yy = np.arange(y - 1, y + height + 1)
    xx = x + mid.mean() + slope * (yy - y - rows.mean())
    ix = np.floor(xx).astype(int)
    if ix.min() < 0 or ix.max() + 1 >= mask.shape[1]:
        return None
    values = score[yy[:, None], ix[:, None] + [0, 1]].astype(float)
    values *= values
    support = values[:, 0] + (xx - ix) * (values[:, 1] - values[:, 0])
    # Longest uninterrupted intersection with the axis; interpolate edges.
    edges = np.flatnonzero(np.diff(np.r_[False, support >= level, False]))
    if not len(edges):
        return None
    runs = edges.reshape(-1, 2)
    a, b = runs[np.argmax(runs[:, 1] - runs[:, 0])]
    if not a or b >= len(yy) or (b - a) * np.hypot(1, slope) < C.SUPPORT * length:
        return None
    i = np.array([a, b])
    end_y = yy[i - 1] + (level - support[i - 1]) / (support[i] - support[i - 1])
    end_x = x + mid.mean() + slope * (end_y - y - rows.mean())
    # Gazebo intrinsics use pixel boundaries; OpenCV indices count centers.
    return np.column_stack((end_x, end_y)) + 0.5


def light_pairs(roi, expected, team="red"):
    """Find plausible pairs near the predicted image scale, in ROI coordinates."""
    if roi.ndim == 3:
        if roi.strides[2] < 0:  # RGB from Gazebo, exposed as a BGR view
            r, g, b = cv2.split(roi[:, :, ::-1])
        else:
            b, g, r = cv2.split(roi)
        primary, other = (r, b) if team == "red" else (b, r)
        score = cv2.subtract(primary, cv2.max(g, other))
        mask = cv2.threshold(score, C.COLOR_MIN, 255, cv2.THRESH_BINARY)[1]
    else:
        # Monochrome has no team information. The base glyph is mandatory.
        mask = cv2.inRange(roi, C.GRAY_MIN, C.GRAY_MAX)
        score = cv2.subtract(cv2.threshold(roi, C.GRAY_MAX, 255, cv2.THRESH_TOZERO_INV)[1], C.GRAY_FLOOR)
    contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    bars = []
    for c in contours:
        if len(c) < 3:
            continue
        _, _, w, h = cv2.boundingRect(c)
        if h < max(C.MIN_H, C.H_LO * expected) or h > C.H_HI * expected or w > h:
            continue
        rect = cv2.minAreaRect(c)
        width, length = sorted(rect[1])
        angle = rect[2] if rect[1][1] >= rect[1][0] else rect[2] - 90
        if (
            abs(angle) > C.BAR_ANGLE
            or not C.BAR_MIN < (length + 1) / (width + 1) < C.BAR_MAX
            or width < C.BAR_WIDTH
            or cv2.contourArea(c) < C.FILL * width * length
        ):
            continue
        bars.append((rect, length, angle))
        if len(bars) > C.MAX_BARS:
            return
    if len(bars) < 2:
        return
    bars.sort(key=lambda b: b[0][0][0])
    refined = {}
    for i, (left, ll, la) in enumerate(bars):
        for j in range(i + 1, len(bars)):
            right, rl, ra = bars[j]
            dx = right[0][0] - left[0][0]
            dy = right[0][1] - left[0][1]
            if dx > (C.PAIR_MAX + .2) * ll / C.SIDE_RATIO:
                break
            if (
                abs(la - ra) > C.PAIR_ANGLE
                or abs(dy) > C.PAIR_SLOPE * dx
                or min(ll, rl) < C.SIDE_RATIO * max(ll, rl)
                or not C.PAIR_MIN < np.hypot(dx, dy) / max(ll, rl) < C.PAIR_MAX
            ):
                continue
            for k in (i, j):
                if k not in refined:
                    refined[k] = _endpoints(mask, score, bars[k][0])
            if refined[i] is not None and refined[j] is not None:
                yield np.vstack((refined[i], refined[j]))


# Calibration and face axes (right, down, outward) in arena ENU.
K = np.array([[470.87, 0.0, 480.0], [0.0, 470.87, 360.0], [0.0, 0.0, 1.0]])
LEVER = (np.array([0.0485, 0.025, -0.0057]), np.array([0.0485, -0.025, -0.0057]))
BOARD = np.array([25.602485, 8.065304, 1.400356])
TILT = math.radians(27.5)
U = np.array([0.0, -1.0, 0.0])
V = np.array([-math.cos(TILT), 0.0, -math.sin(TILT)])
N = np.cross(V, U)
BOARD_POINTS = np.array(
    [BOARD + x * U + y * V + 0.00075 * N for x in (-0.0646, 0.0646) for y in (-0.0275, 0.0275)]
)


def project(points):
    return points[:, :2] / points[:, 2:3] * K[0, 0] + K[:2, 2]


@lru_cache(maxsize=1)
def _template():
    path = Path(__file__).resolve().parent / "hangar_front_tag/base_armor/face.png"
    source = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if source is None:
        raise FileNotFoundError(path)
    return cv2.resize(source[58:456, 56:500], (40, 36), interpolation=cv2.INTER_AREA)


# Match just the white glyph and its black surroundings, excluding LEDs.
GLYPH = np.array([x * U + y * V for x in (-0.05272, 0.05272) for y in (-0.04733, 0.04733)])
DST = np.float32([[-0.5, -0.5], [-0.5, 35.5], [39.5, -0.5], [39.5, 35.5]])


def glyph_score(image, xy):
    if xy.min() < 1 or xy[:, 0].max() >= image.shape[1] - 1 or xy[:, 1].max() >= image.shape[0] - 1:
        return 0.0
    transform = cv2.getPerspectiveTransform(np.float32(xy - 0.5), DST)
    # Keep the RGB buffer contiguous: the template is achromatic.
    rgb = image.ndim == 3 and image.strides[2] < 0
    patch = cv2.warpPerspective(image[:, :, ::-1] if rgb else image, transform, (40, 36))
    if patch.ndim == 3:
        patch = cv2.cvtColor(patch, cv2.COLOR_RGB2GRAY if rgb else cv2.COLOR_BGR2GRAY)
    if cv2.meanStdDev(patch)[1][0, 0] < C.CONTRAST:
        return 0.0
    return float(cv2.matchTemplate(patch, _template(), cv2.TM_CCOEFF_NORMED)[0, 0])


def solve(p, relative):
    """Known attitude: eliminate x,y analytically, fit only camera depth."""
    uv = (p - K[:2, 2]) / K[0, 0]
    rhs = uv * relative[:, 2:3] - relative[:, :2]
    duv = uv - uv.mean(0)
    z = -np.sum(duv * rhs) / np.sum(duv * duv)
    x, y = (rhs + uv * z).mean(0)
    shift = np.array([x, y, z])
    return shift


def refined(p, relative, normal):
    # The visible lower edge can belong to the 1.2 mm side of the LED.
    # Project its rear rim from the initial translation, then undo only
    # outward displacement along each fitted axis and solve again.
    shift = solve(p, relative)
    cam = relative + shift
    if cam[:, 2].min() <= 0.2 or cam[:, 2].max() > C.FAR:
        return None
    rim = project(cam - C.THICKNESS * normal) - project(cam)
    axis = p - p[[1, 0, 3, 2]]
    bias = (rim * axis).sum(1) / (axis * axis).sum(1)
    corrected = p - axis * np.maximum(bias[:, None], 0)
    shift = solve(corrected, relative)
    return shift, project(relative + shift) - corrected


# The overhead plate has the same glyph and tilt. Prefer no fix to
# accepting it as the front when the prior cannot distinguish them.
TOP = np.array([25.737058, 8.065344, 1.640441])


def eye_pose(image, prior, r_body, eye, search_prior=None, trace=None):
    if image.shape not in ((720, 960), (720, 960, 3)) or image.dtype != np.uint8:
        return None
    camera_to_enu = r_body @ LEFT_OPTICAL_TO_FLU
    arm = r_body @ LEVER[eye]
    relative = (BOARD_POINTS - BOARD) @ camera_to_enu
    normal = N @ camera_to_enu

    def search(origin, tracking):
        predicted = (BOARD_POINTS - origin - arm) @ camera_to_enu
        if (
            not np.isfinite(predicted).all()
            or predicted[:, 2].min() <= C.NEAR
            or predicted[:, 2].max() > C.FAR
        ):
            return None
        guess = project(predicted)
        length = np.linalg.norm(guess[1] - guess[0])
        if length < C.MIN_PRED:
            return None
        pad = np.clip((C.TRACK if tracking else C.ACQUIRE) / predicted[:, 2].mean(), C.PAD_LO, C.PAD_HI)
        x0, y0 = np.maximum(0, np.floor(guess.min(0) - pad).astype(int))
        x1, y1 = np.minimum((960, 720), np.ceil(guess.max(0) + pad).astype(int))
        if x1 - x0 < 18 or y1 - y0 < 10:
            return None
        if trace is not None:
            trace.update(roi=[int(x0),int(y0),int(x1),int(y1)], guess=guess.tolist(), status="no_pair")
        solutions = []
        for points in light_pairs(image[y0:y1, x0:x1], length):
            result = refined(points + [x0, y0], relative, normal)
            if result is None:
                continue
            shift, res = result
            residual = float(np.linalg.norm(res) * 0.5)
            if residual > C.RMS_MAX:
                continue
            body = BOARD - camera_to_enu @ shift - arm
            error = math.dist(body, prior)
            if error > MAX_PRIOR_DIFFERENCE_M or error + C.TOP_GAP >= math.dist(
                body + TOP - BOARD, prior
            ):
                continue
            score = glyph_score(image, project(GLYPH @ camera_to_enu + shift))
            if score < C.GLYPH_MIN:
                continue
            if trace is not None:
                uv = project(relative + shift)
                trace.update(status="ok", score=score, rms=residual, observed=(uv-res).tolist(),
                             raw=(points+[x0,y0]).tolist(), projected=uv.tolist())
            solutions.append((residual, body))
        if trace is not None and len(solutions)>1:
            trace.clear()
            trace["status"]="ambiguous"
        return solutions[0] if len(solutions) == 1 else None

    if search_prior is not None:
        fix = search(search_prior, True)
        if fix is not None:
            return fix
    return search(prior, False)
