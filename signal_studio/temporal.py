"""Hierarchical measured sampling and bounded, evidence-indexed visual reasoning."""
import base64
import json
import copy
import math
from pathlib import Path

from . import analysis
from .media import ffmpeg, run


def densify(source, features, candidates, options, control):
    rate = {"Light": 3, "Balanced": 6, "Unleashed": 10}[options["mode"]]
    windows = []
    for candidate in candidates[:options["semantic_budget"]]:
        a, b = candidate["start"], candidate["end"]
        if b - a <= 30:
            intervals = [(a, b)]
        else:
            near = [f for f in features if a < f["time"] < b]
            peaks = sorted(near, key=lambda f: f["motion"] + f["scene"], reverse=True)[:3]
            intervals = [(max(a, p["time"] - 4), min(b, p["time"] + 4)) for p in peaks]
        for left, right in intervals:
            if any(left >= l and right <= r for l, r in windows):
                continue
            windows.append((left, right))
    dense = []
    for left, right in windows:
        dense.extend(analysis.visual_features(source, right - left, options["mode"], options["threads"], control, lambda p: None, start=left, rate=rate))
    return sorted(dense, key=lambda f: f["time"])


OBSERVATION_SCHEMA = {"type": "object", "properties": {
    "scene": {"type": "string", "enum": ["gameplay", "menu", "desktop", "unknown"]},
    "kind": {"type": "string", "enum": ["action", "conversation", "cinematic", "general"]},
    "summary": {"type": "string"},
    "events": {"type": "array", "maxItems": 6, "items": {"type": "object", "properties": {
        "frame_ids": {"type": "array", "items": {"type": "integer"}}, "description": {"type": "string"}},
        "required": ["frame_ids", "description"], "additionalProperties": False}},
    "subject_points": {"type": "array", "maxItems": 6, "items": {"type": "object", "properties": {
        "frame_id": {"type": "integer"}, "x": {"type": "number", "minimum": 0, "maximum": 1000},
        "y": {"type": "number", "minimum": 0, "maximum": 1000}}, "required": ["frame_id", "x", "y"], "additionalProperties": False}},
    "hud_regions": {"type": "array", "maxItems": 6, "items": {"type": "object", "properties": {
        "x0": {"type": "number"}, "y0": {"type": "number"}, "x1": {"type": "number"}, "y1": {"type": "number"}},
        "required": ["x0", "y0", "x1", "y1"], "additionalProperties": False}},
    "payoff_observed": {"type": "boolean"}, "payoff_frame": {"type": "integer"},
    "uncertainty": {"type": "string"}},
    "required": ["scene", "kind", "summary", "events", "subject_points", "hud_regions", "payoff_observed", "payoff_frame", "uncertainty"], "additionalProperties": False}


def frame_times(candidate, dense, mode):
    a, b = candidate["start"], candidate["end"]
    count = {"Light": 3, "Balanced": 4, "Unleashed": 6}[mode]
    times = [a + (b - a) * v for v in (0.10, 0.5, 0.90)]
    peaks = sorted((f for f in dense if a + 0.4 < f["time"] < b - 0.4), key=lambda f: f["motion"] + f["scene"], reverse=True)
    if peaks:
        times.extend([peaks[0]["time"] - 0.25, peaks[0]["time"], peaks[0]["time"] + 0.25])
    times = sorted(set(round(max(a, min(b - 0.05, t)), 3) for t in times))
    if len(times) > count:
        # Retain beginning/end and take dense event context within the bounded budget.
        times = [times[0], *times[1:-1][:count - 2], times[-1]]
    return times


def extract_frames_batched(source, times, work, control, scale_width=1536, hwaccel=None):
    """Extract multiple frames in a single FFmpeg pass. Returns list of frame paths in order of times."""
    if not times:
        return []
    min_time = min(times)
    max_time = max(times)
    duration = max_time - min_time + 0.5
    output_pattern = str(work / "temporal-batch-%03d.jpg")
    vf = f"select='between(t,{min_time},{max_time})',scale={scale_width}:-2"
    if hwaccel:
        cmd = [ffmpeg(), "-y", "-loglevel", "error", "-hwaccel", hwaccel, "-ss", str(min_time), "-i", source, "-t", str(duration), "-an", "-vf", vf, "-q:v", "2", output_pattern]
    else:
        cmd = [ffmpeg(), "-y", "-loglevel", "error", "-ss", str(min_time), "-i", source, "-t", str(duration), "-an", "-vf", vf, "-q:v", "2", output_pattern]
    run(cmd, control)
    files = sorted(work.glob("temporal-batch-*.jpg"))
    if len(files) != len(times):
        fallback_cmd = [ffmpeg(), "-y", "-loglevel", "error", "-ss", str(min_time), "-i", source, "-t", str(duration), "-an", "-vf", vf, "-q:v", "2", output_pattern]
        run(fallback_cmd, control)
        files = sorted(work.glob("temporal-batch-*.jpg"))
    frame_paths = []
    for i, stamp in enumerate(times):
        if i < len(files):
            target = work / f"temporal-frame-{i}.jpg"
            if target.exists():
                target.unlink()
            files[i].rename(target)
            frame_paths.append(target)
        else:
            frame_paths.append(None)
    for f in files:
        f.unlink(missing_ok=True)
    return frame_paths


def observe(model, source, candidate, dense, work, control, options, index):
    """Cover every chapter, then inspect high-interest event context at finer intervals."""
    a, b = candidate['start'], candidate['end']
    if b - a <= 75:
        return _observe_window(model, source, candidate, dense, work, control, options, index)
    chapters = []
    for part in range(math.ceil((b - a) / 75)):
        left = a + part * 75
        right = min(b, left + 75)
        control.status(f'Understanding chapter {part + 1} of {math.ceil((b - a) / 75)}', 0.59)
        data = _observe_window(model, source, {'start': left, 'end': right}, dense, work, control, options, f'{index}-chapter-{part}')
        data.update(start=left, end=right, chapter_id=part)
        chapters.append(data)
    # Deeper evidence stays local to a promising event, rather than six shots of an entire recording.
    promising = sorted(chapters, key=lambda c: (c['payoff_observed'], c['kind'] == 'action'), reverse=True)[:options.get('_reference_detail', min(3, options['semantic_budget']))]
    for part, chapter in enumerate(promising):
        stamp = chapter['frame_times'][chapter['payoff_frame']] if chapter['payoff_observed'] else (chapter['start'] + chapter['end']) / 2
        left = max(chapter['start'], stamp - 8)
        right = min(chapter['end'], stamp + 8)
        if right - left >= 3:
            chapter['detail'] = _observe_window(model, source, {'start': left, 'end': right}, dense, work, control, options, f'{index}-detail-{part}')
    main = max(chapters, key=lambda c: (c['payoff_observed'], c['kind'] == 'action'))
    return {**main, 'chapters': chapters, 'coverage': {'source_start': a, 'source_end': b, 'chapters': len(chapters), 'frames': sum(len(c['frame_times']) + len(c.get('detail', {}).get('frame_times', [])) for c in chapters)}, 'summary': ' / '.join(c['summary'] for c in chapters)[:2000]}


def _observe_window(model, source, candidate, dense, work, control, options, index):
    times = frame_times(candidate, dense, options["mode"])
    from . import cache
    cache_path = None
    if getattr(control, 'store', None):
        key = observation_key(source, times, options, control.store.models, getattr(control, 'source_fingerprint', None))
        cache_path = control.store.root / 'cache/vision' / (key + '.json')
        saved = cache.load(cache_path, key)
        if saved is not None:
            (Path(work) / f'temporal-{index}-cache.json').write_text(json.dumps({'key': key, 'value': saved}, ensure_ascii=False), encoding='utf-8')
            return saved
    schema = copy.deepcopy(OBSERVATION_SCHEMA)
    schema['properties']['events']['items']['properties']['frame_ids'].update(minItems=1, maxItems=len(times), uniqueItems=True)
    schema['properties']['events']['items']['properties']['frame_ids']['items'].update(minimum=0, maximum=len(times) - 1)
    schema['properties']['subject_points']['items']['properties']['frame_id'].update(minimum=0, maximum=len(times) - 1)
    schema['properties']['payoff_frame'].update(minimum=-1, maximum=len(times) - 1)
    content = [{"type": "text", "text":
        "Analyze this ordered sequence from one gameplay moment. A windowed game with thin desktop borders is gameplay, not a desktop scene. "
        "Return only visually supported facts and uncertainty. "
        "Do not infer kills, victory, death, achievements, humor or dialogue without unambiguous evidence. "
        "Never invent readable HUD text: no exact text transcription is requested. "
        "Distinguish buildup, ongoing action and an observable payoff; ongoing combat alone is not a completed outcome. "
        "Use frame IDs as evidence. Identify the controlled player/main action center and HUD rectangles in 0..1000 screen coordinates, "
        "origin top-left, x rightward and y downward. Keep descriptions under 25 words, at most 3 events and 3 HUD rectangles. "
        "Return compact JSON without indentation. Valid frame identifiers are ONLY " + str(list(range(len(times)))) +
        ". Source timestamps are NOT identifiers. User creative direction for attention, never evidence: " + options.get('creative_direction', '')[:4000] +
        ". Reviewed style preferences: " + json.dumps(options.get('_learned_principles', []), ensure_ascii=False)[:1500]}]
    hwaccel = "d3d11va" if options.get("vision_hwaccel", True) else None
    frame_paths = extract_frames_batched(source, times, work, control, scale_width=1536, hwaccel=hwaccel)
    for frame_id, (stamp, frame_path) in enumerate(zip(times, frame_paths)):
        if frame_path is None:
            frame = Path(work) / f"temporal-{index}-{frame_id}.jpg"
            run([ffmpeg(), "-y", "-loglevel", "error", "-ss", str(stamp), "-i", source, "-frames:v", "1", "-vf", "scale=1536:-2", "-update", "1", frame], control)
            frame_paths[frame_id] = frame
        content.extend([{"type": "text", "text": f"Frame {frame_id}, source time {stamp:.3f} s"},
                        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(frame_paths[frame_id].read_bytes()).decode()}}])
    response = model.request([{"role": "user", "content": content}], max_tokens=1100, schema=schema)
    (Path(work) / f"temporal-{index}-response.json").write_text(response, encoding="utf-8")
    data = json.loads(response)
    if not isinstance(data, dict) or set(data) != set(OBS_SCHEMA["properties"]):
        raise ValueError("Invalid temporal observation fields")
    if len(data["summary"]) > 2000 or len(data["uncertainty"]) > 1500:
        raise ValueError("Temporal text exceeds bounds")
    for event in data["events"]:
        if not event["frame_ids"] or any(type(f) is not int or f < 0 or f >= len(times) for f in event["frame_ids"]):
            raise ValueError("Invalid temporal frame evidence")
    if type(data["payoff_frame"]) is not int or not -1 <= data["payoff_frame"] < len(times):
        raise ValueError("Invalid payoff evidence")
    if data["payoff_observed"] and data["payoff_frame"] < 0:
        raise ValueError("Missing payoff frame")
    points = []
    for point in data["subject_points"]:
        if type(point["frame_id"]) is not int or not 0 <= point["frame_id"] < len(times) or any(type(point[k]) not in (int, float) or not 0 <= point[k] <= 1000 for k in ("x", "y")):
            raise ValueError("Invalid subject point")
        points.append(point)
    for box in data["hud_regions"]:
        if not (0 <= box["x0"] < box["x1"] <= 1000 and 0 <= box["y0"] < box["y1"] <= 1000):
            raise ValueError("Invalid HUD bounds")
    data.update(frame_times=times, model=model.pack, backend=model.backend, evidence_status="Model observations; outcomes unverified")
    if cache_path:
        cache.save(cache_path, key, data)
    return data


def observation_key(source, times, options, models_root, fingerprint=None):
    from . import cache
    stat = Path(source).stat()
    return cache.digest({'stage': 'temporal-v05-2', 'source': fingerprint or [str(Path(source).resolve()), stat.st_size, stat.st_mtime_ns],
        'times': times, 'model': cache.model_identity(models_root, options['vision_model']),
        'direction': options.get('creative_direction', ''), 'learned': options.get('_learned_principles', []), 'mode': options['mode']})