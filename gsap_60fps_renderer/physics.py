"""Cubic-bezier motion physics helpers and spring curves for 60fps keyframe evaluation."""

import math
from dataclasses import dataclass
from typing import Dict, Tuple


@dataclass(frozen=True)
class CubicBezier:
    """CSS-compatible cubic-bezier timing function supporting overshoot (y > 1.0)."""

    p1x: float
    p1y: float
    p2x: float
    p2y: float

    def evaluate(self, x: float) -> float:
        return solve_cubic_bezier(self.p1x, self.p1y, self.p2x, self.p2y, x)

    def to_css(self) -> str:
        return f"cubic-bezier({self.p1x:g}, {self.p1y:g}, {self.p2x:g}, {self.p2y:g})"


MOTION_PRESETS: Dict[str, CubicBezier] = {
    "spring_pop": CubicBezier(0.22, 1.35, 0.36, 1.0),
    "editorial_out": CubicBezier(0.16, 1.0, 0.30, 1.0),
    "snappy_in_out": CubicBezier(0.65, 0.0, 0.35, 1.0),
    "broadcast_settle": CubicBezier(0.25, 1.0, 0.50, 1.0),
}


def solve_cubic_bezier(p1x: float, p1y: float, p2x: float, p2y: float, x: float) -> float:
    """Evaluate `cubic-bezier(p1x, p1y, p2x, p2y)` at progress `x` in [0.0, 1.0].

    Uses Newton-Raphson iteration with bisection fallback for steep slopes.
    Supports spring overshoot when `p1y` or `p2y` exceed 1.0.
    """
    if not (0.0 <= p1x <= 1.0 and 0.0 <= p2x <= 1.0):
        raise ValueError(f"Control point X values must lie in [0, 1], got p1x={p1x}, p2x={p2x}")
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0

    cx = 3.0 * p1x
    bx = 3.0 * (p2x - p1x) - cx
    ax = 1.0 - cx - bx
    cy = 3.0 * p1y
    by = 3.0 * (p2y - p1y) - cy
    ay = 1.0 - cy - by

    def sample_x(t_val: float) -> float:
        return ((ax * t_val + bx) * t_val + cx) * t_val

    def sample_dx(t_val: float) -> float:
        return (3.0 * ax * t_val + 2.0 * bx) * t_val + cx

    def sample_y(t_val: float) -> float:
        return ((ay * t_val + by) * t_val + cy) * t_val

    t = x
    for _ in range(8):
        err = sample_x(t) - x
        if abs(err) < 1e-7:
            return round(sample_y(t), 4)
        dx = sample_dx(t)
        if abs(dx) < 1e-6:
            break
        t = max(0.0, min(1.0, t - err / dx))

    lo, hi = 0.0, 1.0
    for _ in range(20):
        mid = 0.5 * (lo + hi)
        if sample_x(mid) < x:
            lo = mid
        else:
            hi = mid
    return round(sample_y(0.5 * (lo + hi)), 4)


def ease_out_cubic(t: float) -> float:
    """Standard cubic ease-out clamped to [0.0, 1.0]."""
    clamped = max(0.0, min(1.0, t))
    return round(1.0 - math.pow(1.0 - clamped, 3.0), 4)


def ease_in_out_cubic(t: float) -> float:
    """Symmetric cubic ease-in-out clamped to [0.0, 1.0]."""
    clamped = max(0.0, min(1.0, t))
    if clamped < 0.5:
        return round(4.0 * clamped * clamped * clamped, 4)
    return round(1.0 - math.pow(-2.0 * clamped + 2.0, 3.0) / 2.0, 4)


def spring_pop_in(
    frame_offset: int,
    pop_frames: int = 6,
    initial_scale: float = 0.86,
    initial_y_px: float = 24.0,
) -> Tuple[float, float, float]:
    """Compute `(opacity, scale, translate_y_px)` for a damped spring pop-in entrance.

    Produces a slight overshoot past 1.0 near the end of the pop window before
    settling cleanly at `(1.0, 1.0, 0.0)` for `frame_offset >= pop_frames`.
    """
    if pop_frames <= 0:
        raise ValueError(f"pop_frames must be positive, got {pop_frames}")
    if frame_offset <= 0:
        return (0.0, initial_scale, initial_y_px)
    if frame_offset >= pop_frames:
        return (1.0, 1.0, 0.0)

    t = frame_offset / float(pop_frames)
    curve = MOTION_PRESETS["spring_pop"].evaluate(t)
    opacity = min(1.0, round(t * 1.45, 4))
    scale = round(initial_scale + (1.0 - initial_scale) * curve, 4)
    translate_y = round(max(0.0, initial_y_px * (1.0 - min(1.0, curve))), 2)
    return (opacity, scale, translate_y)
