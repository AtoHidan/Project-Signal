import json
import os
from pathlib import Path
import shutil
import subprocess
import time


class MediaError(RuntimeError):
    pass


def ffmpeg():
    override = os.environ.get("SIGNAL_FFMPEG")
    if override:
        return override
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError,RuntimeError):
        found=shutil.which("ffmpeg")
        if found:
            return found
        raise MediaError("FFmpeg is missing. Run dependency setup or reinstall the portable package.")


def spawn(args, **kwargs):
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
    process=subprocess.Popen([str(a) for a in args], **kwargs)
    try:
        from .process_guard import attach
        attach(process)
    except Exception:
        process.kill();process.wait();raise
    return process


def suspend_tree(process, suspended):
    import psutil
    try:
        parent = psutil.Process(process.pid)
        for child in [*parent.children(recursive=True), parent]:
            if child.pid not in suspended:
                try:
                    child.suspend()
                    suspended[child.pid] = child
                except psutil.NoSuchProcess:
                    pass
    except psutil.NoSuchProcess:
        pass


def resume_tree(suspended):
    import psutil
    for child in reversed(list(suspended.values())):
        try:
            child.resume()
        except psutil.Error:
            pass


def kill_tree(process):
    import psutil
    try:
        parent = psutil.Process(process.pid)
        for child in [*parent.children(recursive=True), parent]:
            try:
                child.kill()
            except psutil.NoSuchProcess:
                pass
    except psutil.NoSuchProcess:
        pass
    process.wait()


def run(args, control=None, cwd=None, log_path=None):
    """File-backed logs avoid pipe deadlocks and unbounded memory consumption."""
    import tempfile
    with tempfile.TemporaryFile() as log:
        process = spawn(args, stdout=log, stderr=log, cwd=cwd)
        try:
            while process.poll() is None:
                if control:
                    control.gate(process)
                time.sleep(0.15)
            log.seek(0, 2)
            size = log.tell()
            log.seek(max(0, size - 16000))
            output = log.read().decode("utf-8", "replace")
            if log_path:
                Path(log_path).write_text(output, encoding="utf-8")
            if process.returncode:
                raise MediaError(output[-6000:] or f"Media tool exited {process.returncode}")
            return output
        finally:
            if process.poll() is None:
                kill_tree(process)


def probe(path):
    """PyAV probes the same libav media metadata without a system FFprobe install."""
    import av
    try:
        with av.open(str(path)) as container:
            videos = container.streams.video
            if not videos:
                raise MediaError("This file contains no video stream.")
            video = videos[0]
            duration = float(container.duration / av.time_base) if container.duration else float((video.duration or 0) * (video.time_base or 0))
            if duration <= 0:
                raise MediaError("No reliable duration. The recording may be incomplete.")
            rate = float(video.average_rate or video.guessed_rate or 30)
            return {"duration": duration, "width": video.width, "height": video.height,
                    "fps": rate, "codec": video.codec_context.name,
                    "audio": [{"index": s.index, "ordinal": i, "codec": s.codec_context.name,
                               "channels": s.codec_context.channels, "rate": s.codec_context.sample_rate,
                               "title": s.metadata.get("title", f"Audio {i + 1}")}
                              for i, s in enumerate(container.streams.audio)],
                    "bytes": Path(path).stat().st_size, "mtime_ns": Path(path).stat().st_mtime_ns}
    except MediaError:
        raise
    except Exception as exc:
        raise MediaError(f"Cannot open recording: {exc}") from exc


def ensure_space(path, required=0, reserve_gb=2):
    folder = Path(path)
    folder.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(folder).free
    needed = required + reserve_gb * 1024**3
    if free < needed:
        raise MediaError(f"Not enough free space: {free / 1024**3:.1f} GB available; {needed / 1024**3:.1f} GB needed including reserve.")


def ingest(store, path, stable_seconds=3, gate=lambda: None):
    from .store import fingerprint
    path = Path(path).resolve()
    if path.suffix.lower() not in {".mp4", ".mkv", ".mov", ".webm", ".avi"}:
        raise MediaError("Import MP4, MKV, MOV, WebM or AVI recordings.")
    if not path.is_file():
        raise MediaError("Recording does not exist.")
    before = (path.stat().st_size, path.stat().st_mtime_ns)
    deadline = time.monotonic() + stable_seconds
    while time.monotonic() < deadline:
        gate()
        time.sleep(0.1)
    if os.name == "nt":
        # Exclude files held open for writing by OBS/LIVE Studio, even during a quiet period.
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.CreateFileW(str(path), 0x80000000, 1, None, 3, 0, None)
        if handle == wintypes.HANDLE(-1).value:
            raise MediaError("File is locked or still being recorded. Retry after recording stops.")
        kernel.CloseHandle(handle)
    if before != (path.stat().st_size, path.stat().st_mtime_ns):
        raise MediaError("Recording is still changing. Import it after recording stops.")
    info = probe(path)
    digest = fingerprint(path, gate)
    if before != (path.stat().st_size, path.stat().st_mtime_ns):
        raise MediaError("Recording changed during import. Please retry later.")
    existing = store.rows("SELECT id FROM recordings WHERE fingerprint=?", (digest,))
    if existing:
        store.execute('UPDATE recordings SET hidden=0 WHERE id=?',(existing[0]['id'],))
        return existing[0]["id"], False
    rid = store.execute("INSERT INTO recordings(path,fingerprint,name,info,added) VALUES(?,?,?,?,?)",
                        (str(path), digest, path.stem, json.dumps(info), time.time()))
    return rid, True


def capabilities():
    import platform
    import psutil
    output = run([ffmpeg(), "-hide_banner", "-encoders"])
    hw = run([ffmpeg(), "-hide_banner", "-hwaccels"])
    # Compilation support is distinct from an actual functioning driver.
    return {"ffmpeg": ffmpeg(), "amf_compiled": "h264_amf" in output,
            "vulkan_compiled": "vulkan" in hw, "cpu": True,
            "logical_cpu_threads":psutil.cpu_count(),"ram_gb":round(psutil.virtual_memory().total/1024**3,1),
            "system":platform.system(),"architecture":platform.machine()}


def test_amf():
    try:
        run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
             "color=s=256x256:d=0.2", "-c:v", "h264_amf", "-f", "null", "-"])
        return True, "AMD AMF successfully encoded test frames."
    except Exception as exc:
        return False, str(exc)[-1200:]
