"""Unit tests for virtual-time HTML generation and raw RGBA FFmpeg pipe builder."""

import unittest

from gsap_60fps_renderer.pipe import FramePipeConfig, FramePipeRenderer, build_raw_rgba_ffmpeg_command
from gsap_60fps_renderer.timeline import RenderSpec, default_demo_cues
from gsap_60fps_renderer.virtual_clock import VIRTUAL_CLOCK_SHIM_JS, render_html_template


class TestVirtualClockAndPipe(unittest.TestCase):
    def test_html_template_contains_virtual_clock_and_cues(self) -> None:
        spec = RenderSpec(width=1280, height=720, fps=60, duration_sec=2.0, transparent=True, cues=default_demo_cues())
        html_doc = render_html_template(spec)
        self.assertIn("window.__seekToFrame", VIRTUAL_CLOCK_SHIM_JS)
        self.assertIn("window.__seekToFrame", html_doc)
        self.assertIn("background: transparent;", html_doc)
        self.assertIn("HOOK_KPI_CARD", html_doc)

    def test_rgba_ffmpeg_command_profiles(self) -> None:
        spec = RenderSpec(width=1920, height=1080, fps=60, duration_sec=1.0)
        mp4_cmd = build_raw_rgba_ffmpeg_command(spec, FramePipeConfig(output_path="out.mp4", codec="libx264"))
        self.assertIn("rawvideo", mp4_cmd)
        self.assertIn("rgba", mp4_cmd)
        self.assertIn("pipe:0", mp4_cmd)
        self.assertIn("libx264", mp4_cmd)

        alpha_cmd = build_raw_rgba_ffmpeg_command(spec, FramePipeConfig(output_path="hud.mov", codec="prores_4444"))
        self.assertIn("prores_ks", alpha_cmd)
        self.assertIn("yuva444p10le", alpha_cmd)

    def test_frame_pipe_renderer_streams_exact_rgba_bytes_to_sink(self) -> None:
        spec = RenderSpec(width=16, height=16, fps=10, duration_sec=0.5)
        cfg = FramePipeConfig(output_path="demo.mp4")
        renderer = FramePipeRenderer(spec, cfg)
        received = []

        def fake_frame(frame_idx: int, _t_sec: float) -> bytes:
            return bytes([frame_idx % 256]) * (16 * 16 * 4)

        report = renderer.render(frame_provider=fake_frame, sink=received.append, dry_run=False)
        self.assertEqual(report.frames_processed, 5)
        self.assertEqual(len(received), 5)
        self.assertEqual(report.total_bytes_streamed, 5 * 16 * 16 * 4)

    def test_frame_pipe_renderer_rejects_corrupted_frame_size(self) -> None:
        spec = RenderSpec(width=16, height=16, fps=10, duration_sec=0.2)
        renderer = FramePipeRenderer(spec, FramePipeConfig(output_path="demo.mp4"))
        with self.assertRaises(ValueError):
            renderer.render(frame_provider=lambda _i, _t: b"\x00\x01", sink=lambda _b: None, dry_run=False)


if __name__ == "__main__":
    unittest.main()
