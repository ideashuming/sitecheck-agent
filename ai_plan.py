#!/usr/bin/env python3
"""AI fix-it plan generation for SiteCheck.

Primary inference: Nebius Token Factory (OpenAI-compatible API) - this is
the Nebius Power-Up integration. The model reads the raw checkup results
and writes a plain-language fix-it plan for a small-business owner.

Fallback chain (always labelled in the output, never silent):
  1. Nebius Token Factory   (NEBIUS_API_KEY set)
  2. ASI:One LLM            (ASI1_API_KEY set)
  3. Local rule-based plan  (no key / any API failure) - clearly marked
     "rule-based fallback" so judges and users can tell it apart from
     real model inference.

Env (never commit real keys):
  NEBIUS_API_KEY   Nebius Token Factory key
  NEBIUS_MODEL     Public model id from the Nebius catalog
                   (default: zai-org/GLM-5.4 - verify in the catalog)
  NEBIUS_BASE_URL  default https://api.tokenfactory.nebius.com/v1/
  ASI1_API_KEY     ASI:One API key (fallback inference)
"""
import os

from sitecheck import summarize

NEBIUS_BASE_URL = os.getenv("NEBIUS_BASE_URL", "https://api.tokenfactory.nebius.com/v1/")
NEBIUS_MODEL = os.getenv("NEBIUS_MODEL", "zai-org/GLM-5.4")

PROMPT_TEMPLATE = """You are SiteCheck, a friendly website auditor for small businesses.
Below is an automated SEO + AI-visibility checkup of a business website.

Write a short fix-it plan the owner can act on this week:
- Line 1: the overall score and what it means in one plain sentence.
- Then the 3 highest-impact fixes, each as: what is wrong -> what to do -> why it brings more inquiries.
- End with one encouraging sentence.
Plain language only, no jargon, max 160 words.

Checkup:
{summary}
"""


def _chat(base_url: str, api_key: str, model: str, prompt: str) -> str:
    from openai import OpenAI

    client = OpenAI(base_url=base_url, api_key=api_key, timeout=60)
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.4,
        max_tokens=500,
    )
    return resp.choices[0].message.content.strip()


def rule_based_plan(report) -> str:
    """Deterministic local plan built from the failed checks (no LLM)."""
    s = report["scores"]
    lines = [f"Your site scores {s['overall']}/100 overall "
             f"(SEO {s['seo']}, AI visibility {s['ai_visibility']})."]
    if report.get("input_mode") == "snapshot":
        lines.append(f"Note: snapshot mode - scores cover {report.get('checks_checked', '?')} of "
                     f"{report.get('checks_total', 19)} checks; network checks not included "
                     "in the snapshot were not scored.")
    if report["top_fixes"]:
        lines.append("Fix these first - they have the biggest impact on inquiries:")
        for i, f in enumerate(report["top_fixes"][:3], 1):
            lines.append(f"{i}. {f['name']}: {f['fix']}")
    else:
        lines.append("No major issues found - your site is in good shape.")
    lines.append("Work through the list top-down and re-run SiteCheck to watch the score climb.")
    return "\n".join(lines)


def ai_plan(report):
    """Return (plan_text, source_label). Source is always explicit."""
    prompt = PROMPT_TEMPLATE.format(summary=summarize(report))

    if os.getenv("NEBIUS_API_KEY"):
        try:
            text = _chat(NEBIUS_BASE_URL, os.environ["NEBIUS_API_KEY"], NEBIUS_MODEL, prompt)
            return text, f"Nebius Token Factory ({NEBIUS_MODEL})"
        except Exception as e:  # noqa: BLE001 - fall through, but label it
            return (rule_based_plan(report),
                    f"rule-based fallback (Nebius call failed: {type(e).__name__})")

    if os.getenv("ASI1_API_KEY"):
        try:
            text = _chat("https://api.asi1.ai/v1", os.environ["ASI1_API_KEY"], "asi1-mini", prompt)
            return text, "ASI:One LLM (asi1-mini)"
        except Exception as e:  # noqa: BLE001
            return (rule_based_plan(report),
                    f"rule-based fallback (ASI:One call failed: {type(e).__name__})")

    return rule_based_plan(report), "rule-based fallback (no LLM API key configured)"


if __name__ == "__main__":
    import json
    import sys

    with open(sys.argv[1], encoding="utf-8") as f:
        rep = json.load(f)
    plan, source = ai_plan(rep)
    print(plan)
    print(f"\n[plan source: {source}]")
