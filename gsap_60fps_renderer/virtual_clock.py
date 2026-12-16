"""Browser virtual-time clock shim and HTML5/GSAP template generator."""

import html
import json
from dataclasses import asdict
from typing import Sequence

from .timeline import KeyframeCue, RenderSpec

VIRTUAL_CLOCK_SHIM_JS = """(() => {
  window.__virtualTimeMs = 0;
  const BASE_EPOCH_MS = 1700000000000;
  performance.now = () => window.__virtualTimeMs;
  Date.now = () => BASE_EPOCH_MS + window.__virtualTimeMs;

  window.__rafCallbacks = [];
  window.requestAnimationFrame = (cb) => {
    window.__rafCallbacks.push(cb);
    return window.__rafCallbacks.length;
  };
  window.cancelAnimationFrame = () => {};

  window.__seekToFrame = (frameIndex, fps = 60) => {
    const timeSec = frameIndex / fps;
    window.__virtualTimeMs = timeSec * 1000.0;
    if (window.gsap) {
      if (window.gsap.globalTimeline) {
        window.gsap.globalTimeline.time(timeSec);
      } else if (window.gsap.globalRoot && typeof window.gsap.globalRoot.totalTime === "function") {
        window.gsap.globalRoot.totalTime(timeSec);
      }
    }
    if (typeof window.__onVirtualFrame === "function") {
      window.__onVirtualFrame(frameIndex, timeSec, fps);
    }
    const pending = window.__rafCallbacks.splice(0, window.__rafCallbacks.length);
    for (const fn of pending) {
      fn(window.__virtualTimeMs);
    }
    return { frameIndex, timeSec, fps };
  };
})();"""


def render_html_template(
    spec: RenderSpec,
    cues: Sequence[KeyframeCue] | None = None,
    title: str = "GSAP 60fps Deterministic Stage",
) -> str:
    """Generate a self-contained HTML5/GSAP stage pre-wired with the virtual-time clock shim."""
    spec.validate()
    active_cues = list(cues) if cues is not None else list(spec.cues)
    for cue in active_cues:
        cue.validate()

    bg_css = "transparent" if spec.transparent else "#0B1120"
    cues_json = json.dumps([asdict(c) for c in active_cues], ensure_ascii=True)
    safe_title = html.escape(title)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{safe_title}</title>
  <script>{VIRTUAL_CLOCK_SHIM_JS}</script>
  <script src="https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: {spec.width}px;
      height: {spec.height}px;
      overflow: hidden;
      background: {bg_css};
      font-family: "Inter", "Segoe UI", system-ui, sans-serif;
      color: #F8FAFC;
    }}
    .stage {{
      position: relative;
      width: 100%;
      height: 100%;
      display: flex;
      align-items: flex-end;
      justify-content: center;
      padding-bottom: 120px;
    }}
    .hud-card {{
      width: min(86%, 1280px);
      background: rgba(15, 23, 42, 0.92);
      border: 2px solid rgba(148, 163, 184, 0.28);
      border-left: 8px solid #10B981;
      border-radius: 18px;
      padding: 28px 36px;
      box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
      opacity: 0;
      transform: translateY(24px) scale(0.86);
      will-change: transform, opacity;
    }}
    .headline {{
      font-size: 52px;
      font-weight: 800;
      letter-spacing: -0.02em;
      line-height: 1.1;
    }}
    .subheadline {{
      margin-top: 10px;
      font-size: 24px;
      font-weight: 500;
      color: #CBD5E1;
      letter-spacing: 0.04em;
    }}
    .accent-bar {{
      margin-top: 18px;
      height: 6px;
      width: 100%;
      background: rgba(148, 163, 184, 0.22);
      border-radius: 999px;
      overflow: hidden;
    }}
    .accent-fill {{
      height: 100%;
      width: 0%;
      background: #10B981;
    }}
  </style>
</head>
<body>
  <main class="stage">
    <section id="hud-card" class="hud-card" aria-live="polite">
      <h1 id="headline" class="headline"></h1>
      <p id="subheadline" class="subheadline"></p>
      <div class="accent-bar"><div id="accent-fill" class="accent-fill"></div></div>
    </section>
  </main>
  <script>
    const CUES = {cues_json};
    const FPS = {spec.fps};
    const card = document.getElementById("hud-card");
    const headlineEl = document.getElementById("headline");
    const subheadlineEl = document.getElementById("subheadline");
    const accentFillEl = document.getElementById("accent-fill");

    if (window.gsap) {{
      const tl = window.gsap.timeline({{ paused: true }});
      for (const cue of CUES) {{
        const dur = Math.max(0.1, cue.end_sec - cue.start_sec);
        tl.call(() => {{
          headlineEl.textContent = cue.headline;
          subheadlineEl.textContent = cue.subheadline;
          card.style.borderLeftColor = cue.accent_hex;
          accentFillEl.style.backgroundColor = cue.accent_hex;
        }}, null, cue.start_sec);
        tl.fromTo(card,
          {{ opacity: 0, y: 24, scale: 0.86 }},
          {{ opacity: 1, y: 0, scale: 1.0, duration: {spec.pop_frames} / FPS, ease: "back.out(1.7)" }},
          cue.start_sec
        );
        tl.fromTo(accentFillEl,
          {{ width: "0%" }},
          {{ width: "100%", duration: dur * 0.45, ease: "power3.out" }},
          cue.start_sec
        );
        tl.to(card,
          {{ opacity: 0, y: 10, duration: 4 / FPS, ease: "power2.in" }},
          Math.max(cue.start_sec, cue.end_sec - (4 / FPS))
        );
      }}
      window.__masterTimeline = tl;
    }}

    window.__onVirtualFrame = (frameIndex, timeSec) => {{
      if (window.__masterTimeline) {{
        window.__masterTimeline.time(timeSec, false);
        return;
      }}
      // Fallback deterministic DOM updater when GSAP CDN is unavailable offline
      const active = CUES.find(c => timeSec >= c.start_sec && timeSec < c.end_sec);
      if (!active) {{
        card.style.opacity = "0";
        return;
      }}
      headlineEl.textContent = active.headline;
      subheadlineEl.textContent = active.subheadline;
      card.style.borderLeftColor = active.accent_hex;
      accentFillEl.style.backgroundColor = active.accent_hex;
      card.style.opacity = "1";
      card.style.transform = "translateY(0px) scale(1)";
      const prog = Math.min(1, (timeSec - active.start_sec) / Math.max(0.001, (active.end_sec - active.start_sec) * 0.45));
      accentFillEl.style.width = `${{(prog * 100).toFixed(1)}}%`;
    }};
  </script>
</body>
</html>
"""
