"""Command-line interface for gsap-60fps-video-renderer."""

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from .pipe import FramePipeConfig, FramePipeRenderer
from .timeline import RenderSpec, default_demo_cues, evaluate_timeline
from .virtual_clock import render_html_template


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gsap-60fps-renderer",
        description="Deterministic virtual-time 60fps HTML5/GSAP video rendering toolkit.",
    )
    parser.add_argument("--width", type=int, default=1920, help="Canvas width in pixels (even).")
    parser.add_argument("--height", type=int, default=1080, help="Canvas height in pixels (even).")
    parser.add_argument("--fps", type=int, default=60, help="Target constant frame rate.")
    parser.add_argument("--duration", type=float, default=3.0, help="Timeline duration in seconds.")
    parser.add_argument(
        "--codec",
        choices=("libx264", "prores_4444", "nvenc", "videotoolbox"),
        default="libx264",
        help="FFmpeg output encoder profile.",
    )
    parser.add_argument("--transparent", action="store_true", help="Render stage with alpha background.")
    parser.add_argument("--output", default="render_60fps.mp4", help="Target output video path.")
    parser.add_argument(
        "--export-template",
        default=None,
        help="Write a ready-to-run HTML5/GSAP demo stage file to this path.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Evaluate timeline physics and print FFmpeg pipe plan without launching a browser or FFmpeg.",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    cues = default_demo_cues()
    spec = RenderSpec(
        width=args.width,
        height=args.height,
        fps=args.fps,
        duration_sec=args.duration,
        transparent=args.transparent,
        cues=cues,
    )
    spec.validate()

    exported_path: Optional[str] = None
    if args.export_template:
        out_html = Path(args.export_template)
        out_html.parent.mkdir(parents=True, exist_ok=True)
        out_html.write_text(render_html_template(spec), encoding="utf-8")
        exported_path = str(out_html)

    states = evaluate_timeline(cues, duration_sec=spec.duration_sec, fps=spec.fps, pop_frames=spec.pop_frames)
    pipe_cfg = FramePipeConfig(output_path=args.output, codec=args.codec)
    renderer = FramePipeRenderer(spec, pipe_cfg)
    report = renderer.render(dry_run=True)

    peak_scale = max(s.scale for s in states)
    payload = {
        "dry_run": args.dry_run or report.dry_run,
        "resolution": f"{spec.width}x{spec.height}",
        "fps": spec.fps,
        "total_frames": len(states),
        "peak_spring_scale": peak_scale,
        "exported_template": exported_path,
        "sample_frames": {
            "frame_0": states[0].to_dict(),
            "frame_4": states[min(4, len(states) - 1)].to_dict(),
            "frame_6": states[min(6, len(states) - 1)].to_dict(),
        },
        "ffmpeg_command": report.ffmpeg_command,
    }
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
