# Task 6.2 — VideoRAG Source-Code Investigation

**Inspected repository:** `https://github.com/HKUDS/VideoRAG`
**Exact inspected revision:** `c412a093a820ef7a0e0dda31076ed871136198b3` (shallow clone of default branch; commit retrieved 2026-11-28).
**Method:** Source retrieval + static inspection only. No model downloads, no dependency installation, no third-party code execution, no inference, no training, no production changes. The repository was cloned read-only into a temp directory and read with file tools; nothing was run.
**Comparison baseline:** `research/pipeline_reassessment/01_existing_pipeline_audit.md` (SIGNAL, revision `90df346`).

> Scope note: only VideoRAG was investigated. The repo also contains a `Vimo-desktop/` component; it was **not** investigated beyond noting its license, per the single-repository / single-target scope.

---

## 1. Repository layout (relevant parts)

```
VideoRAG/                         (root, LICENSE = dual MIT + NonCommercial)
  VideoRAG-algorithm/             ← the actual algorithm (investigated)
    videorag/
      videorag.py                 VideoRAG dataclass: insert_video / ainsert / aquery
      _op.py                      chunking, entity extraction, videorag_query
      _llm.py                     LLM/embedding configs (OpenAI/Azure/Ollama/DeepSeek)
      _splitter.py, _utils.py, base.py, prompt.py
      _storage/                   JsonKVStorage, NanoVectorDB*, NetworkXStorage, neo4j
      _videoutil/                 split.py, asr.py, caption.py, feature.py
    examples/                     process_videos_deepseek.py, query_videos_deepseek.py
  Vimo-desktop/                   (NOT investigated)
```

Source permalinks (at `c412a09`):
- `VideoRAG-algorithm/videorag/videorag.py` — orchestration
- `VideoRAG-algorithm/videorag/_op.py` — retrieval + query construction
- `VideoRAG-algorithm/videorag/_videoutil/{split,asr,caption,feature}.py` — media I/O
- `VideoRAG-algorithm/videorag/_storage/vdb_nanovectordb.py` — vector stores incl. video-segment ImageBind store
- `VideoRAG-algorithm/videorag/_llm.py` — model providers
- `VideoRAG-algorithm/videorag/prompt.py` — graphrag-derived prompts

---

## 2. Actual execution flow

```mermaid
graph TD
    subgraph INGEST["insert_video (videorag.py:202-301)"]
      A[video_path_list] --> B[split_video<br/>30s segments, 5 rough frames, mp3 audio]
      B --> C[speech_to_text<br/>faster-whisper large-v3 per segment]
      B --> D[saving_video_segments<br/>mp4 subclips]
      B --> E[segment_caption<br/>MiniCPM-V-2.6 over 5 frames + transcript]
      C --> F[merge_segment_information<br/>Caption+Transcript+frame_times+time]
      D --> F
      E --> F
      F --> G[(video_segments KV: per-video segment dicts)]
      G --> H[video_segment_feature_vdb.upsert<br/>ImageBind VISION embedding per segment]
      G --> I[get_chunks -> chunking_by_video_segments]
      I --> J[extract_entities<br/>LLM -> entity/relationship KG]
      J --> K[(NetworkX graph + entities_vdb + chunks_vdb + text_chunks)]
    end
    subgraph QUERY["aquery mode=videorag (_op.py:580-744)"]
      Q[query] --> R[chunks_vdb.query top_k<br/>text-embedding-3-small]
      Q --> S[_refine_entity_retrieval_query -> entities_vdb.query]
      S --> T[_find_most_related_segments_from_entities<br/>1-hop graph expansion]
      Q --> U[_refine_visual_retrieval_query -> video_segment_feature_vdb.query<br/>ImageBind TEXT vs VISION]
      R --> V[union retrieved segments]
      T --> V
      U --> V
      V --> W[_filter_single_segment<br/>LLM yes/no per rough caption]
      W --> X[retrieved_segment_caption<br/>MiniCPM-V fine re-caption @15 frames + keywords]
      X --> Y[build CSV table + chunk context -> system prompt]
      Y --> Z[best_model_func -> final answer]
    end
```

### Stage-by-stage: input → processing → output → retained / discarded

**Ingest (videorag.py:202-301).**
- `split_video` (`split.py:10-59`): input video → fixed **30 s** segments (`video_segment_length=30`); per segment `np.linspace(0, dur, 5, endpoint=False)` rough frame times; extracts mp3 audio per segment. Last segment <5 s merged. **Discards:** nothing at split time — every segment is kept and processed; no content-based selection.
- `speech_to_text` (`asr.py:8-30`): per-segment faster-whisper large-v3 → transcript string with `[start->end]` lines. Missing audio → empty string.
- `segment_caption` (`caption.py:17-43`): MiniCPM-V-2.6 over the 5 rough frames **plus the transcript** → one caption string per segment. Frames resized to 1280×720.
- `merge_segment_information` (`caption.py:45-54`): per segment `{content: "Caption:…\nTranscript:…", transcript, frame_times[5], time:"start-end"}`.
- `video_segment_feature_vdb.upsert` (`vdb_nanovectordb.py:93-126`): **ImageBind-Huge** VISION embedding (dim 1024) per segment mp4 → persistent vector DB.
- `get_chunks` + `chunking_by_video_segments` (`_op.py:68-178`): pack segment `content` into ≤1200-token chunks, each chunk records `video_segment_id` list (traceability back to segments).
- `extract_entities` (`_op.py:356-484`): graphrag-style LLM extraction → typed entities + weighted relationships; merges into a NetworkX graph (`NetworkXStorage`) and an entity vector DB; entity descriptions summarized if >500 tokens.

**Query (`videorag_query`, `_op.py:580-744`). Three parallel retrieval paths:**
1. **Naive text RAG** — `chunks_vdb.query(query, top_k)` over text-embedding-3-small chunk vectors; truncated to `naive_max_token_for_text_unit=12000`.
2. **Entity/KG path** — rewrite query (`_refine_entity_retrieval_query`) → `entities_vdb.query` → for each entity, 1-hop neighbours + `node_degree` ranking → `_find_most_related_segments_from_entities` maps chunks→`video_segment_id`s (`_op.py:487-545`).
3. **Visual path** — rewrite query (`_refine_visual_retrieval_query`) → **ImageBind TEXT** embedding queried against **ImageBind VISION** segment embeddings (`vdb_nanovectordb.py:128-142`, `better_than_threshold=-1` i.e. always returns top_k = `segment_retrieval_top_k`, default **4**).

Then: union of entity+visual segments → **LLM yes/no filter** per rough caption (`filtering_segment` prompt via `cheap_model_func`, `_op.py:302-320,666-697`); if none remain, all retrieved segments are kept (`_op.py:694-696`) → **fine re-caption** with MiniCPM-V at **15 frames** + extracted keywords (`retrieved_segment_caption`, `caption.py:56-88`) → build a CSV table (`video_name,start,end,content`) + chunk context → inject into `videorag_response` system prompt → `best_model_func` produces the answer.

---

## 3. Input/output representations

| Stage | Input | Output representation |
|-------|-------|----------------------|
| Split | video file | 30 s subclips (mp4) + per-segment mp3 + 5 frame timestamps |
| ASR | segment mp3 | transcript text `[s->e] text` |
| Caption (rough) | 5 frames + transcript | one caption string |
| Segment record | caption+transcript+times | `{content, transcript, frame_times[5], time}` (KV) |
| Segment feature | segment mp4 | ImageBind 1024-d VISION vector (persistent) |
| Chunk | segment contents | ≤1200-token text chunk with `video_segment_id[]` |
| KG | chunks | typed entity nodes + weighted edges (NetworkX) + entity vectors |
| Retrieval | query | ranked chunk ids, entity-mapped segment ids, visual segment ids |
| Fine caption | 15 frames + keywords | detailed query-focused caption per surviving segment |
| Reasoning input | CSV table + chunks | `videorag_response` system prompt → answer |

---

## 4. Important algorithms & implementation details

- **Fixed-time segmentation, not content-aware.** 30 s windows with 5 uniformly spaced frames (`split.py:29,42`). No scene/motion detection; no early semantic filtering.
- **Dual embedding spaces.** Text uses `text-embedding-3-small` (1536-d) for chunks/entities; video segments use **ImageBind-Huge** (1024-d) for cross-modal VISION↔TEXT retrieval (`feature.py`, `vdb_nanovectordb.py:93-142`). This is the key architectural difference: a *query-conditioned cross-modal nearest-neighbour* retriever over the whole video.
- **Entity knowledge graph (graphrag-derived).** LLM extracts `(entity,type,description)` and `(source,target,description,strength)`; merges/summarizes; supports 1-hop expansion + degree ranking (`_op.py:181-545`, `prompt.py:9-110`).
- **Three-way retrieval union** (text chunks ∪ entity-graph segments ∪ visual segments) then **LLM relevance filter** then **query-focused re-captioning** at higher frame density (15 vs 5).
- **Persistent memory.** Everything is written to `working_dir` (JsonKVStorage, NanoVectorDB `.json`, NetworkX graph) and reused; `insert_video` skips already-indexed videos (`videorag.py:207-209`); LLM responses cached (`enable_llm_cache`).
- **Pluggable LLM/embedding** via `LLMConfig` (`_llm.py`): `openai_config` (gpt-4o + text-embedding-3-small), `azure_openai_config`, `ollama_config` (local: gemma2 + nomic-embed-text), `deepseek_bge_config` (DeepSeek + BAAI/bge-m3 via SiliconFlow).

---

## 5. Information retained vs discarded

**Retained:** every 30 s segment is captioned, transcribed, embedded, and indexed — there is **no pre-selection discard** at ingest. Fine re-captioning re-reads actual pixels at 15 frames for the *retrieved* segments, conditioned on the query + keywords. Persistent indices survive across runs.

**Discarded / lossy:**
- Visual: only 5 frames/segment at ingest (rough), 15 at fine re-caption; frames resized to 1280×720 (rough) — fine detail between samples is never seen.
- Audio: reduced to a transcript string; non-speech audio, speaker identity, tone are not represented (no diarization).
- The LLM yes/no filter (`_op.py:666-697`) *can* drop retrieved segments, but with an explicit fallback to keep all if none pass — so it is a soft filter, not a hard recall gate.
- Entity extraction is bounded by `entity_extract_max_gleaning=1` and 500-token summaries; the graph is lossy by construction.

---

## 6. Direct comparison against SIGNAL

| Dimension | SIGNAL (audit `90df346`) | VideoRAG (`c412a09`) |
|-----------|--------------------------|----------------------|
| Selection philosophy | **Heuristic-first**: `select_candidates` weighted motion/scene/audio score + hard threshold + `target_count≤20` *before any model runs* (W1) | **Index-first, query-conditioned**: all segments captioned+embedded; selection happens at query time via cross-modal NN + LLM filter with keep-all fallback |
| Visual sampling | 160×96 gray ≤2 fps coarse; 3–6 frames/window | 5 frames/segment rough (1280×720), 15 frames fine re-caption |
| Audio | RMS/second only (no semantics) | Whisper transcript (still no diarization/tone) |
| Persistent evidence | ephemeral dicts + `clips.evidence` blob; **no typed/reusable store** (W4) | persistent KV + vector DBs + KG on disk, reusable across queries |
| Cross-modal retrieval | none (per-candidate isolation) | ImageBind VISION↔TEXT NN over whole video |
| Reasoning input | compressed **text** view (`_evidence_view`, <18 KB) (W3) | CSV of query-focused fine captions + retrieved chunks |
| Recall control | fixed heuristic gate (earliest irreversible filter) | query-time retrieval top_k + soft LLM filter |
| Representation mismatch risk | Qwen dict vs non-Qwen list (W2) | uniform segment dict + uniform embedding store |

**Does VideoRAG "understand before selecting"?** Partially. At ingest it **understands everything** (caption+transcript+embedding for every segment) and defers selection to query time — directly the opposite of SIGNAL's early heuristic gate. However, its *understanding* is itself bounded (5 frames/segment, transcript-only audio), and final selection still passes through an LLM yes/no filter. So it removes SIGNAL's W1 premature-recall problem but introduces its own fixed-sampling ceiling (analogous to W5) and a query-time LLM filter that, while soft, is still a selection step.

---

## 7. Potentially reusable architectural techniques (mapped to SIGNAL weaknesses)

| Technique (VideoRAG source) | Addresses SIGNAL | Reusability |
|------------------------------|------------------|-------------|
| **Index-first, defer selection to query time** (`insert_video` indexes all; `videorag_query` selects) | **W1** premature candidate selection | Architectural pattern — independently implementable |
| **Persistent segment/evidence store** (JsonKV + NanoVectorDB + NetworkX on disk) | **W4** no persistent typed evidence | Reimplement with SIGNAL's own storage; pattern is MIT |
| **Cross-modal query→segment retrieval** (ImageBind VISION/TEXT NN) | W1, per-candidate isolation | Technique reusable; **ImageBind weights are NonCommercial** — must substitute a commercially usable embedder |
| **Query-focused fine re-captioning** (15 frames + keywords, `retrieved_segment_caption`) | W3 text-only director; W5 sparse frames | Reimplement using SIGNAL's existing local VLM (Qwen3-VL) — no ImageBind needed |
| **Entity/relationship KG over segments** (`extract_entities`, graphrag prompts) | W4; cross-candidate grounding | Reimplement; prompts derived from microsoft/graphrag (check its license) |
| **Three-way retrieval union + keep-all fallback** (`_op.py:652-697`) | W1 recall | Reimplement as a recall strategy |
| **Pluggable LLMConfig** (`_llm.py`) incl. Ollama/local | local AMD deployment | Pattern reusable; SIGNAL already has local llama.cpp |

---

## 8. Licensing & local deployment limitations

**Licensing (root `LICENSE`, dual):**
- **Framework architecture / concepts: MIT** — independently implementable.
- **Current implementation as-is: NonCommercial only**, because it hard-integrates **ImageBind (Attribution-NonCommercial-ShareAlike 4.0)** in both components. MiniCPM is Apache-2.0 (commercial OK). The license explicitly says replacing ImageBind with a commercial-friendly model changes the terms and the architecture stays MIT.
- **graphrag-derived prompts** (`prompt.py:1-4`) originate from `microsoft/graphrag` — its license must be checked separately before reuse (not verified here; flagged).

**External API dependencies:** default `openai_config` calls OpenAI (gpt-4o + text-embedding-3-small); `deepseek_bge_config` calls DeepSeek + SiliconFlow. These are **network/paid** and out of scope for SIGNAL's Auto-Free local constraints. An `ollama_config` (local) exists but still expects Ollama, not SIGNAL's llama.cpp server.

**AMD / local Windows deployment blockers (source-observed):**
- **Hard CUDA dependency:** `imagebind_model.imagebind_huge(pretrained=True).cuda()` (`vdb_nanovectordb.py:94,129`) and `torch.cuda.empty_cache()` (`caption.py:40,86`) — will fail on AMD/RX 6800 XT without a CUDA device. ImageBind has no ROCm path in this code.
- **Model paths hardcoded** to `./MiniCPM-V-2_6-int4`, `./faster-distil-whisper-large-v3` (relative), requiring manual placement.
- **`multiprocessing` + `spawn`** and per-segment `VideoFileClip` re-opens — heavy, not integrated with SIGNAL's resource `Control` gating.
- No use of SIGNAL's existing Vulkan/llama.cpp runtime; the caption model is a separate MiniCPM load.

---

## 9. Verified findings vs hypotheses

**Verified (read directly from source at `c412a09`):**
- Fixed 30 s segmentation, 5 rough / 15 fine frames; Whisper ASR; MiniCPM-V captioning; ImageBind segment embeddings; graphrag entity KG; three-way retrieval + LLM filter + keep-all fallback; persistent on-disk stores; pluggable LLM configs; CUDA-hard ImageBind; NonCommercial ImageBind license; MIT architecture.

**Hypotheses / not verified (no execution):**
- Actual retrieval quality or whether the LLM filter drops important segments in practice (not run).
- `microsoft/graphrag` prompt license terms (not fetched — out of single-repo scope).
- Real AMD failure mode (inferred from `.cuda()` calls, not executed).
- ImageBind/ MiniCPM exact VRAM footprint on 16 GB (not measured).

---

## 10. Component-level recommendations

| Component | Recommendation | Rationale |
|-----------|----------------|-----------|
| Index-first / defer-selection architecture | **ADOPT (pattern)** | Directly targets W1; MIT-architecture, independently implementable |
| Persistent evidence store (KV + vector + graph on disk) | **ADAPT** | Targets W4; reimplement on SIGNAL's SQLite/JSON + local embeddings, not NanoVectorDB/ImageBind |
| ImageBind cross-modal retrieval | **REIMPLEMENT (substitute embedder)** | Technique valuable, but ImageBind is NonCommercial + CUDA-only; use a commercial/local AMD-capable embedder |
| Query-focused fine re-captioning (15 frames + keywords) | **ADAPT** | Targets W3/W5; reuse SIGNAL's Qwen3-VL, no new runtime |
| Entity/relationship KG (graphrag prompts) | **INVESTIGATE FURTHER** | Useful for cross-candidate grounding; resolve graphrag prompt license first |
| Three-way retrieval union + keep-all fallback | **ADOPT (pattern)** | Improves recall over a single hard gate |
| MiniCPM-V caption model as-is | **REJECT** | CUDA-hard, separate model load, redundant with SIGNAL's VLM |
| OpenAI/DeepSeek/SiliconFlow API configs | **REJECT** | Paid/network; violates Auto-Free local constraint |
| Full VideoRAG runtime integration | **REJECT (for now)** | NonCommercial + CUDA blockers; adopt techniques, not the runtime |

**Overall determination:** VideoRAG is **not** a drop-in superior pipeline for SIGNAL, and this analysis does not assume it is. Its implemented techniques — index-first selection, persistent evidence stores, query-conditioned cross-modal retrieval, and query-focused re-captioning — are architecturally **relevant and partially reusable** against SIGNAL's W1 (premature selection), W3 (text-only director), W4 (no persistent evidence), and W5 (sparse sampling). Direct runtime reuse is blocked by ImageBind's NonCommercial + CUDA-only constraints; the durable value is the **MIT-licensed architectural pattern**, reimplemented with SIGNAL's own local, AMD-capable, Auto-Free components.

---

*Static source analysis of VideoRAG at `c412a093a820ef7a0e0dda31076ed871136198b3`. No code executed, no models downloaded, no dependencies installed. Items not verifiable by source alone are marked as hypotheses. SIGNAL checkpoints preserved; no main merge.*