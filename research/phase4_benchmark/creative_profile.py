"""Reusable creative profile integration for the experimental creative planning pipeline.

Loads signal.creative_profile/v1 from research/creative_foundation/creative_profile.json,
selects relevant techniques based on editing mode and footage context, and provides
them as flexible guidance to the model's creative reasoning. Profile parameters are
guidance, not rigid rules (per parameter_policy). Provenance is preserved end-to-end:
every applied technique is tagged source='learned' and recorded in model_evidence.

Research-side only; reads the creative profile read-only and never modifies it.
"""
from __future__ import annotations

import json
from pathlib import Path

PROFILE_PATH = Path(__file__).resolve().parents[1] / "creative_foundation" / "creative_profile.json"


def load_profile(path=PROFILE_PATH):
    """Load the creative profile JSON (signal.creative_profile/v1)."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def techniques_for_mode(profile, editing_mode):
    """Return technique ids relevant to an editing mode.

    Returns candidate guidance techniques, not a mandate. The model decides
    whether to apply each based on footage context and evidence.
    """
    modes = profile.get("editing_modes", {})
    comedy = profile.get("comedy_profile", {})

    if editing_mode == "comedy":
        return list(comedy.get("primary_techniques", []))

    if editing_mode not in modes:
        # Unknown/custom mode: all techniques are candidate guidance
        return [t["id"] for t in profile.get("techniques", [])]

    # All techniques are relevant guidance for any named mode; the model
    # selects which to apply based on evidence and footage context.
    return [t["id"] for t in profile.get("techniques", [])]


def build_guidance(profile, technique_ids, editing_mode, footage_context=None):
    """Build flexible guidance text for the model from selected techniques.

    Parameter ranges are presented as guidance (per parameter_policy), not
    rigid rules. Instructs the model to tag applied techniques source='learned'
    and to report applied_profile / applied_foundations in model_evidence.
    """
    techniques = {t["id"]: t for t in profile.get("techniques", [])}
    lines = []
    lines.append(f"Editing mode: {editing_mode}")
    lines.append("")
    lines.append(
        "Relevant creative techniques (flexible guidance, not rigid rules): "
        "Parameter ranges are guidance; deviate when narrative or audio context "
        "warrants, within safety budgets and guardrails."
    )
    for tid in technique_ids:
        t = techniques.get(tid)
        if not t:
            continue
        lines.append(f"- {t['name']} ({tid}): {t['description']}")
        for pname, prange in t.get("parameters", {}).items():
            if isinstance(prange, list) and len(prange) == 2:
                lines.append(f"  {pname}: {prange[0]} to {prange[1]} (guidance)")
            elif isinstance(prange, bool):
                lines.append(f"  {pname}: {prange}")
            else:
                lines.append(f"  {pname}: {prange}")
    if footage_context:
        lines.append("")
        lines.append("Footage context: " + str(footage_context))
    lines.append("")
    lines.append(
        "Apply techniques only where the evidence supports them. Tag each applied "
        "technique with source='learned'. In model_evidence, record "
        "applied_profile (schema version + profile id) and applied_foundations "
        "(list of applied technique ids)."
    )
    return "\n".join(lines)


def profile_summary(profile):
    """Return a compact summary for logging: schema, modes, techniques, policy."""
    return {
        "schema": profile.get("schema"),
        "editing_modes": list(profile.get("editing_modes", {}).keys()),
        "techniques": [t["id"] for t in profile.get("techniques", [])],
        "parameter_policy": profile.get("parameter_policy"),
    }
