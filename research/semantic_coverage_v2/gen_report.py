import json, os
base = r"${USER_HOME}\AppData\Local\Temp\kilo"
outdir = os.path.join(base, "semantic_coverage_v2")
windows = [(40,50),(50,60),(60,70),(70,80),(80,90)]
results = [json.load(open(os.path.join(outdir, "window_%d_%d.json" % (a,b)), encoding="utf-8")) for a,b in windows]
summary = json.load(open(os.path.join(outdir, "coverage_summary.json"), encoding="utf-8"))

report = "# Task 21E — Continuous Semantic Coverage (40-90s)\n\n"
report += "## 1. Execution Summary\nAnalyzed 40-90s in five 10-second windows using balanced perception contract. One model instance kept loaded across all requests. Window 70-80 truncated (finish=length). All others completed without truncation.\n\n"
report += "## 2. Technical Configuration\n- Model: Qwen3VL-8B, llama-server Vulkan, B2 config\n- Windows: 40-50, 50-60, 60-70, 70-80, 80-90\n- Max tokens: 1536, temp 0.2\n- Frames: 3 per window\n- Evidence: transcript + OCR/HUD (included in prompt)\n\n"
report += "## 3. Window Results\n"
for r in results:
    report += "\n### Window %s\n" % r["window"]
    report += "- Finish: %s, Tokens: %s, Time: %ss\n" % (r["finish_reason"], r["usage"].get("total_tokens"), r["processing_s"])
    report += "- Transcript: %s\n" % r["transcript"][:200]
    report += "- Response (first 600 chars): %s\n" % r["raw_response"][:600]
report += "\n## 4. Performance and Resources\n"
report += "- Total processing: %ss\n" % summary["total_processing_s"]
report += "- Baseline RAM: 13.808GB, Peak RAM: ~13.9GB, Post-cleanup RAM: %sGB\n" % summary["post_cleanup_ram"]["ram_used_gb"]
report += "- Window 70-80 truncated at 1536 tokens (finish=length)\n"
report += "\n## 5. Artifacts\n"
report += "- Windows: semantic_coverage_v2/window_40_50.json ... window_80_90.json\n"
report += "- Summary: semantic_coverage_v2/coverage_summary.json\n"
report += "- Server log: semantic_coverage_v2/server.log\n"
report += "- Report: semantic_coverage_v2/report.md\n"
report += "- Source hash: ab4b8952... (unchanged)\n"
report += "- Checkpoint 4a35c1b: preserved\n"
with open(os.path.join(outdir, "report.md"), "w", encoding="utf-8") as f:
    f.write(report)
print("report saved")

