"""Deterministic 60fps cue timeline specification and frame evaluator."""

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Sequence

from .physics import ease_out_cubic, spring_pop_in


@dataclass(frozen=True)
class KeyframeCue:
    """Timed motion graphic cue placed on the master timeline."""

    cue_id: str
    start_sec: float
    end_sec: float
    headline: str
    subheadline: str = ""
    accent_hex: str = "#10B981"
    exit_frames: int = 4

    def validate(self) -> None:
        if not self.cue_id.strip():
            raise ValueError("cue_id must be non-empty")
        if self.start_sec < 0.0:
            raise ValueError(f"start_sec must be >= 0.0, got {self.start_sec}")
        if self.end_sec <= self.start_sec:
            raise ValueError(f"end_sec ({self.end_sec}) must exceed start_sec ({self.start_sec})")
        if self.exit_frames < 0:
            raise ValueError(f"exit_frames must be >= 0, got {self.exit_frames}")


@dataclass(frozen=True)
class RenderSpec:
    """Video canvas, frame rate, and duration contract for virtual-time rendering."""

    width: int = 1920
    height: int = 1080
    fps: int = 60
    duration_sec: float = 3.0
    pop_frames: int = 6
    transparent: bool = False
    cues: List[KeyframeCue] = field(default_factory=list)

    @property
    def total_frames(self) -> int:
        return int(round(self.duration_sec * self.fps))

    def validate(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError(f"Canvas dimensions must be positive, got {self.width}x{self.height}")
        if self.width % 2 != 0 or self.height % 2 != 0:
            raise ValueError(f"Video dimensions must be even, got {self.width}x{self.height}")
        if self.fps <= 0:
            raise ValueError(f"fps must be positive, got {self.fps}")
        if self.duration_sec <= 0.0:
            raise ValueError(f"duration_sec must be positive, got {self.duration_sec}")
        if self.pop_frames <= 0:
            raise ValueError(f"pop_frames must be positive, got {self.pop_frames}")
        for cue in self.cues:
            cue.validate()


@dataclass(frozen=True)
class FrameTransformState:
    """Deterministic evaluated visual state at a single discrete frame index."""

    frame_index: int
    timestamp_sec: float
    active_cue_id: str
    opacity: float
    scale: float
    translate_y_px: float
    highlight_progress: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def evaluate_timeline(
    cues: Sequence[KeyframeCue],
    duration_sec: float,
    fps: int = 60,
    pop_frames: int = 6,
) -> List[FrameTransformState]:
    """Evaluate exact per-frame motion transforms across `[0, round(duration_sec * fps))`."""
    if duration_sec <= 0.0 or fps <= 0:
        raise ValueError(f"duration_sec and fps must be positive, got {duration_sec}, {fps}")
    for cue in cues:
        cue.validate()

    total_frames = int(round(duration_sec * fps))
    states: List[FrameTransformState] = []

    for frame_idx in range(total_frames):
        t_sec = round(frame_idx / float(fps), 6)
        active = next((c for c in cues if c.start_sec <= t_sec < c.end_sec), None)
        if active is None:
            states.append(
                FrameTransformState(
                    frame_index=frame_idx,
                    timestamp_sec=t_sec,
                    active_cue_id="NONE",
                    opacity=0.0,
                    scale=1.0,
                    translate_y_px=0.0,
                    highlight_progress=0.0,
                )
            )
            continue

        cue_start_frame = int(round(active.start_sec * fps))
        cue_end_frame = int(round(active.end_sec * fps))
        frame_offset = frame_idx - cue_start_frame
        frames_remaining = cue_end_frame - frame_idx

        opacity, scale, ty = spring_pop_in(frame_offset, pop_frames=pop_frames)

        # Smooth fade-out tail on the final `exit_frames` before cue termination
        if active.exit_frames > 0 and 0 < frames_remaining <= active.exit_frames:
            exit_ratio = frames_remaining / float(active.exit_frames)
            opacity = round(min(opacity, exit_ratio), 4)
            ty = round(ty + (1.0 - exit_ratio) * 10.0, 2)

        cue_dur = max(0.001, active.end_sec - active.start_sec)
        hl_progress = ease_out_cubic((t_sec - active.start_sec) / (cue_dur * 0.45))

        states.append(
            FrameTransformState(
                frame_index=frame_idx,
                timestamp_sec=t_sec,
                active_cue_id=active.cue_id,
                opacity=opacity,
                scale=scale,
                translate_y_px=ty,
                highlight_progress=hl_progress,
            )
        )

    return states


def default_demo_cues() -> List[KeyframeCue]:
    """Return a clean two-cue demonstration timeline."""
    return [
        KeyframeCue(
            cue_id="HOOK_KPI_CARD",
            start_sec=0.0,
            end_sec=1.5,
            headline="THROUGHPUT UP 3.4X",
            subheadline="DETERMINISTIC 60FPS VIRTUAL-TIME PIPELINE",
            accent_hex="#10B981",
        ),
        KeyframeCue(
            cue_id="BENCHMARK_CALLOUT",
            start_sec=1.5,
            end_sec=3.0,
            headline="ZERO DROPPED FRAMES",
            subheadline="RAW RGBA STDIN PIPE -> H.264 / PRORES 4444",
            accent_hex="#38BDF8",
        ),
    ]
