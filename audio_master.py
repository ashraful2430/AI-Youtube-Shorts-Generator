"""One audio mastering chain for every render path: compress, limit, loudness-normalise, stereo 48 kHz."""
import json
import re
import subprocess
from pathlib import Path

TARGET_LUFS, TARGET_TP = -14.5, -1.5
ENCODE_MARGIN = 0.5  # the AAC encoder adds inter-sample overshoot, so loudnorm aims this far under the ceiling
# acompressor/alimiter take linear values: 0.125 = -18 dB, 0.708 = -3 dB. level=false stops alimiter's auto make-up gain.
PRE = "acompressor=threshold=0.125:ratio=4,alimiter=limit=0.708:level=false"
LOUDNORM = f"loudnorm=I={TARGET_LUFS}:TP={TARGET_TP - ENCODE_MARGIN}:LRA=11"
POST = "aresample=48000,aformat=channel_layouts=stereo"
MASTER_CHAIN = f"{PRE},{LOUDNORM},{POST}"  # single pass, for use inside a larger filtergraph


def true_peak(path):
    log = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(path), "-map", "0:a:0", "-af", "ebur128=peak=true",
                          "-f", "null", "-"], capture_output=True, text=True, errors="ignore", check=True).stderr
    return float(re.findall(r"Peak:\s+(-inf|-?[\d.]+) dBFS", log)[-1])


def enforce_ceiling(path):
    """Guarantee the finished file's true peak is <= TARGET_TP: limit the audio only (video copied), then re-measure."""
    path = Path(path)
    peak = true_peak(path)
    fixed = path.with_suffix(".peak.mp4")
    fixed.unlink(missing_ok=True)  # a leftover from a crashed run must never replace this export
    for limit in (0.75, 0.6):
        if peak <= TARGET_TP:
            break
        # limit at 4x rate: a plain volume cut misses the inter-sample peaks AAC makes from gunshots
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(path), "-c:v", "copy",
                        "-af", f"aresample=192000,alimiter=limit={limit}:level=false,{POST}", "-c:a", "aac", "-b:a", "192k",
                        "-movflags", "+faststart", str(fixed)], check=True)
        peak = true_peak(fixed)
    if peak > TARGET_TP:
        fixed.unlink(missing_ok=True)
        raise RuntimeError(f"{path.name}: true peak {peak} dBTP is still above {TARGET_TP}")
    if fixed.is_file():
        fixed.replace(path)
    return peak


def master_mux(video, audio, out):
    """Two-pass loudnorm on `audio`, muxed onto `video` (video stream copied). `out` must not exist."""
    probe = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-i", str(audio), "-af", f"{PRE},{LOUDNORM}:print_format=json",
         "-f", "null", "-"], capture_output=True, text=True, errors="ignore", check=True).stderr
    m = json.loads(probe[probe.rindex("{"):probe.rindex("}") + 1])
    second = (f"{PRE},{LOUDNORM}:linear=true:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
              f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']},{POST}")
    mastered = Path(str(audio) + ".mastered.wav")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(audio), "-af", second,
                    "-c:a", "pcm_s16le", str(mastered)], check=True)
    # loudnorm falls back to dynamic mode on peaky material and can miss by 1 LU: trim the miss, peak-limited
    log = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(mastered), "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True, errors="ignore", check=True).stderr
    miss = TARGET_LUFS - float(re.findall(r"I:\s+(-?[\d.]+) LUFS", log)[-1])
    trim = ["-af", f"volume={miss:.2f}dB,alimiter=limit=0.794:level=false,{POST}"] if 0.3 < abs(miss) < 6 else []
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-n", "-i", str(video), "-i", str(mastered),
                    "-map", "0:v:0", "-map", "1:a:0", *trim, "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", "-movflags", "+faststart", str(out)],
                   check=True)
    mastered.unlink()
    enforce_ceiling(out)


def retarget(path):
    """After a single-pass render: if loudness missed the target, fix the audio of that fresh file (video copied)."""
    log = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True, errors="ignore", check=True).stderr
    miss = TARGET_LUFS - float(re.findall(r"I:\s+(-?[\d.]+) LUFS", log)[-1])
    if not 0.4 < abs(miss) < 8:
        enforce_ceiling(path)
        return
    fixed = Path(path).with_suffix(".retarget.mp4")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-n", "-i", str(path), "-c:v", "copy",
                    "-af", f"volume={miss:.2f}dB,alimiter=limit=0.794:level=false,{POST}",
                    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(fixed)], check=True)
    fixed.replace(path)
    enforce_ceiling(path)
