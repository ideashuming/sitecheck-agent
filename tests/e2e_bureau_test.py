#!/usr/bin/env python3
"""Local end-to-end test: a tester agent chats with SiteCheck over the
real uAgents chat protocol (Bureau local dispatch, no network needed).

Serves fixture/ on http://127.0.0.1:8901 and asks SiteCheck to check it.
Saves the transcript to reports/e2e-bureau-test-<date>.txt
"""
import asyncio
import functools
import http.server
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

os.environ["SITECHECK_ALLOW_PRIVATE"] = "1"
# httpx in this VM chokes on bracketed IPv6 entries in no_proxy
os.environ["no_proxy"] = "127.0.0.1,localhost"
os.environ["NO_PROXY"] = "127.0.0.1,localhost"

from uagents import Agent, Bureau, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement, ChatMessage, TextContent, chat_protocol_spec)

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from agent import GREETING, handle_text

ROOT = Path(__file__).resolve().parent.parent
transcript = []


def serve_fixture():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler,
                                directory=str(ROOT / "fixture"))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 8901), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def build_sitecheck() -> Agent:
    agent = Agent(name="SiteCheck", seed="sitecheck-merry-shipmas-2026",
                  port=8011, endpoint="http://127.0.0.1:8011/submit")
    protocol = Protocol(spec=chat_protocol_spec)

    @protocol.on_message(ChatMessage)
    async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
        await ctx.send(sender, ChatAcknowledgement(
            timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
        text = "".join(c.text for c in msg.content if isinstance(c, TextContent))
        transcript.append(f"USER -> SiteCheck: {text}")
        try:
            reply = handle_text(text)
        except Exception as e:  # noqa: BLE001
            reply = f"Sorry, the checkup hit an error ({type(e).__name__})."
        transcript.append(f"SiteCheck -> USER:\n{reply}")
        await ctx.send(sender, ChatMessage(
            timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
            content=[TextContent(type="text", text=reply)]))

    @protocol.on_message(ChatAcknowledgement)
    async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
        pass

    agent.include(protocol, publish_manifest=True)
    return agent


def main():
    serve_fixture()
    sitecheck = build_sitecheck()
    tester = Agent(name="Tester", seed="sitecheck-tester-2026",
                   port=8012, endpoint="http://127.0.0.1:8012/submit")
    done = asyncio.Event()

    @tester.on_event("startup")
    async def ask(ctx: Context):
        await ctx.send(sitecheck.address, ChatMessage(
            timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
            content=[TextContent(type="text",
                                 text="Check http://127.0.0.1:8901/")]))

    @tester.on_message(ChatMessage)
    async def got(ctx: Context, sender: str, msg: ChatMessage):
        text = "".join(c.text for c in msg.content if isinstance(c, TextContent))
        if "Scores" in text or "could not reach" in text:
            stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            out = ROOT / "reports" / f"e2e-bureau-test-{stamp}.txt"
            out.write_text("\n\n".join(transcript) + "\n\nRESULT: PASS\n",
                           encoding="utf-8")
            print(f"saved {out}\nPASS")
            os._exit(0)

    @tester.on_message(ChatAcknowledgement)
    async def ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
        pass

    bureau = Bureau(port=8013)
    bureau.add(sitecheck)
    bureau.add(tester)

    def watchdog():
        import time
        time.sleep(120)
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        out = ROOT / "reports" / f"e2e-bureau-test-{stamp}.txt"
        out.write_text("\n\n".join(transcript) + "\n\nRESULT: TIMEOUT\n",
                       encoding="utf-8")
        print("TIMEOUT")
        os._exit(1)

    threading.Thread(target=watchdog, daemon=True).start()
    bureau.run()


if __name__ == "__main__":
    main()
