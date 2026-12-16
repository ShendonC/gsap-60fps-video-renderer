"""Optional headless Chromium frame capture driver built on Playwright.

Core library modules remain 100% Python stdlib-only. Both `playwright` and
`Pillow` are imported lazily when `PlaywrightFrameProvider` or
`png_bytes_to_rgba` is invoked at runtime.
"""

import os
from io import BytesIO
from pathlib import Path
from typing import Any, Callable, Optional, Sequence, Union

from .timeline import RenderSpec

PngDecoder = Callable[[bytes, int, int], bytes]


def _discover_installed_playwright_chromium() -> Optional[Path]:
    """Locate an already-installed Playwright Chromium binary if the pinned revision is absent."""
    roots: list[Path] = []
    env_dir = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if env_dir and env_dir != "0":
        roots.append(Path(env_dir))
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        roots.append(Path(local_app) / "ms-playwright")
    roots.append(Path.home() / ".cache" / "ms-playwright")

    candidates: list[Path] = []
    patterns = (
        "chromium_headless_shell-*/chrome-headless-shell-win64/chrome-headless-shell.exe",
        "chromium-*/chrome-win64/chrome.exe",
        "chromium_headless_shell-*/chrome-linux/headless_shell",
        "chromium-*/chrome-linux/chrome",
    )
    for root in roots:
        if not root.is_dir():
            continue
        for pat in patterns:
            for found in root.glob(pat):
                if found.is_file():
                    candidates.append(found)
    if not candidates:
        return None
    # Prefer the newest revision directory lexicographically (e.g. chromium-1243 > chromium-1223)
    candidates.sort(key=lambda p: p.as_posix(), reverse=True)
    return candidates[0]


def png_bytes_to_rgba(
    png_bytes: bytes,
    expected_width: int,
    expected_height: int,
) -> bytes:
    """Decode PNG bytes into exact `expected_width * expected_height * 4` raw RGBA bytes."""
    if expected_width <= 0 or expected_height <= 0:
        raise ValueError(
            f"Expected positive dimensions, got {expected_width}x{expected_height}"
        )
    if not png_bytes:
        raise ValueError("png_bytes must be non-empty")

    try:
        from PIL import Image  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "Pillow is required to decode PNG screenshots to raw RGBA bytes. "
            "Install optional browser dependencies: "
            "pip install 'gsap-60fps-video-renderer[browser]'"
        ) from exc

    with Image.open(BytesIO(png_bytes)) as img:
        if img.size != (expected_width, expected_height):
            raise ValueError(
                f"Decoded PNG dimensions {img.size[0]}x{img.size[1]} do not match "
                f"expected {expected_width}x{expected_height}"
            )
        rgba_img = img.convert("RGBA")
        raw = rgba_img.tobytes()

    expected_bytes = expected_width * expected_height * 4
    if len(raw) != expected_bytes:
        raise ValueError(
            f"Decoded RGBA byte length mismatch: expected {expected_bytes}, got {len(raw)}"
        )
    return raw


class PlaywrightFrameProvider:
    """Context-managed isolated headless Chromium provider for deterministic frame stepping.

    Launches a fresh, isolated Chromium instance via `playwright.sync_api`
    (never attaching to existing Chrome CDP debug ports) and steps virtual time
    via `window.__seekToFrame(frameIndex, fps)` before capturing raw RGBA frames.
    """

    def __init__(
        self,
        html_path: Union[str, Path],
        spec: RenderSpec,
        wait_until: str = "networkidle",
        headless: bool = True,
        *,
        executable_path: Optional[Union[str, Path]] = None,
        channel: Optional[str] = None,
        decoder: Optional[PngDecoder] = None,
        playwright_factory: Optional[Callable[[], Any]] = None,
        launch_args: Optional[Sequence[str]] = None,
    ) -> None:
        spec.validate()
        self.html_path = Path(html_path)
        self.spec = spec
        self.wait_until = wait_until
        self.headless = headless
        self.executable_path = Path(executable_path) if executable_path is not None else None
        self.channel = channel
        self._decoder: PngDecoder = decoder if decoder is not None else png_bytes_to_rgba
        self._playwright_factory = playwright_factory
        self._launch_args = list(launch_args) if launch_args is not None else []

        self._pw_cm: Any = None
        self._pw: Any = None
        self._browser: Any = None
        self._context: Any = None
        self._page: Any = None

    def _launch_browser(self, chromium: Any) -> Any:
        launch_kwargs: dict[str, Any] = {"headless": self.headless}
        if self._launch_args:
            launch_kwargs["args"] = list(self._launch_args)
        if self.executable_path is not None:
            launch_kwargs["executable_path"] = str(self.executable_path)
        elif self.channel is not None:
            launch_kwargs["channel"] = self.channel

        try:
            return chromium.launch(**launch_kwargs)
        except Exception as exc:
            if (
                self.executable_path is None
                and self.channel is None
                and "Executable doesn't exist" in str(exc)
            ):
                fallback_bin = _discover_installed_playwright_chromium()
                if fallback_bin is not None:
                    retry_kwargs = dict(launch_kwargs)
                    retry_kwargs["executable_path"] = str(fallback_bin)
                    return chromium.launch(**retry_kwargs)
            raise

    def __enter__(self) -> "PlaywrightFrameProvider":
        resolved = self.html_path.resolve()
        if not resolved.is_file():
            raise FileNotFoundError(f"HTML stage file not found: {resolved}")

        factory = self._playwright_factory
        if factory is None:
            try:
                from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]
            except ImportError as exc:
                raise RuntimeError(
                    "Playwright is required to launch headless Chromium. "
                    "Install optional browser dependencies: "
                    "pip install 'gsap-60fps-video-renderer[browser]' && playwright install chromium"
                ) from exc
            factory = sync_playwright

        try:
            self._pw_cm = factory()
            self._pw = self._pw_cm.start()
            self._browser = self._launch_browser(self._pw.chromium)
            self._context = self._browser.new_context(
                viewport={"width": self.spec.width, "height": self.spec.height},
                device_scale_factor=1,
            )
            self._page = self._context.new_page()
            self._page.goto(resolved.as_uri(), wait_until=self.wait_until)

            has_seek = self._page.evaluate(
                '() => typeof window.__seekToFrame === "function"'
            )
            if not has_seek:
                raise RuntimeError(
                    f"HTML stage {resolved} does not expose window.__seekToFrame(frameIndex, fps)."
                )
        except Exception:
            self.close()
            raise

        return self

    def __call__(self, frame_idx: int, t_sec: float) -> bytes:
        del t_sec  # Virtual time is derived deterministically from (frame_idx, spec.fps).
        if self._page is None:
            raise RuntimeError(
                "PlaywrightFrameProvider must be entered as a context manager before capturing frames."
            )
        self._page.evaluate(
            "([i, fps]) => window.__seekToFrame(i, fps)",
            [frame_idx, self.spec.fps],
        )
        png_bytes = self._page.screenshot(
            type="png",
            omit_background=self.spec.transparent,
        )
        return self._decoder(png_bytes, self.spec.width, self.spec.height)

    def close(self) -> None:
        """Close page, context, browser, and Playwright runtime safely."""
        page, self._page = self._page, None
        context, self._context = self._context, None
        browser, self._browser = self._browser, None
        pw, self._pw = self._pw, None
        self._pw_cm = None

        for resource, method in (
            (page, "close"),
            (context, "close"),
            (browser, "close"),
            (pw, "stop"),
        ):
            if resource is not None:
                try:
                    getattr(resource, method)()
                except Exception:
                    pass

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()
