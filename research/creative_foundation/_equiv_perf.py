import json, shutil, tempfile, time
from pathlib import Path
from research.creative_foundation import analyze as A

REAL = A.CACHE
LIMIT = 45
RMS_TOLERANCE_DB = 0.5
results = {}

def mkenv(video):
    tmp = Path(tempfile.mkdtemp(prefix="cf_eq_"))
    trim = tmp / f"{video}_{LIMIT}.webm"
    A.run([A.FFMPEG, "-y", "-loglevel", "error", "-t", str(LIMIT), "-i", A.VIDEOS[video],
           "-c", "copy", str(trim)])
    A.VIDEOS[video] = str(trim)
    (tmp / "probe.json").write_text(json.dumps({"duration": LIMIT}), encoding="utf-8")
    return tmp

def rmsmap(audio):
    return {round(p["t"], 2): p["rms_db"] for p in audio["rms_env"]}

for video in ["zombie", "rust"]:
    tmp = mkenv(video)
    A.CACHE = tmp
    # separate (software)
    d1 = tmp / "sep"; d1.mkdir()
    (d1 / "probe.json").write_text(json.dumps({"duration": LIMIT}), encoding="utf-8")
    t0 = time.perf_counter(); cuts_s = A.stage_cuts(video, d1, True); audio_s = A.stage_audio(video, d1, True)
    t_sep = time.perf_counter() - t0
    # combined software
    d2 = tmp / "csw"; d2.mkdir()
    (d2 / "probe.json").write_text(json.dumps({"duration": LIMIT}), encoding="utf-8")
    t0 = time.perf_counter(); cuts_c, audio_c = A.stage_combined(video, d2, True, limit=LIMIT, hwaccel=None)
    t_csw = time.perf_counter() - t0
    # combined amf
    d3 = tmp / "camf"; d3.mkdir()
    (d3 / "probe.json").write_text(json.dumps({"duration": LIMIT}), encoding="utf-8")
    t0 = time.perf_counter(); cuts_a, audio_a = A.stage_combined(video, d3, True, limit=LIMIT, hwaccel="amf")
    t_camf = time.perf_counter() - t0

    eq_cuts = cuts_s["scene_times"] == cuts_c["scene_times"] == cuts_a["scene_times"]
    eq_sil = audio_s["silences"] == audio_c["silences"] == audio_a["silences"]
    ms, mc, ma = rmsmap(audio_s), rmsmap(audio_c), rmsmap(audio_a)
    common = set(ms) & set(mc) & set(ma)
    maxdiff = max((abs(ms[t] - mc[t]) for t in common), default=0.0)
    maxdiff_a = max((abs(ms[t] - ma[t]) for t in common), default=0.0)
    rms_eq = maxdiff <= RMS_TOLERANCE_DB and maxdiff_a <= RMS_TOLERANCE_DB
    passed = eq_cuts and eq_sil and rms_eq
    results[video] = dict(t_sep=round(t_sep, 2), t_csw=round(t_csw, 2), t_camf=round(t_camf, 2),
                          cuts=cuts_s["count"], sil=audio_s["silence_count"], rms=len(ms),
                          eq_cuts=eq_cuts, eq_sil=eq_sil, rms_common=len(common),
                          maxdiff_sw=round(maxdiff, 3), maxdiff_amf=round(maxdiff_a, 3),
                          rms_tolerance_db=RMS_TOLERANCE_DB, rms_eq=rms_eq, passed=passed)
    print(f"== {video} ==")
    print(f"  separate={t_sep:.1f}s  combined_sw={t_csw:.1f}s  combined_amf={t_camf:.1f}s")
    print(f"  cuts={cuts_s['count']} silences={audio_s['silence_count']} rms_pts={len(ms)}")
    print(f"  cuts_equal={eq_cuts} silences_equal={eq_sil} rms_common={len(common)} "
          f"maxdiff_sw={maxdiff:.3f}dB maxdiff_amf={maxdiff_a:.3f}dB (tol {RMS_TOLERANCE_DB})")
    print(f"  savings: sw={100*(1-t_csw/t_sep):.0f}%  amf={100*(1-t_camf/t_sep):.0f}%  "
          f"amf_vs_sw={100*(1-t_camf/t_csw):.0f}%")
    print(f"  EQUIVALENCE: {'PASS' if passed else 'FAIL'}")
    shutil.rmtree(tmp, ignore_errors=True)

out = Path("research/creative_foundation/_results"); out.mkdir(parents=True, exist_ok=True)
(out / "equiv_perf_45s.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
print(json.dumps(results, indent=2))