"""Live mailbox test: register a throwaway tester agent mailbox, send a
chat message to SiteCheck through Agentverse, print the reply."""
import asyncio, sys, os
sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from uagents import Agent, Context, Model
from uagents_core.contrib.protocols.chat import ChatMessage, ChatAcknowledgement, TextContent, chat_protocol_spec
from uagents import Protocol

SITECHECK = "agent1q0kngfmr670gwsc7n4l8qgl0kg295dknxv7dsg897lpls388nzufxmzc2qv"

tester = Agent(name="sitecheck-tester", seed="sitecheck-mailbox-live-test-2026", mailbox=True)
proto = Protocol(spec=chat_protocol_spec)
done = asyncio.Event()
result = {}

@proto.on_message(ChatMessage)
async def on_msg(ctx: Context, sender: str, msg: ChatMessage):
    text = "".join(c.text for c in msg.content if isinstance(c, TextContent))
    result["reply"] = text
    result["sender"] = sender
    done.set()

@proto.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    result.setdefault("acks", []).append(sender)

tester.include(proto, publish_manifest=True)

@tester.on_event("startup")
async def start(ctx: Context):
    await ctx.send(SITECHECK, ChatMessage(content=[TextContent(type="text", text="Check https://example.com")]))
    ctx.logger.info("sent check request")

async def main():
    task = asyncio.create_task(tester.run_async())
    try:
        await asyncio.wait_for(done.wait(), timeout=120)
        print("REPLY FROM:", result.get("sender"))
        print(result.get("reply", "")[:3000])
    except asyncio.TimeoutError:
        print("TIMEOUT: no reply in 120s; acks:", result.get("acks"))
    finally:
        task.cancel()

if __name__ == "__main__":
    asyncio.run(main())
