"""Unit tests for gsap-60fps-video-renderer CLI dry-run and template export."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from gsap_60fps_renderer.cli import main as cli_main


class TestCLI(unittest.TestCase):
    def test_cli_dry_run_and_template_export(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            html_out = Path(tmpdir) / "stage.html"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cli_main(
                    [
                        "--width", "1920",
                        "--height", "1080",
                        "--fps", "60",
                        "--duration", "3.0",
                        "--codec", "prores_4444",
                        "--transparent",
                        "--output", "hud_alpha.mov",
                        "--export-template", str(html_out),
                        "--dry-run",
                    ]
                )
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertTrue(payload["dry_run"])
            self.assertEqual(payload["total_frames"], 180)
            self.assertGreater(payload["peak_spring_scale"], 1.0)
            self.assertTrue(html_out.is_file())
            self.assertIn("window.__seekToFrame", html_out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
