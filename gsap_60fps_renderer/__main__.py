"""Module entrypoint for `python -m gsap_60fps_renderer`."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
