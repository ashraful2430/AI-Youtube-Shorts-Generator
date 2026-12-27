"""Research-only visual/audio evidence packages from already-local media.

This module extracts bounded still frames and reads existing transcript or
VOD-scan JSON. It does not download media, transcribe audio, render video, or
infer gameplay semantics.
"""
import argparse
import json
import math
import os
import re
import statistics
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from .discover import frame_observation, grab_frames
from .transcriber import _load_srt_cache

ROOT = Path(os.getenv("CLIP_ROOT", r"D:\GTA-VI-Clipping")).resolve()
SCHEMA_VERSION = "v74-evidence-1"
MAX_SOURCE_DURATION_S = 7 * 24 * 60 * 60
MAX_SOURCE_PIXELS = 3840 * 2160
MAX_CONTEXT_DURATION_S = 600.0
MAX_CONTEXT_INTERVALS = 8
MAX_CONTEXT_FRAMES = 120
MAX_EVENT_WINDOW_S = 10.0
MAX_EVENT_WINDOWS = 4
MAX_EXACT_FRAMES = 8
MAX_TOTAL_FRAMES = 120
MAX_FRAME_WIDTH = 640
MAX_FRAME_HEIGHT = 360
MAX_FRAME_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = 24 * 1024 * 1024
MAX_TRANSCRIPT_ITEMS = 2000
MAX_ALIGNED_TRANSCRIPT_ITEMS = 500
MAX_CANDIDATE_REACTIONS = 256
MAX_ANALYSIS_FILE_BYTES = 8 * 1024 * 1024
MAX_AUDIO_ANALYSIS_FILES = 12
MAX_AUDIO_ANALYSIS_TOTAL_BYTES = 16 * 1024 * 1024
MAX_AUDIO_SAMPLES = 7200
SCENE_CHANGE_THRESHOLD = 55.0

INTERPRETATION_FIELDS = (
    "context_before",
    "setup",
    "trigger_or_action",
    "gameplay_event",
    "streamer_reaction",
    "escalation",
    "payoff",
    "important_visual_objects",
    "relevant_dialogue",
    "intentional_pauses",
    "candidate_comedic_or_emotional_opportunity",
    "candidate_reaction_timestamps",
    "confidence",
    "uncertainty",
    "missing_evidence",
)


def _finite_number(value, name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a finite number")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must be a finite number")
    return result


def _validate_duration(duration_s: float) -> float:
    duration = _finite_number(duration_s, "duration")
    if duration <= 0 or duration > MAX_SOURCE_DURATION_S:
        raise ValueError("Source duration is outside the supported bounds")
    return duration


def validate_crop(crop: Optional[Sequence[float]]) -> Optional[List[float]]:
    if crop is None:
        return None
    try:
        if len(crop) != 4:
            raise ValueError("Crop must be normalized x, y, width, height")
    except TypeError as exc:
        raise ValueError("Crop must be normalized x, y, width, height") from exc
    x, y, width, height = (_finite_number(value, "crop coordinate") for value in crop)
    if x < 0 or y < 0 or width <= 0 or height <= 0 or x + width > 1 or y + height > 1:
        raise ValueError("Normalized crop must be positive and remain within the frame")
    return [round(x, 6), round(y, 6), round(width, 6), round(height, 6)]


def _point(timestamp_s: float, mode: str, interval_id: str,
           crop: Optional[Sequence[float]]) -> Dict:
    return {
        "timestamp_s": round(_finite_number(timestamp_s, "timestamp"), 6),
        "sampling_modes": [mode],
        "interval_ids": [interval_id],
        "crop_normalized": validate_crop(crop),
    }


def _validate_interval(duration_s: float, start_s: float, end_s: float) -> Tuple[float, float]:
    duration = _validate_duration(duration_s)
    start = _finite_number(start_s, "interval start")
    end = _finite_number(end_s, "interval end")
    if start < 0 or end <= start or end > duration:
        raise ValueError("Source interval must satisfy 0 <= start < end <= duration")
    return start, end


def plan_context_samples(duration_s: float, start_s: float, end_s: float,
                         interval_s: float = 5.0, crop: Optional[Sequence[float]] = None,
                         interval_id: str = "context-01",
                         mode: str = "context") -> List[Dict]:
    duration = _validate_duration(duration_s)
    start, end = _validate_interval(duration, start_s, end_s)
    step = _finite_number(interval_s, "context interval")
    if step < 0.5:
        raise ValueError("Context sampling interval must be at least 0.5 seconds")
    if end - start > MAX_CONTEXT_DURATION_S:
        raise ValueError("Context interval exceeds the 600-second limit")
    count = int(math.ceil((end - start) / step))
    if count > MAX_CONTEXT_FRAMES:
        raise ValueError("Context sampling exceeds the frame-count limit")
    crop_value = validate_crop(crop)
    samples = []
    for index in range(count):
        timestamp = round(start + index * step, 6)
        if timestamp < end and timestamp < duration:
            samples.append(_point(timestamp, mode, interval_id, crop_value))
    return samples


def _event_window(duration_s: float, event_s: float,
                  before_s: float, after_s: float) -> Tuple[float, float, float]:
    duration = _validate_duration(duration_s)
    event = _finite_number(event_s, "event timestamp")
    before = _finite_number(before_s, "event context before")
    after = _finite_number(after_s, "event context after")
    if event < 0 or event >= duration or before < 0 or after <= 0:
        raise ValueError("Event timestamp and event context are invalid")
    if before + after > MAX_EVENT_WINDOW_S:
        raise ValueError("Detailed event window exceeds the 10-second limit")
    start = max(0.0, event - before)
    end = min(duration, event + after)
    if end <= start:
        raise ValueError("Detailed event window is empty")
    return start, end, event


def plan_event_samples(duration_s: float, event_s: float,
                       before_s: float = 2.0, after_s: float = 4.0,
                       fps: float = 8.0, crop: Optional[Sequence[float]] = None,
                       interval_id: str = "event-01") -> List[Dict]:
    duration = _validate_duration(duration_s)
    start, end, event = _event_window(duration, event_s, before_s, after_s)
    rate = _finite_number(fps, "event sampling frequency")
    if rate < 1 or rate > 12:
        raise ValueError("Detailed event sampling frequency must be between 1 and 12 fps")
    count = int(math.ceil((end - start) * rate))
    timestamps = [start + index / rate for index in range(count) if start + index / rate < end]
    if not any(abs(timestamp - event) < 0.0000005 for timestamp in timestamps):
        nearest = min(range(len(timestamps)), key=lambda index: abs(timestamps[index] - event))
        timestamps[nearest] = event
    normalized = sorted({round(timestamp, 6) for timestamp in timestamps})
    if round(event, 6) >= duration:
        raise ValueError("Event timestamp cannot be represented within the source duration")
    if len(normalized) > MAX_TOTAL_FRAMES:
        raise ValueError("Detailed event sampling exceeds the frame-count limit")
    crop_value = validate_crop(crop)
    return [
        _point(timestamp, "event", interval_id, crop_value)
        for timestamp in normalized
        if timestamp < duration and timestamp < end
    ]


def plan_exact_sample(duration_s: float, timestamp_s: float,
                      crop: Optional[Sequence[float]] = None,
                      interval_id: str = "exact-01") -> List[Dict]:
    duration = _validate_duration(duration_s)
    timestamp = _finite_number(timestamp_s, "exact timestamp")
    if timestamp < 0 or timestamp >= duration:
        raise ValueError("Exact timestamp must be within the source duration")
    if round(timestamp, 6) >= duration:
        raise ValueError("Exact timestamp cannot be represented within the source duration")
    return [_point(timestamp, "exact", interval_id, crop)]


def _normalize_segments(items: Sequence[Dict], prefix: str = "T") -> List[Dict]:
    if len(items) > MAX_TRANSCRIPT_ITEMS:
        raise ValueError("Transcript item count exceeds the analysis limit")
    normalized = []
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ValueError("Transcript entries must be objects")
        start = _finite_number(item.get("start"), "transcript start")
        end = _finite_number(item.get("end"), "transcript end")
        text_value = item.get("text", "")
        if not isinstance(text_value, str):
            raise ValueError("Transcript text must be a string")
        text = text_value.strip()
        if start < 0 or end <= start or not text:
            raise ValueError("Transcript entries need valid timestamps and non-empty text")
        normalized.append({
            "id": str(item.get("id") or f"{prefix}{index:04d}"),
            "start": round(start, 3),
            "end": round(end, 3),
            "text": text[:1000],
        })
    return normalized


def _normalize_words(items: Sequence[Dict]) -> List[Dict]:
    if len(items) > MAX_TRANSCRIPT_ITEMS:
        raise ValueError("Word timestamp count exceeds the analysis limit")
    normalized = []
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ValueError("Word timestamp entries must be objects")
        start = _finite_number(item.get("start"), "word start")
        end = _finite_number(item.get("end"), "word end")
        word_value = item.get("word", "")
        if not isinstance(word_value, str):
            raise ValueError("Word value must be a string")
        word = word_value.strip()
        if start < 0 or end <= start or not word:
            raise ValueError("Word entries need valid timestamps and non-empty words")
        probability = item.get("prob")
        if probability is not None:
            probability = _finite_number(probability, "word probability")
            if probability < 0 or probability > 1:
                raise ValueError("Word probability must be between 0 and 1")
        normalized.append({
            "id": str(item.get("id") or f"W{index:04d}"),
            "start": round(start, 3),
            "end": round(end, 3),
            "word": word[:200],
            "prob": probability,
        })
    return normalized


def load_transcript(path: os.PathLike) -> Tuple[List[Dict], List[Dict]]:
    transcript_path = Path(path)
    if not transcript_path.is_file():
        raise FileNotFoundError(f"Transcript file not found: {transcript_path}")
    if transcript_path.stat().st_size > MAX_ANALYSIS_FILE_BYTES:
        raise ValueError("Transcript file exceeds the 8 MiB limit")
    if transcript_path.suffix.lower() == ".srt":
        parsed = _load_srt_cache(transcript_path)
        return _normalize_segments(parsed["segments"]), []
    if transcript_path.suffix.lower() != ".json":
        raise ValueError("Transcript input must be an existing .srt or .json file")
    data = json.loads(transcript_path.read_text(encoding="utf-8-sig"))
    if isinstance(data, list):
        if not data:
            raise ValueError("Transcript JSON contains no supported segments or word timestamps")
        if data and "word" in data[0]:
            return [], _normalize_words(data)
        return _normalize_segments(data), []
    if not isinstance(data, dict):
        raise ValueError("Transcript JSON must be an object or a list")
    segments = data.get("segments", data.get("records", []))
    words = data.get("words", [])
    if not isinstance(segments, list) or not isinstance(words, list):
        raise ValueError("Transcript segments and words must be lists")
    normalized_segments = _normalize_segments(segments) if segments else []
    normalized_words = _normalize_words(words) if words else []
    if not normalized_segments and not normalized_words:
        raise ValueError("Transcript JSON contains no supported segments or word timestamps")
    return normalized_segments, normalized_words


def load_vod_scan_audio(paths: Sequence[os.PathLike]) -> Tuple[List[Dict], List[Dict], List[Dict]]:
    if len(paths) > MAX_AUDIO_ANALYSIS_FILES:
        raise ValueError("At most twelve existing VOD-scan chunks may be read")
    segments = []
    levels = []
    total_bytes = 0
    seen_chunk_indices = set()
    for path in paths:
        chunk_path = Path(path)
        if not chunk_path.is_file():
            raise FileNotFoundError(f"Audio-analysis file not found: {chunk_path}")
        if chunk_path.stat().st_size > MAX_ANALYSIS_FILE_BYTES:
            raise ValueError("Audio-analysis file exceeds the 8 MiB limit")
        total_bytes += chunk_path.stat().st_size
        if total_bytes > MAX_AUDIO_ANALYSIS_TOTAL_BYTES:
            raise ValueError("Combined audio-analysis input exceeds the 16 MiB limit")
        match = re.fullmatch(r"chunk-(\d+)\.json", chunk_path.name, re.IGNORECASE)
        if not match:
            raise ValueError(f"Not a recognized existing VOD-scan chunk file: {chunk_path.name}")
        chunk_index = int(match.group(1))
        if chunk_index in seen_chunk_indices:
            raise ValueError(f"Duplicate VOD-scan chunk index: {chunk_index}")
        seen_chunk_indices.add(chunk_index)
        data = json.loads(chunk_path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict) or not isinstance(data.get("loud"), list) or not isinstance(data.get("records"), list):
            raise ValueError("VOD-scan JSON must contain loud and records lists")
        offset = chunk_index * 600
        if len(data["loud"]) > 600:
            raise ValueError("VOD-scan chunk exceeds its 600-second bounds")
        for index, value in enumerate(data["loud"]):
            lufs = _finite_number(value, "short-term loudness")
            levels.append({
                "source_time_s": offset + index,
                "short_term_lufs": lufs,
                "may_be_placeholder": abs(lufs - (-70.0)) < 1e-9,
            })
        if len(levels) > MAX_AUDIO_SAMPLES:
            raise ValueError("Audio-analysis sample count exceeds the 7200-second limit")
        segments.extend(_normalize_segments(data["records"], prefix=f"C{offset:06d}T"))
    if len(segments) > MAX_TRANSCRIPT_ITEMS:
        raise ValueError("VOD-scan transcript count exceeds the analysis limit")
    return segments, [], levels


def _overlaps(start_s: float, end_s: float, item: Dict) -> bool:
    return item["start"] < end_s and item["end"] > start_s


def align_audio_evidence(start_s: float, end_s: float,
                         segments: Sequence[Dict] = (),
                         words: Sequence[Dict] = (),
                         loudness_samples: Sequence[Dict] = (),
                         candidate_reaction_timestamps: Sequence[float] = ()) -> Dict:
    start, end = _finite_number(start_s, "audio interval start"), _finite_number(end_s, "audio interval end")
    if start < 0 or end <= start:
        raise ValueError("Audio interval must satisfy 0 <= start < end")
    normalized_segments = _normalize_segments(segments) if segments else []
    normalized_words = _normalize_words(words) if words else []
    aligned_segments = [item for item in normalized_segments if _overlaps(start, end, item)]
    aligned_words = [item for item in normalized_words if _overlaps(start, end, item)]
    aligned_levels = []
    for item in loudness_samples:
        timestamp = _finite_number(item.get("source_time_s"), "loudness timestamp")
        level = _finite_number(item.get("short_term_lufs"), "short-term loudness")
        if start <= timestamp < end:
            aligned_levels.append({
                "source_time_s": timestamp,
                "short_term_lufs": level,
                "may_be_placeholder": bool(item.get("may_be_placeholder", False)),
            })
    if len(aligned_segments) > MAX_ALIGNED_TRANSCRIPT_ITEMS or len(aligned_words) > MAX_ALIGNED_TRANSCRIPT_ITEMS:
        raise ValueError("Aligned transcript exceeds the 500-item window limit")
    if len(aligned_levels) > 600:
        raise ValueError("An audio-evidence window exceeds the 600-sample limit")
    valid_levels = [item for item in aligned_levels if not item.get("may_be_placeholder", False)]
    highest = max(valid_levels, key=lambda item: item["short_term_lufs"]) if valid_levels else None
    median = statistics.median(item["short_term_lufs"] for item in valid_levels) if valid_levels else None
    candidates = []
    for timestamp in candidate_reaction_timestamps:
        value = _finite_number(timestamp, "candidate reaction timestamp")
        if start <= value < end:
            candidates.append({
                "timestamp_s": round(value, 3),
                "origin": "caller-supplied; not inferred from loudness or transcript",
            })
    return {
        "measured": {
            "source_interval": {"start_s": round(start, 3), "end_s": round(end, 3)},
            "loudness_measurements": aligned_levels,
            "highest_short_term_lufs": highest["short_term_lufs"] if highest else None,
            "highest_short_term_lufs_at_s": highest["source_time_s"] if highest else None,
            "relative_loudness_above_median_db": (
                round(highest["short_term_lufs"] - median, 2) if highest and median is not None else None
            ),
            "waveform_true_peak_dbfs": None,
            "transcript_segments": aligned_segments,
            "word_timestamps": aligned_words,
            "uncertainty": {
                "speech": (
                    "Transcript excerpts are supplied evidence, not verified recognition; "
                    "no transcript is not evidence of silence."
                ),
                "non_speech": (
                    "Non-speech events were not analyzed; no automatic classification was performed."
                ),
                "loudness": (
                    "VOD-scan S values are short-term LUFS readings; -70.0 may be a missing-value "
                    "placeholder. This is not a waveform true-peak measurement."
                ),
            },
        },
        "interpretation": {
            "candidate_reaction_timestamps": candidates,
            "source": "caller-supplied; not inferred from loudness or transcript",
        },
    }


def make_event_observation(event_id: str, start_s: float, end_s: float,
                           event_anchor_s: float, frame_ids: Sequence[str] = (),
                           audio_evidence: Optional[Dict] = None) -> Dict:
    start, end = _finite_number(start_s, "event interval start"), _finite_number(end_s, "event interval end")
    anchor = _finite_number(event_anchor_s, "event anchor")
    if start < 0 or end <= start or not start <= anchor < end:
        raise ValueError("Event interval and anchor are inconsistent")
    audio = audio_evidence or align_audio_evidence(start, end)
    audio_measured = audio["measured"]
    audio_interpretation = audio["interpretation"]
    return {
        "id": event_id,
        "candidate_source_interval": {"start_s": round(start, 3), "end_s": round(end, 3)},
        "event_anchor_s": round(anchor, 3),
        "measured": {
            "visual_frame_ids": list(frame_ids),
            "audio": audio_measured,
        },
        "interpretation": {
            "context_before": "",
            "setup": "",
            "trigger_or_action": "",
            "gameplay_event": "",
            "streamer_reaction": "",
            "escalation": "",
            "payoff": "",
            "important_visual_objects": [],
            "relevant_dialogue": "",
            "intentional_pauses": [],
            "candidate_comedic_or_emotional_opportunity": "",
            "candidate_reaction_timestamps": audio_interpretation["candidate_reaction_timestamps"],
            "confidence": None,
            "uncertainty": "",
            "missing_evidence": [],
        },
        "evidence_references": {
            "frame_ids": list(frame_ids),
            "transcript_segment_ids": [item["id"] for item in audio_measured["transcript_segments"]],
            "word_timestamp_ids": [item["id"] for item in audio_measured["word_timestamps"]],
            "audio_loudness_timestamps_s": [
                item["source_time_s"] for item in audio_measured["loudness_measurements"]
            ],
        },
        "interpretation_source": "unreviewed; fill manually from the evidence",
    }


def validate_event_record(record: Dict) -> bool:
    if not isinstance(record, dict):
        raise ValueError("Event record must be an object")
    interval = record.get("candidate_source_interval", {})
    start = _finite_number(interval.get("start_s"), "candidate interval start")
    end = _finite_number(interval.get("end_s"), "candidate interval end")
    anchor = _finite_number(record.get("event_anchor_s"), "event anchor")
    if start < 0 or end <= start or not start <= anchor < end:
        raise ValueError("Event record has an invalid source interval or anchor")
    measured = record.get("measured")
    if not isinstance(measured, dict) or set(measured) != {"visual_frame_ids", "audio"}:
        raise ValueError("Measured evidence must contain only frame IDs and audio evidence")
    interpretation = record.get("interpretation")
    if not isinstance(interpretation, dict) or set(interpretation) != set(INTERPRETATION_FIELDS):
        raise ValueError("Interpretation fields do not match the V74 evidence record")
    confidence = interpretation["confidence"]
    if confidence is not None:
        confidence_value = _finite_number(confidence, "interpretation confidence")
        if confidence_value < 0 or confidence_value > 1:
            raise ValueError("Interpretation confidence must be between 0 and 1")
    for key in ("context_before", "setup", "trigger_or_action", "gameplay_event",
                "streamer_reaction", "escalation", "payoff", "relevant_dialogue",
                "candidate_comedic_or_emotional_opportunity", "uncertainty"):
        if not isinstance(interpretation[key], str):
            raise ValueError(f"Interpretation field {key} must be text")
    for key in ("important_visual_objects", "intentional_pauses", "missing_evidence"):
        if not isinstance(interpretation[key], list):
            raise ValueError(f"Interpretation field {key} must be a list")
    if not isinstance(interpretation["candidate_reaction_timestamps"], list):
        raise ValueError("Candidate reaction timestamps must be a list in the interpretation section")
    return True


def _color_key(image: np.ndarray) -> List[Tuple[Tuple[int, int, int], int]]:
    tiny = cv2.resize(image, (32, 18), interpolation=cv2.INTER_AREA)
    rgb = cv2.cvtColor(tiny, cv2.COLOR_BGR2RGB)
    quantized = ((rgb.astype(np.uint16) // 32) * 32 + 16).clip(0, 255).astype(np.uint8)
    colors, counts = np.unique(quantized.reshape(-1, 3), axis=0, return_counts=True)
    return [(tuple(int(channel) for channel in color), int(count))
            for color, count in zip(colors, counts)]


def approximate_shots(start_s: float, end_s: float,
                      cut_timestamps: Sequence[float]) -> List[Dict]:
    start, end = _finite_number(start_s, "reference start"), _finite_number(end_s, "reference end")
    if start < 0 or end <= start:
        raise ValueError("Reference interval must have positive duration")
    normalized_cuts = []
    for timestamp in cut_timestamps:
        cut = _finite_number(timestamp, "scene-change timestamp")
        if start < cut < end:
            normalized_cuts.append(cut)
    boundaries = [start]
    boundaries.extend(sorted(set(normalized_cuts)))
    boundaries.append(end)
    return [
        {
            "start_s": round(left, 3),
            "end_s": round(right, 3),
            "duration_s": round(right - left, 3),
        }
        for left, right in zip(boundaries, boundaries[1:])
        if right > left
    ]


def analyze_reference_samples(samples: Sequence[Dict], start_s: float, end_s: float) -> Dict:
    start, end = _finite_number(start_s, "reference start"), _finite_number(end_s, "reference end")
    if start < 0 or end <= start or end - start > MAX_CONTEXT_DURATION_S:
        raise ValueError("Reference interval is invalid or exceeds 600 seconds")
    if not samples:
        raise ValueError("Reference analysis requires at least one sampled frame")
    normalized_samples = []
    for sample in samples:
        if not isinstance(sample, dict):
            raise ValueError("Reference samples must be objects")
        timestamp = _finite_number(sample.get("timestamp_s"), "reference frame timestamp")
        normalized_samples.append((timestamp, sample))
    ordered = [sample for _, sample in sorted(normalized_samples, key=lambda pair: pair[0])]
    cut_candidates = []
    observations = []
    color_counts: Dict[Tuple[int, int, int], int] = {}
    previous_gray = None
    previous_timestamp = None
    for sample in ordered:
        timestamp = _finite_number(sample["timestamp_s"], "reference frame timestamp")
        if timestamp < start or timestamp >= end:
            raise ValueError("Reference sample timestamp is outside the reference interval")
        image = sample["image"]
        if not isinstance(image, np.ndarray) or image.ndim != 3 or image.shape[2] != 3:
            raise ValueError("Reference frames must be three-channel BGR images")
        gray = cv2.cvtColor(cv2.resize(image, (64, 36), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        delta = None if previous_gray is None else float(
            np.abs(gray.astype(np.int16) - previous_gray.astype(np.int16)).mean()
        )
        if delta is not None and delta >= SCENE_CHANGE_THRESHOLD:
            cut_candidates.append({
                "timestamp_s": round(timestamp, 3),
                "compared_to_previous_sample_at_s": round(previous_timestamp, 3),
                "sample_gap_s": round(timestamp - previous_timestamp, 3),
                "mean_absolute_gray_difference": round(delta, 2),
                "threshold": SCENE_CHANGE_THRESHOLD,
                "classification": "heuristic candidate; requires visual review",
            })
        previous_gray = gray
        previous_timestamp = timestamp
        for color, count in _color_key(image):
            color_counts[color] = color_counts.get(color, 0) + count
        observations.append({
            "timestamp_s": round(timestamp, 3),
            "measured": {
                "mean_luma": round(float(gray.mean()), 2),
                "mean_absolute_gray_difference": round(delta, 2) if delta is not None else None,
            },
            "interpretation": "",
        })
    dominant = sorted(color_counts.items(), key=lambda item: item[1], reverse=True)[:2]
    colors = []
    for rank, (color, count) in enumerate(dominant):
        colors.append({
            "rank": "dominant" if rank == 0 else "accent",
            "hex": "#{:02X}{:02X}{:02X}".format(*color),
            "sample_count": count,
        })
    cut_times = [item["timestamp_s"] for item in cut_candidates]
    return {
        "reference_interval": {"start_s": round(start, 3), "end_s": round(end, 3)},
        "duration_s": round(end - start, 3),
        "scene_detection_is_heuristic": True,
        "scene_change_candidates": cut_candidates,
        "approximate_shots": approximate_shots(start, end, cut_times),
        "estimated_cuts_per_minute": round(len(cut_candidates) * 60.0 / (end - start), 2),
        "dominant_and_accent_colors": colors,
        "timestamped_visual_observations": observations,
        "signature_technique_candidates": [],
        "signature_technique_note": "Populate manually with frame/audio evidence; no editing style is inferred.",
    }


def probe_source(path: os.PathLike) -> Dict:
    source = Path(path)
    if not source.is_file():
        raise ValueError("Source must be an existing local media file")
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "format=duration:stream=codec_type,width,height", "-of", "json", str(source),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    metadata = json.loads(result.stdout)
    duration = _validate_duration(metadata.get("format", {}).get("duration"))
    video_streams = [stream for stream in metadata.get("streams", []) if stream.get("codec_type") == "video"]
    if not video_streams:
        raise ValueError("Local source has no video stream")
    width = int(video_streams[0].get("width", 0))
    height = int(video_streams[0].get("height", 0))
    if width <= 0 or height <= 0 or width * height > MAX_SOURCE_PIXELS:
        raise ValueError("Source dimensions exceed the 3840x2160 pixel limit")
    return {
        "duration_s": duration,
        "width": width,
        "height": height,
        "audio_stream_count": sum(stream.get("codec_type") == "audio" for stream in metadata.get("streams", [])),
    }


def _output_paths(run_id: str) -> Tuple[Path, Path]:
    if not isinstance(run_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", run_id):
        raise ValueError("Run ID must be a 1-64 character safe identifier")
    root = Path(ROOT).resolve()
    runs_root = (root / "work" / "runs").resolve()
    try:
        inside_project = os.path.commonpath([str(runs_root), str(root)]) == str(root)
    except ValueError:
        inside_project = False
    if not inside_project:
        raise ValueError("Run storage resolves outside the project work/runs directory")
    run_dir = (runs_root / run_id).resolve()
    try:
        inside_runs = os.path.commonpath([str(run_dir), str(runs_root)]) == str(runs_root)
    except ValueError:
        inside_runs = False
    if not inside_runs:
        raise ValueError("Run ID resolves outside work/runs")
    return run_dir, run_dir / "evidence-v74"


def _merge_points(points: Sequence[Dict]) -> List[Dict]:
    merged = {}
    for point in points:
        key = (point["timestamp_s"], tuple(point["crop_normalized"] or []))
        if key not in merged:
            merged[key] = {
                "timestamp_s": point["timestamp_s"],
                "sampling_modes": [],
                "interval_ids": [],
                "crop_normalized": point["crop_normalized"],
            }
        target = merged[key]
        for mode in point["sampling_modes"]:
            if mode not in target["sampling_modes"]:
                target["sampling_modes"].append(mode)
        for interval_id in point["interval_ids"]:
            if interval_id not in target["interval_ids"]:
                target["interval_ids"].append(interval_id)
    return sorted(merged.values(), key=lambda item: (item["timestamp_s"], item["crop_normalized"] or []))


def _crop_image(image: np.ndarray, crop: Optional[Sequence[float]]) -> np.ndarray:
    normalized = validate_crop(crop)
    if normalized is None:
        return image
    height, width = image.shape[:2]
    x, y, crop_width, crop_height = normalized
    left = int(math.floor(x * width))
    top = int(math.floor(y * height))
    right = int(math.ceil((x + crop_width) * width))
    bottom = int(math.ceil((y + crop_height) * height))
    if right <= left or bottom <= top:
        raise ValueError("Normalized crop is too small for the sampled frame")
    return image[top:bottom, left:right].copy()


def _contact_sheet(frame_images: Sequence[Tuple[Dict, np.ndarray]]) -> bytes:
    columns, cell_width, cell_height = 6, 160, 114
    rows = int(math.ceil(len(frame_images) / columns))
    sheet = np.zeros((rows * cell_height, columns * cell_width, 3), dtype=np.uint8)
    for index, (record, image) in enumerate(frame_images):
        x, y = (index % columns) * cell_width, (index // columns) * cell_height
        height, width = image.shape[:2]
        scale = min(160 / width, 90 / height)
        thumb = cv2.resize(image, (max(1, int(width * scale)), max(1, int(height * scale))),
                           interpolation=cv2.INTER_AREA)
        left, top = x + (cell_width - thumb.shape[1]) // 2, y + (90 - thumb.shape[0]) // 2
        sheet[top:top + thumb.shape[0], left:left + thumb.shape[1]] = thumb
        label = f"{record['source_timestamp_s']:.3f}s {','.join(record['sampling_modes'])}"
        cv2.putText(sheet, label[:30], (x + 3, y + 108), cv2.FONT_HERSHEY_SIMPLEX, 0.32,
                    (255, 255, 255), 1, cv2.LINE_AA)
    ok, encoded = cv2.imencode(".jpg", sheet, [cv2.IMWRITE_JPEG_QUALITY, 88])
    if not ok:
        raise RuntimeError("Could not encode the synthetic contact-sheet output")
    return encoded.tobytes()


def validate_evidence_record(record: Dict) -> bool:
    if not isinstance(record, dict) or record.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported V74 evidence record")
    duration = _validate_duration(record.get("source", {}).get("duration_s"))
    frames = record.get("frames")
    events = record.get("events")
    if not isinstance(frames, list) or len(frames) > MAX_TOTAL_FRAMES:
        raise ValueError("Evidence frame list exceeds the supported limit")
    for frame in frames:
        timestamp = _finite_number(frame.get("source_timestamp_s"), "frame source timestamp")
        if timestamp < 0 or timestamp >= duration or "interpretation" in frame:
            raise ValueError("Frame measurement has an invalid timestamp or mixed interpretation")
    if not isinstance(events, list) or len(events) > MAX_EVENT_WINDOWS:
        raise ValueError("Event list exceeds the supported limit")
    for event in events:
        validate_event_record(event)
    return True


def create_evidence_package(source_path: os.PathLike, run_id: str,
                            context_intervals: Sequence[Tuple[float, float]] = (),
                            event_timestamps: Sequence[float] = (),
                            exact_timestamps: Sequence[float] = (),
                            reference_interval: Optional[Tuple[float, float]] = None,
                            context_step_s: float = 5.0,
                            event_before_s: float = 2.0,
                            event_after_s: float = 4.0,
                            event_fps: float = 8.0,
                            reference_step_s: float = 1.0,
                            crop: Optional[Sequence[float]] = None,
                            transcript_path: Optional[os.PathLike] = None,
                            audio_analysis_paths: Sequence[os.PathLike] = (),
                            candidate_reaction_timestamps: Sequence[float] = ()) -> Path:
    run_dir, package_dir = _output_paths(run_id)
    if package_dir.exists():
        raise FileExistsError(f"Evidence package already exists and will not be overwritten: {package_dir}")
    source = Path(source_path)
    if not source.is_file():
        raise ValueError("Source must be an existing local media file; remote URLs are not accepted")
    source = source.resolve()
    metadata = probe_source(source)
    duration = metadata["duration_s"]
    crop_value = validate_crop(crop)
    points = []
    event_definitions = []
    sampling_intervals = []
    context_step = _finite_number(context_step_s, "context interval")
    if len(context_intervals) > MAX_CONTEXT_INTERVALS:
        raise ValueError("At most eight context intervals may be requested")

    for index, interval in enumerate(context_intervals, start=1):
        if not isinstance(interval, (list, tuple)) or len(interval) != 2:
            raise ValueError("Each context interval must contain start and end timestamps")
        start, end = _validate_interval(duration, interval[0], interval[1])
        interval_id = f"context-{index:02d}"
        points.extend(plan_context_samples(
            duration, start, end, context_step, crop_value, interval_id=interval_id,
        ))
        sampling_intervals.append({
            "id": interval_id, "mode": "context", "start_s": start, "end_s": end,
            "sample_interval_s": context_step,
        })
    if len(event_timestamps) > MAX_EVENT_WINDOWS:
        raise ValueError("At most four detailed event windows may be requested")
    for index, event_time in enumerate(event_timestamps, start=1):
        interval_id = f"event-{index:02d}"
        start, end, anchor = _event_window(duration, event_time, event_before_s, event_after_s)
        event_rate = _finite_number(event_fps, "event sampling frequency")
        points.extend(plan_event_samples(
            duration, anchor, event_before_s, event_after_s, event_rate, crop_value, interval_id
        ))
        event_definitions.append({"id": interval_id, "start_s": start, "end_s": end, "anchor_s": anchor})
        sampling_intervals.append({
            "id": interval_id, "mode": "event", "start_s": start, "end_s": end,
            "event_anchor_s": anchor, "sample_rate_fps": event_rate,
        })
    if len(exact_timestamps) > MAX_EXACT_FRAMES:
        raise ValueError("At most eight exact frame timestamps may be requested")
    for index, timestamp in enumerate(exact_timestamps, start=1):
        exact_time = _finite_number(timestamp, "exact timestamp")
        points.extend(plan_exact_sample(duration, exact_time, crop_value, f"exact-{index:02d}"))
        sampling_intervals.append({
            "id": f"exact-{index:02d}", "mode": "exact",
            "start_s": exact_time, "end_s": exact_time, "requested_timestamp_s": exact_time,
        })

    reference_bounds = None
    if reference_interval is not None:
        if not isinstance(reference_interval, (list, tuple)) or len(reference_interval) != 2:
            raise ValueError("Reference interval must contain start and end timestamps")
        reference_bounds = _validate_interval(duration, reference_interval[0], reference_interval[1])
        reference_step = _finite_number(reference_step_s, "reference sampling interval")
        points.extend(plan_context_samples(
            duration, reference_bounds[0], reference_bounds[1], reference_step,
            crop_value, "reference-01", mode="reference",
        ))
        sampling_intervals.append({
            "id": "reference-01", "mode": "reference",
            "start_s": reference_bounds[0], "end_s": reference_bounds[1],
            "sample_interval_s": reference_step,
        })
    if not points:
        raise ValueError("Request at least one context, event, exact-frame, or reference interval")
    points = _merge_points(points)
    if len(points) > MAX_TOTAL_FRAMES:
        raise ValueError("Combined evidence sampling exceeds the 120-frame package limit")
    if not run_dir.exists():
        run_dir.mkdir(parents=True, exist_ok=True)
    if os.path.commonpath([str(run_dir.resolve()), str((Path(ROOT) / "work" / "runs").resolve())]) != str(
        (Path(ROOT) / "work" / "runs").resolve()
    ):
        raise ValueError("Run directory resolves outside work/runs")

    transcript_segments, transcript_words = ([], [])
    if transcript_path is not None:
        transcript_segments, transcript_words = load_transcript(transcript_path)
    scan_segments, scan_words, loudness_samples = load_vod_scan_audio(audio_analysis_paths)
    transcript_segments.extend(scan_segments)
    transcript_words.extend(scan_words)
    if len(transcript_segments) > MAX_TRANSCRIPT_ITEMS or len(transcript_words) > MAX_TRANSCRIPT_ITEMS:
        raise ValueError("Combined transcript exceeds the analysis item limit")
    reactions = [_finite_number(value, "candidate reaction timestamp")
                 for value in candidate_reaction_timestamps]
    if len(reactions) > MAX_CANDIDATE_REACTIONS:
        raise ValueError("At most 256 candidate reaction timestamps may be supplied")
    if any(value < 0 or value >= duration for value in reactions):
        raise ValueError("Candidate reaction timestamps must be within the source duration")

    raw_frames = grab_frames(
        str(source),
        n=len(points),
        width=MAX_FRAME_WIDTH,
        timestamps=[point["timestamp_s"] for point in points],
        source_duration=duration,
        max_samples=MAX_TOTAL_FRAMES,
        max_frame_bytes=MAX_FRAME_BYTES,
        max_height=MAX_FRAME_HEIGHT,
    )
    if len(raw_frames) != len(points):
        raise RuntimeError(f"Frame extraction returned {len(raw_frames)} of {len(points)} requested frames")

    frame_records = []
    frame_images = []
    reference_samples = []
    for index, (point, jpg) in enumerate(zip(points, raw_frames), start=1):
        if not jpg or len(jpg) > MAX_FRAME_BYTES:
            raise RuntimeError(f"Frame {index} is empty or exceeds the per-frame byte limit")
        decoded = cv2.imdecode(np.frombuffer(jpg, dtype=np.uint8), cv2.IMREAD_COLOR)
        if decoded is None:
            raise RuntimeError(f"Frame {index} could not be decoded")
        selected = _crop_image(decoded, point["crop_normalized"])
        ok, encoded = cv2.imencode(".jpg", selected, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not ok:
            raise RuntimeError(f"Frame {index} could not be encoded")
        output_jpg = encoded.tobytes()
        if len(output_jpg) > MAX_FRAME_BYTES:
            raise RuntimeError(f"Frame {index} exceeds the per-frame output limit")
        frame_id = f"F{index:04d}"
        record = {
            "id": frame_id,
            "source_timestamp_s": point["timestamp_s"],
            "timestamp_basis": "Requested FFmpeg seek time; decoded presentation timestamp was not independently measured.",
            "sampling_modes": point["sampling_modes"],
            "source_interval_ids": point["interval_ids"],
            "crop_normalized": point["crop_normalized"],
            "file": f"frames/{frame_id}.jpg",
            "measured": frame_observation(output_jpg),
            "measurement_note": "Sampled still only; not continuous-footage review or semantic interpretation.",
        }
        if record["measured"].get("status") == "UNKNOWN":
            raise RuntimeError(f"Frame {index} measurements could not be decoded")
        frame_records.append(record)
        frame_images.append((record, selected))
        if "reference-01" in point["interval_ids"]:
            reference_samples.append({"timestamp_s": point["timestamp_s"], "image": selected})

    audio_windows = []
    for index, interval in enumerate(context_intervals, start=1):
        start, end = _validate_interval(duration, interval[0], interval[1])
        audio = align_audio_evidence(
            start, end, transcript_segments, transcript_words, loudness_samples, reactions
        )
        audio_windows.append({
            "id": f"context-{index:02d}",
            "measured": audio["measured"],
            "interpretation": audio["interpretation"],
        })
    events = []
    for definition in event_definitions:
        frame_ids = [
            frame["id"] for frame in frame_records
            if definition["id"] in frame["source_interval_ids"]
        ]
        audio = align_audio_evidence(
            definition["start_s"], definition["end_s"],
            transcript_segments, transcript_words, loudness_samples, reactions,
        )
        events.append(make_event_observation(
            definition["id"], definition["start_s"], definition["end_s"],
            definition["anchor_s"], frame_ids, audio,
        ))
    reference_analysis = None
    if reference_bounds is not None:
        reference_analysis = analyze_reference_samples(
            reference_samples, reference_bounds[0], reference_bounds[1]
        )
        reference_analysis["audio_evidence"] = align_audio_evidence(
            reference_bounds[0], reference_bounds[1],
            transcript_segments, transcript_words, loudness_samples, reactions,
        )

    record = {
        "schema_version": SCHEMA_VERSION,
        "research_only": True,
        "source": {
            "name": source.name,
            "duration_s": duration,
            "width": metadata["width"],
            "height": metadata["height"],
            "audio_stream_count": metadata["audio_stream_count"],
        },
        "limits": {
            "source_duration_s": MAX_SOURCE_DURATION_S,
            "source_pixels": MAX_SOURCE_PIXELS,
            "context_interval_s": MAX_CONTEXT_DURATION_S,
            "event_window_s": MAX_EVENT_WINDOW_S,
            "total_frames": MAX_TOTAL_FRAMES,
            "frame_width": MAX_FRAME_WIDTH,
            "frame_height": MAX_FRAME_HEIGHT,
            "per_frame_bytes": MAX_FRAME_BYTES,
            "package_bytes": MAX_PACKAGE_BYTES,
            "continuous_footage_reviewed": False,
        },
        "frames": frame_records,
        "sampling_intervals": sampling_intervals,
        "candidate_reaction_timestamps": [
            {
                "timestamp_s": round(timestamp, 3),
                "origin": "caller-supplied; not inferred from loudness or transcript",
            }
            for timestamp in reactions
        ],
        "audio_windows": audio_windows,
        "events": events,
        "reference_analysis": reference_analysis,
        "interpretation_guidance": (
            "Populate event interpretation fields manually from referenced evidence. "
            "Motion, colors, transcript and loudness do not establish humor, excitement, or meaning."
        ),
    }
    validate_evidence_record(record)

    with tempfile.TemporaryDirectory(prefix=".evidence-v74-", dir=str(run_dir)) as staging_name:
        staging = Path(staging_name)
        frames_dir = staging / "frames"
        frames_dir.mkdir()
        for record_frame, (_, selected) in zip(frame_records, frame_images):
            original = cv2.imencode(".jpg", selected, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()
            (staging / record_frame["file"]).write_bytes(original)
        sheet = _contact_sheet(frame_images)
        (staging / "contact-sheet.jpg").write_bytes(sheet)
        (staging / "evidence.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        package_bytes = sum(item.stat().st_size for item in staging.rglob("*") if item.is_file())
        if package_bytes > MAX_PACKAGE_BYTES:
            raise RuntimeError(f"Evidence package exceeds the {MAX_PACKAGE_BYTES}-byte limit")
        staging.rename(package_dir)
    return package_dir


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Create a bounded research-only visual evidence package.")
    parser.add_argument("source", help="Existing local media file; remote URLs are not accepted")
    parser.add_argument("--run-id", required=True, help="Safe identifier under work/runs")
    parser.add_argument("--context", nargs=2, type=float, action="append", default=[],
                        metavar=("START", "END"), help="Bounded low-frequency context interval; repeatable")
    parser.add_argument("--context-step", type=float, default=5.0, help="Context interval in seconds (minimum 0.5)")
    parser.add_argument("--event", type=float, action="append", default=[],
                        help="Explicit event center timestamp; repeatable, max four")
    parser.add_argument("--event-before", type=float, default=2.0)
    parser.add_argument("--event-after", type=float, default=4.0)
    parser.add_argument("--event-fps", type=float, default=8.0, help="Detailed event rate, 1-12 fps")
    parser.add_argument("--exact", type=float, action="append", default=[],
                        help="Exact still-frame timestamp; repeatable, max eight")
    parser.add_argument("--reference", nargs=2, type=float, metavar=("START", "END"),
                        help="Reference-edit analysis interval")
    parser.add_argument("--reference-step", type=float, default=1.0)
    parser.add_argument("--crop", nargs=4, type=float, metavar=("X", "Y", "WIDTH", "HEIGHT"),
                        help="Optional normalized crop coordinates from 0 to 1")
    parser.add_argument("--transcript", help="Existing SRT or JSON transcript; no transcription is run")
    parser.add_argument("--audio-analysis", action="append", default=[],
                        help="Existing vod_scan chunk-NNNN.json; repeatable")
    parser.add_argument("--candidate-reaction", type=float, action="append", default=[],
                        help="Manually selected candidate timestamp; never inferred from audio")
    args = parser.parse_args(argv)
    package = create_evidence_package(
        args.source,
        args.run_id,
        context_intervals=args.context,
        event_timestamps=args.event,
        exact_timestamps=args.exact,
        reference_interval=args.reference,
        context_step_s=args.context_step,
        event_before_s=args.event_before,
        event_after_s=args.event_after,
        event_fps=args.event_fps,
        reference_step_s=args.reference_step,
        crop=args.crop,
        transcript_path=args.transcript,
        audio_analysis_paths=args.audio_analysis,
        candidate_reaction_timestamps=args.candidate_reaction,
    )
    print(f"Research evidence package created: {package}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
