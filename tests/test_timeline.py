"""Unit tests for deterministic 60fps cue timeline evaluation."""

import unittest

from gsap_60fps_renderer.timeline import KeyframeCue, RenderSpec, default_demo_cues, evaluate_timeline


class TestTimeline(unittest.TestCase):
    def test_exact_frame_count_and_cue_transitions(self) -> None:
        cues = default_demo_cues()
        states = evaluate_timeline(cues, duration_sec=3.0, fps=60, pop_frames=6)
        self.assertEqual(len(states), 180)

        self.assertEqual(states[0].active_cue_id, "HOOK_KPI_CARD")
        self.assertLess(states[0].scale, 1.0)
        self.assertGreater(states[4].scale, 1.0)
        self.assertEqual(states[6].scale, 1.0)
        self.assertEqual(states[6].opacity, 1.0)

        # Smooth fade-out tail on final exit frames before 1.5s handoff
        self.assertLess(states[89].opacity, 1.0)

        # Frame 90 (1.50s) transitions cleanly to cue 2
        self.assertEqual(states[90].active_cue_id, "BENCHMARK_CALLOUT")
        self.assertEqual(states[96].scale, 1.0)

    def test_gap_frames_emit_none_cue(self) -> None:
        cues = [KeyframeCue(cue_id="LATE_CUE", start_sec=1.0, end_sec=2.0, headline="HELLO")]
        states = evaluate_timeline(cues, duration_sec=2.0, fps=30)
        self.assertEqual(len(states), 60)
        self.assertEqual(states[0].active_cue_id, "NONE")
        self.assertEqual(states[0].opacity, 0.0)
        self.assertEqual(states[30].active_cue_id, "LATE_CUE")

    def test_validation_rejects_invalid_spec_and_cues(self) -> None:
        with self.assertRaises(ValueError):
            RenderSpec(width=1921, height=1080).validate()
        with self.assertRaises(ValueError):
            KeyframeCue(cue_id="BAD", start_sec=2.0, end_sec=1.0, headline="X").validate()


if __name__ == "__main__":
    unittest.main()
