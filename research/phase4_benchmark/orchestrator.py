"""Creative orchestrator: model-driven investigation + single-turn creative plan.

PLAN.md v2 Corr 3/4/5, req 1. The model is the ONLY decision-maker for what to
investigate (go-finer) and for the creative plan. There are NO silent retries
and NO manual creative corrections: the first autonomous attempt is preserved in
full (raw output + parse/validation result). An invalid action or plan is
recorded and stops that phase; it is never silently retried.

The MODEL CLIENT and the interval-inspection function are injectable so the
orchestrator is testable offline without model inference.
"""
import json
import re

from . import config

ACTION_RE = re.compile(r"\{.*\}", re.S)


class ModelClient:
    """Interface: chat(messages, max_tokens) -> {content, reasoning_content,
    finish_reason, usage}."""

    def chat(self, messages, max_tokens):
        raise NotImplementedError


def build_evidence_text(store, limit=400):
    rows = store.query(limit=limit)
    lines = []
    for r in rows:
        ts = r["timestamp_s"]
        lines.append(f"[{ts}s][{r['modality']}/{r['kind']}][{r['confidence']}] {r['text']}")
    return "\n".join(lines)


def _est_tokens(text):
    # conservative estimator ( Aristotle assessment: ~3.5 chars/token )
    return len(text) / 3.5


def evidence_token_budget(budget):
    """Deterministic evidence budget derived from declared runtime + caps.
    Does NOT change the controller/runtime; only bounds prompt assembly."""
    ctx = config.CONTROLLER_RUNTIME["ctx"]
    maxc = budget["controller_max_tokens_per_step"]
    overhead = 400  # system + tools + safety margin
    return max(512, ctx - overhead - maxc)


def _bound_text(text, token_budget):
    """Deterministic UNIFORM-COVERAGE truncation to fit token_budget. Selects
    evenly spaced lines across the whole timeline (first + last always kept) so
    the controller sees evidence spanning the ENTIRE footage despite the ctx
    limit. Full evidence is never deleted (store intact)."""
    lines = text.split("\n") if text else []
    total = len(lines)
    if total == 0:
        return "", {"truncated": False, "rows_used": 0, "rows_total": 0,
                    "token_budget": token_budget, "chars": 0, "est_tokens": 0.0}
    est = [_est_tokens(l) + 1 for l in lines]
    avg = sum(est) / total
    k = max(1, int(token_budget // avg)) if avg > 0 else total
    k = min(k, total)
    if k >= total:
        out, used, truncated, rows_used = text, sum(est), False, total
    else:
        idx = sorted({round(i * (total - 1) / (k - 1)) for i in range(k)}) if k > 1 else [0]
        kept = [lines[i] for i in idx]
        out = "\n".join(kept)
        used = sum(est[i] for i in idx)
        truncated, rows_used = True, len(idx)
    return out, {"truncated": truncated, "rows_used": rows_used, "rows_total": total,
                 "token_budget": token_budget, "chars": len(out), "est_tokens": round(used, 1)}


def build_evidence_text_bounded(store, token_budget, limit=400):
    text = build_evidence_text(store, limit=limit)
    return _bound_text(text, token_budget)


def parse_action(content):
    """Return (action_dict, error). Strict; no retry."""
    m = ACTION_RE.search(content or "")
    if not m:
        return None, "no JSON object found"
    try:
        obj = json.loads(m.group(0))
    except Exception as e:
        return None, f"JSON parse error: {e}"
    act = obj.get("action")
    if act in ("done", "final"):
        return obj, None
    if act == "inspect_media":
        iv = obj.get("interval")
        if not (isinstance(iv, list) and len(iv) == 2):
            return None, "inspect_media missing 'interval' [start,end]"
        try:
            s, e = float(iv[0]), float(iv[1])
        except Exception:
            return None, "interval not numeric"
        if s < 0 or e <= s:
            return None, "invalid interval"
        obj["_interval"] = (s, e)
        return obj, None
    if act == "query_evidence":
        if not obj.get("query"):
            return None, "query_evidence missing 'query'"
        return obj, None
    return None, f"unknown action '{act}'"


INVESTIGATION_TOOLS = """You may respond with EXACTLY ONE JSON object per turn:
- {"action":"inspect_media","interval":[<start_s>,<end_s>],"focus":"<what to determine>"}
- {"action":"query_evidence","query":"<text>"}
- {"action":"done"}
inspect_media performs NEW perception on the ORIGINAL media at the interval YOU choose (you decide; it is not chosen for you). Use it only when existing evidence is insufficient. When you have enough, output action=done."""


def run_investigation(model, store, logger, evidence_text, inspect_fn, source, info,
                      budget=None, max_steps=None):
    """Model-driven investigation. Returns summary dict. No silent retries: an
    invalid action is recorded and stops the loop. Zero inspections is logged as
    a limitation (not fabricated)."""
    budget = budget or config.BUDGETS
    max_steps = max_steps or budget["max_investigation_steps"]
    tb = evidence_token_budget(budget)
    if evidence_text is None:
        evidence_text, em = build_evidence_text_bounded(store, tb)
    else:
        evidence_text, em = _bound_text(evidence_text, tb)
    if logger:
        logger.log("evidence_bounded", actor="engineering", stage="investigation", **em)
    msgs = [{"role": "system", "content": "You investigate gameplay evidence to resolve uncertainty. You never invent details."},
            {"role": "user", "content": f"{INVESTIGATION_TOOLS}\n\nEVIDENCE:\n{evidence_text}"}]
    inspections = 0
    inspected_seconds = 0.0
    invalid = None
    steps = 0
    while steps < max_steps:
        steps += 1
        res = model.chat(msgs, budget["controller_max_tokens_per_step"])
        content = res.get("content", "")
        reasoning = res.get("reasoning_content", "")
        action, err = parse_action(content)
        if action is None:
            invalid = err
            # Channel diagnosis: an empty FINAL channel with private reasoning is
            # NOT a valid action. Reasoning is never parsed as the final action.
            channel = ("empty_final_with_reasoning" if (not content and reasoning)
                       else "empty_final" if not content else "non_json_final")
            store.log_first_attempt(steps, "investigation", content, 0, err,
                                    reasoning_content=reasoning,
                                    finish_reason=res.get("finish_reason"),
                                    usage=res.get("usage"))
            if logger:
                logger.log("investigation_invalid", actor="model", step=steps, error=err,
                           channel=channel, finish_reason=res.get("finish_reason"),
                           reasoning_chars=len(reasoning or ""),
                           note="recorded; no silent retry; reasoning not treated as action")
            break
        act = action["action"]
        if act in ("done", "final"):
            if logger:
                logger.log("investigation_done", actor="model", step=steps)
            break
        if act == "query_evidence":
            q = action.get("query")
            rows = store.query(text=q, limit=30)
            store.log_investigation(steps, "query_evidence", {"query": q}, [r["id"] for r in rows], True)
            summary = "\n".join(f"[{r['timestamp_s']}s][{r['modality']}/{r['kind']}] {r['text']}" for r in rows) or "(no matches)"
            msgs.append({"role": "assistant", "content": content})
            msgs.append({"role": "user", "content": f"TOOL RESULT (query_evidence):\n{summary}"})
            continue
        if act == "inspect_media":
            s, e = action["_interval"]
            if inspections >= budget["max_inspect_calls"] or inspected_seconds + (e - s) > budget["max_cumulative_inspected_seconds"]:
                store.log_investigation(steps, "inspect_media", {"interval": [s, e]}, [], False, "budget limit")
                msgs.append({"role": "assistant", "content": content})
                msgs.append({"role": "user", "content": "TOOL REJECTED: inspect budget reached. Use query_evidence or done."})
                continue
            inspections += 1
            inspected_seconds += (e - s)
            # MODEL decision -> logged as go-finer (req 3 / Corr 5)
            store.log_go_finer(steps, s, e, action.get("focus", ""), "model-elected finer investigation")
            if logger:
                logger.log("go_finer", actor="model", step=steps, interval=[s, e],
                           focus=action.get("focus", ""))
            ids = inspect_fn(s, e, action.get("focus", "")) or []
            store.log_investigation(steps, "inspect_media", {"interval": [s, e]}, ids, True,
                                    f"focus={action.get('focus','')}")
            new_txt = "\n".join(f"[{r['timestamp_s']}s][{r['modality']}/{r['kind']}] {r['text']}"
                                for r in store.query(limit=500) if r["id"] in ids) or "(no new observations)"
            msgs.append({"role": "assistant", "content": content})
            msgs.append({"role": "user", "content": f"TOOL RESULT (inspect_media NEW perception {s}-{e}s):\n{new_txt}"})
            continue
    if inspections == 0:
        store.set_meta("investigation_zero", "1")
        if logger:
            logger.log("investigation_limitation", actor="engineering",
                       note="model elected zero investigations; reported as limitation, not fabricated")
    return {"steps": steps, "inspections": inspections, "inspected_seconds": inspected_seconds,
            "invalid": invalid}


CREATIVE_OBJECTIVE = ("Produce a grounded creative edit decision for the segment. Decide what is "
                      "entertaining and how to present it. Do not fabricate events. Preserve uncertainty. "
                      "Withholding a creative decision is valid.")
OUTPUT_CONTRACT = """Output STRICT JSON only:
{"concept":"<one-paragraph creative concept>","kind":"action|conversation|cinematic|general",
 "spans":[{"start":<s>,"end":<e>,"speed":<0.75-1.0>,"replay":<bool>,"freeze":<0-2>,"zoom":<1-1.12>,"reason":"<why>"}],
 "zoom":<1-1.12>,"focus_x":<0.15-0.85>,"reason":"<rationale>",
 "audio_intent":"<music/sfx intent>","effects":["transition","visual","sfx"],
 "model_evidence":{"concepts":["..."]}}
Rules: spans must be in source chronological order; speed>1 is not allowed; only include fields you use.
FREEZE REPRESENTATION: a freeze is a held-frame EFFECT, not a zero-length span. Every span MUST have a valid source range with end >= start + 0.1 (seconds). To hold on a single moment, give that span a minimal valid source range around the moment (start=moment, end=moment+0.1) and set "freeze" to the desired hold length in seconds (0-2). NEVER set start==end; a zero-length span is invalid and will not be rendered."""


def run_creative(model, store, logger, evidence_text, objective=None, output_contract=None,
                 profile_guidance=None, moments=None, moment_guidance=None,
                 edits=None, edit_guidance=None):
    """Single-turn creative plan. First attempt preserved in full; NO retry.

    ``profile_guidance`` (when provided) is injected into the user prompt as
    flexible creative-technique guidance from the reusable creative profile.
    Profile parameters are guidance, not rigid rules; the model decides whether
    to apply each technique based on footage context and evidence, and records
    applied_profile / applied_foundations in model_evidence.

    ``moments`` (when provided) is a list of pre-selected contextual moments
    (setup, payoff, reaction, skilled gameplay, narrative significance) with
    provenance. ``moment_guidance`` is injected into the user prompt as flexible
    moment-selection guidance; the model decides which moments to use based on
    evidence and may record applied_moments in model_evidence.

    ``edits`` (when provided) is a list of pre-selected contextual editing
    decisions (cuts, pacing, transitions, zooms, replays, sound design,
    narrative structure) with provenance. ``edit_guidance`` is injected into
    the user prompt as flexible editing-decision guidance; the model decides
    which edits to apply based on evidence and may record applied_edits in
    model_evidence.

    The pre-selected moments list is bounded to the top 8 by score so the
    prompt never grows unboundedly with the number of detected moments.
    """
    objective = objective or CREATIVE_OBJECTIVE
    output_contract = output_contract or OUTPUT_CONTRACT
    tb = evidence_token_budget(config.BUDGETS)
    guidance = None
    gm = None
    if profile_guidance:
        g_est = _est_tokens(profile_guidance) + 1
        guidance_budget = max(128, min(g_est, tb // 4))
        guidance, gm = _bound_text(profile_guidance, guidance_budget)
        tb = tb - guidance_budget
    moment_guidance_bounded = None
    mm = None
    if moment_guidance:
        m_est = _est_tokens(moment_guidance) + 1
        moment_budget = max(128, min(m_est, tb // 4))
        moment_guidance_bounded, mm = _bound_text(moment_guidance, moment_budget)
        tb = tb - moment_budget
    edit_guidance_bounded = None
    em_ = None
    if edit_guidance:
        e_est = _est_tokens(edit_guidance) + 1
        edit_budget = max(128, min(e_est, tb // 4))
        edit_guidance_bounded, em_ = _bound_text(edit_guidance, edit_budget)
        tb = tb - edit_budget
    if evidence_text is None:
        evidence_text, em = build_evidence_text_bounded(store, tb)
    else:
        evidence_text, em = _bound_text(evidence_text, tb)
    if logger:
        logger.log("evidence_bounded", actor="engineering", stage="creative", **em)
        if gm:
            logger.log("profile_guidance_bounded", actor="engineering", stage="creative", **gm)
        if mm:
            logger.log("moment_guidance_bounded", actor="engineering", stage="creative", **mm)
        if em_:
            logger.log("edit_guidance_bounded", actor="engineering", stage="creative", **em_)
    parts = [objective, output_contract]
    if guidance:
        parts.append(guidance)
    if moment_guidance_bounded:
        parts.append(moment_guidance_bounded)
    if edit_guidance_bounded:
        parts.append(edit_guidance_bounded)
    parts.append(f"EVIDENCE:\n{evidence_text}")
    if moments:
        bounded_moments = sorted(moments, key=lambda m: m.get("score", 0), reverse=True)[:8]
        parts.append("PRE-SELECTED MOMENTS (engineered, for reference only; the model may accept or veto each):\n"
                     + "\n".join(f"- [{m['type']}] {m['start']}s-{m['end']}s score={m.get('score',0):.2f} {m.get('reason','')}" for m in bounded_moments))
    if edits:
        bounded_edits = sorted(edits, key=lambda e: e.get("score", 0), reverse=True)[:8]
        parts.append("PRE-SELECTED EDITING DECISIONS (engineered, for reference only; the model may accept or veto each):\n"
                     + "\n".join(f"- [{e['type']}] {e['start']}s-{e['end']}s score={e.get('score',0):.2f} {e.get('reason','')}" for e in bounded_edits))
    msgs = [{"role": "system", "content": "You are an experienced professional gameplay video editor and creative director. You prioritize entertainment, storytelling, meaningful moment selection, and purposeful editing over arbitrary effects. You select moments based on their narrative role (setup, payoff, reaction, skilled gameplay, narrative significance) and apply editing techniques (cuts, pacing, transitions, zooms, replays, sound design, narrative structure) only where they serve the story. Every effect must have a creative purpose. You reason ONLY over provided grounded evidence."},
            {"role": "user", "content": "\n\n".join(parts)}]
    res = model.chat(msgs, config.BUDGETS["controller_max_tokens_per_step"])
    raw = res.get("content", "")
    reasoning = res.get("reasoning_content", "")
    parsed, err = parse_action(raw) if raw.strip().startswith("{") else (None, "not a JSON object")
    if parsed is None:
        # try direct JSON parse of full content
        try:
            parsed = json.loads(raw)
            err = None
        except Exception:
            parsed = None
    store.log_first_attempt(1, "creative", raw, 1 if parsed is not None else 0, err,
                            reasoning_content=reasoning,
                            finish_reason=res.get("finish_reason"),
                            usage=res.get("usage"))
    if logger:
        logger.log("creative_first_attempt", actor="model", parsed_ok=parsed is not None,
                   error=err, chars=len(raw), finish_reason=res.get("finish_reason"),
                   reasoning_chars=len(reasoning or ""))
    return parsed, (parsed is not None), raw