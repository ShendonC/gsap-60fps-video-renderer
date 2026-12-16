"""Unit tests for cubic-bezier solver, easing curves, and spring pop-in physics."""

import unittest

from gsap_60fps_renderer.physics import (
    MOTION_PRESETS,
    CubicBezier,
    ease_in_out_cubic,
    ease_out_cubic,
    solve_cubic_bezier,
    spring_pop_in,
)


class TestMotionPhysics(unittest.TestCase):
    def test_cubic_bezier_endpoints_and_spring_overshoot(self) -> None:
        self.assertEqual(solve_cubic_bezier(0.22, 1.35, 0.36, 1.0, 0.0), 0.0)
        self.assertEqual(solve_cubic_bezier(0.22, 1.35, 0.36, 1.0, 1.0), 1.0)
        self.assertGreater(solve_cubic_bezier(0.22, 1.35, 0.36, 1.0, 0.65), 1.0)

    def test_cubic_bezier_rejects_invalid_x_control_points(self) -> None:
        with self.assertRaises(ValueError):
            solve_cubic_bezier(-0.1, 0.5, 0.5, 1.0, 0.5)
        with self.assertRaises(ValueError):
            solve_cubic_bezier(0.2, 0.5, 1.2, 1.0, 0.5)

    def test_spring_pop_in_progression(self) -> None:
        op0, sc0, ty0 = spring_pop_in(0, pop_frames=6)
        self.assertEqual((op0, sc0, ty0), (0.0, 0.86, 24.0))

        _, sc4, _ = spring_pop_in(4, pop_frames=6)
        self.assertGreater(sc4, 1.0)

        op6, sc6, ty6 = spring_pop_in(6, pop_frames=6)
        self.assertEqual((op6, sc6, ty6), (1.0, 1.0, 0.0))

    def test_ease_helpers_and_presets(self) -> None:
        self.assertEqual(ease_out_cubic(-1.0), 0.0)
        self.assertEqual(ease_out_cubic(2.0), 1.0)
        self.assertAlmostEqual(ease_out_cubic(0.5), 0.875, places=3)
        self.assertEqual(ease_in_out_cubic(0.5), 0.5)
        self.assertEqual(CubicBezier(0.16, 1.0, 0.3, 1.0).to_css(), "cubic-bezier(0.16, 1, 0.3, 1)")
        self.assertIn("spring_pop", MOTION_PRESETS)


if __name__ == "__main__":
    unittest.main()
