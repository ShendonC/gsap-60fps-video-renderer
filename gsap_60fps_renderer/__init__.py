"""Deterministic virtual-time 60fps HTML5/GSAP video rendering framework."""

from .browser import PlaywrightFrameProvider, png_bytes_to_rgba
from .physics import (
    MOTION_PRESETS,
    CubicBezier,
    ease_in_out_cubic,
    ease_out_cubic,
    solve_cubic_bezier,
    spring_pop_in,
)
from .pipe import FramePipeConfig, FramePipeRenderer, build_raw_rgba_ffmpeg_command
from .timeline import FrameTransformState, KeyframeCue, RenderSpec, evaluate_timeline
from .virtual_clock import VIRTUAL_CLOCK_SHIM_JS, render_html_template

__all__ = [
    "CubicBezier",
    "FramePipeConfig",
    "FramePipeRenderer",
    "FrameTransformState",
    "KeyframeCue",
    "MOTION_PRESETS",
    "PlaywrightFrameProvider",
    "RenderSpec",
    "VIRTUAL_CLOCK_SHIM_JS",
    "build_raw_rgba_ffmpeg_command",
    "ease_in_out_cubic",
    "ease_out_cubic",
    "evaluate_timeline",
    "png_bytes_to_rgba",
    "render_html_template",
    "solve_cubic_bezier",
    "spring_pop_in",
]

__version__ = "1.0.0"
