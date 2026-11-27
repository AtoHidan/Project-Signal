"""Invoked as a child process so model memory is returned to the OS after each job."""
import json
import math
import os
from pathlib import Path
import sys
import wave


def main(args):
    audio, model, output, language, threads, task = args[:6]
    config=json.loads(Path(args[6]).read_text(encoding="utf-8")) if len(args)>6 else {}
    if Path(model).name=="large-v3":
        from .speech_cpp import transcribe
        from .media import MediaError
        try:
            return transcribe(audio,model,output,language,int(threads),task,config)
        except (RuntimeError,OSError) as exc:
            if config.get("backend")!="Vulkan": raise
            transcribe(audio,model,output,language,int(threads),task,{**config,"backend":"CPU"})
            path=Path(output);data=json.loads(path.read_text(encoding="utf-8"))
            data["fallback_reason"]="Vulkan failed; CPU used: "+str(exc)[-1500:]
            path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
            return
    if task=="translate" and "turbo" in Path(model).name.lower():
        raise ValueError("Whisper Turbo is not trained for translation. Use a validated multilingual non-Turbo model.")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["OMP_NUM_THREADS"] = threads
    from faster_whisper import WhisperModel
    engine = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=int(threads), num_workers=1, local_files_only=True)
    result = []
    import numpy as np
    detected = language
    # Bound decoded audio to three minutes, even for multi-hour recordings.
    with wave.open(audio, "rb") as stream:
        if stream.getframerate() != 16000 or stream.getnchannels() != 1 or stream.getsampwidth() != 2:
            raise ValueError("Transcription input must be 16 kHz mono PCM16 WAV.")
        frames, position = stream.getnframes(), 0
        while position < frames:
            stream.setpos(position)
            raw = stream.readframes(16000 * 180)
            values = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
            offset = position / 16000
            automatic=language in {"auto","mixed"}
            segments, info = engine.transcribe(values, language=None if automatic else language,
                                               task=task, multilingual=automatic, beam_size=5,
                                               vad_filter=True, word_timestamps=task == "transcribe",
                                               condition_on_previous_text=False, hallucination_silence_threshold=2,
                                               hotwords=config.get("vocabulary","") or None,
                                               language_detection_segments=3, language_detection_threshold=0.8)
            detected = info.language
            for segment in segments:
                if segment.no_speech_prob > 0.65 or segment.avg_logprob < -1.25:
                    continue
                a, b = segment.start + offset, segment.end + offset
                if result and b <= result[-1]["end"] + 0.15:
                    continue
                cue_language, language_probability = language, 1.0
                if automatic:
                    snippet=values[max(0,int(segment.start*16000)):min(len(values),int(segment.end*16000))]
                    if len(snippet)>=8000:
                        cue_language,language_probability,_=engine.detect_language(audio=snippet,language_detection_segments=1,language_detection_threshold=0.8)
                    else:
                        cue_language,language_probability="unknown",0.0
                result.append({"start": a, "end": b, "text": segment.text.strip(),
                               "language":cue_language if not automatic or language_probability>=0.7 else "unknown",
                               "language_probability":round(language_probability,3) if automatic else None,
                               "language_evidence":"detected" if automatic else "user-selected",
                               "confidence": round(math.exp(min(0, segment.avg_logprob)), 3),
                               "uncertain": segment.avg_logprob < -0.43 or any(w.probability<0.55 for w in (segment.words or [])),
                               "words": [{"start": w.start+offset, "end": w.end+offset, "word": w.word, "probability": w.probability} for w in (segment.words or [])]})
            if position + len(values) >= frames:
                break
            position += 16000 * 178
    Path(output).write_text(json.dumps({"language": detected,"language_mode":language,"task":task, "segments": result}, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
