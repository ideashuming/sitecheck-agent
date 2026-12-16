# SiteCheck — Instant SEO + AI-Visibility Checkup Agent

**Merry Shipmas 2026 entry** · Main track: **Fetch.ai** · Power-Ups: **Luxor Agent Cloud**, **Nebius**

> Paste your website URL and get an instant SEO + AI-visibility checkup with clear fix-it steps. Built for small businesses that want more inquiries from search and AI answers.

Most small businesses have no idea whether search engines — or AI assistants like ChatGPT, Perplexity and Doubao — can actually find, read and cite their website. SiteCheck answers that in under a minute: send the agent a URL on ASI:One, and it runs **19 checks** across two scores (**SEO** and **AI visibility**), then explains the three fixes that matter most in plain language, with a link to the full report.

## Try it (example prompts)

On ASI:One, open the **SiteCheck** agent and send any of:

```text
Check my website: https://example.com
https://www.yibaixun.com/
Can you audit example.com and tell me why AI assistants never mention us?
```

The agent replies with your scores (Overall / SEO / AI visibility, each /100), a plain-language fix-it plan, and a link to the full 19-check HTML report. If you send no URL, it explains what it needs. If a site can't be reached, it says so — it never invents a score.

## How it works

```text
ASI:One chat (user sends URL)
        │
        ▼
agent.py — Fetch.ai uAgents chat protocol, mailbox-hosted on Agentverse
        │        (discoverable + hireable on ASI:One)
        ▼
luxor_run.py — checkup executes inside a disposable Luxor sandbox
        │        (session id recorded as execution evidence)
        ▼
sitecheck.py — 19 checks, stdlib-only engine
        │        SEO: reachability, HTTPS, speed, title, meta, H1,
        │             canonical, viewport, Open Graph, image alt,
        │             robots/sitemap, <lastmod>
        │        AI:  crawlable text, AI-crawler access in robots.txt,
        │             llms.txt, JSON-LD, FAQPage schema, business entity
        ▼
ai_plan.py — Nebius Token Factory (OpenAI-compatible) turns raw checks
        │        into a plain-language fix-it plan
        │        (labelled rule-based fallback if no key is configured)
        ▼
Reply: scores + fix-it plan + full HTML report link
       (reports served by the agent at /report/{id}, or REPORT_BASE_URL)
```

Design choices worth noting:

- **No fake scores.** An unreachable site returns an explicit "could not reach" message, not a number.
- **Honest AI labelling.** Every plan states its source — `Nebius Token Factory (model)`, `ASI:One LLM`, or `rule-based fallback (...)`. Judges can always tell real inference from the fallback.
- **SSRF-guarded fetcher.** The engine refuses private/loopback targets, since it runs behind a public chat agent.
- **Stdlib-only engine.** `sitecheck.py` needs no pip installs, so it runs identically in a Luxor sandbox, CI, or a laptop.
- **Real-world afterlife.** The report page carries a "Get a free complete proposal" inquiry entry for Shenzhen Yibaixun Technology, a website-construction company operating since 2010 — after the hackathon, SiteCheck becomes a live lead-generation tool, not a demo that dies.

## Run it yourself

### 1. Checkup engine only (no accounts, no keys)

```bash
python3 sitecheck.py https://example.com --json report.json --html report.html
```

### 2. Full agent (ASI:One)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env   # fill in keys; never commit .env
.venv/bin/python agent.py
```

The agent registers with `mailbox=True` and `publish_agent_details=True`, so it appears on ASI:One under the name **SiteCheck**. Keep `AGENT_SEED` fixed so the agent address stays stable.

### 3. Luxor sandbox execution

With `LUXOR_API_KEY` set, every checkup runs in a fresh Luxor sandbox (`luxor_run.run_in_sandbox`): the engine files are uploaded, executed, and the report is downloaded with the sandbox session id attached. Inside a sandbox you can also run it manually:

```bash
python3 luxor_run.py https://example.com --serve   # writes report.json/html, serves on :8000
luxor sandbox preview-url                          # shareable report link
```

### 4. Nebius inference

Set `NEBIUS_API_KEY` (Nebius Token Factory) and `NEBIUS_MODEL` to a Public model from the catalog. The plan generator calls `https://api.tokenfactory.nebius.com/v1/` through the OpenAI client. Without a key it falls back to ASI:One (`ASI1_API_KEY`), then to a clearly labelled rule-based plan.

### 5. Snapshot input mode (network-restricted sandboxes)

When the analysis environment cannot fetch ordinary websites (e.g. a Luxor sandbox on a NEVER_PURCHASED account), the host fetches the site and passes a snapshot in; the engine analyses the snapshot and never fetches anything itself:

```bash
# Host: fetch page + robots/sitemap/llms into a JSON bundle
python3 luxor_run.py --fetch-snapshot https://example.com snapshot.json
# Sandbox (or anywhere): analyse the bundle, writes report.json/report.html
python3 luxor_run.py --snapshot snapshot.json
# Or directly, HTML only:
python3 sitecheck.py https://example.com --snapshot-html page.html --json report.json
```

Honesty rules: checks that need resources not included in the snapshot are marked `snapshot mode: not checked`, excluded from scoring and from the fix list - no score is invented for them. With an HTML-only snapshot, 12 of 19 checks run; with the full bundle (host also fetched robots/sitemap/llms and observed status/timing), all 19 run and reachability/speed are labelled host-observed. Every snapshot report carries `input_mode: "snapshot"`, per-check `checked`/`status` fields, and a `score_basis` note. In code: `sitecheck.run_checkup_snapshot(url, html, ...)` and `luxor_run.run_snapshot_in_sandbox(url)` (host-side Luxor driver). Live mode (`run_checkup`) is unchanged.

### 6. Tests

```bash
python3 -m unittest discover -s tests -v
```

Tests run the full pipeline against a local fixture site with planted defects (missing alt text, sitemap without `<lastmod>`, no FAQ schema, thin body text) and assert every defect is caught and every healthy basic passes. `tests/test_snapshot.py` covers snapshot mode: HTML-only and full-bundle reports, not-checked exclusion from scoring, empty-snapshot handling, the CLI, and a local host-fetch -> sandbox-analysis round trip.

## Configuration

| Env var | Purpose |
|---|---|
| `AGENT_SEED` | Fixed seed → stable agent address |
| `AGENT_PORT` | Agent HTTP port (default 8001) |
| `NEBIUS_API_KEY` | Nebius Token Factory key (primary inference) |
| `NEBIUS_MODEL` | Nebius public model id |
| `NEBIUS_BASE_URL` | Default `https://api.tokenfactory.nebius.com/v1/` |
| `ASI1_API_KEY` | ASI:One key (fallback inference) |
| `LUXOR_API_KEY` | Enables Luxor sandbox execution |
| `REPORT_BASE_URL` | Optional public base URL for report links |
| `SITECHECK_ALLOW_PRIVATE` | `1` allows localhost targets — local tests only, never production |

## Project layout

```text
sitecheck.py        19-check engine (stdlib only) + HTML report renderer
ai_plan.py          Nebius / ASI:One / rule-based fix-it plan generation
agent.py            uAgents chat-protocol agent + /report/{id} endpoint
luxor_run.py        Luxor sandbox driver (host side + in-sandbox entry)
fixture/            demo site with planted defects (test target)
tests/              end-to-end unittest suite
reports/            generated reports (gitignored)
docs/               submission draft + demo video script
```

## About the builder

SiteCheck is built by Shuming Zhang, who has run a Shenzhen website-construction company since 2010 and delivered websites for 1,500+ business clients. The checkup encodes the same SEO + AI-visibility audit his team performs for clients — packaged so any small business can run it in one chat message.
