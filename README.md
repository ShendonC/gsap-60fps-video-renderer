# gsap-60fps-video-renderer

Deterministic virtual-time 60fps HTML5/GSAP-to-MP4 rendering framework with a **100% Python stdlib-only core** and an optional isolated headless Chromium driver (`PlaywrightFrameProvider`). Eliminates real-time browser jitter and dropped frames by virtualizing `performance.now()`, `Date.now()`, `requestAnimationFrame`, and GSAP's global timeline via `window.__seekToFrame(frameIndex, fps)` before streaming raw RGBA frames into FFmpeg.

![60fps Lower-Third HUD Demo rendered via PlaywrightFrameProvider and FFmpeg](assets/demo_lower_third.gif)

*Preview generated from [templates/lower_third_hud.html](templates/lower_third_hud.html) via `examples/render_lower_third_mp4.py` (`1920x1080`, `60/1` CFR H.264 `yuv420p`, `180` frames / `3.00s`, 0 dropped frames).*

## Architecture

```mermaid
flowchart LR
    CUES["KeyframeCue Spec<br/>(start, end, headline, accent)"] --> PHY["Cubic-Bezier & Spring Physics<br/>Newton-Raphson + Overshoot"]
    CUES --> HTML["HTML5 + GSAP Stage Generator<br/>Injected Virtual Clock Shim"]
    HTML --> STEP["PlaywrightFrameProvider<br/>Isolated Chromium + window.__seekToFrame(idx, 60)"]
    STEP -->|"Exact WxHx4 RGBA bytes"| PIPE["FFmpeg stdin pipe:0"]
    PIPE --> OUT["60fps CFR MP4 (H.264) or<br/>ProRes 4444 Alpha (.mov)"]
```

## Key Features

- **Zero-Dependency Core Library**: Core timeline, spring physics, virtual-clock shim, and FFmpeg RGBA pipe builder require **zero** external packages (`pip install -e .`). Optional browser capture dependencies (`playwright`, `Pillow`) are lazy-imported only when `PlaywrightFrameProvider` or `png_bytes_to_rgba` is invoked (`pip install -e ".[browser]"`).
- **Virtual-Time Browser Clock Shim**: Overrides `performance.now`, `Date.now`, and `requestAnimationFrame` so every frame renders at exact timestamp `frameIndex / fps` regardless of CPU or GPU load.
- **Isolated Headless Chromium Capture (`PlaywrightFrameProvider`)**: Launches a fresh ephemeral headless Chromium instance (never attaching to existing Chrome CDP debug ports), verifies `window.__seekToFrame`, steps each frame deterministically, and decodes PNG screenshots to exact `width * height * 4` raw RGBA bytes.
- **Cubic-Bezier Solver with Spring Overshoot**: Newton-Raphson solver with bisection fallback supporting `p1y/p2y > 1.0` for crisp 6-frame damped spring entrances.
- **Zero-Copy Raw RGBA FFmpeg Pipe Builder**: Compiles `pipe:0` FFmpeg invocations for `libx264`, `prores_4444` (`yuva444p10le` alpha overlays), `nvenc`, and `videotoolbox`, validating exact per-frame byte lengths (`width * height * 4`).

## Quick Start

### 1. Real End-to-End 60fps MP4 Render (Playwright + FFmpeg)

Install the optional browser extras and Playwright's Chromium binary (requires `ffmpeg` on `PATH`):

```bash
pip install -e ".[browser]"
playwright install chromium
```

Render the included [templates/lower_third_hud.html](templates/lower_third_hud.html) stage to a real `1920x1080` 60fps H.264 MP4:

```bash
python examples/render_lower_third_mp4.py \
  --html templates/lower_third_hud.html \
  --output out/lower_third_60fps.mp4 \
  --duration 3.0 \
  --fps 60 \
  --codec libx264 \
  --width 1920 \
  --height 1080
```

Or wire `PlaywrightFrameProvider` directly into `FramePipeRenderer` in Python:

```python
from gsap_60fps_renderer import (
    FramePipeConfig,
    FramePipeRenderer,
    PlaywrightFrameProvider,
    RenderSpec,
)

spec = RenderSpec(width=1920, height=1080, fps=60, duration_sec=3.0)
renderer = FramePipeRenderer(spec, FramePipeConfig(output_path="out/demo_60fps.mp4", codec="libx264"))

with PlaywrightFrameProvider("templates/lower_third_hud.html", spec=spec) as provider:
    report = renderer.render(frame_provider=provider)

print(f"Rendered {report.frames_processed} frames ({report.total_bytes_streamed:,} RGBA bytes)")
```

### 2. Offline Dry-Run & Stage Export (Zero External Dependencies)

```bash
python -m gsap_60fps_renderer \
  --width 1920 \
  --height 1080 \
  --fps 60 \
  --duration 3.0 \
  --codec prores_4444 \
  --transparent \
  --output hud_alpha.mov \
  --export-template out/stage_demo.html \
  --dry-run
```

### 3. Pure-Stdlib Timeline Evaluation

```python
from gsap_60fps_renderer import (
    FramePipeConfig,
    FramePipeRenderer,
    KeyframeCue,
    RenderSpec,
    evaluate_timeline,
    render_html_template,
)

cues = [
    KeyframeCue(
        cue_id="KPI_1",
        start_sec=0.0,
        end_sec=2.0,
        headline="LATENCY DOWN 62%",
        subheadline="60FPS DETERMINISTIC MOTION ENGINE",
    )
]
spec = RenderSpec(width=1920, height=1080, fps=60, duration_sec=2.0, cues=cues)

frames = evaluate_timeline(cues, duration_sec=spec.duration_sec, fps=spec.fps)
html_stage = render_html_template(spec)
renderer = FramePipeRenderer(spec, FramePipeConfig(output_path="render.mp4", codec="libx264"))
plan = renderer.render(dry_run=True)
print(plan.ffmpeg_command)
```

## Running Tests

All unit tests run 100% offline without requiring a live browser, `playwright`, `Pillow`, or `ffmpeg`:

```bash
python -m unittest discover -s tests -v
```

## License

MIT License. See [LICENSE](LICENSE).
