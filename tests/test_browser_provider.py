"""Offline unit tests for PlaywrightFrameProvider, png_bytes_to_rgba, and example CLI."""

import builtins
import importlib
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gsap_60fps_renderer import (
    FramePipeConfig,
    FramePipeRenderer,
    PlaywrightFrameProvider,
    RenderSpec,
    png_bytes_to_rgba,
)


class _FakePage:
    def __init__(
        self,
        *,
        has_seek: bool = True,
        png_payload: bytes = b"FAKE_PNG_BYTES",
        fail_on_frame: int | None = None,
    ) -> None:
        self.has_seek = has_seek
        self.png_payload = png_payload
        self.fail_on_frame = fail_on_frame
        self.goto_calls: list[tuple[str, str]] = []
        self.evaluate_calls: list[tuple[str, object]] = []
        self.screenshot_calls: list[dict[str, object]] = []
        self.closed = False

    def goto(self, url: str, wait_until: str = "load") -> None:
        self.goto_calls.append((url, wait_until))

    def evaluate(self, expression: str, arg: object = None) -> object:
        self.evaluate_calls.append((expression, arg))
        if "__seekToFrame" in expression and "typeof" in expression:
            return self.has_seek
        if isinstance(arg, list) and self.fail_on_frame is not None and arg[0] == self.fail_on_frame:
            raise RuntimeError("Injected frame evaluation error")
        return {"ok": True}

    def screenshot(self, *, type: str = "png", omit_background: bool = False) -> bytes:
        self.screenshot_calls.append({"type": type, "omit_background": omit_background})
        return self.png_payload

    def close(self) -> None:
        self.closed = True


class _FakeContext:
    def __init__(self, page: _FakePage, viewport: dict[str, int], device_scale_factor: int) -> None:
        self.page = page
        self.viewport = viewport
        self.device_scale_factor = device_scale_factor
        self.closed = False

    def new_page(self) -> _FakePage:
        return self.page

    def close(self) -> None:
        self.closed = True


class _FakeBrowser:
    def __init__(self, page: _FakePage) -> None:
        self.page = page
        self.contexts: list[_FakeContext] = []
        self.closed = False

    def new_context(
        self,
        *,
        viewport: dict[str, int],
        device_scale_factor: int = 1,
    ) -> _FakeContext:
        ctx = _FakeContext(self.page, viewport=viewport, device_scale_factor=device_scale_factor)
        self.contexts.append(ctx)
        return ctx

    def close(self) -> None:
        self.closed = True


class _FakeChromium:
    def __init__(self, browser: _FakeBrowser) -> None:
        self.browser = browser
        self.launch_calls: list[dict[str, object]] = []
        self.cdp_calls: list[object] = []

    def launch(self, **kwargs: object) -> _FakeBrowser:
        self.launch_calls.append(dict(kwargs))
        return self.browser

    def connect_over_cdp(self, *args: object, **kwargs: object) -> None:  # pragma: no cover
        self.cdp_calls.append((args, kwargs))
        raise AssertionError("Must NEVER connect over Chrome CDP ports")


class _FakePlaywrightRuntime:
    def __init__(self, chromium: _FakeChromium) -> None:
        self.chromium = chromium
        self.stopped = False

    def stop(self) -> None:
        self.stopped = True


class _FakePlaywrightCM:
    def __init__(self, runtime: _FakePlaywrightRuntime) -> None:
        self.runtime = runtime
        self.started = False

    def start(self) -> _FakePlaywrightRuntime:
        self.started = True
        return self.runtime


class BrowserProviderTests(unittest.TestCase):
    def _make_html(self, tmpdir: str) -> Path:
        html_path = Path(tmpdir) / "stage.html"
        html_path.write_text("<!doctype html><html><body></body></html>", encoding="utf-8")
        return html_path

    def test_core_import_is_lazy_and_stdlib_only(self) -> None:
        """Importing the package must not force playwright or PIL imports."""
        saved = {k: sys.modules.pop(k) for k in list(sys.modules) if k.startswith(("playwright", "PIL"))}
        try:
            import gsap_60fps_renderer.browser as browser_mod

            importlib.reload(browser_mod)
            self.assertFalse(any(k.startswith("playwright") for k in sys.modules))
            self.assertFalse(any(k.startswith("PIL") for k in sys.modules))
        finally:
            sys.modules.update(saved)

    def test_provider_steps_frames_and_pipes_exact_rgba_into_renderer(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            html_path = self._make_html(tmpdir)
            spec = RenderSpec(width=8, height=4, fps=10, duration_sec=0.3, transparent=True)
            page = _FakePage(has_seek=True, png_payload=b"\x89PNG\r\n\x1a\nFAKE")
            browser = _FakeBrowser(page)
            chromium = _FakeChromium(browser)
            runtime = _FakePlaywrightRuntime(chromium)
            cm = _FakePlaywrightCM(runtime)

            decoder_calls: list[tuple[bytes, int, int]] = []

            def fake_decoder(png_bytes: bytes, w: int, h: int) -> bytes:
                decoder_calls.append((png_bytes, w, h))
                return bytes([len(decoder_calls) % 255]) * (w * h * 4)

            captured_frames: list[bytes] = []
            renderer = FramePipeRenderer(spec, FramePipeConfig(output_path="out.mov", codec="prores_4444"))

            with PlaywrightFrameProvider(
                html_path=html_path,
                spec=spec,
                wait_until="networkidle",
                headless=True,
                decoder=fake_decoder,
                playwright_factory=lambda: cm,
            ) as provider:
                report = renderer.render(frame_provider=provider, sink=captured_frames.append)

            self.assertTrue(cm.started)
            self.assertEqual(chromium.launch_calls, [{"headless": True}])
            self.assertEqual(chromium.cdp_calls, [])
            self.assertEqual(len(browser.contexts), 1)
            self.assertEqual(browser.contexts[0].viewport, {"width": 8, "height": 4})
            self.assertEqual(browser.contexts[0].device_scale_factor, 1)
            self.assertEqual(page.goto_calls, [(html_path.resolve().as_uri(), "networkidle")])

            self.assertEqual(report.frames_processed, 3)
            self.assertEqual(report.expected_frame_bytes, 8 * 4 * 4)
            self.assertEqual(report.total_bytes_streamed, 3 * 8 * 4 * 4)
            self.assertEqual(len(captured_frames), 3)
            self.assertEqual(
                page.evaluate_calls[1:],
                [
                    ("([i, fps]) => window.__seekToFrame(i, fps)", [0, 10]),
                    ("([i, fps]) => window.__seekToFrame(i, fps)", [1, 10]),
                    ("([i, fps]) => window.__seekToFrame(i, fps)", [2, 10]),
                ],
            )
            self.assertTrue(all(c == {"type": "png", "omit_background": True} for c in page.screenshot_calls))
            self.assertTrue(page.closed and browser.contexts[0].closed and browser.closed and runtime.stopped)

    def test_provider_raises_when_seek_hook_missing_and_cleans_up(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            html_path = self._make_html(tmpdir)
            spec = RenderSpec(width=8, height=4, fps=10, duration_sec=0.1)
            page = _FakePage(has_seek=False)
            browser = _FakeBrowser(page)
            chromium = _FakeChromium(browser)
            runtime = _FakePlaywrightRuntime(chromium)
            cm = _FakePlaywrightCM(runtime)

            with self.assertRaisesRegex(RuntimeError, "__seekToFrame"):
                with PlaywrightFrameProvider(
                    html_path=html_path,
                    spec=spec,
                    playwright_factory=lambda: cm,
                ):
                    pass

            self.assertTrue(page.closed and browser.closed and runtime.stopped)

    def test_provider_raises_on_missing_file_or_unentered_call(self) -> None:
        spec = RenderSpec(width=8, height=4, fps=10, duration_sec=0.1)
        provider = PlaywrightFrameProvider(html_path="does_not_exist_stage.html", spec=spec)
        with self.assertRaises(RuntimeError):
            provider(0, 0.0)
        with self.assertRaises(FileNotFoundError):
            with provider:
                pass

    def test_png_bytes_to_rgba_validation_and_missing_pillow_error(self) -> None:
        with self.assertRaises(ValueError):
            png_bytes_to_rgba(b"", 4, 4)
        with self.assertRaises(ValueError):
            png_bytes_to_rgba(b"abc", 0, 4)

        real_import = builtins.__import__

        def block_pil(name: str, *args: object, **kwargs: object) -> object:
            if name == "PIL" or name.startswith("PIL."):
                raise ImportError("No module named 'PIL'")
            return real_import(name, *args, **kwargs)

        with mock.patch.object(builtins, "__import__", side_effect=block_pil):
            with self.assertRaisesRegex(RuntimeError, "Pillow is required"):
                png_bytes_to_rgba(b"\x89PNG\r\n\x1a\n", 2, 2)

    def test_png_bytes_to_rgba_decodes_real_minimal_png_if_pillow_available(self) -> None:
        if importlib.util.find_spec("PIL") is None:
            self.skipTest("Pillow not installed in this pure-stdlib interpreter")

        import io
        from PIL import Image  # type: ignore[import-not-found]

        img = Image.new("RGBA", (2, 2), (16, 185, 129, 255))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        raw = png_bytes_to_rgba(buf.getvalue(), 2, 2)
        self.assertEqual(len(raw), 16)
        self.assertEqual(raw[:4], bytes([16, 185, 129, 255]))

        with self.assertRaisesRegex(ValueError, "do not match expected"):
            png_bytes_to_rgba(buf.getvalue(), 4, 4)

    def test_example_cli_parser_defaults(self) -> None:
        example_path = Path(__file__).resolve().parent.parent / "examples" / "render_lower_third_mp4.py"
        spec = importlib.util.spec_from_file_location("render_lower_third_mp4", example_path)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        args = mod.build_parser().parse_args(
            ["--output", "demo.mp4", "--duration", "3.0", "--fps", "60", "--codec", "libx264"]
        )
        self.assertEqual(args.width, 1920)
        self.assertEqual(args.height, 1080)
        self.assertEqual(args.fps, 60)
        self.assertEqual(args.duration, 3.0)
        self.assertEqual(args.codec, "libx264")
        self.assertEqual(args.output, "demo.mp4")

    def test_provider_passes_channel_and_falls_back_on_missing_bundled_browser(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            html_path = self._make_html(tmpdir)
            spec = RenderSpec(width=8, height=4, fps=10, duration_sec=0.1)
            page = _FakePage(has_seek=True)
            browser = _FakeBrowser(page)
            chromium = _FakeChromium(browser)
            runtime = _FakePlaywrightRuntime(chromium)
            cm = _FakePlaywrightCM(runtime)

            with PlaywrightFrameProvider(
                html_path=html_path,
                spec=spec,
                channel="chrome",
                playwright_factory=lambda: cm,
            ):
                pass
            self.assertEqual(chromium.launch_calls, [{"headless": True, "channel": "chrome"}])

            class _FallbackChromium(_FakeChromium):
                def launch(self, **kwargs: object) -> _FakeBrowser:
                    self.launch_calls.append(dict(kwargs))
                    if "executable_path" not in kwargs:
                        raise RuntimeError("BrowserType.launch: Executable doesn't exist at /missing")
                    return self.browser

            fb_chromium = _FallbackChromium(browser)
            fb_cm = _FakePlaywrightCM(_FakePlaywrightRuntime(fb_chromium))
            with mock.patch(
                "gsap_60fps_renderer.browser._discover_installed_playwright_chromium",
                return_value=Path("/opt/ms-playwright/chromium-1243/chrome"),
            ):
                with PlaywrightFrameProvider(
                    html_path=html_path,
                    spec=spec,
                    playwright_factory=lambda: fb_cm,
                ):
                    pass

            self.assertEqual(len(fb_chromium.launch_calls), 2)
            self.assertNotIn("executable_path", fb_chromium.launch_calls[0])
            self.assertIn("executable_path", fb_chromium.launch_calls[1])


if __name__ == "__main__":
    unittest.main()
