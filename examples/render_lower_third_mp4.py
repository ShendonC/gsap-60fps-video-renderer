"""End-to-end 60fps HTML5/GSAP-to-MP4 render CLI using PlaywrightFrameProvider and FFmpeg."""

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from gsap_60fps_renderer import (  # noqa: E402
    FramePipeConfig,
    FramePipeRenderer,
    PlaywrightFrameProvider,
    RenderSpec,
)

DEFAULT_HTML = REPO_ROOT / "templates" / "lower_third_hud.html"
DEFAULT_OUTPUT = REPO_ROOT / "out" / "lower_third_60fps.mp4"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="render_lower_third_mp4.py",
        description=(
            "Render a deterministic virtual-time HTML5/GSAP stage to a 60fps video "
            "via isolated headless Chromium (Playwright) and raw RGBA FFmpeg piping."
        ),
    )
    parser.add_argument(
        "--html",
        default=str(DEFAULT_HTML),
        help="Path to the HTML5/GSAP stage exposing window.__seekToFrame(idx, fps).",
    )
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT),
        help="Output video file path (e.g. demo_lower_third_60fps.mp4).",
    )
    parser.add_argument("--duration", type=float, default=3.0, help="Duration in seconds.")
    parser.add_argument("--fps", type=int, default=60, help="Target constant frame rate.")
    parser.add_argument(
        "--codec",
        choices=("libx264", "prores_4444", "nvenc", "videotoolbox"),
        default="libx264",
        help="FFmpeg output codec profile.",
    )
    parser.add_argument("--width", type=int, default=1920, help="Canvas width (even).")
    parser.add_argument("--height", type=int, default=1080, help="Canvas height (even).")
    parser.add_argument(
        "--transparent",
        action="store_true",
        help="Capture transparent background (pair with prores_4444).",
    )
    parser.add_argument("--crf", type=int, default=18, help="FFmpeg CRF/CQ quality (0-51).")
    parser.add_argument("--preset", default="medium", help="x264 encoder preset.")
    parser.add_argument(
        "--wait-until",
        default="networkidle",
        choices=("load", "domcontentloaded", "networkidle", "commit"),
        help="Playwright page.goto wait condition.",
    )
    parser.add_argument(
        "--executable-path",
        default=None,
        help="Optional Chromium executable path for Playwright launch.",
    )
    parser.add_argument(
        "--channel",
        default=None,
        help="Optional Playwright browser channel (e.g. 'chrome', 'msedge').",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    html_path = Path(args.html).resolve()
    output_path = Path(args.output).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    spec = RenderSpec(
        width=args.width,
        height=args.height,
        fps=args.fps,
        duration_sec=args.duration,
        transparent=args.transparent,
    )
    pipe_cfg = FramePipeConfig(
        output_path=str(output_path),
        codec=args.codec,
        crf=args.crf,
        preset=args.preset,
    )
    renderer = FramePipeRenderer(spec, pipe_cfg)

    with PlaywrightFrameProvider(
        html_path=html_path,
        spec=spec,
        wait_until=args.wait_until,
        headless=True,
        executable_path=args.executable_path,
        channel=args.channel,
    ) as provider:
        report = renderer.render(frame_provider=provider)

    payload = {
        "html": str(html_path),
        "output": str(output_path),
        "frames_processed": report.frames_processed,
        "expected_frame_bytes": report.expected_frame_bytes,
        "total_bytes_streamed": report.total_bytes_streamed,
        "dry_run": report.dry_run,
        "ffmpeg_command": report.ffmpeg_command,
    }
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
