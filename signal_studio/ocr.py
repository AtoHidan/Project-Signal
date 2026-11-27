"""Optional offline Windows OCR. Cross-frame repetition is evidence, not certainty."""
import asyncio
import json
from pathlib import Path
import re
import sys

from .media import ffmpeg,run


async def read_image(path):
    from winrt.windows.globalization import Language
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage import StorageFile,FileAccessMode
    from winrt.windows.graphics.imaging import BitmapDecoder,BitmapPixelFormat,BitmapAlphaMode
    engine=OcrEngine.try_create_from_language(Language("en-US")) or OcrEngine.try_create_from_user_profile_languages()
    if engine is None: raise RuntimeError("No installed Windows OCR language is available")
    file=await StorageFile.get_file_from_path_async(str(Path(path).resolve()))
    stream=await file.open_async(FileAccessMode.READ)
    decoder=await BitmapDecoder.create_async(stream)
    bitmap=await decoder.get_software_bitmap_async(BitmapPixelFormat.BGRA8,BitmapAlphaMode.PREMULTIPLIED)
    try:
        result=await engine.recognize_async(bitmap)
        return [line.text for line in result.lines if len(line.text.strip())>=4]
    finally: bitmap.close();stream.close()


def recognize(config):
    """Child process only: models, OpenCV and OCR memory leave with this worker."""
    entries=[];method="RapidOCR PP-OCRv4 CPU"
    try:
        from rapidocr_onnxruntime import RapidOCR
        engine=RapidOCR(intra_op_num_threads=max(1,min(4,config.get("threads",2))),inter_op_num_threads=1,text_score=0.80)
        for item in config["images"]:
            result,_=engine(item["path"],use_cls=False)
            lines=[];details=[]
            for box,text,confidence in result or []:
                if len(text.strip())<4: continue
                lines.append(text[:240]);details.append({"text":text[:240],"confidence":round(float(confidence),3),"crop_box":box})
            entries.append({"time":item["time"],"region":item["region"],"lines":lines[:30],"details":details[:30]})
    except (ImportError,RuntimeError) as error:
        import winrt.runtime
        entries=[];method="Windows OCR fallback: "+str(error)[:100]
        winrt.runtime.init_apartment(winrt.runtime.ApartmentType.MULTI_THREADED)
        try:
            for item in config["images"]:
                entries.append({"time":item["time"],"region":item["region"],"lines":asyncio.run(read_image(item["path"]))[:30]})
        finally: winrt.runtime.uninit_apartment()
    repeated=[]
    for item in entries:
        for line in item["lines"]:
            normalized=re.sub(r"\W+","",line).casefold()
            if len(normalized)<8: continue
            if any(other["time"]!=item["time"] and any(re.sub(r"\W+","",s).casefold()==normalized for s in other["lines"]) for other in entries):
                if line not in repeated: repeated.append(line)
    return {"method":method,"frames":entries,"repeated_text":repeated[:20],
            "status":"OCR observations; repetition and confidence are not proof of game outcomes"}


def observe(source,times,info,work,control,index,threads=2):
    images=[]
    width,height=info["width"],info["height"]
    for frame_id,stamp in enumerate((times[0],times[-1])):
        for region,(x,y,w,h) in enumerate(((0,0,0.75,0.08),(0,0.40,0.28,0.58),(0.72,0.45,0.28,0.53))):
            crop=[int(v)//2*2 for v in (width*w,height*h,width*x,height*y)]
            path=Path(work)/f"ocr-{index}-{frame_id}-{region}.png"
            scale=min(2,2400/max(crop[:2]))
            run([ffmpeg(),"-y","-loglevel","error","-ss",str(stamp),"-i",source,"-frames:v","1","-vf",
                 f"crop={crop[0]}:{crop[1]}:{crop[2]}:{crop[3]},scale=iw*{scale}:ih*{scale}","-update","1",path],control)
            images.append({"path":str(path.resolve()),"time":stamp,"region":region})
    output=Path(work)/f"ocr-{index}-result.json"
    config=Path(work)/f"ocr-{index}-config.json"
    config.write_text(json.dumps({"images":images,"threads":threads,"output":str(output.resolve())}),encoding="utf-8")
    command=[sys.executable,"--ocr"] if getattr(sys,"frozen",False) else [sys.executable,"-m","signal_studio.ocr"]
    run([*command,config.resolve()],control)
    return json.loads(output.read_text(encoding="utf-8"))


def main(path):
    config=json.loads(Path(path).read_text(encoding="utf-8"))
    output=Path(config["output"])
    try:
        output.write_text(json.dumps(recognize(config),ensure_ascii=False,indent=2),encoding="utf-8")
    except Exception:
        import traceback
        output.with_suffix(".error.txt").write_text(traceback.format_exc(),encoding="utf-8")
        raise


if __name__=="__main__": main(sys.argv[1])
