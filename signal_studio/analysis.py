"""Bounded-memory, transparent candidate discovery. Scores are heuristic estimates."""
import math
from pathlib import Path
import subprocess
import wave

from .media import ffmpeg, spawn, run, MediaError, kill_tree


def extract_audio(source, target, track, threads, control):
    run([ffmpeg(), "-y", "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", str(threads),
         "-i", source, "-map", f"0:a:{track}", "-vn", "-ac", "1", "-ar", "16000",
         "-c:a", "pcm_s16le", target], control)


def audio_features(path, control):
    import numpy as np
    result = []
    with wave.open(str(path), "rb") as stream:
        while raw := stream.readframes(16000):
            control.gate()
            values = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
            result.append(float(np.sqrt(np.mean(values * values))))
    return result


def visual_features(source, duration, mode, threads, control, notify, start=0, rate=None, hwaccel=None):
    import numpy as np
    fps = rate or {"Light": 0.5, "Balanced": 1.0, "Unleashed": 2.0}.get(mode, 0.5)
    command = [ffmpeg(), "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", str(threads)]
    if hwaccel:
        command += ["-hwaccel", hwaccel]
    command += ["-ss", str(start), "-skip_frame", "noref", "-i", source, "-t", str(duration), "-an", "-vf", f"fps={fps},scale=160:96:flags=fast_bilinear,format=gray",
                "-threads", str(threads), "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"]
    import tempfile
    results, previous, previous_hist = [], None, None
    with tempfile.TemporaryFile() as errors:
        process = spawn(command, stdout=subprocess.PIPE, stderr=errors)
        try:
            while True:
                control.gate(process)
                raw = process.stdout.read(160 * 96)
                if not raw:
                    break
                if len(raw) != 160 * 96:
                    raise MediaError("Truncated video frame during analysis.")
                frame = np.frombuffer(raw, np.uint8).reshape(96, 160).astype(np.float32)
                hist = np.histogram(frame, bins=16, range=(0, 256))[0] / frame.size
                motion = float(np.mean(np.abs(frame - previous)) / 255) if previous is not None else 0
                delta = np.abs(frame - previous) if previous is not None else np.zeros_like(frame)
                weights = delta.sum(axis=0)
                focus_x = float((weights * np.arange(160)).sum() / max(1, weights.sum()) / 159)
                scene = float(np.abs(hist - previous_hist).sum() / 2) if previous_hist is not None else 0
                small = frame.reshape(8, 12, 8, 20).mean(axis=(1, 3))
                bits = small > small.mean()
                signature = np.packbits(bits).tobytes().hex()
                stamp = start + len(results) / fps
                results.append({"time": stamp, "motion": motion, "scene": scene,
                                "detail": float(frame.std() / 128), "hash": signature, "focus_x": focus_x if motion > 0.01 else 0.5, "sampling_fps": fps})
                previous, previous_hist = frame, hist
                if len(results) % 8 == 0:
                    notify(min(1, (stamp - start) / duration))
            process.wait()
            if process.returncode:
                errors.seek(0)
                raise MediaError(errors.read()[-6000:].decode("utf-8", "replace"))
        finally:
            if process.poll() is None:
                kill_tree(process)
            process.stdout.close()
    return results


def hamming(first, second):
    return (int(first, 16) ^ int(second, 16)).bit_count()


def select_candidates(features, audio, segments, duration, options, manual=(), prior=(), feedback=()):
    from .preferences import normalize
    options = normalize(options)
    if options['creative_mode']=='AI decides':
        from .director import resolve
        options['creative_mode']=resolve(options,segments=segments)['_resolved_mode']
    import numpy as np
    length = min(float(options["clip_seconds"]), duration)
    count = max(1, min(20, int(options["target_count"])))
    threshold = float(options["threshold"])
    baseline = float(np.median(audio)) if audio else 0
    events = []
    # User feedback nudges preferences; it cannot invent evidence or a narrative.
    preferences = {"Excellent": 0.025, "Funny": 0.015, "Boring": -0.025}
    bias = max(-0.05, min(0.05, sum(preferences.get(f, 0) for f in feedback) / max(1, len(feedback))))
    for feature in features:
        t = feature["time"]
        motion = min(1, feature["motion"] / 0.16)
        scene = min(1, feature["scene"] / 0.5)
        amplitude = audio[min(len(audio) - 1, int(t))] if audio else 0
        surge = min(1, max(0, (amplitude - baseline) / max(0.025, baseline * 2)))
        speech = [s for s in segments if s["start"] <= t + 2 and s["end"] >= t - 2]
        speech_support = 0.5 if any(s.get("confidence", 0.5) > 0.55 for s in speech) else 0
        activity = feature["detail"] > 0.08 and feature["motion"] > 0.012
        if not options["features"]["reaction_analysis"]:
            surge = speech_support = 0
        if not options["features"]["detect_action"]:
            motion *= 0.35
        if not options["features"]["detect_cinematic"]:
            scene = 0
        if not any(options["features"][name] for name in ("detect_action","detect_funny","detect_cinematic")):
            continue
        if options.get('creative_mode')=='Shitpost':
            score=min(1,0.25*motion+0.10*scene+0.15*surge+0.50*speech_support+bias)
            activity=activity or bool(speech and feature['detail']>0.05)
        else:
            score = min(1, 0.50 * motion + 0.15 * scene + 0.25 * surge + 0.10 * speech_support + bias)
        # Loudness cannot select an otherwise unchanging frame.
        if not activity or score < threshold:
            continue
        evidence = []
        if motion > 0.35:
            evidence.append("visual motion")
        if scene > 0.45:
            evidence.append("scene change")
        if surge > 0.35:
            evidence.append("audio surge (not a classified reaction)")
        if speech:
            evidence.append("timestamped speech nearby")
        events.append({**feature, "score": score, "evidence": evidence, "manual": False})
    for mark in manual:
        t = float(mark["time"])
        if 0 <= t < duration:
            nearby = min(features, key=lambda x: abs(x["time"] - t)) if features else {"hash": "0"}
            events.append({"time": t, "hash": nearby["hash"], "score": 1.0,
                           "evidence": ["manual highlight: " + mark.get("label", "User selected")], "manual": True})
    selected = []
    signatures = [p.get("hash", "") for p in prior if p.get("hash")]
    for event in sorted(events, key=lambda x: (x["manual"], x["score"]), reverse=True):
        start = max(0, event["time"] - length * 0.55)
        end = min(duration, start + length)
        start = max(0, end - length)
        # Extend at a sentence boundary within a small context budget.
        for segment in segments:
            if segment["start"] < start < segment["end"]:
                start = max(0,segment["start"]-0.15)
            if segment["start"] < end < segment["end"]:
                end = min(duration, segment["end"] + 0.35)
        if any(max(0, min(end, p["end"]) - max(start, p["start"])) / max(1, min(end - start, p["end"] - p["start"])) > 0.3 for p in [*selected, *prior]):
            continue
        if not event["manual"] and any(hamming(event["hash"], sig) < 6 for sig in signatures):
            continue
        selected.append({"start": round(start, 3), "end": round(end, 3),
                         "score": round(event["score"], 3), "evidence": event["evidence"], "hash": event["hash"]})
        signatures.append(event["hash"])
        if len(selected) >= count:
            break
    return sorted(selected, key=lambda x: x["start"])
