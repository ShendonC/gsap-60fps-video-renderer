"""Raw RGBA stdin pipe builder and deterministic frame-stepping renderer."""

import subprocess
from dataclasses import dataclass
from typing import Callable, List, Optional

from .timeline import RenderSpec

FrameProvider = Callable[[int, float], bytes]


@dataclass(frozen=True)
class FramePipeConfig:
    """FFmpeg encoding target for raw RGBA stdin frame streaming."""

    output_path: str
    codec: str = "libx264"
    crf: int = 18
    preset: str = "medium"
    ffmpeg_bin: str = "ffmpeg"

    def validate(self) -> None:
        if not self.output_path:
            raise ValueError("output_path must be non-empty")
        if self.codec not in ("libx264", "prores_4444", "nvenc", "videotoolbox"):
            raise ValueError(f"Unsupported codec profile: {self.codec!r}")
        if not (0 <= self.crf <= 51):
            raise ValueError(f"crf must be in [0, 51], got {self.crf}")


def build_raw_rgba_ffmpeg_command(spec: RenderSpec, pipe_cfg: FramePipeConfig) -> List[str]:
    """Build an FFmpeg command that ingests raw RGBA frames from `pipe:0`."""
    spec.validate()
    pipe_cfg.validate()

    cmd = [
        pipe_cfg.ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-f", "rawvideo",
        "-pix_fmt", "rgba",
        "-s", f"{spec.width}x{spec.height}",
        "-r", str(spec.fps),
        "-i", "pipe:0",
    ]

    if pipe_cfg.codec == "prores_4444":
        cmd.extend(
            [
                "-c:v", "prores_ks",
                "-profile:v", "4444",
                "-pix_fmt", "yuva444p10le",
            ]
        )
    elif pipe_cfg.codec == "nvenc":
        cmd.extend(
            [
                "-c:v", "h264_nvenc",
                "-preset", "p6",
                "-rc", "vbr",
                "-cq", str(pipe_cfg.crf),
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
            ]
        )
    elif pipe_cfg.codec == "videotoolbox":
        cmd.extend(
            [
                "-c:v", "h264_videotoolbox",
                "-b:v", "12M",
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
            ]
        )
    else:
        cmd.extend(
            [
                "-c:v", "libx264",
                "-preset", pipe_cfg.preset,
                "-crf", str(pipe_cfg.crf),
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
            ]
        )

    cmd.append(pipe_cfg.output_path)
    return cmd


@dataclass(frozen=True)
class RenderRunReport:
    """Telemetry returned after piping or dry-running a frame sequence."""

    frames_processed: int
    expected_frame_bytes: int
    total_bytes_streamed: int
    ffmpeg_command: List[str]
    dry_run: bool


class FramePipeRenderer:
    """Streams deterministic virtual-time RGBA frames into FFmpeg or a sink callable."""

    def __init__(self, spec: RenderSpec, pipe_cfg: FramePipeConfig) -> None:
        spec.validate()
        pipe_cfg.validate()
        self.spec = spec
        self.pipe_cfg = pipe_cfg

    @property
    def expected_frame_bytes(self) -> int:
        return self.spec.width * self.spec.height * 4

    def render(
        self,
        frame_provider: Optional[FrameProvider] = None,
        sink: Optional[Callable[[bytes], None]] = None,
        dry_run: bool = False,
    ) -> RenderRunReport:
        """Iterate frames `0..total_frames-1`, validating exact RGBA byte sizes."""
        cmd = build_raw_rgba_ffmpeg_command(self.spec, self.pipe_cfg)
        if dry_run:
            return RenderRunReport(
                frames_processed=self.spec.total_frames,
                expected_frame_bytes=self.expected_frame_bytes,
                total_bytes_streamed=0,
                ffmpeg_command=cmd,
                dry_run=True,
            )

        if frame_provider is None:
            raise ValueError("frame_provider is required when dry_run=False.")

        total_bytes = 0
        if sink is not None:
            for frame_idx in range(self.spec.total_frames):
                t_sec = round(frame_idx / float(self.spec.fps), 6)
                buf = frame_provider(frame_idx, t_sec)
                if len(buf) != self.expected_frame_bytes:
                    raise ValueError(
                        f"Frame {frame_idx} byte length mismatch: expected {self.expected_frame_bytes}, got {len(buf)}"
                    )
                sink(buf)
                total_bytes += len(buf)
            return RenderRunReport(
                frames_processed=self.spec.total_frames,
                expected_frame_bytes=self.expected_frame_bytes,
                total_bytes_streamed=total_bytes,
                ffmpeg_command=cmd,
                dry_run=False,
            )

        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        assert proc.stdin is not None
        try:
            for frame_idx in range(self.spec.total_frames):
                t_sec = round(frame_idx / float(self.spec.fps), 6)
                buf = frame_provider(frame_idx, t_sec)
                if len(buf) != self.expected_frame_bytes:
                    raise ValueError(
                        f"Frame {frame_idx} byte length mismatch: expected {self.expected_frame_bytes}, got {len(buf)}"
                    )
                proc.stdin.write(buf)
                total_bytes += len(buf)
        finally:
            proc.stdin.close()

        stderr_bytes = proc.stderr.read() if proc.stderr else b""
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(
                f"FFmpeg RGBA pipe exited with code {rc}: {stderr_bytes.decode('utf-8', errors='replace')}"
            )

        return RenderRunReport(
            frames_processed=self.spec.total_frames,
            expected_frame_bytes=self.expected_frame_bytes,
            total_bytes_streamed=total_bytes,
            ffmpeg_command=cmd,
            dry_run=False,
        )
