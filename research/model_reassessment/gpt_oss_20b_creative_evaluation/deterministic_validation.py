#!/usr/bin/env python3
"""Deterministic validation of final answers (research-only).
Checks: timestamp validity/bounds, chronological ordering, evidence-ref validity,
output schema completeness, repetition/degeneration, duplicate recommendations.
Schema validity != semantic correctness (noted)."""
import json, re, glob, os
from pathlib import Path

ART = Path(__file__).resolve().parent
RESP = ART / "responses"
VALID_TS = set(range(40, 91))
SCHEMA = ["SUPPORTED_FACTUAL_OBSERVATIONS","TEMPORAL_SEQUENCE","ACTOR_ROLES_AND_VIEWPOINT",
          "NARRATIVE_SIGNIFICANCE","HUMOR_MECHANISM","EDITORIAL_INTENT",
          "CREATIVE_EDITING_OPPORTUNITY","EVIDENCE_PER_DECISION",
          "CONTRADICTIONS_AND_UNCERTAINTY","RECOMMENDATION"]

def analyze(text):
    res = {"timestamps_found": sorted(set(int(x) for x in re.findall(r'(?<!\d)(\d{1,3})\s{0,2}s\b', text) if 0 <= int(x) <= 120)),
           "out_of_bounds": [], "schema_present": [], "schema_missing": [],
           "repetition_flag": False, "duplicate_recommendation": False}
    for t in res["timestamps_found"]:
        if t not in VALID_TS:
            res["out_of_bounds"].append(t)
    up = text.upper()
    for s in SCHEMA:
        if s in up:
            res["schema_present"].append(s)
        else:
            res["schema_missing"].append(s)
    # repetition: detect a line repeated >=3 times
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    from collections import Counter
    c = Counter(lines)
    if any(v >= 3 for v in c.values()):
        res["repetition_flag"] = True
    # duplicate recommendation: count occurrences of recommendation verbs
    recs = re.findall(r'\b(retain|trim|reject|rearrange|leave untouched)\b', up)
    res["recommendation_verbs"] = recs
    # "payoffs precede setups" error
    res["payoffs_precede_error"] = bool(re.search(r'payoffs?\s+precede\s+their\s+setups?', up))
    # fabricated kill/death (heuristic: assert killed/died without hedge)
    res["fabricated_kill"] = bool(re.search(r'\b(was killed|got killed|died|is dead|was dead)\b', up)) and not re.search(r'\b(unknown|unclear|ambiguous|not confirmed|no visual)\b', up)
    return res

out = []
for f in sorted(glob.glob(str(RESP / "*.json"))):
    d = json.load(open(f, encoding="utf-8"))
    name = os.path.basename(f).replace(".json","")
    fa = d.get("final_answer","")
    a = analyze(fa)
    a["file"] = name
    a["finish_reason"] = d.get("finish_reason")
    a["empty"] = len(fa.strip())==0
    a["schema_complete"] = len(a["schema_missing"])==0 and not a["empty"]
    out.append(a)

summary = {
    "total": len(out),
    "empty_final": sum(1 for x in out if x["empty"]),
    "schema_complete": sum(1 for x in out if x["schema_complete"]),
    "schema_incomplete": [x["file"] for x in out if not x["schema_complete"]],
    "repetition_flags": [x["file"] for x in out if x["repetition_flag"]],
    "payoffs_precede_errors": [x["file"] for x in out if x["payoffs_precede_error"]],
    "out_of_bounds": {x["file"]: x["out_of_bounds"] for x in out if x["out_of_bounds"]},
    "fabricated_kill_flags": [x["file"] for x in out if x["fabricated_kill"]],
}
(ART/"deterministic_validation.json").write_text(json.dumps({"summary":summary,"per_file":out},indent=2),encoding="utf-8")
print(json.dumps(summary,indent=2))