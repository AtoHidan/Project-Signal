# GPU Video Decode Verification (AMD RX 6800 XT / RDNA2)

Method: Windows PDH `\GPU Engine(*)\Utilization Percentage`, grouped by `engtype_*`,
sampled during a 15 s zombie 4K AV1 decode (`-t 15 -i zombie -f null -`). Per-PID
attribution is unavailable for the ffmpeg process (0 engine instances enumerated for
its PID), so totals are summed over all PIDs; background processes contribute a
baseline (see confound). Corroborated by ffmpeg's own decoder-selection log.

## Counter instance names (evidence)

Engine instances are named like:
`pid_<pid>_luid_..._phys_0_eng_12_engtype_Video Decode 1`,
`..._eng_14_engtype_Video Codec 0`, `..._eng_15_engtype_Video Codec 1`.
On this AMD platform the `Video Decode` engine reads **0%** even when hardware decode
is active; the VCN decode load appears under **`Video Codec 0`**.

## Measured peaks (all PIDs, 15 s clip)

| Path | Wall | Video Codec 0 (VCN) | Video Decode | 3D (background) |
|------|------|---------------------|--------------|-----------------|
| software | 10.1 s | ~31% (background) | 0% | ~32–49% |
| d3d11va | 10.0 s | ~92% | 0% | ~26% |
| amf | 7.6 s | ~101% | 0% | ~10% |

## ffmpeg decoder log (amf)

```
[vist#0:0/av1 @ ...] Selecting decoder 'av1_amf' because of requested hwaccel method amf
[AMF @ ...] AMF initialisation succeeded via D3D11.
Stream #0:0 -> #0:0 (av1 (av1_amf) -> wrapped_avframe (native))
```

## Conclusion

- Hardware AV1 **decode** is real and used by both `d3d11va` and `amf` (VCN
  `Video Codec 0` ~92–101%); software does not saturate VCN.
- `amf` is the fastest decode path (7.6 s vs 10.1 s software, ~25–34%).
- **Verify with `Video Codec 0` (VCN), not `Video Decode`** (0% on this platform).

## Confounds

- All-PIDs summation includes background GPU use (desktop/browser); the amf-vs-software
  delta plus the ffmpeg `av1_amf` log are the reliable signals.
- Per-PID GPU attribution is not available for ffmpeg via PDH on this driver.
- 15 s sample only; full-video perf not measured (not authorized).