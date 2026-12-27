import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shorts_generator.local import discover, visual_evidence  # noqa: E402


def jpeg_for(image):
    ok, encoded = cv2.imencode(".jpg", image)
    if not ok:
        raise AssertionError("Synthetic JPEG encoding failed")
    return encoded.tobytes()


class SamplingTests(unittest.TestCase):
    def test_context_samples_are_bounded_and_chronological(self):
        samples = visual_evidence.plan_context_samples(100, 10, 20, interval_s=2)
        self.assertEqual([sample["timestamp_s"] for sample in samples], [10, 12, 14, 16, 18])
        with self.assertRaises(ValueError):
            visual_evidence.plan_context_samples(1000, 0, 601, interval_s=1)
        with self.assertRaises(ValueError):
            visual_evidence.plan_context_samples(100, 0, 20, interval_s=0.1)

    def test_short_event_window_is_clamped_and_includes_anchor(self):
        samples = visual_evidence.plan_event_samples(
            5, 0.1, before_s=2, after_s=2, fps=8
        )
        times = [sample["timestamp_s"] for sample in samples]
        self.assertEqual(times[0], 0)
        self.assertIn(0.1, times)
        self.assertLess(times[-1], 2.1)
        self.assertTrue(all(0 <= timestamp < 5 for timestamp in times))
        full_rate = visual_evidence.plan_event_samples(
            12, 5.04, before_s=4.97, after_s=5.03, fps=12
        )
        self.assertEqual(len(full_rate), 120)
        self.assertIn(5.04, [sample["timestamp_s"] for sample in full_rate])

    def test_exact_timestamp_and_frame_count_limits(self):
        self.assertEqual(
            visual_evidence.plan_exact_sample(12, 3.125)[0]["timestamp_s"], 3.125
        )
        with self.assertRaises(ValueError):
            visual_evidence.plan_exact_sample(12, 12)
        with self.assertRaises(ValueError):
            visual_evidence.plan_context_samples(100, 0, 20, interval_s=0.25)

    def test_crop_coordinates_are_validated(self):
        self.assertEqual(
            visual_evidence.validate_crop((0.1, 0.2, 0.5, 0.5)),
            [0.1, 0.2, 0.5, 0.5],
        )
        for crop in ((-0.1, 0, 0.5, 0.5), (0.8, 0, 0.3, 0.5),
                     (0, 0, 0, 0.5), (0, 0, float("nan"), 0.5)):
            with self.subTest(crop=crop), self.assertRaises(ValueError):
                visual_evidence.validate_crop(crop)

    def test_grab_frames_supports_exact_times_with_a_byte_cap(self):
        image = jpeg_for(np.zeros((12, 16, 3), dtype=np.uint8))
        with patch.object(
            discover.subprocess,
            "run",
            side_effect=[
                SimpleNamespace(stdout="10"),
                SimpleNamespace(stdout=image),
            ],
        ) as run:
            frames = discover.grab_frames(
                "synthetic.mp4",
                timestamps=[1.25],
                width=640,
                max_height=360,
                max_frame_bytes=131072,
            )
        self.assertEqual(frames, [image])
        command = run.call_args_list[1].args[0]
        self.assertEqual(command[command.index("-ss") + 1], "1.250000")
        self.assertIn("-fs", command)
        self.assertIn("scale=640:360:force_original_aspect_ratio=decrease", command)

    def test_grab_frames_rejects_out_of_range_time_before_ffmpeg(self):
        with patch.object(discover.subprocess, "run") as run:
            with self.assertRaises(ValueError):
                discover.grab_frames(
                    "synthetic.mp4", timestamps=[10], source_duration=10
                )
        run.assert_not_called()


class AudioAndRecordTests(unittest.TestCase):
    def test_existing_srt_and_word_json_are_read_without_transcription(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            srt = Path(temp_dir) / "existing.srt"
            srt.write_text(
                "1\n00:00:01,000 --> 00:00:02,000\nsynthetic phrase\n",
                encoding="utf-8",
            )
            segments, words = visual_evidence.load_transcript(srt)
            self.assertEqual(segments[0]["text"], "synthetic phrase")
            self.assertEqual(words, [])

            word_json = Path(temp_dir) / "words.json"
            word_json.write_text(
                json.dumps([{"start": 1.1, "end": 1.3, "word": "synthetic", "prob": 0.9}]),
                encoding="utf-8",
            )
            segments, words = visual_evidence.load_transcript(word_json)
            self.assertEqual(segments, [])
            self.assertEqual(words[0]["word"], "synthetic")

    def test_audio_alignment_keeps_transcript_and_loudness_uncertainty(self):
        audio = visual_evidence.align_audio_evidence(
            1,
            3,
            segments=[
                {"start": 0.5, "end": 1.5, "text": "overlaps start"},
                {"start": 3, "end": 4, "text": "outside"},
            ],
            words=[
                {"start": 1.2, "end": 1.4, "word": "wait", "prob": 0.9},
                {"start": 3.1, "end": 3.2, "word": "later"},
            ],
            loudness_samples=[
                {"source_time_s": 1, "short_term_lufs": -30.0},
                {"source_time_s": 2, "short_term_lufs": -20.0},
                {"source_time_s": 3, "short_term_lufs": -10.0},
            ],
            candidate_reaction_timestamps=[1.5, 3.0],
        )
        measured = audio["measured"]
        interpretation = audio["interpretation"]
        self.assertEqual([item["text"] for item in measured["transcript_segments"]],
                         ["overlaps start"])
        self.assertEqual([item["word"] for item in measured["word_timestamps"]], ["wait"])
        self.assertEqual(measured["highest_short_term_lufs"], -20.0)
        self.assertEqual(measured["relative_loudness_above_median_db"], 5.0)
        self.assertIsNone(measured["waveform_true_peak_dbfs"])
        self.assertEqual(
            [item["timestamp_s"] for item in interpretation["candidate_reaction_timestamps"]],
            [1.5],
        )
        self.assertIn("not evidence of silence", measured["uncertainty"]["speech"])
        self.assertIn("not analyzed", measured["uncertainty"]["non_speech"])
        self.assertNotIn("candidate_reaction_timestamps", measured)

    def test_event_record_separates_measured_data_from_interpretation(self):
        record = visual_evidence.make_event_observation(
            "event-01", 1, 5, 3, frame_ids=["F0001"]
        )
        self.assertTrue(visual_evidence.validate_event_record(record))
        self.assertEqual(record["measured"]["visual_frame_ids"], ["F0001"])
        self.assertEqual(record["interpretation"]["gameplay_event"], "")
        self.assertIsNone(record["interpretation"]["confidence"])
        self.assertEqual(record["interpretation"]["candidate_reaction_timestamps"], [])
        record["measured"]["gameplay_event"] = "machine-generated meaning"
        with self.assertRaises(ValueError):
            visual_evidence.validate_event_record(record)

    def test_vod_scan_audio_reader_only_parses_existing_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "chunk-0002.json"
            path.write_text(json.dumps({
                "loud": [-70.0, -25.0],
                "records": [{"start": 1201.0, "end": 1202.0, "text": "synthetic"}],
            }), encoding="utf-8")
            segments, words, levels = visual_evidence.load_vod_scan_audio([path])
        self.assertEqual(segments[0]["start"], 1201.0)
        self.assertEqual(levels[0]["source_time_s"], 1200)
        self.assertTrue(levels[0]["may_be_placeholder"])
        self.assertEqual(levels[1]["source_time_s"], 1201)
        self.assertEqual(words, [])


class ReferenceAndPackageTests(unittest.TestCase):
    def test_reference_analysis_reports_heuristics_and_approximate_shots(self):
        black = np.zeros((90, 160, 3), dtype=np.uint8)
        white = np.full((90, 160, 3), 255, dtype=np.uint8)
        report = visual_evidence.analyze_reference_samples(
            [
                {"timestamp_s": 0, "image": black},
                {"timestamp_s": 1, "image": white},
                {"timestamp_s": 2, "image": white},
            ],
            0,
            3,
        )
        self.assertTrue(report["scene_detection_is_heuristic"])
        self.assertEqual(len(report["scene_change_candidates"]), 1)
        self.assertEqual(
            [shot["duration_s"] for shot in report["approximate_shots"]],
            [1, 2],
        )
        self.assertEqual(report["estimated_cuts_per_minute"], 20.0)
        self.assertEqual(len(report["dominant_and_accent_colors"]), 2)
        self.assertEqual(report["signature_technique_candidates"], [])

    def test_package_is_synthetic_safe_and_preserves_source(self):
        source = b"synthetic source placeholder"
        image = jpeg_for(np.full((90, 160, 3), 50, dtype=np.uint8))
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            source_path = Path(temp_dir) / "synthetic.mp4"
            source_path.write_bytes(source)
            metadata = {
                "duration_s": 5.0,
                "width": 160,
                "height": 90,
                "audio_stream_count": 1,
            }
            def fake_grab(source, **kwargs):
                self.assertTrue(Path(source).is_file())
                return [image] * len(kwargs["timestamps"])

            with patch.object(visual_evidence, "ROOT", root), \
                 patch.object(visual_evidence, "probe_source", return_value=metadata), \
                 patch.object(
                     visual_evidence,
                     "grab_frames",
                     side_effect=fake_grab,
                 ) as grab, \
                 patch.object(
                     visual_evidence,
                     "frame_observation",
                     return_value={"mean_luma": 50, "laplacian_variance": 0, "status": "ADVISORY"},
                 ):
                output = visual_evidence.create_evidence_package(
                    source_path,
                    "synthetic-v74",
                    context_intervals=[(0, 2)],
                    event_timestamps=[1],
                    exact_timestamps=[4],
                    reference_interval=(0, 2),
                    context_step_s=1,
                    event_before_s=0.5,
                    event_after_s=0.5,
                    event_fps=2,
                    reference_step_s=1,
                    crop=(0.25, 0.25, 0.5, 0.5),
                )
            package = json.loads((output / "evidence.json").read_text(encoding="utf-8"))
            self.assertTrue((output / "contact-sheet.jpg").is_file())
            self.assertGreater(len(package["frames"]), 0)
            self.assertEqual(package["frames"][0]["crop_normalized"], [0.25, 0.25, 0.5, 0.5])
            self.assertEqual(package["events"][0]["interpretation"]["payoff"], "")
            self.assertIn("reference_analysis", package)
            self.assertEqual(source_path.read_bytes(), source)
            self.assertLessEqual(len(package["frames"]), visual_evidence.MAX_TOTAL_FRAMES)
            self.assertIn("timestamps", grab.call_args.kwargs)

    def test_existing_package_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            output = root / "work" / "runs" / "keep" / "evidence-v74"
            output.mkdir(parents=True)
            sentinel = output / "sentinel.txt"
            sentinel.write_text("unchanged", encoding="utf-8")
            source = Path(temp_dir) / "synthetic.mp4"
            source.write_bytes(b"synthetic")
            with patch.object(visual_evidence, "ROOT", root), \
                 patch.object(visual_evidence, "probe_source") as probe, \
                 patch.object(visual_evidence, "grab_frames") as grab:
                with self.assertRaises(FileExistsError):
                    visual_evidence.create_evidence_package(
                        source, "keep", context_intervals=[(0, 1)]
                    )
            probe.assert_not_called()
            grab.assert_not_called()
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "unchanged")

    def test_invalid_crop_never_reaches_frame_extractor(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            source = Path(temp_dir) / "synthetic.mp4"
            source.write_bytes(b"synthetic")
            with patch.object(visual_evidence, "ROOT", root), \
                 patch.object(visual_evidence, "probe_source", return_value={
                     "duration_s": 5.0, "width": 160, "height": 90, "audio_stream_count": 0,
                 }), \
                 patch.object(visual_evidence, "grab_frames") as grab:
                with self.assertRaises(ValueError):
                    visual_evidence.create_evidence_package(
                        source, "bad-crop", context_intervals=[(0, 1)],
                        crop=(0.9, 0, 0.2, 1),
                    )
            grab.assert_not_called()

    def test_package_output_limit_fails_without_publishing_partial_package(self):
        image = jpeg_for(np.zeros((90, 160, 3), dtype=np.uint8))
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            source = Path(temp_dir) / "synthetic.mp4"
            source.write_bytes(b"synthetic")
            metadata = {
                "duration_s": 5.0,
                "width": 160,
                "height": 90,
                "audio_stream_count": 0,
            }
            def fake_grab(source, **kwargs):
                self.assertTrue(Path(source).is_file())
                return [image] * len(kwargs["timestamps"])

            with patch.object(visual_evidence, "ROOT", root), \
                 patch.object(visual_evidence, "probe_source", return_value=metadata), \
                 patch.object(
                     visual_evidence,
                     "grab_frames",
                     side_effect=fake_grab,
                 ), \
                 patch.object(
                     visual_evidence,
                     "frame_observation",
                     return_value={"mean_luma": 0, "laplacian_variance": 0, "status": "ADVISORY"},
                 ), \
                 patch.object(visual_evidence, "MAX_PACKAGE_BYTES", 1):
                with self.assertRaises(RuntimeError):
                    visual_evidence.create_evidence_package(
                        source, "size-limit", context_intervals=[(0, 1)]
                    )
            self.assertFalse((root / "work" / "runs" / "size-limit" / "evidence-v74").exists())


if __name__ == "__main__":
    unittest.main()
