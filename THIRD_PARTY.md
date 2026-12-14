# Dependencies and model licenses

SIGNAL’s own source is licensed under [MIT](LICENSE), with exclusions described in [LICENSE-SCOPE.md](LICENSE-SCOPE.md). Dependencies and third-party assets retain their own licenses, including the [Inter font](signal_studio/assets/Inter-LICENSE.txt).
The Windows portable distribution dynamically loads Qt; it is not statically linked.
Optional Whisper, vision and text model weights are not bundled in the portable
package. The small MIT-licensed Silero VAD model ships with faster-whisper for
speech activity detection, as listed below.
The v0.3 package also includes the Apache-2.0 PP-OCRv4 detection/recognition and
text-direction models distributed by RapidOCR. These small OCR models run in a
disposable CPU worker. Optional large speech/vision/text weights remain separate.

| Component | Purpose | License / source |
| --- | --- | --- |
| Qt for Python / PySide6 / Shiboken | Native widgets and multimedia preview | LGPLv3 / GPLv3, [Qt licensing](https://doc.qt.io/qtforpython-6/licenses.html), [source](https://code.qt.io/cgit/pyside/pyside-setup.git/) |
| FFmpeg bundled by imageio-ffmpeg | Decode, filters, captions, H.264 encoding | This build enables GPL components including libx264. See the bundled FFmpeg license and build configuration; [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg), [FFmpeg source](https://ffmpeg.org/download.html), [FFmpeg legal](https://ffmpeg.org/legal.html) |
| PyAV | Media metadata | BSD-3-Clause; dynamically bundled libav libraries have separate LGPL/GPL licenses. [Source](https://github.com/PyAV-Org/PyAV) |
| faster-whisper / CTranslate2 | Offline speech recognition | MIT; [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [CTranslate2](https://github.com/OpenNMT/CTranslate2) |
| Silero VAD model in faster-whisper | Speech activity detection | MIT; [source](https://github.com/snakers4/silero-vad) |
| NumPy | Sampled-frame and audio calculations | BSD-3-Clause; [source](https://github.com/numpy/numpy) |
| psutil | Child processes and memory measurements | BSD-3-Clause; [source](https://github.com/giampaolo/psutil) |
| ONNX Runtime | Local VAD execution | MIT; [source](https://github.com/microsoft/onnxruntime) |
| Hugging Face Hub / tokenizers | Local model infrastructure | Apache-2.0; [Hub](https://github.com/huggingface/huggingface_hub), [tokenizers](https://github.com/huggingface/tokenizers) |
| Whisper tiny / base / small converted by Systran | Optional multilingual weights | MIT; [tiny](https://huggingface.co/Systran/faster-whisper-tiny), [base](https://huggingface.co/Systran/faster-whisper-base), [small](https://huggingface.co/Systran/faster-whisper-small) |
| llama.cpp b12777 CPU runtime | Optional short-lived local inference | MIT; [source](https://github.com/ggml-org/llama.cpp/tree/b12777), included LLVM OpenMP notice has its own terms |
| SmolVLM-500M-Instruct Q8 GGUF / projector | Optional selective frame descriptions | Apache-2.0; [converted model](https://huggingface.co/ggml-org/SmolVLM-500M-Instruct-GGUF), [original](https://huggingface.co/HuggingFaceTB/SmolVLM-500M-Instruct) |
| Qwen2.5-0.5B-Instruct Q5_K_M GGUF | Optional context/copy draft model | Apache-2.0; [model and license](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) |
| Qwen3-VL 4B / 8B Q4_K_M and Q8 projector | Optional gameplay and language models | Apache-2.0; [4B](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct-GGUF), [8B](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct-GGUF) |
| Full Whisper Large-v3 Q5 | Optional local transcription/native translation research | MIT; [converted weights](https://huggingface.co/ggerganov/whisper.cpp), [upstream](https://github.com/openai/whisper) |
| whisper.cpp b5907, ggml Vulkan | Bundled application-local speech runtime | MIT; [source](https://github.com/ggml-org/whisper.cpp/tree/b5907) |
| Microsoft Visual C++ CRT / OpenMP | Existing VS redistributable DLLs beside speech runtime | Unmodified redistributables; [terms/list](https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution) |
| RapidOCR / PP-OCRv4 | Offline HUD OCR worker | Apache-2.0; [RapidOCR](https://github.com/RapidAI/RapidOCR), [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) |
| OpenCV / Pillow / pyclipper | OCR image handling and geometry | Apache-2.0 / HPND / MIT; notices included |
| Shapely / GEOS | OCR text-region geometry | BSD-3-Clause / LGPL-2.1-or-later; replaceable DLLs and notices included |
| PyWinRT | Windows OCR fallback | MIT; [source](https://github.com/pywinrt/pywinrt) |

Original package metadata, license texts and bundled Qt license material are included
in the portable distribution where available. Qt DLLs remain replaceable in `_internal`.
No restrictions are imposed on debugging modifications to those libraries.
For redistribution, supply the applicable corresponding FFmpeg/Qt source and build
instructions as required by their licenses. This initial package is intended for
the requested personal local use; source links alone are not a complete GPL source offer.
See the [exact binary review and evaluated alternative](docs/DISTRIBUTION-REVIEW.md).

## Validation media

- `synthetic-arena.mkv`: original procedural test animation generated by
  [make_sample.py](scripts/make_sample.py). Original graphics and generated tones, MIT.
  Its English speech is explicitly synthetic Windows text-to-speech, not streamer speech.
- Greek speech fixture: one **Google FLEURS** `el_gr` validation recording, row 0,
  id 1560. [Dataset](https://huggingface.co/datasets/google/fleurs),
  [dataset license](https://huggingface.co/datasets/google/fleurs/blob/main/README.md).
  CC BY 4.0, credited to the FLEURS authors. Kept in the development samples only.
  Mixed-language validation concatenates that unmodified Greek audio with synthetic
  English speech and silence. It is a test fixture, not a gameplay reaction.
- The Wikimedia pronunciation file was investigated but could not be downloaded;
  it is not included or used.
# v0.4 additions

The bundled Inter font is licensed under the SIL Open Font License 1.1; its full
notice is included beside the font in `signal_studio/assets/Inter-LICENSE.txt`.
PyAudioWPatch/PortAudio provides user-mode WASAPI audio capture (MIT/PortAudio
licenses); notices and version metadata are included in the release inventory.
SIGNAL's new scalable silver/violet artwork is application source artwork.
Wikimedia audio is optional and separately rights-filtered; per-asset provenance
is retained with the export. Public availability does not grant unrestricted use.

