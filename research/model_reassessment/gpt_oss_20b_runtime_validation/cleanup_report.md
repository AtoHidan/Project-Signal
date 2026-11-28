# Cleanup Report

## Models Removed

### Obsolete (replaced by newer version)
| Model | Location | Size | Reason |
|-------|----------|------|--------|
| Qwen3-VL 4B (Q4_K_M) | Active | 2,381.59 MB | Replaced by Qwen3-VL 8B |
| Qwen3-VL 4B mmproj (Q8_0) | Active | 432.94 MB | Replaced by Qwen3-VL 8B mmproj |
| Qwen3-VL 4B (Q4_K_M) | Backup | 2,381.59 MB | Duplicate of active (hash verified) |
| Qwen3-VL 4B mmproj (Q8_0) | Backup | 432.94 MB | Duplicate of active (hash verified) |

### Redundant (verified duplicate copies)
| Model | Location | Size | Reason |
|-------|----------|------|--------|
| Qwen3-VL 8B (Q4_K_M) | Backup | 4,794.87 MB | Duplicate of active (hash verified) |
| Qwen3-VL 8B mmproj (Q8_0) | Backup | 717.44 MB | Duplicate of active (hash verified) |
| Whisper large-v3 (q5_0) | Backup | 1,031.06 MB | Duplicate of active (hash verified) |
| SmolVLM-500M (Q8_0) | Backup | 416.57 MB | Duplicate of active (hash verified) |
| SmolVLM mmproj (Q8_0) | Backup | 103.74 MB | Duplicate of active (hash verified) |
| Qwen2.5-0.5B writer (Q5_K_M) | Backup | 498.00 MB | Duplicate of active (hash verified) |

## Total Reclaimed
- ~10.6 GB from backup directory
- ~2.8 GB from active (obsolete 4B model)
- Total: ~13.4 GB

## Protected (not removed)
- Qwen3-VL 8B + mmproj (active)
- Whisper large-v3 (active)
- SmolVLM-500M (active, uncertain status)
- Qwen2.5-0.5B writer (active, uncertain status)
- SmolVLM small (active, uncertain status)
- llama-cpu/vulkan runtimes (active)
- whisper-cpu/vulkan runtimes (active)
- Native media executable and backup
- All research artifacts and reports

## Backup Directory
- Directory preserved (non-model contents intact)
- verified.json files preserved
- Runtime DLLs preserved
- Only model weight files (.gguf, .bin) removed