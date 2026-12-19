#!/usr/bin/env python3
"""SiteCheck agent for ASI:One (Fetch.ai uAgents chat protocol) - main track.

Flow: user sends a website URL in ASI:One chat
  -> agent runs the 19-check SEO + AI-visibility checkup
     (inside a Luxor sandbox when LUXOR_API_KEY is set - Luxor Power-Up;
      locally otherwise)
  -> Nebius Token Factory turns the raw checks into a plain fix-it plan
     (ai_plan.py; labelled rule-based fallback when no key is configured)
  -> agent replies with scores, the plan, and a link to the full HTML report

Report links: reports are stored under reports/ and served two ways -
  1. REST endpoint on the agent itself: GET /report/{report_id}
  2. REPORT_BASE_URL env (e.g. a Luxor preview URL or any static host)
     takes precedence when set.

Hosting: Agentverse mailbox hosting (mailbox=True) so the agent is
discoverable and hireable on ASI:One without a public server.

Env (never commit real keys - see .env.example):
  AGENT_SEED        fixed seed so the agent address stays stable
  AGENT_PORT        default 8001
  ASI1_API_KEY      ASI:One API key (fallback inference only)
  NEBIUS_API_KEY    Nebius Token Factory key (primary inference)
  NEBIUS_MODEL      Nebius public model id
  LUXOR_API_KEY     enables sandbox execution of each checkup
  REPORT_BASE_URL   public base URL for report links (optional)
"""
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from ai_plan import ai_plan
from sitecheck import run_checkup, summarize, to_html

URL_RE = re.compile(r"(https?://[^\s]+|[\w-]+(?:\.[\w-]+)+(?:/[^\s]*)?)")
REPORTS_DIR = Path(__file__).parent / "reports"
REPORTS_DIR.mkdir(exist_ok=True)

GREETING = (
    "Hi, I'm SiteCheck. I check how easily customers can find your website on search engines "
    "and in AI answers, then tell you the 3 fixes that matter most.\n\n"
    "Just send me your website address, for example:\n"
    "Check my website: https://example.com\n\n"
    "You'll get: 19 checks, two scores out of 100, a plain-language fix-it plan, "
    "and a full report you can share.\n\n"
    "Want to see the output first? Sample 19-check report: "
    "https://github.com/ideashuming/sitecheck-agent/blob/main/reports/luxor-snapshot-2026-12-16.html\n"
    "60-second demo: https://www.youtube.com/watch?v=djlZHnO7vfg"
)


def extract_url(text: str):
    m = URL_RE.search(text or "")
    return m.group(1).rstrip(".,)") if m else None


def save_report(report) -> str:
    """Persist JSON + HTML report; return the report id."""
    report_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:8]
    (REPORTS_DIR / f"{report_id}.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (REPORTS_DIR / f"{report_id}.html").write_text(to_html(report), encoding="utf-8")
    return report_id


def report_link(report_id: str) -> str:
    base = os.getenv("REPORT_BASE_URL", "").rstrip("/")
    if base:
        return f"{base}/{report_id}.html"
    return f"(report {report_id} - served by this agent via POST /report)"


def run_checkup_with_luxor(url: str):
    """Run the checkup in a Luxor sandbox; return (report, sandbox_note).

    Falls back to a local run on any sandbox error so the user always
    gets a report; the note records where the checkup actually ran.
    """
    if os.getenv("LUXOR_API_KEY"):
        try:
            from luxor_run import run_in_sandbox

            report, session = run_in_sandbox(url)
            return report, f"Checkup executed in Luxor sandbox session {session}."
        except Exception as e:  # noqa: BLE001
            return run_checkup(url), f"Luxor sandbox unavailable ({type(e).__name__}); ran locally."
    return run_checkup(url), "Checkup executed locally (LUXOR_API_KEY not set)."


def handle_text(text: str) -> str:
    """Pure request handler - also used by tests without the agent runtime."""
    url = extract_url(text)
    if not url:
        return GREETING
    report, sandbox_note = run_checkup_with_luxor(url)
    plan, source = ai_plan(report)
    report["ai_plan"] = plan
    report["ai_plan_source"] = source
    report["execution"] = sandbox_note
    report_id = save_report(report)
    if not report["reachable"]:
        return (summarize(report) + "\n\n" + sandbox_note)
    overall = report['scores']['overall']
    meaning = ("solid - small fixes will polish it" if overall >= 70 else
               "needs work - a few key fixes will lift it" if overall >= 40 else
               "urgent - customers likely struggle to find this site")
    return (
        f"{plan}\n\n"
        f"Scores - Overall {overall}/100 ({meaning}), "
        f"SEO {report['scores']['seo']}, AI visibility {report['scores']['ai_visibility']}.\n"
        f"Full 19-check report: {report_link(report_id)}\n"
        f"Plan source: {source}. {sandbox_note}\n"
        f"Want these fixes done for you? Get a free complete proposal: https://www.yibaixun.com/"
    )


def main():
    from uagents import Agent, Context, Model, Protocol
    from uagents_core.contrib.protocols.chat import (
        ChatAcknowledgement, ChatMessage, TextContent, chat_protocol_spec)

    agent = Agent(
        name="SiteCheck",
        seed=os.getenv("AGENT_SEED", "sitecheck-merry-shipmas-2026"),
        port=int(os.getenv("AGENT_PORT", "8001")),
        mailbox=True,
        publish_agent_details=True,
    )
    protocol = Protocol(spec=chat_protocol_spec)

    @protocol.on_message(ChatMessage)
    async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
        await ctx.send(sender, ChatAcknowledgement(
            timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
        text = "".join(c.text for c in msg.content if isinstance(c, TextContent))
        try:
            reply = handle_text(text)
        except Exception as e:  # noqa: BLE001 - never leave the user hanging
            ctx.logger.exception("checkup failed")
            reply = f"Sorry, the checkup hit an error ({type(e).__name__}). Please try again."
        await ctx.send(sender, ChatMessage(
            timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
            content=[TextContent(type="text", text=reply)]))

    @protocol.on_message(ChatAcknowledgement)
    async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
        ctx.logger.info(f"ack from {sender}: {msg.acknowledged_msg_id}")

    agent.include(protocol, publish_manifest=True)

    # Serve stored HTML reports from the agent's own HTTP endpoint.
    # (This uAgents version matches REST paths exactly, so the report id
    # travels in the POST body rather than the URL path.)
    class ReportRequest(Model):
        report_id: str

    class ReportResponse(Model):
        report_id: str
        html: str

    @agent.on_rest_post("/report", ReportRequest, ReportResponse)
    async def get_report(ctx: Context, req: ReportRequest) -> ReportResponse:
        safe = re.sub(r"[^A-Za-z0-9-]", "", req.report_id)
        path = REPORTS_DIR / f"{safe}.html"
        if path.exists():
            return ReportResponse(report_id=safe, html=path.read_text(encoding="utf-8"))
        return ReportResponse(report_id=safe, html="<h1>Report not found</h1>")

    agent.run()


if __name__ == "__main__":
    main()
