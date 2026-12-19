# Merry Shipmas Submission Draft — SiteCheck

> Fill in the bracketed links after deployment. Deadline: 2026-12-19 10:00 SGT (submit on Dec 18).

## Title

SiteCheck — Instant SEO + AI-Visibility Checkup Agent

## One-liner

Paste your website URL and get an instant SEO + AI-visibility checkup with clear fix-it steps. Built for small businesses that want more inquiries from search and AI answers.

## Tracks

- **Main track: Fetch.ai** — SiteCheck is a live, hireable agent on ASI:One. Send it a URL; it completes the whole task end-to-end (fetch → 19 checks → scores → AI fix-it plan → full report link) inside the chat.
- **Power-Up: Luxor Agent Cloud** — checkups execute inside a disposable Luxor sandbox. Because this workspace's sandboxes run in restricted-network mode (no general web egress), the host fetches the site snapshot (HTML + robots/sitemap/llms + status/timing) and the sandbox runs all 19 checks on it; the report labels host-observed items and carries the sandbox session id as execution evidence.

## Links

- Agent address: `agent1q0kngfmr670gwsc7n4l8qgl0kg295dknxv7dsg897lpls388nzufxmzc2qv`
- ASI:One agent: discoverable via Agentverse mailbox (registered 2026-12-15, identity challenge → signed proof → registration HTTP 200); agent page: https://agentverse.ai/agents/details/agent1q0kngfmr670gwsc7n4l8qgl0kg295dknxv7dsg897lpls388nzufxmzc2qv/profile
- Agentverse agent: https://agentverse.ai/agents/details/agent1q0kngfmr670gwsc7n4l8qgl0kg295dknxv7dsg897lpls388nzufxmzc2qv/profile
- Public repository: https://github.com/ideashuming/sitecheck-agent
- Demo video (2 min): https://www.youtube.com/watch?v=p3FW6lmm4-w
- Sample evidence: live mailbox test transcript https://github.com/ideashuming/sitecheck-agent/blob/main/reports/mailbox-live-test-2026-12-15.txt (yibaixun.com, overall 91); full sample report from the Luxor snapshot run, archived in this repository: https://github.com/ideashuming/sitecheck-agent/blob/main/reports/luxor-snapshot-2026-12-16.html (machine-readable copy: https://github.com/ideashuming/sitecheck-agent/blob/main/reports/luxor-snapshot-2026-12-16.json; run notes: https://github.com/ideashuming/sitecheck-agent/blob/main/reports/luxor-snapshot-2026-12-16-evidence.md)
- Luxor execution evidence: sandbox session 01a27c59-2d0b-7569-8889-c4adda42a134 ran the full checkup in snapshot mode on 2026-12-16 (target https://www.yibaixun.com; overall 88, SEO 89, AI visibility 86; 19/19 checks run); during the run the report was served via the sandbox preview URL and fetched back HTTP 200, and the report files are archived in this repository under `reports/luxor-snapshot-2026-12-16.*` (the preview URL itself expired with the disposable sandbox session, as expected). Snapshot mode: the host fetches the page plus robots/sitemap/llms and observed status/timing, and the sandbox analyses the bundle without fetching — necessary because this workspace's sandboxes run in restricted-network mode (`SESSION_NETWORK_MODE_RESTRICTED`, no general web egress until credits are purchased). Checks that need network data are either supplied by the host bundle (labelled host-observed) or marked not checked and excluded from scoring; nothing is invented. An earlier direct-fetch sandbox run (session 01a2794c-5066-7413-9336-9d74f361bb2b, 2026-12-15, cost ~$0.0055) documented the restricted-network limitation: sandbox-side fetch of public sites is blocked and the engine reported unreachable honestly with no fake score.

## Deployment status (updated 2026-12-18, pre-submission check)

- Snapshot input mode added 2026-12-16 for Luxor sandboxes (`run_checkup_snapshot` in `sitecheck.py`, `run_snapshot_in_sandbox` in `luxor_run.py`): the host fetches the site bundle, the sandbox analyses it; the live fetch mode used by the hosted agent is unchanged. Test suite is now 25 tests (8 original + 17 snapshot), all passing.

- Agent runs under a systemd service (`sitecheck-agent.service`, `Restart=always`, boot-enabled; rebuild recipe in `deploy/REBUILD.md`, log at `logs/agent.log`) with `mailbox=True` and `publish_agent_details=True`. On 2026-12-15 the service was rebuilt after a VM replacement and recovery was proven by test: service restart and forced process kill both restored the local endpoint, and the 8-test suite passed. A liveness watch checks the agent every 30 minutes and rebuilds it automatically if the hosting environment is replaced, running until 2026-12-23 to cover the judging window.
- Almanac API registration succeeded: the Almanac lists the agent as `active`, type `mailbox`, endpoint `https://agentverse.ai/v2/agents/mailbox/submit`, chat protocol digest published.
- Mailbox connect completed 2026-12-15 (`deploy_agentverse.py`: identity challenge → signed proof → registration, all HTTP 200). Agent listed on Agentverse as mailbox agent "SiteCheck"; service restarted and polling its mailbox.
- End-to-end test passed locally over the real chat protocol (Bureau test, `reports/e2e-bureau-test-2026-12-13.txt`): a tester agent sent a URL and received scores (76/100), the fix-it plan, and the report reference. Live mailbox test 2026-12-15: a signed chat envelope submitted through the Agentverse mailbox triggered a full checkup of https://www.yibaixun.com (overall 91, SEO 96, AI visibility 86; `reports/mailbox-live-test-2026-12-15.txt`).
- Pre-submission live test 2026-12-18: a throwaway mailbox tester sent "Check my website: https://example.com" through the Agentverse mailbox; SiteCheck acknowledged and replied through the mailbox with a generated report (`reports/mailbox-live-test-2026-12-18.txt`). The current host's direct egress timed out on TLS to example.com, so the reply was the designed honest "could not reach" message with no invented score; the same engine reaches example.com (overall 26) and yibaixun.com (overall 76) when egress works, confirming the limitation is host egress, not the checkup engine.

## What it does

Small businesses lose inquiries every day because search engines and AI assistants can't find, read, or cite their websites — and owners have no quick way to know. SiteCheck fixes that in one chat message:

1. **19 checks, two scores.** SEO (reachability, HTTPS, speed, title/meta/H1, canonical, viewport, Open Graph, image alt text, sitemap + `<lastmod>`) and AI visibility (crawlable text, AI-crawler access in robots.txt, llms.txt, JSON-LD structured data, FAQPage schema, business entity consistency).
2. **A plan, not just a score.** An LLM turns the raw results into the three highest-impact fixes in plain language — what is wrong, what to do, and why it brings more inquiries.
3. **A full report.** Every run produces a shareable HTML report with all 19 checks, evidence, and fix steps.
4. **Honest by design.** Unreachable sites get an explicit "could not reach" reply instead of an invented score, and every plan labels its source (ASI:One / rule-based fallback).

## How to test it (for judges)

Open the ASI:One agent link and send:

```text
Check my website: https://example.com
```

Then try your own site, or a deliberately flawed one — the agent will surface missing alt text, absent FAQ schema, blocked AI crawlers, and similar issues with concrete fixes. Suggested test prompts:

```text
https://www.yibaixun.com/
Can you audit example.com and tell me why AI assistants never mention us?
hello   (the agent explains what it needs)
```

## Why it serves real users

SiteCheck is built by Shuming Zhang, who has run a Shenzhen website-construction company since 2010 and delivered websites for 1,500+ business clients. The 19 checks encode the same SEO + AI-visibility audit his team performs for paying clients. After the hackathon, SiteCheck ships as a live lead-generation tool: the report page invites owners to request a free complete proposal, turning checkups into real inquiries.

## Tech stack

- Fetch.ai uAgents (chat protocol, Agentverse mailbox hosting)
- Luxor Agent Cloud sandboxes (per-checkup execution)
- ASI:One (OpenAI-compatible inference) with transparent rule-based fallback; every reply labels its plan source
- Python standard library checkup engine (zero-dependency, sandbox-friendly)

## Existing code declaration

The checkup engine prototype (19 checks + report renderer) was built on 2026-12-13 during the hackathon build window. All code in the repository was written for this event.

## 2/2/1 feedback loop (2026-12-19)

Feedback received from two fellow builders (@li-ning, @3756387841). Both pointed at the same gap: testers could not preview SiteCheck's output without an ASI:One login, and asked for a no-login sample report / demo link.

Change shipped in response (agent v1.1, 25/25 tests pass):
- Greeting now includes a copyable example prompt plus direct links to a sample 19-check report and the 60-second demo video, so anyone can preview the output before chatting.
- Score line now carries a plain-language meaning (e.g. "76/100 (solid - small fixes will polish it)").
- Public demo link fixed to the Agentverse details URL that opens for logged-out visitors.
