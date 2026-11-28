import csv
import json
import os
from pathlib import Path
import sys
import threading
import time

from . import analysis, models
from .media import MediaError, ensure_space, ingest, run, suspend_tree, resume_tree
from .render import metadata, render


class Cancelled(Exception):
    pass


class Interrupted(Exception):
    pass


class YieldResources(Interrupted):
    def __init__(self,reason,paused=False):
        self.reason,self.paused=reason,paused


def active_workload(options):
    import psutil
    names = {s.strip().lower() for s in options.get("game_processes", "").split(",") if s.strip()}
    if options.get("pause_on_stream", True):
        names |= {"obs64.exe", "obs32.exe", "tiktok live studio.exe", "tiktok live studio desktop.exe", "tiktok live studio launcher.exe"}
    for process in psutil.process_iter(["name"]):
        if (process.info["name"] or "").lower() in names:
            return process.info["name"]
    if options.get('pause_on_game',True):
        from .capture import active_game
        return active_game(options.get('game_processes','')) or None
    return None


class Control:
    def __init__(self, service, job, options):
        self.service, self.store, self.job_id = service, service.store, job["id"]
        self.options = options
        self.last_check = 0
        self.peak_rss = 0
        self.last_stage = "Starting"
        self.blocker = None
        self.process_stats = {}
        self.gpu_counters=None
        self.peak_vram_mb=0
        self.peak_gpu_percent=0

    def status(self, stage, progress=None):
        self.last_stage = stage
        fields = {"stage": stage}
        if progress is not None:
            fields["progress"] = max(0, min(1, progress))
        self.store.update_job(self.job_id, **fields)

    def gate(self, process=None):
        import psutil
        suspended = {}
        try:
            while True:
                if self.service.stopping.is_set():
                    raise Interrupted()
                rows = self.store.rows("SELECT state FROM jobs WHERE id=?", (self.job_id,))
                if not rows or rows[0]["state"] == "cancelled":
                    raise Cancelled()
                now = time.monotonic()
                if self.gpu_counters is None:
                    from .hardware import GpuCounters
                    self.gpu_counters=GpuCounters()
                if now - self.last_check > 2:
                    self.last_check = now
                    # Live settings allow resuming after OBS closes or a preference changes.
                    live = self.store.settings()
                    capture=getattr(self.service,'capture',None)
                    self.blocker = 'gameplay recording' if capture and capture.recording and live.get('pause_on_game',True) else active_workload(live)
                    current = psutil.Process()
                    rss = current.memory_info().rss
                    cpu = 0.0
                    for child in [current,*current.children(recursive=True)]:
                        try:
                            if child.pid != current.pid:
                                rss += child.memory_info().rss
                            sample = self.process_stats.setdefault(child.pid,child)
                            cpu += sample.cpu_percent()
                        except psutil.Error:
                            pass
                    self.peak_rss = max(self.peak_rss, rss)
                    gpu=self.gpu_counters.sample([current.pid,*self.process_stats.keys()])
                    if gpu.get("available"):
                        self.peak_vram_mb=max(self.peak_vram_mb,gpu["process_dedicated_mb"])
                        self.peak_gpu_percent=max(self.peak_gpu_percent,gpu["process_gpu_engine_percent"])
                    if rss > self.options.get("memory_limit_mb",2048)*1024**2:
                        raise MediaError("Processing exceeded your configured memory budget. Choose a smaller model or raise the limit in Settings; original recordings are safe.")
                    cpu_target = self.options.get("cpu_percent",25)*max(1,psutil.cpu_count())
                    if cpu > cpu_target*1.15:
                        throttled = {}
                        if process and process.poll() is None:
                            suspend_tree(process,throttled)
                        self.service.stopping.wait(min(1.0,2*(cpu/cpu_target-1)))
                        resume_tree(throttled)
                paused = rows[0]["state"] == "paused" or self.blocker
                if paused and process and self.peak_vram_mb>256:
                    raise YieldResources("Paused by you" if rows[0]["state"]=="paused" else f"Waiting for {self.blocker}",rows[0]["state"]=="paused")
                if not paused:
                    break
                if process and process.poll() is None:
                    suspend_tree(process, suspended)
                reason = f"Paused for {self.blocker}" if self.blocker else "Paused by you"
                self.store.update_job(self.job_id, stage=reason)
                self.service.stopping.wait(0.4)
            if suspended or self.blocker is None:
                current = self.store.rows("SELECT stage FROM jobs WHERE id=?", (self.job_id,))[0]["stage"]
                if current.startswith("Paused"):
                    self.store.update_job(self.job_id, stage=self.last_stage)
        finally:
            resume_tree(suspended)


def transcribe(audio, store, options, control, output, translate=False):
    name = options["model"]
    if translate:
        from .translation import require_approved
        require_approved({**options,"translation":True})
    if not models.installed(store.models, name):
        raise MediaError(f"Speech is enabled but Whisper {name} is not installed. Download it in Models, or disable speech in Settings.")
    models.verify(store.models, name)
    args = [str(audio), str(store.models / name), str(output),
            options["language"], str(options["threads"]), "translate" if translate else "transcribe"]
    config_path=Path(str(output)+".config.json")
    from .hardware import choose_backend
    backend,reason=choose_backend(store.models,options.get("backend","Auto"),"whisper-vulkan",3000)
    config_path.write_text(json.dumps({"vocabulary":options.get("vocabulary",""),"backend":backend,
                                      "language_preferences":options.get("language_preferences","el,en")},ensure_ascii=False),encoding="utf-8")
    args.append(str(config_path))
    from . import cache
    from .artifacts import sha256
    speech_key=cache.digest({"speech_decoder":2,"audio_sha256":sha256(audio),
        "model":cache.model_identity(store.models,name),"language":options["language"],"threads":options["threads"],
        "config":config_path.read_text(encoding="utf-8"),"task":translate,
        "runtime":cache.model_identity(store.models,"whisper-vulkan" if backend=="Vulkan" else "whisper-cpu")})
    speech_cache=store.root/"cache/speech"/(speech_key+".json")
    saved=cache.load(speech_cache,speech_key)
    if saved is None and store.models.parent!=store.root:
        saved=cache.load(store.models.parent/'cache/speech'/(speech_key+'.json'),speech_key)
    if saved is not None:
        control.status("Reusing matching local speech checkpoint")
        return saved
    if getattr(sys, "frozen", False):
        command = [sys.executable, "--transcribe", *args]
    else:
        command = [sys.executable, "-m", "signal_studio.transcribe", *args]
    error_file = Path(str(output) + ".error.txt")
    error_file.unlink(missing_ok=True)
    try:
        run(command, control)
    except MediaError as exc:
        if error_file.exists():
            raise MediaError(error_file.read_text(encoding="utf-8")[-6000:]) from exc
        raise
    segments=json.loads(Path(output).read_text(encoding="utf-8"))["segments"]
    cache.save(speech_cache,speech_key,segments)
    return segments


class Service:
    def __init__(self, store):
        self.store = store
        self.stopping = threading.Event()
        self.active_job = None
        self.worker = None
        self.watch_seen = {}
        self.watch_errors = {}
        self.watch_status = "Folder watch is off"

    def start(self):
        self.store.recover()
        self.store.execute("UPDATE learning SET state='pending' WHERE state='analyzing'")
        self.worker = threading.Thread(target=self.loop, daemon=True, name="signal-worker")
        self.worker.start()

    def close(self):
        self.stopping.set()
        if self.worker:
            self.worker.join(timeout=8)

    def state(self, job_id, action):
        if action == "resume":
            self.store.update_job(job_id, state="running" if self.active_job == job_id else "queued", error="")
        elif action == "pause":
            self.store.update_job(job_id, state="paused")
        elif action == "cancel":
            self.store.update_job(job_id, state="cancelled", stage="Cancelled; original retained")

    def loop(self):
        last_watch = 0
        while not self.stopping.is_set():
            job = self.store.claim()
            if job:
                self.active_job = job["id"]
                try:
                    self.produce(job)
                except Cancelled:
                    self.store.update_job(job["id"], stage="Cancelled; original retained")
                except YieldResources as exc:
                    self.store.update_job(job["id"],state="paused" if exc.paused else "queued",stage=exc.reason+"; GPU models released")
                except Interrupted:
                    self.store.update_job(job["id"], state="queued", stage="Will resume on next launch")
                except Exception as exc:
                    self.store.update_job(job["id"], state="failed", error=str(exc)[-6000:], stage="Needs attention")
                finally:
                    self.active_job = None
                continue
            if time.monotonic() - last_watch > 10:
                last_watch = time.monotonic()
                try:
                    self.scan_watched()
                except Exception as exc:
                    self.watch_status = f"Watch error: {exc}"
            pending=self.store.rows("SELECT * FROM learning WHERE state='pending' ORDER BY id LIMIT 1")
            if pending and not active_workload(self.store.settings()):
                reference=pending[0]
                class ReferenceControl:
                    def gate(inner,process=None):
                        if self.stopping.is_set() or active_workload(self.store.settings()):
                            raise Interrupted()
                    def status(inner,stage,progress=None):
                        self.store.execute('UPDATE learning SET error=? WHERE id=?',(stage,reference['id']))
                self.store.execute("UPDATE learning SET state='analyzing' WHERE id=?",(reference['id'],))
                try:
                    from .learning import analyze
                    analyze(self.store,reference,ReferenceControl())
                except Interrupted:
                    self.store.execute("UPDATE learning SET state='pending' WHERE id=?",(reference['id'],))
                except Exception as exc:
                    self.store.execute("UPDATE learning SET state='failed',error=? WHERE id=?",(str(exc)[-2000:],reference['id']))
            if not hasattr(self,'last_cleanup') or time.monotonic()-self.last_cleanup>3600:
                self.last_cleanup=time.monotonic()
                if self.store.settings().get('auto_cleanup',True):
                    try:
                        from .storage import cleanup
                        cleanup(self.store)
                    except OSError:pass
            self.stopping.wait(0.6)

    def scan_watched(self):
        options = self.store.settings()
        if not options["auto_watch"]:
            self.watch_status = "Folder watch is off"
            return
        blocker = active_workload(options)
        if blocker:
            self.watch_status = f"Watch paused for {blocker}"
            return
        self.watch_status = "Watching for completed recordings"
        known = {r["path"] for r in self.store.rows("SELECT path FROM recordings")}
        for directory in options["watch_dirs"]:
            for path in Path(directory).glob("*"):
                if self.stopping.is_set():
                    return
                if path.suffix.lower() not in {".mp4", ".mkv", ".mov", ".webm", ".avi"} or not path.is_file():
                    continue
                key = str(path.resolve())
                if key in known:
                    continue
                stat = path.stat()
                snapshot = (stat.st_size, stat.st_mtime_ns)
                previous = self.watch_seen.get(key)
                self.watch_seen[key] = snapshot
                if snapshot != previous or time.time() - stat.st_mtime < 30:
                    continue
                try:
                    rid, _ = ingest(self.store, path, stable_seconds=1, gate=self.watch_gate)
                    self.watch_status='Recording imported; configure production in Library when ready.'
                    self.watch_errors.pop(key, None)
                except Interrupted:
                    return
                except Exception as exc:
                    self.watch_errors[key] = str(exc)
                    self.watch_status = f"Waiting: {path.name}: {exc}"

    def watch_gate(self):
        if self.stopping.is_set():
            raise Interrupted()

    def produce(self, job):
        from .preferences import normalize
        from .plans import make_plan
        from . import intelligence,temporal
        from . import cache
        options = normalize(json.loads(job["options"]))
        options["threads"] = max(1, min(8, int(options["threads"])))
        control = Control(self, job, options)
        started = time.monotonic()
        control.gate()
        recording = self.store.rows("SELECT * FROM recordings WHERE id=?", (job["recording_id"],))[0]
        from .game_session import enforce_single_game
        enforce_single_game(self.store, recording, options)
        info = json.loads(recording["info"])
        source = Path(recording["path"])
        if not source.is_file() or source.stat().st_size != info["bytes"] or (info.get("mtime_ns") and source.stat().st_mtime_ns != info["mtime_ns"]):
            raise MediaError("Source is missing or has changed since import. Re-import the completed recording.")
        if options.get("_revision_clip_id"):
            self.revise(job, recording, info, options, control, started)
            return
        if info["audio"] and not 0 <= options["audio_track"] < len(info["audio"]):
            raise MediaError("Selected audio track is not present. Update Settings and create a new job.")
        work = self.store.root / "work" / str(job["id"])
        work.mkdir(exist_ok=True)
        control.audit_dir=work
        control.source_fingerprint=recording['fingerprint']
        ensure_space(work, int(info["duration"] * 32000) if info["audio"] else 0, options["reserve_gb"])
        analysis_path = work / "analysis.json"
        audio_path = work / "analysis.wav"
        key=cache.run_key(recording["fingerprint"],options,self.store.models,{"game":recording["game"],"manual":recording["manual"]})
        found=cache.load(analysis_path,key)
        if found is not None:
            control.status("Restoring completed analysis", 0.62)
        else:
            audio, segments, translated = [], [], []
            if info["audio"]:
                control.status("Extracting selected audio track", 0.03)
                audio_key=cache.digest({"source":recording["fingerprint"],"track":options["audio_track"]})
                extract_needed = not audio_path.exists() or cache.load(work/"audio-key.json",audio_key) is None
                if extract_needed:
                    partial = work / "analysis.partial.wav"
                    analysis.extract_audio(source, partial, options["audio_track"], options["threads"], control)
                    partial.replace(audio_path)
                    cache.save(work/"audio-key.json",audio_key,True)
                control.status("Measuring audio events", 0.12)
                audio = analysis.audio_features(audio_path, control)
                if options["speech"]:
                    control.status("Transcribing locally · model unloads afterward", 0.18)
                    segments = transcribe(audio_path, self.store, options, control, work / "speech.json")
            control.status("Sampling motion and scene changes", 0.30)
            hwaccel = "d3d11va" if options.get("analysis_hwaccel", True) else None
            features = analysis.visual_features(source, info["duration"], options["mode"], options["threads"], control,
                                                lambda p: control.status("Sampling motion and scene changes", 0.30 + p * 0.28), hwaccel=hwaccel)
            # Cross-job reuse is decided by the full settings/model key at enqueue.
            # Rejected or differently configured exports must not suppress this analysis.
            prior = []
            feedback = [r["feedback"] for r in self.store.rows("SELECT feedback FROM clips WHERE creative_mode=? AND feedback != '' AND hidden=0", (options["creative_mode"],))]
            shortlist_options = {**options,"target_count": min(20,options["target_count"]*2)}
            if options['output_format']=='Short-form' and options['short_duration']!='Custom duration':
                shortlist_options['clip_seconds']={'15–30 seconds':24,'30–60 seconds':50,'60–180 seconds':90}[options['short_duration']]
            candidates = analysis.select_candidates(features, audio, segments, info["duration"], shortlist_options,
                                                    json.loads(recording["manual"]), prior, feedback)
            if options["workflow"]=="Auto Edit":
                if info['duration']<=180 or options['output_format']=='Long-form':
                    candidates=[{"start":0.0,"end":round(min(info["duration"],1800),3),"score":1.0,
                                 "evidence":["User-selected footage: Auto Edit"],"hash":features[0]["hash"] if features else "0"}]
                elif not candidates:
                    candidates=[{'start':0.0,'end':min(90,info['duration']),'score':1,'evidence':['User-selected footage'],'hash':'0'}]
            from .director import independent_candidates,context
            candidates=independent_candidates(candidates,features,segments,info['duration'],options)
            if info['duration']>180 and not options.get('basic_edit'):
                candidates=[{'start':0.0,'end':round(min(info['duration'],1800),3),'score':1.0,'hash':features[0]['hash'] if features else '0','evidence':['Full-source hierarchical understanding before editorial selection']}]
            coarse_samples=len(features)
            dense=[]
            if candidates and options["features"]["semantic_vision"]:
                control.status("Sampling dense motion around shortlisted events",0.56)
                dense=temporal.densify(source,features,candidates,options,control)
                features=sorted([*features,*dense],key=lambda f:f["time"])
            observations, semantic = {}, {}
            diagnostics = []
            budget = 0 if options.get('basic_edit') else min(len(candidates),options["semantic_budget"])
            if budget and options["features"]["semantic_vision"]:
                if intelligence.installed(self.store.models,options["vision_model"]):
                    control.status("Inspecting shortlisted moments with local vision",0.59)
                    try:
                        with intelligence.open_model(self.store.models,options["vision_model"],control,options) as model:
                            for index,candidate in enumerate(candidates[:budget]):
                                observations[str(index)] = (temporal.observe(model,source,candidate,dense,work,control,options,index)
                                    if model.pack in {"qwen3vl","qwen3vl8"} else intelligence.observe_frames(model,source,candidate,work,control))
                            diagnostics.extend(model.diagnostics)
                    except (Cancelled,Interrupted):
                        raise
                    except Exception as exc:
                        diagnostics.append("Vision fallback: "+str(exc)[-1000:])
                else:
                    diagnostics.append("Vision requested but pack unavailable; measured-signal fallback used.")
            for index,observation in observations.items():
                if not isinstance(observation,dict): continue
                try:
                    from . import ocr
                    control.status("Reading HUD regions with local OCR",0.60)
                    observation["ocr"]=ocr.observe(source,observation["frame_times"],info,work,control,index,options["threads"])
                except (Cancelled,Interrupted): raise
                except Exception as exc: diagnostics.append("OCR unavailable: "+str(exc)[-400:])
            use_writer = options["features"]["context_evaluation"] or options["features"]["ai_titles"] or options["features"]["ai_descriptions"]
            if budget and use_writer and intelligence.installed(self.store.models,options["reasoning_model"]):
                control.status("Evaluating context with local text model",0.60)
                try:
                    with intelligence.open_model(self.store.models,options["reasoning_model"],control,options,vision=False) as model:
                        for index,candidate in enumerate(candidates[:budget]):
                            semantic[str(index)] = intelligence.evaluate(model,candidate,observations.get(str(index),[]),segments,
                                                                         recording["game"],options["metadata_language"],context(options))
                            if isinstance(observations.get(str(index)),dict):semantic[str(index)]['temporal']=observations[str(index)]
                            from .director import propose_sequence
                            narrative=propose_sequence(model,candidate,segments,semantic[str(index)],options)
                            if narrative:semantic[str(index)]['narrative']=narrative
                        diagnostics.extend(model.diagnostics)
                except (Cancelled,Interrupted):
                    raise
                except Exception as exc:
                    diagnostics.append("Text inference fallback: "+str(exc)[-1000:])
            accepted = []
            for index,candidate in enumerate(candidates):
                evaluation = semantic.get(str(index),{})
                if not options.get('basic_edit'):
                    visual=observations.get(str(index))
                    if not isinstance(visual,dict) or not evaluation.get('narrative'):
                        detail='; '.join(diagnostics) or 'Validated visual evidence and narrative decisions were not available.'
                        raise MediaError('Creative analysis could not be completed. No creative export was made. Reconfigure and retry, or explicitly choose Basic edit. '+detail)
                # Creative rejection is opt-in, needs actual contextual evidence and high confidence.
                if options["workflow"]!="Auto Edit" and options["features"]["creative_evaluation"] and evaluation and evaluation.get("interesting") is False and evaluation.get("confidence",0) >= 0.8 and observations.get(str(index)):
                    continue
                kind = evaluation.get("kind","general")
                if evaluation.get("confidence",0)>=0.7:
                    flag = {"action":"detect_action","conversation":"detect_funny","cinematic":"detect_cinematic"}.get(kind)
                    if flag and not options["features"][flag] and options["workflow"]!="Auto Edit":
                        continue
                candidate["semantic"] = evaluation
                candidate["observations"] = observations.get(str(index),[])
                if isinstance(candidate["observations"],dict):
                    evaluation["temporal"]=candidate["observations"]
                candidate["plan"] = make_plan(candidate,features,audio,segments,options,evaluation)
                accepted.append(candidate)
                if len(accepted)>=options["target_count"]:
                    break
            candidates = accepted
            if options.get("translation") and candidates and segments:
                control.status("Translating selected spoken moments locally",0.61)
                from .translation import require_approved, translate_segments, align_native
                require_approved(options)
                selected_speech=[s for s in segments if any(s["start"]<c["end"] and s["end"]>c["start"] for c in candidates)]
                translation_audit=[]
                try:
                    if options["translation_method"]=="Native Whisper translation":
                        native=transcribe(audio_path,self.store,options,control,work/"native-translation.json",True)
                        with intelligence.open_model(self.store.models,options["reasoning_model"],control,options,vision=False) as model:
                            translated,translation_audit=align_native(selected_speech,native,options["translation_target"],model)
                    else:
                        with intelligence.open_model(self.store.models,options["reasoning_model"],control,options,vision=False) as model:
                            translated,translation_audit=translate_segments(selected_speech,model,options["translation_target"],options["vocabulary"])
                except (Cancelled,Interrupted): raise
                except Exception as exc:
                    translated=[]
                    diagnostics.append("Translation withheld: "+str(exc)[-1000:])
                (work/"translation-audit.json").write_text(json.dumps(translation_audit,ensure_ascii=False,indent=2),encoding="utf-8")
            found = {"candidates": candidates, "segments": segments, "translation": translated,
                     "samples": len(features),"coarse_samples":coarse_samples,"dense_samples":len(dense), "audio_seconds": len(audio), "diagnostics":diagnostics}
            found["cache_key"]=key
            found["workflow"]=options["workflow"]
            cache.save(analysis_path,key,found)
            self.store.update_job(job["id"], checkpoint=json.dumps({"analysis": True, "candidates": len(candidates)}))
        candidates = found["candidates"]
        if not options.get('basic_edit') and any(not c.get('semantic',{}).get('narrative') or not isinstance(c.get('observations'),dict) for c in candidates):
            raise MediaError('Cached analysis lacks a validated creative plan. Retry analysis or explicitly choose Basic edit.')
        if not options["features"]["automatic_export"]:
            self.store.update_job(job["id"],state="done",progress=1,stage=f"{len(candidates)} validated editing plans saved; automatic export disabled",
                                  metrics=json.dumps({"exports":0,"plans":len(candidates),"wall_seconds":round(time.monotonic()-started,2)}))
            return
        exports = []
        for index, candidate in enumerate(candidates):
            control.gate()
            existing = self.store.rows("SELECT path FROM clips WHERE job_id=? AND start=? AND end=?", (job["id"], candidate["start"], candidate["end"]))
            if existing and Path(existing[0]["path"]).is_file():
                exports.append(existing[0]["path"])
                continue
            control.status(f"Rendering & validating clip {index+1} of {len(candidates)}", 0.62 + 0.36 * index / max(1, len(candidates)))
            destination = Path(options["export_dir"]) / f"signal-{recording['id']}-{job['id']}-{index+1:02}"
            from .quality import QualityError
            try:
                output, thumbnail, transcript, rendered = render(source, info, candidate, found["segments"], options,
                                                                 destination, control, found.get("translation"))
            except QualityError as exc:
                if not options["features"]["automatic_correction"]:
                    found.setdefault("diagnostics",[]).append("Rejected export: "+str(exc))
                    continue
                control.status("Correcting technical quality once with conservative composition")
                safe = {**options,"encoder":"CPU","layout":"Preserve gameplay"}
                try:
                    output,thumbnail,transcript,rendered = render(source,info,candidate,found["segments"],safe,destination/"corrected",control,found.get("translation"))
                    rendered["correction"] = str(exc)
                except QualityError as second:
                    found.setdefault("diagnostics",[]).append("Rejected after bounded correction: "+str(second))
                    continue
            if not options.get('basic_edit'):
                from .creative_quality import check_and_correct
                (output,thumbnail,transcript,rendered),candidate=check_and_correct((output,thumbnail,transcript,rendered),source,info,candidate,
                    found['segments'],options,Path(output).parent,control,found.get('translation'),self.store.models,work)
            copy = metadata(recording, transcript, candidate["start"], candidate["end"], options["metadata_language"])
            semantic = candidate.get("semantic",{})
            # Generated copy is a draft based on observed evidence, never a verified event label.
            from .intelligence import grounded_copy
            grounded,copy_reason=grounded_copy(semantic,candidate.get("observations"))
            if grounded:
                if options["features"]["ai_titles"] and semantic.get("title"):
                    copy["title"] = semantic["title"][:140]
                if options["features"]["ai_descriptions"] and semantic.get("description"):
                    copy["caption"] = semantic["description"][:1200]
                copy["metadata_method"] = "Local model draft from transcript and unverified ordered frames; review required"
            copy["metadata_validation"]=copy_reason
            from .director import resolve
            creative=resolve(options,semantic,transcript)['_resolved_mode']
            copy['creative_mode']=creative
            if creative=='Shitpost' and not grounded:
                copy['caption']='Original gameplay. The conversation keeps its own timing.' if transcript else 'Original gameplay, with room to breathe.'
            if not options["features"]["ai_titles"]:
                copy["title"] = ""
            if not options["features"]["ai_descriptions"]:
                copy["caption"] = ""
            if not options["features"]["hashtags"]:
                copy["hashtags"] = ""
            destination = Path(output).parent
            from .editor_summary import build as editor_summary
            summary=editor_summary(info,candidate,rendered,options,destination,found.get('diagnostics',[]))
            manifest = {"source": str(source), "source_sha256": recording["fingerprint"], "candidate": candidate,
                        "game": recording.get("game", ""), "editor_summary":summary,
                        "style": options["style"], "render": rendered, **copy, "transcript": transcript,
                        "review_required": True, "synthetic": "synthetic" in source.name.lower(),
                        "features":options["features"],"inference_diagnostics":found.get("diagnostics",[])}
            (destination / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            (destination / "metadata.txt").write_text(copy["title"] + "\n\n" + copy["caption"] + "\n\n" + copy["hashtags"], encoding="utf-8")
            from .publishing import packages
            packages(destination,copy)
            self.store.execute('''INSERT INTO clips(recording_id,job_id,start,end,score,evidence,path,thumbnail,title,caption,hashtags,transcript,style,created)
                                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                               (recording["id"], job["id"], candidate["start"], candidate["end"], candidate["score"],
                json.dumps({"signals": candidate["evidence"], "hash": candidate["hash"]}), str(output), str(thumbnail),
                                copy["title"], copy["caption"], copy["hashtags"], json.dumps(transcript, ensure_ascii=False), options["style"], time.time()))
            self.store.execute('UPDATE clips SET creative_mode=? WHERE path=?',(creative,str(output)))
            exports.append(str(output))
            self.store.update_job(job["id"], checkpoint=json.dumps({"analysis": True, "exported": index + 1}))
        if exports:
            from .game_session import validate_production
            produced = self.store.rows("SELECT recording_id FROM clips WHERE job_id=?", (job["id"],))
            validate_production(self.store, recording, produced)
        elapsed = time.monotonic() - started
        metrics = {"wall_seconds": round(elapsed, 2), "source_seconds": info["duration"],
                   "source_seconds_per_wall_second": round(info["duration"] / max(elapsed, 0.01), 2),
                   "peak_tree_rss_mb": round(control.peak_rss / 1024**2, 1), "samples": found["samples"],
                   "exports": len(exports),"peak_process_dedicated_vram_mb":round(control.peak_vram_mb,1),
                   "peak_gpu_engine_percent":round(control.peak_gpu_percent,1),
                   "note": "RSS includes app and worker children; Windows process GPU counters sampled during processing; paused time included."}
        self.store.update_job(job["id"], state='failed' if candidates and not exports else 'done', progress=1,
                              stage=f"{len(exports)} clips ready for review" if exports else (
                                  "Candidates failed export validation; see diagnostics" if candidates else
                                  "No highlights selected by current settings; use a manual highlight or Auto Edit"),
                              metrics=json.dumps(metrics))
        # Only SIGNAL-owned temporary audio is removed. Analysis is retained for recovery/audit.
        audio_path.unlink(missing_ok=True)

    def revise(self, job, recording, info, options, control, started):
        clip = self.store.rows("SELECT * FROM clips WHERE id=?", (options["_revision_clip_id"],))[0]
        control.status("Rendering caption revision; previous export retained", 0.15)
        previous = Path(clip["path"]).parent
        folder = Path(options["export_dir"]) / f"signal-revision-{clip['id']}-{job['id']}"
        candidate = dict(clip)
        if (previous/"edit-plan.json").exists():
            candidate["plan"] = json.loads((previous/"edit-plan.json").read_text(encoding="utf-8"))
        if options.get('_revision_plan'):
            candidate['plan']=options['_revision_plan']
        output, thumb, _, rendered = render(recording["path"], info, candidate, json.loads(clip["transcript"]), options, folder, control)
        manifest_path = previous / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
        manifest.update(transcript=json.loads(clip["transcript"]), captions_need_render=False,
                        previous_export=clip["path"], render=rendered,
                        title=clip["title"], caption=clip["caption"], hashtags=clip["hashtags"])
        (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        (folder / "metadata.txt").write_text(clip["title"] + "\n\n" + clip["caption"] + "\n\n" + clip["hashtags"], encoding="utf-8")
        from .publishing import packages
        packages(folder,{"title":clip["title"],"caption":clip["caption"],"hashtags":clip["hashtags"]})
        self.store.execute('INSERT INTO edit_versions(clip_id,path,instruction,created) VALUES(?,?,?,?)',
            (clip['id'],clip['path'],str(options.get('_revision_request','Caption revision')),time.time()))
        self.store.execute("UPDATE clips SET path=?,thumbnail=?,state='Review' WHERE id=?", (str(output), str(thumb), clip["id"]))
        self.store.update_job(job["id"], state="done", progress=1, stage="Caption revision ready for review",
                              metrics=json.dumps({"wall_seconds": round(time.monotonic()-started, 2), "peak_tree_rss_mb": round(control.peak_rss / 1024**2, 1)}))


def import_analytics(store, path):
    required = {"clip_id", "platform", "published"}
    fields = {"views": int, "likes": int, "comments": int, "shares": int, "watch_seconds": float, "completion": float, "followers": int}
    with open(path, encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not required <= set(reader.fieldnames or []):
            raise ValueError("CSV needs clip_id, platform, published. Missing metrics must be left blank.")
        entries = []
        for row in reader:
            clip_id = int(row["clip_id"])
            if not store.rows("SELECT id FROM clips WHERE id=?", (clip_id,)):
                raise ValueError(f"Unknown clip_id: {clip_id}")
            values = []
            for key, convert in fields.items():
                value = convert(row[key]) if row.get(key, "").strip() else None
                if value is not None and (value < 0 or (key == "completion" and value > 1)):
                    raise ValueError(f"Invalid {key}; completion uses 0–1, counts must be nonnegative.")
                if value is not None:
                    import math
                    if not math.isfinite(value):
                        raise ValueError(f"Invalid {key}: non-finite value")
                values.append(value)
            entries.append((clip_id, row["platform"], row["published"], *values, time.time()))
    with store.connection() as db:
        db.executemany("INSERT OR REPLACE INTO analytics(clip_id,platform,published,views,likes,comments,shares,watch_seconds,completion,followers,imported) VALUES(?,?,?,?,?,?,?,?,?,?,?)", entries)
    return len(entries)
