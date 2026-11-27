"""Read-only hardware discovery and Windows process-specific GPU measurements."""
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import time


class GpuCounters:
    def __init__(self):
        self.query=None;self.counters={};self.error=None
        if os.name!="nt":
            self.error="Windows GPU counters unavailable";return
        try:
            self.pdh=ctypes.WinDLL("pdh")
            self.pdh.PdhOpenQueryW.argtypes=[wintypes.LPCWSTR,ctypes.c_size_t,ctypes.POINTER(wintypes.HANDLE)]
            self.pdh.PdhAddEnglishCounterW.argtypes=[wintypes.HANDLE,wintypes.LPCWSTR,ctypes.c_size_t,ctypes.POINTER(wintypes.HANDLE)]
            self.pdh.PdhCollectQueryData.argtypes=[wintypes.HANDLE]
            self.pdh.PdhGetFormattedCounterArrayW.argtypes=[wintypes.HANDLE,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD),ctypes.POINTER(wintypes.DWORD),ctypes.c_void_p]
            self.pdh.PdhCloseQuery.argtypes=[wintypes.HANDLE]
            query=wintypes.HANDLE()
            if self.pdh.PdhOpenQueryW(None,0,ctypes.byref(query)): raise OSError("PdhOpenQuery failed")
            self.query=query
            for key,path in {"dedicated":r"\GPU Process Memory(*)\Dedicated Usage","engine":r"\GPU Engine(*)\Utilization Percentage",
                             "adapter":r"\GPU Adapter Memory(*)\Dedicated Usage"}.items():
                handle=wintypes.HANDLE()
                if self.pdh.PdhAddEnglishCounterW(query,path,0,ctypes.byref(handle))==0: self.counters[key]=handle
            if not self.counters: raise OSError("No GPU counters available")
            self.pdh.PdhCollectQueryData(query)
        except Exception as exc:
            self.error=str(exc);self.close()

    def array(self,handle):
        class ValueUnion(ctypes.Union):
            _fields_=[("double",ctypes.c_double),("large",ctypes.c_int64)]
        class Value(ctypes.Structure):
            _fields_=[("status",wintypes.DWORD),("value",ValueUnion)]
        class Item(ctypes.Structure):
            _fields_=[("name",wintypes.LPWSTR),("data",Value)]
        size,count=wintypes.DWORD(),wintypes.DWORD()
        result=self.pdh.PdhGetFormattedCounterArrayW(handle,0x200,ctypes.byref(size),ctypes.byref(count),None)
        if result not in (0,-2147481646) and (result & 0xffffffff)!=0x800007d2: return []
        if not size.value: return []
        buffer=ctypes.create_string_buffer(size.value)
        if self.pdh.PdhGetFormattedCounterArrayW(handle,0x200,ctypes.byref(size),ctypes.byref(count),buffer): return []
        values=ctypes.cast(buffer,ctypes.POINTER(Item))
        return [(values[i].name,float(values[i].data.value.double)) for i in range(count.value) if values[i].data.status in (0,1)]

    def sample(self,pids=()):
        if not self.query: return {"available":False,"reason":self.error}
        self.pdh.PdhCollectQueryData(self.query)
        result={key:self.array(handle) for key,handle in self.counters.items()}
        def relevant(name): return any(name.startswith(f"pid_{pid}_") for pid in pids)
        dedicated=[value for name,value in result.get("dedicated",[]) if relevant(name)]
        engine=[value for name,value in result.get("engine",[]) if relevant(name)]
        return {"available":bool(result.get("adapter")),"process_dedicated_mb":sum(dedicated)/1024**2 if dedicated else 0,
                "process_gpu_engine_percent":min(100,sum(engine)) if engine else 0,
                "adapter_dedicated_mb":sum(value for _,value in result.get("adapter",[]))/1024**2}

    def close(self):
        if self.query:
            self.pdh.PdhCloseQuery(self.query);self.query=None

    def __del__(self):
        try: self.close()
        except Exception: pass


def adapters():
    """DXGI reports 64-bit dedicated VRAM sizes (Win32 AdapterRAM truncates at 4 GB)."""
    if os.name!="nt": return []
    import uuid
    class Guid(ctypes.Structure): _fields_=[("bytes",ctypes.c_ubyte*16)]
    class Luid(ctypes.Structure): _fields_=[("low",wintypes.DWORD),("high",wintypes.LONG)]
    class Desc(ctypes.Structure):
        _fields_=[("name",wintypes.WCHAR*128),("vendor",wintypes.UINT),("device",wintypes.UINT),("subsystem",wintypes.UINT),
                  ("revision",wintypes.UINT),("dedicated",ctypes.c_size_t),("system",ctypes.c_size_t),("shared",ctypes.c_size_t),
                  ("luid",Luid),("flags",wintypes.UINT)]
    def method(obj,index,restype,*types):
        address=ctypes.cast(obj,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents[index]
        return ctypes.WINFUNCTYPE(restype,ctypes.c_void_p,*types)(address)
    factory=ctypes.c_void_p()
    iid=Guid.from_buffer_copy(uuid.UUID("770aae78-f26f-4dba-a829-253c83d1b387").bytes_le)
    library=ctypes.WinDLL("dxgi")
    library.CreateDXGIFactory1.argtypes=[ctypes.POINTER(Guid),ctypes.POINTER(ctypes.c_void_p)]
    if library.CreateDXGIFactory1(ctypes.byref(iid),ctypes.byref(factory)): return []
    result=[]
    try:
        for index in range(16):
            adapter=ctypes.c_void_p()
            if method(factory,12,ctypes.c_long,wintypes.UINT,ctypes.POINTER(ctypes.c_void_p))(factory,index,ctypes.byref(adapter)): break
            try:
                desc=Desc()
                if method(adapter,10,ctypes.c_long,ctypes.POINTER(Desc))(adapter,ctypes.byref(desc))==0:
                    result.append({"name":desc.name,"dedicated_mb":desc.dedicated//1024**2,"vendor_id":desc.vendor,"software":bool(desc.flags&2)})
            finally: method(adapter,2,wintypes.ULONG)(adapter)
    finally: method(factory,2,wintypes.ULONG)(factory)
    return result


def discover():
    import psutil
    return {"cpu_logical":psutil.cpu_count(),"cpu_physical":psutil.cpu_count(logical=False),
            "ram_total_mb":psutil.virtual_memory().total//1024**2,"ram_available_mb":psutil.virtual_memory().available//1024**2,
            "adapters":adapters()}


def validate_backend(root,runtime,metrics,log):
    from .artifacts import sha256
    folder=Path(root)/runtime
    manifest=folder/"verified.json"
    names=[a["name"] for a in adapters() if not a["software"] and a["dedicated_mb"]>=1024]
    if (not metrics.get("gpu_counters_available") or metrics.get("peak_process_dedicated_vram_mb",0)<256 or
            metrics.get("peak_gpu_engine_percent",0)<1 or not any(name.casefold() in log.casefold() for name in names)):
        raise ValueError("GPU validation needs executed inference, process VRAM, GPU activity and device evidence")
    path=Path(root)/"backend-validation.json"
    data=json.loads(path.read_text()) if path.exists() else {}
    data[runtime]={"runtime_manifest_sha256":sha256(manifest),"adapters":adapters(),"measured":metrics,
                   "validated_at":time.time(),"inference_executed":True}
    path.write_text(json.dumps(data,indent=2),encoding="utf-8")


def choose_backend(root,requested="Auto",runtime="llama-vulkan",required_mb=6000,reserve_mb=2048):
    from .artifacts import sha256
    if requested=="CPU": return "CPU","CPU selected"
    folder=Path(root)/runtime
    if not (folder/"verified.json").exists(): return "CPU","Vulkan runtime not installed"
    try:
        evidence=json.loads((Path(root)/"backend-validation.json").read_text())[runtime]
        if not evidence.get("inference_executed") or evidence["runtime_manifest_sha256"]!=sha256(folder/"verified.json") or evidence["adapters"]!=adapters():
            return "CPU","GPU validation does not match current runtime/device"
    except (OSError,ValueError,KeyError): return "CPU","Vulkan inference has not passed validation"
    counters=GpuCounters()
    try: sample=counters.sample()
    finally: counters.close()
    total=max((a["dedicated_mb"] for a in adapters() if not a["software"]),default=0)
    if not sample.get("available"): return "CPU","Cannot verify available GPU memory"
    free=total-sample["adapter_dedicated_mb"]
    if free<required_mb+reserve_mb:
        return "CPU",f"GPU headroom guard: {free:.0f} MB free; {required_mb+reserve_mb:.0f} MB required"
    return "Vulkan",f"Validated Vulkan; {free:.0f} MB free with {reserve_mb} MB reserve"


def recommendations(mode,root):
    import psutil
    root=Path(root)
    values={"Light":{"threads":2,"cpu_percent":25,"memory_limit_mb":4096,"semantic_budget":1},
            "Balanced":{"threads":4,"cpu_percent":45,"memory_limit_mb":8192,"semantic_budget":3},
            "Unleashed":{"threads":8,"cpu_percent":75,"memory_limit_mb":12288,"semantic_budget":5}}[mode].copy()
    values["threads"]=min(values["threads"],max(1,psutil.cpu_count(logical=False) or 2))
    values["memory_limit_mb"]=min(values["memory_limit_mb"],max(2048,int(psutil.virtual_memory().available/1024**2)-4096))
    pack="qwen3vl8" if mode=="Unleashed" and (root/"qwen3vl8/verified.json").exists() else "qwen3vl" if mode!="Light" and (root/"qwen3vl/verified.json").exists() else "vision"
    values.update(vision_model=pack,reasoning_model=pack if pack!="vision" else "writer",backend="Auto")
    values["model"]="large-v3" if mode!="Light" and (root/"large-v3/verified.json").exists() else "small" if (root/"small/verified.json").exists() else "tiny"
    return values


def probe_inference(root,work,options,stopping=lambda:False):
    """Run actual local workloads; device discovery alone never enables acceleration."""
    from . import intelligence,models
    from .media import run,ffmpeg,MediaError
    root,work=Path(root),Path(work);work.mkdir(parents=True,exist_ok=True)
    results={}
    class Probe(Measurement):
        def gate(self,process=None):
            if stopping(): raise InterruptedError("Inference validation cancelled")
            super().gate(process)
    counters=GpuCounters()
    try: sample=counters.sample()
    finally: counters.close()
    free=max((a["dedicated_mb"] for a in adapters() if not a["software"]),default=0)-sample.get("adapter_dedicated_mb",0)
    if not sample.get("available") or free<6000: raise MediaError("GPU validation needs measurable GPU memory and at least 6 GB free")
    if models.installed(root,"large-v3") and (root/"whisper-vulkan/verified.json").exists():
        models.verify(root,"whisper-vulkan")
        audio=work/"validation-silence.wav"
        run([ffmpeg(),"-y","-loglevel","error","-f","lavfi","-i","anullsrc=r=16000:cl=mono","-t","3","-c:a","pcm_s16le",audio])
        measure=Probe()
        try:
            cli=next((root/"whisper-vulkan").rglob("whisper-cli.exe"))
            log=run([cli,"-m",root/"large-v3/ggml-large-v3-q5_0.bin","-f",audio,"-l","en","-t",str(options["threads"]),"-sns"],measure)
            results["whisper-vulkan"]=measure.result()
            validate_backend(root,"whisper-vulkan",results["whisper-vulkan"],log)
        finally: measure.close();audio.unlink(missing_ok=True)
    pack=options["vision_model"]
    if intelligence.installed(root,pack) and (root/"llama-vulkan/verified.json").exists():
        if pack=="qwen3vl8" and free<12000: raise MediaError("8B validation needs at least 12 GB free GPU memory")
        models.verify(root,"llama-vulkan")
        measure=Probe();model=intelligence.LocalModel(root,pack,measure,options["threads"],backend="Vulkan",vision=False,context=4096)
        try:
            with model:
                reply=model.request([{"role":"user","content":"Reply with the word OK."}],max_tokens=8)
                if not reply.strip(): raise RuntimeError("GPU inference returned no response")
            results["llama-vulkan"]=measure.result()
            validate_backend(root,"llama-vulkan",results["llama-vulkan"],model.runtime_log)
        finally: measure.close()
    if not results: raise MediaError("Install a matching model and Vulkan runtime first")
    (work/"gpu-inference-validation.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
    return results


class Measurement:
    """Inference benchmark/control adapter; includes cold startup and child process trees."""
    def __init__(self):
        self.gpu=GpuCounters();self.started=time.monotonic();self.last=0;self.peak_rss=0;self.peak_vram=0;self.peak_gpu=0
        self.gpu_available=False;self.cpu={};self.cpu_seconds=0;self.samples=0
    def gate(self,process=None):
        import psutil
        now=time.monotonic()
        if now-self.last<0.2: return
        self.last=now
        parent=psutil.Process();pids=[];rss=0
        for item in [parent,*parent.children(recursive=True)]:
            try:
                pids.append(item.pid);rss+=item.memory_info().rss
                times=item.cpu_times();value=times.user+times.system
                old=self.cpu.get(item.pid,value if item.pid==parent.pid else 0)
                self.cpu_seconds+=max(0,value-old);self.cpu[item.pid]=value
            except psutil.Error: pass
        self.peak_rss=max(rss,self.peak_rss)
        sample=self.gpu.sample(pids)
        if sample.get("available"):
            self.gpu_available=True
            self.peak_vram=max(self.peak_vram,sample["process_dedicated_mb"])
            self.peak_gpu=max(self.peak_gpu,sample["process_gpu_engine_percent"])
        self.samples+=1
    def status(self,*args): pass
    def result(self):
        return {"wall_seconds":round(time.monotonic()-self.started,2),"cpu_seconds":round(self.cpu_seconds,2),
                "peak_process_tree_rss_mb":round(self.peak_rss/1024**2,1),"gpu_counters_available":self.gpu_available,
                "peak_process_dedicated_vram_mb":round(self.peak_vram,1) if self.gpu_available else None,
                "peak_gpu_engine_percent":round(self.peak_gpu,1) if self.gpu_available else None,"samples":self.samples}
    def close(self): self.gpu.close()
