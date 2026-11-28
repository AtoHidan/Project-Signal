# gpt-oss-20b Runtime Validation Report

## Phase 3, Task 4

## 1. Decision Gate: BLOCKED

The controlled download of gpt-oss-20b-MXFP4.gguf failed checksum verification. The downloaded file does not match the published SHA-256. Runtime validation was not performed. No model was loaded.

## 2. Model Inventory

### Active Models (C:\Users\mitso\AppData\Local\SIGNAL\models\)
| Model | Size | Status |
|-------|------|--------|
| Qwen3-VL 8B (Q4_K_M + mmproj) | 5.5 GB | PROTECTED (active) |
| Whisper large-v3 (q5_0) | 1.0 GB | PROTECTED (active) |
| SmolVLM-500M | 0.5 GB | Retained (uncertain) |
| Qwen2.5-0.5B writer | 0.5 GB | Retained (uncertain) |
| SmolVLM small | 0.5 GB | Retained (uncertain) |
| llama-cpu runtime | ~50 MB | PROTECTED (runtime) |
| llama-vulkan runtime | ~50 MB | PROTECTED (runtime) |
| whisper-cpu runtime | ~50 MB | PROTECTED (runtime) |
| whisper-vulkan runtime | ~50 MB | PROTECTED (runtime) |

### Removed Models
| Model | Location | Size | Reason |
|-------|----------|------|--------|
| Qwen3-VL 4B (Q4_K_M + mmproj) | Active + Backup | 5.6 GB | Obsolete (replaced by 8B) |
| Duplicate weights (all models) | Backup directory | 10.6 GB | Verified redundant copies (hash match) |

### Disk Space
- Before cleanup: ~10.6 GB in backup model weights
- After cleanup: ~0 GB in backup model weights
- Reclaimed: ~10.6 GB

## 3. Download Attempt

### Artifact Details
- **Repository**: https://huggingface.co/ggml-org/gpt-oss-20b-GGUF
- **Filename**: gpt-oss-20b-MXFP4.gguf
- **Expected size**: 12,109,566,624 bytes (12.1 GB)
- **Expected SHA-256**: 27cd6c432c7672cb812a92f611cf3ba7bbc35928262bb1e1253ff4ee6ae35901

### Download Result
- **Downloaded size**: 15,446,447,424 bytes (14.39 GB)
- **Downloaded SHA-256**: 2D9DD3E837ED904AA6519760834DDF93A4220654B79EE25FBCB64D8F387C2963
- **Checksum match**: NO
- **Size match**: NO (3.3 GB larger than expected)

### Action Taken
- Corrupted file deleted
- No model loaded
- No runtime validation performed

### Possible Causes
1. Resume from corrupted partial download
2. HuggingFace Xet storage served different content
3. Network interruption during download
4. Redirect to a different file

## 4. Runtime Validation
NOT PERFORMED — checksum mismatch prevented model loading.

## 5. Configuration Results
NOT AVAILABLE — no model loaded.

## 6. Resource Measurements
NOT AVAILABLE — no model loaded.

## 7. Response Validation
NOT AVAILABLE — no model loaded.

## 8. Independent Review
Not performed (no automatic Supervisor agent available).

## 9. Working Application Preservation
- Native media executable: Preserved
- Backup executable: Preserved (SHA-256 verified)
- Qwen3-VL 8B: Protected
- Whisper large-v3: Protected
- All research artifacts: Preserved

## 10. Exact Next Authorized Action
Owner must re-approve download of gpt-oss-20b-MXFP4.gguf. Use a fresh download (not resume) with checksum verification. If checksum still fails, investigate HuggingFace repository integrity or try alternative download method.