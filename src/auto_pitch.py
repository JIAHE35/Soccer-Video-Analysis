"""Register a visible right penalty area from broadcast paint, without a reference image."""

from __future__ import annotations

import itertools
from pathlib import Path

import cv2
import numpy as np

from .homography import transform_points
from .map_pitch import file_hash
from .pitch import pitch_lines

# Sample each curve at 60 locations. Check the arc and small box independently
# of the large rectangle that supplies the initial hypotheses.
BOX = np.array([[88.5, 13.84], [105, 13.84], [105, 54.16], [88.5, 54.16]])
LINES = [
    *[np.linspace(a, b, 60) for a, b in zip(BOX, np.roll(BOX, -1, axis=0))],
    *[np.linspace(a, b, 60) for a, b in zip(pitch_lines()[2], pitch_lines()[2][1:])],
    pitch_lines()[3],
]
MODEL = np.array(LINES)
SAMPLES = MODEL.reshape(-1, 2)


def paint(frame):
    blue, green, red = cv2.split(frame.astype(np.float32))
    grass = ((green > red * 1.045) & (green > blue * 1.08) & (green > 35)).astype(np.uint8)
    surround = cv2.boxFilter(grass, cv2.CV_32F, (27, 27)) > 0.64
    neutral = np.minimum(blue, red)
    contrast = neutral - cv2.GaussianBlur(neutral, (0, 0), 4)
    return ((contrast > 13) & surround).astype(np.uint8) * 255


def intersections(first, second):
    m, b = first
    slope, offset = second
    x = (offset - b) / (m - slope)
    return [x, m * x + b]


def hypotheses(mask):
    height, width = mask.shape
    lines = cv2.HoughLinesP(
        mask, 1, np.pi / 720, max(40, width // 22), minLineLength=width * 0.065, maxLineGap=width * 0.017
    )
    if lines is None:
        return
    fronts, sides = [], []
    for x, y, X, Y in sorted(lines.reshape(-1, 4).tolist(), key=lambda line: line[0] - line[2]):
        if X - x < width * 0.055:
            continue
        m = (Y - y) / (X - x)
        b = y - m * x
        if 0.12 < m < 1.1:
            group = fronts
        elif -0.45 < m < 0.07:
            group = sides
        else:
            continue
        if len(group) >= 9 or any(
            abs(n - m) < 0.024 and abs((n - m) * width / 2 + c - b) < width * 0.012 for n, c in group
        ):
            continue
        group.append((m, b))

    for front, goal in itertools.permutations(fronts, 2):
        if not 0.04 < front[0] - goal[0] < 0.55:
            continue
        for far, near in itertools.permutations(sides, 2):
            if not -0.035 < far[0] - near[0] < 0.26:
                continue
            pts = np.array(
                [
                    intersections(front, far),
                    intersections(goal, far),
                    intersections(goal, near),
                    intersections(front, near),
                ]
            )
            if not plausible(pts, width, height):
                continue
            yield cv2.getPerspectiveTransform(BOX.astype("f"), pts.astype("f"))


def plausible(pts, w, h):
    if not np.all(np.isfinite(pts)) or not cv2.isContourConvex(pts.astype("f")):
        return False
    a, b, c, d = pts
    aw, bw = b[0] - a[0], c[0] - d[0]
    return (
        w * 0.09 < aw < w * 0.95
        and 0.9 * aw < bw < 2.15 * aw
        and w * 0.14 < d[0] - a[0] < w * 1.65
        and h * 0.17 < d[1] - a[1] < h * 1.65
        and -0.75 * w < a[0] < 0.72 * w
        and 0.1 * w < b[0] < 1.4 * w
        and 0.35 * w < d[0] < 1.8 * w
        and 0 < a[1] < 0.82 * h
        and -0.25 * h < b[1] < 0.8 * h
        and 0.4 < (c[1] - b[1]) / (d[1] - a[1]) < 1.45
    )


def support(matrix, dist, limit=5):
    pts = transform_points(matrix, SAMPLES).reshape(MODEL.shape)
    h, w = dist.shape
    x, y = np.rint(pts).astype(int).transpose(2, 0, 1)
    valid = (x >= 0) & (x < w) & (y >= 0) & (y < h)
    good = valid & (dist[y.clip(0, h - 1), x.clip(0, w - 1)] <= limit)
    return good.sum(axis=1) / np.maximum(30, valid.sum(axis=1))


def rate(s):
    return 0.40 * np.mean(s[:4]) + 0.35 * np.mean(s[4:7]) + 0.25 * s[-1]


def initialize(mask, dist):
    best, score = None, 0
    for candidate in hypotheses(mask):
        try:
            s = support(candidate, dist, 8)
        except ValueError:
            continue
        value = rate(s)
        if value > score and s[-1] > 0.30 and s[5] > 0.35 and min(s[0], s[3]) > 0.32:
            best, score = candidate, value
    return best if score > 0.53 else None


def refine(matrix, mask):
    """Align the eight model curves to nearby white ridges along their normals.

    Fit a small incremental projective warp around the image center. Regularize
    directions poorly constrained when a penalty-area corner leaves the frame.
    """
    h, w = mask.shape
    scale = np.array([[2 / w, 0, -1], [0, 2 / w, -h / w], [0, 0, 1.0]])
    for radius in (12, 8, 6, 5, 4):
        sample = transform_points(matrix, SAMPLES).reshape(MODEL.shape)
        delta = np.gradient(sample, axis=1).reshape(-1, 2)
        normal = np.column_stack((-delta[:, 1], delta[:, 0])) / np.maximum(
            1e-6, np.linalg.norm(delta, axis=1)[:, None]
        )
        xy = sample.reshape(-1, 2)
        offsets = np.arange(-radius, radius + 1)
        scan = xy[:, None, :] + normal[:, None, :] * offsets[None, :, None]
        x, y = np.rint(scan).astype(int).transpose(2, 0, 1)
        hits = (x >= 0) & (x < w) & (y >= 0) & (y < h) & (mask[y.clip(0, h - 1), x.clip(0, w - 1)] > 0)
        use = hits.any(axis=1) & (hits.sum(axis=1) < radius + 2)
        if use.sum() < 60:
            break
        residual = hits[use] @ offsets / hits[use].sum(axis=1)
        x, y = transform_points(scale, xy[use]).T
        nx, ny = normal[use].T
        z = nx * x + ny * y
        jac = np.column_stack([nx * x, nx * y, nx, ny * x, ny * y, ny, -x * z, -y * z])
        weights = 1 / (1 + (residual / (radius * 0.55)) ** 2)
        lhs = jac.T * weights
        step = np.linalg.solve(
            lhs @ jac + np.diag([0.6, 0.6, 0.1, 0.6, 0.6, 0.1, 1.0, 1.0]), lhs @ residual
        )
        warp = np.eye(3) + np.append(step * 2 / w, 0).reshape(3, 3)
        matrix = np.linalg.inv(scale) @ warp @ scale @ matrix
    return matrix


def motion(previous, gray, mask):
    features = cv2.goodFeaturesToTrack(
        previous, 550, 0.004, 6, mask=cv2.dilate(mask, np.ones((11, 11), np.uint8))
    )
    if features is None or len(features) < 12:
        return None
    new, status, errors = cv2.calcOpticalFlowPyrLK(
        previous, gray, features, None, winSize=(35, 35), maxLevel=4
    )
    valid = (status.reshape(-1) > 0) & (errors.reshape(-1) < 24)
    if valid.sum() < 10:
        return None
    affine, inliers = cv2.estimateAffinePartial2D(features[valid], new[valid], ransacReprojThreshold=3.5)
    if (
        affine is None
        or inliers.sum() < max(8, valid.sum() * 0.22)
        or not 0.8 < np.linalg.det(affine[:, :2]) < 1.25
    ):
        return None
    return np.vstack([affine, [0, 0, 1]])


def auto_calibrate(path: Path, progress=lambda _: None, step=5):
    """Return a complete, validated shot or abstain. Never read a clip-specific template."""
    capture = cv2.VideoCapture(str(path))
    w, h, count = [
        int(capture.get(prop))
        for prop in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT, cv2.CAP_PROP_FRAME_COUNT)
    ]
    fps = float(capture.get(cv2.CAP_PROP_FPS))
    matrix = last = None
    keys = []
    try:
        if w < 480 or h < 240 or count < 2 or fps <= 0:
            return None
        for i in range(count):
            if not capture.grab():
                return None
            if i % step and i != count - 1:
                continue
            ok, frame = capture.retrieve()
            if not ok:
                return None
            progress(i)
            mask = paint(frame)
            dist = cv2.distanceTransform(255 - mask, cv2.DIST_L2, 3)
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            if last is not None:
                change = motion(last[0], gray, last[1])
                if change is None:
                    return None
                matrix = change @ matrix
            else:
                matrix = initialize(mask, dist)
                if matrix is None:
                    return None
            matrix = refine(matrix, mask)
            pts = transform_points(matrix, BOX)
            s = support(matrix, dist)
            if not plausible(pts, w, h) or rate(s) < 0.35 or max(s[3], s[5]) < 0.30:
                return None
            keys.append(
                dict(frame=i, projected_roi=pts.round(3).tolist(), support=round(float(rate(s)), 4))
            )
            last = (gray, mask)
    except (ValueError, np.linalg.LinAlgError, cv2.error):
        return None
    finally:
        capture.release()
    digest = file_hash(path)
    return dict(
        schema_version=2,
        method="automatic",
        shot_id="auto_" + digest[:12],
        clip_sha256=digest,
        source_start_frame=0,
        frame_count=count,
        fps=fps,
        image_size=[w, h],
        pitch_size_m=[105, 68],
        valid_pitch_polygon=BOX.tolist(),
        keyframes=keys,
    )
