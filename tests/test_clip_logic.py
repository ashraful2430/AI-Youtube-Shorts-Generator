"""Self-checks for the clipping logic. Run: .venv\\Scripts\\python.exe tests\\test_clip_logic.py"""
import os
import subprocess
import sys
import tempfile
from unittest.mock import patch
from types import SimpleNamespace
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shorts_generator.local.discover import box_for_corner, corner_boxes, dedupe, hms, parse_hms, score, sample_times, grab_frames, frame_observation, story_status, STORY_CHECKS, visual_check, window_candidates  # noqa: E402
from shorts_generator.local import sfx  # noqa: E402
from shorts_generator.local.enhance import _map_time, apply_caption_fixes, build_pieces, make_auto_plan  # noqa: E402

from clip import OPENING_CHECKS, opening_review_flags  # noqa: E402

assert opening_review_flags({}) == ["opening_review"]
opening = dict.fromkeys(OPENING_CHECKS, True)
opening.update(entertainment_score=8, evidence="Source 01:35:42.14: visible game result and genuine reaction.")
assert opening_review_flags({"opening_review": opening}) == []
for check in OPENING_CHECKS:
    assert opening_review_flags({"opening_review": {**opening, check: False}}) == [check]
assert opening_review_flags({"opening_review": {**opening, "entertainment_score": True, "evidence": " "}}) == [
    "entertainment_score", "evidence"
]

# dedupe keeps the higher-scored of two overlapping moments, keeps distinct ones
c = [{"start": 0, "end": 30, "pre": 50}, {"start": 5, "end": 35, "pre": 80}, {"start": 100, "end": 120, "pre": 10}]
assert [x["pre"] for x in dedupe(c, "pre")] == [80, 10]

# rubric: menu screens and missing facecam are penalised; perfect clip scores 100
good = {"hook_score": 10, "reaction_score": 10, "payoff_score": 10,
        "visual": {"gameplay_action": 10, "visual_quality": 10, "activity": "combat", "facecam_visible": True},
        "local_visual": {"static_ratio": 0.1, "black_ratio": 0.0}, "facecam_ratio": 1.0}
assert score(good, True)[0] == 100
menu = {**good, "visual": {**good["visual"], "activity": "inventory", "facecam_visible": False}, "facecam_ratio": 0.0}
s, notes = score(menu, True)
assert s == 75 and len(notes) == 2, (s, notes)

react = {**good, "visual": {**good["visual"], "third_party_media": True}}
assert score(react, True, no_third_party=True)[0] == 0 and score(react, True)[0] == 100

assert hms(3725) == "1:02:05" and parse_hms("1:02:05") == 3725

# the facecam box is tried in all four corners
boxes = corner_boxes([0.7676, 0.7104, 0.2230, 0.2208])
assert len(boxes) == 4 and [0.0094, 0.7104, 0.223, 0.2208] in boxes, boxes
assert box_for_corner([0.7676, 0.7104, 0.2230, 0.2208], "bottom-left") == [0.0094, 0.7104, 0.223, 0.2208]
assert box_for_corner([0.7676, 0.7104, 0.2230, 0.2208], "full_screen") is None

# Silence alone never authorizes a cut, including legacy tighten plans.
words = [{"start": 0.0, "end": 0.5, "word": "a"}, {"start": 0.7, "end": 1.0, "word": "b"},
         {"start": 4.0, "end": 4.5, "word": "c"}]
pieces = build_pieces({"segments": [{"start": 0, "end": 5, "tighten": True}]}, words)
assert len(pieces) == 1 and pieces[0]["len"] == 5, pieces
assert build_pieces({"segments": [{"start": 0, "end": 5, "tighten": True}]}, [])[0]["len"] == 5
cut = {"start": 1.18, "end": 3.9, "reviewer": "synthetic owner", "evidence": "Playback confirms no action, suspense, context or reaction lost"}
segment = {"start": 0, "end": 5, "reviewed_cuts": [cut]}
pieces = build_pieces({"segments": [segment]}, words)
assert len(pieces) == 2 and abs(pieces[1]["out"] - 1.18) < 1e-6

def refuses(plan):
    try:
        build_pieces(plan, words)
    except ValueError:
        return
    raise AssertionError("Unsafe plan accepted")

refuses({"segments": [{**segment, "role": "disclosure"}]})
refuses({"segments": [segment], "protected_intervals": [[2, 3]]})
refuses({"segments": [{**segment, "reviewed_cuts": [{**cut, "evidence": ""}]}]})
refuses({"segments": [{"start": 0, "end": 2}, {"start": 1, "end": 4}]})
refuses({"segments": [{"start": 3, "end": 4}, {"start": 0, "end": 2}]})
refuses({"segments": [{"start": 0, "end": float('nan')}]})
reviewed_sequence = {"segments": [{"start": 3, "end": 4}, {"start": 0, "end": 2}],
                     "sequence_review": {"campaign_allows_reordering": True, "reviewer": "synthetic owner",
                                         "evidence": "Synthetic brief permits this flashback", "editorial_cue": "Earlier"}}
assert len(build_pieces(reviewed_sequence, words)) == 2
refuses({**reviewed_sequence, "sequence_review": {**reviewed_sequence['sequence_review'], 'campaign_allows_reordering': False}})
assert build_pieces({'segments': [{'start': 0, 'end': 5, 'role': 'disclosure', 'tighten': True}]}, words)[0]['len'] == 5

# Six bounded samples cover opening and ending without increasing image/API budgets.
for duration in (.01, .5, 2, 10, 120, 3600):
    times = sample_times(duration)
    assert len(times) == 6 and times[0] == 0 and times[2] <= 2
    assert times == sorted(set(times)) and all(0 <= t < duration for t in times)
assert sample_times(60)[:3] == [0, 1, 2]
assert sample_times(0) == sample_times(float('nan')) == []
assert len(sample_times(20, 1)) == 1

import numpy as np
import cv2
jpg = cv2.imencode('.jpg', np.zeros((90, 160), dtype=np.uint8))[1].tobytes()
observation = frame_observation(jpg)
assert observation['mean_luma'] == 0 and observation['status'].startswith('ADVISORY')
assert frame_observation(b'bad image')['status'] == 'UNKNOWN'
observations = []
with patch('shorts_generator.local.discover.subprocess.run', side_effect=[SimpleNamespace(stdout='60')] + [SimpleNamespace(stdout=jpg)] * 6) as calls:
    assert len(grab_frames('synthetic.mp4', observations=observations)) == 6
assert [x['clip_seconds'] for x in observations] == sample_times(60)
assert calls.call_args_list[1].args[0][4] == '0.000000'
missing_observations = []
with patch('shorts_generator.local.discover.subprocess.run', side_effect=[SimpleNamespace(stdout='60'), SimpleNamespace(stdout=b'')] + [SimpleNamespace(stdout=jpg)] * 5):
    assert len(grab_frames('synthetic.mp4', observations=missing_observations)) == 5
assert missing_observations[0]['clip_seconds'] == 1

# Missing frames/evidence must not be confused with a confirmed story failure.
c = {'id': 1, 'clip_start': 10, 'clip_end': 70, 'title': 'Silent escape', 'excerpt': '',
     '_frames': [jpg] * 6, 'frame_observations': observations,
     'visual': {'story_review': {k: {'status': 'PASS', 'source_seconds': 11, 'evidence': 'Visible event at source 11s'} for k in STORY_CHECKS}}}
assert story_status(c)[0] == 'PASS'
assert story_status({**c, 'frame_observations': []})[0] == 'UNKNOWN'
assert story_status({**c, 'frame_observations': missing_observations})[0] == 'UNKNOWN'
for field in ('context', 'payoff'):
    c['visual']['story_review'][field]['status'] = 'FAIL'
    assert story_status(c)[0] == 'FAIL'
    c['visual']['story_review'][field]['status'] = 'PASS'
c['visual']['story_review']['payoff']['evidence'] = ''
assert story_status(c)[0] == 'UNKNOWN'
c['visual']['story_review']['payoff'].update(evidence='Unverified outside window', source_seconds=100)
assert story_status(c)[0] == 'UNKNOWN'
assert story_status({**c, 'visual': {}})[0] == 'UNKNOWN'
with patch('shorts_generator.local.discover.llm', return_value={'clips': []}) as request:
    visual_check([c])
    assert request.call_count == 1 and len(request.call_args.args[1]) == 6
    assert 'source seconds=[10.0, 11.0, 12.0' in request.call_args.args[0]
assert score({**good, 'local_visual': {'static_ratio': 1, 'black_ratio': 1}}, True)[0] == 100

# Transcript-free windows still receive the existing review request, never fabricated dialogue.
tracks = {'loud_z': np.zeros(30), 'motion': np.ones(30), 'motion_med': 1, 'bright': np.ones(30)*100}
with patch('shorts_generator.local.discover.read_json', return_value=None), patch('shorts_generator.local.discover.write_json'), patch('shorts_generator.local.discover.studio.progress'), patch('shorts_generator.local.discover.llm', return_value={'moments': [{'start': 0, 'end': 20}]}) as request:
    assert len(window_candidates([{'segments': [], 'start': 0, 'dur': 30}], tracks, '', (0, 30), 'gameplay')) == 1
    assert request.call_count == 1 and 'no speech detected' in request.call_args.args[0]

with patch('shorts_generator.local.enhance.word_transcript', return_value=[]), patch('shorts_generator.local.llm.call_local_llm') as request:
    silent = make_auto_plan('synthetic.mp4', 0, 10)
    assert silent['verdict']['status'] == 'UNKNOWN' and not request.called
    assert build_pieces(silent, [])[0]['len'] == 10
with patch('shorts_generator.local.enhance.word_transcript', return_value=words), patch('shorts_generator.local.llm.call_local_llm', return_value=json.dumps({'hook': [1, 2], 'story': [[0, 2]], 'verdict': {'score': 9}})):
    auto = make_auto_plan('synthetic.mp4', 0, 5)
    assert len(auto['segments']) == 1 and auto['segments'][0]['role'] == 'story'
    assert auto['verdict']['score'] == 9 and auto['verdict']['status'] == 'UNKNOWN'
    assert len(build_pieces(auto, words)) == 1

# slowed replay (muted, double length) and freeze frames shift the timeline correctly
plan = {"segments": [{"start": 0, "end": 2, "role": "hook"}, {"start": 3, "end": 4, "speed": 0.5, "role": "replay"},
                     {"freeze": 3.5, "dur": 1.0, "role": "replay"}, {"start": 5, "end": 6}]}
p = build_pieces(plan, words)
assert [round(x["len"], 2) for x in p] == [2.0, 2.0, 1.0, 1.0] and [x["out"] for x in p] == [0, 2, 4, 5], p
assert p[1]["mute"] and p[2]["mute"] and not p[0]["mute"]
assert [round(t, 2) for t in _map_time(p, 3.5)] == [3.0, 4.0]
for name in sfx.SOUNDS:
    s = sfx.SOUNDS[name][0]()
    assert 0.2 < abs(s).max() <= 1.0 and len(s) > 1000, name

# caption fixes: replace a word, merge a split word into the previous one
w = [{"start": 1.0, "end": 1.2, "word": "into"}, {"start": 1.3, "end": 1.6, "word": "twined"}]
fixed = apply_caption_fixes(w, {"1.0": "intertwined", "1.3": ""})
assert [x["word"] for x in fixed] == ["intertwined"] and fixed[0]["end"] == 1.6

# clean refuses run ids that point outside work/runs
with tempfile.TemporaryDirectory() as root:
    os.makedirs(os.path.join(root, "work", "runs"))
    env = {**os.environ, "CLIP_ROOT": root}
    clip = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "clip.py")
    r = subprocess.run([sys.executable, clip, "clean", "--run", "..\\..", "--rejected-only"], env=env, capture_output=True, text=True)
    assert r.returncode != 0 and "No run" in r.stderr, r.stderr
    assert os.path.isdir(os.path.join(root, "work", "runs"))

from compliance import reaction_montage_source_map

flashback = [{"source": [20, 22], "output": [0, 2]},
             {"source": [8, 11], "output": [2, 5]},
             {"source": [22, 24], "output": [5, 7]}]
assert reaction_montage_source_map(flashback)[0] == "PASS"
assert reaction_montage_source_map(flashback + [{"source": [21, 23], "output": [7, 9]}])[0] == "FAIL"
assert reaction_montage_source_map(flashback + [{"source": [25, 27], "output": [8, 10]}])[0] == "FAIL"
assert reaction_montage_source_map(None)[0] == "NEEDS MANUAL REVIEW"

print("all checks passed")
