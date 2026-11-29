# Adaptive, Hardware-Agnostic Resource Management

**Status:** Mandatory production requirement. Documented now; implementation deferred.
**Scope:** Applies to all SIGNAL capture, understanding, editing, and production
workloads on any supported machine.

## Requirement
Production resource management MUST be adaptive and hardware-agnostic. The system
MUST automatically determine safe resource reserves and workload sizes from
detected hardware capabilities and real-time system pressure.

It MUST NOT hardcode:
- numeric memory/VRAM/disk limits,
- GPU vendors or vendor-specific code paths,
- model residency or placement decisions,
- processing/thread/runtime settings,

around the developer's specific PC. Any value observed on the development
machine is a development safeguard only and MUST NOT become a production default.

## Development safeguards vs production policy
The current 4 GiB RAM / 4 GiB commit / 2 GiB VRAM thresholds enforced by
`SafetyController` (`research/phase4_benchmark/config.py` -> `resource_safety`)
are **development safeguards only**. They exist to protect the developer's
machine during research runs. They are not the production resource policy and
MUST NOT be shipped as fixed production limits.

## Mandatory capabilities
1. **Capability detection.** Detect CPU core count, total/available RAM, commit
   (RAM + pagefile), GPU adapter(s), dedicated and shared VRAM, and supported
   decode/encode APIs (e.g. D3D11VA, AMF, Vulkan, VA-API) at runtime.
2. **Dynamic reserve computation.** Derive minimum free-memory reserves from
   detected totals and current pressure, not from constants. Reserves MUST
   scale with machine size and workload.
3. **Workload sizing.** Choose batch sizes, frame counts, concurrency, and
   model/runtime selection from detected capability and live pressure.
4. **Model residency.** Decide residency/eviction (CPU vs GPU, unload/reload)
   from measured VRAM/RAM headroom and model size, never from a fixed
   developer-specific placement.
5. **Real-time backpressure.** Sample pressure continuously; degrade, queue, or
   abort safely when derived reserves are breached. Never relax a derived
   reserve to make a run pass.
6. **Codec/runtime portability.** Select decode/encode and runtimes by
   capability probe with explicit, logged fallback. Keep Windows capture and
   desktop integrations behind platform interfaces; do not infer Linux support.
7. **No vendor branches.** No `if vendor == ...` logic. Behavior MUST be
   capability-driven and identical in structure across vendors.
8. **Telemetry.** Record detected capabilities, derived reserves, chosen
   workloads, and pressure samples so decisions are auditable and reproducible.
9. **Configuration.** Production config MUST express policy (objectives,
   safety margins) and MUST accept runtime capability input; it MUST NOT embed
   machine-specific constants.

## Acceptance criteria
- On a machine with different CPU/RAM/GPU/VRAM, the system starts and runs
  without source changes and without machine-specific config edits.
- No numeric memory/VRAM/disk limit, GPU vendor name, model residency rule, or
  processing setting is hardcoded in production code paths.
- Reserves and workloads are demonstrably derived from detected capability and
  live pressure (logged).
- Breach behavior is safe (degrade/abort) and never silently bypassed.
- Windows-only integrations remain behind platform interfaces.

## Non-goals (this document)
- No implementation, refactor, or config change is authorized by this document.
- Development safeguards remain in place unchanged until implementation.
- No new dependencies, model downloads, or production modifications.

## References
- `research/phase4_benchmark/safety.py` (SafetyController, current dev guard)
- `research/phase4_benchmark/config.py` (`SAFETY` from PoC `resource_safety`)
- `research/creative_foundation/creative_profile.json` (`resource_budgets`)
- `signal_studio/media.py` (`capabilities()` capability probe)