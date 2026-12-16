# SiteCheck — 2-Minute Demo Video Script

Total runtime target: **1:55–2:05**. Record screen at 1080p, voice-over in English (AI narration is fine). Every claim on screen must be real: live ASI:One chat, live Luxor sandbox, live Nebius call.

## Shot list + narration

### 0:00–0:15 — The problem (hook)
- **Screen:** ASI:One home / SiteCheck agent page. Cursor hovers over the agent name.
- **Narration:** "Your customers are asking AI assistants for recommendations. If the AI can't read your website, you don't exist. This is SiteCheck — paste a URL, get an instant SEO and AI-visibility checkup."

### 0:15–0:45 — Live checkup on ASI:One (Fetch.ai main track)
- **Screen:** In the ASI:One chat with SiteCheck, type `Check my website: https://example.com` (or a real small-business site). Show the acknowledgement, then the reply arriving: scores, fix-it plan, report link.
- **Narration:** "I send SiteCheck a website URL. It fetches the site and runs nineteen checks — titles, sitemaps, structured data, whether AI crawlers are even allowed in. Seconds later: an overall score, an SEO score, an AI-visibility score, and the three fixes that matter most, in plain language."

### 0:45–1:05 — The full report
- **Screen:** Click the report link. Scroll the 19-check table: green ticks, red crosses with evidence and fix steps. Pause on the "free complete proposal" banner at the bottom.
- **Narration:** "Every check shows its evidence and exactly how to fix it. And the report ends where it should — with a way to get help, turning a checkup into a real inquiry."

### 1:05–1:30 — Luxor sandbox execution (Power-Up evidence)
- **Screen:** Luxor dashboard / terminal: sandbox session created, `luxor_run.py` executing, report.json produced, preview URL opened showing the same report. Zoom on the session id in the agent's reply.
- **Narration:** "Behind the scenes, every checkup runs inside a disposable Luxor sandbox — isolated, reproducible, and recorded. The session ID travels with the report, so execution is verifiable, not just claimed."

### 1:30–1:50 — Nebius inference (Power-Up evidence)
- **Screen:** Split view: terminal showing the Nebius Token Factory request (model name visible, key masked), then the model's response streaming into the fix-it plan. Highlight the "Plan source: Nebius Token Factory" label in the chat reply.
- **Narration:** "The fix-it plan is written by a Nebius model, reading the raw checkup results and translating them for a business owner — no jargon. Every reply labels its source, so real inference is always distinguishable from the fallback."

### 1:50–2:00 — Honesty + close
- **Screen:** Send a broken URL (`https://this-site-does-not-exist-12345.com`). Agent replies it could not reach the site and refuses to invent a score. Cut to the SiteCheck agent page.
- **Narration:** "And if a site can't be reached, SiteCheck says so — no fake scores. SiteCheck: know whether search and AI can see you, and fix it in minutes. Try it on ASI:One today."

## Recording checklist

- [ ] ASI:One agent live and responding (test 10 min before recording)
- [ ] LUXOR_API_KEY set — confirm the reply shows a Luxor session id
- [ ] NEBIUS_API_KEY set — confirm the reply label reads "Nebius Token Factory"
- [ ] API keys masked on screen (env vars shown as `***`)
- [ ] Test site chosen: one real small-business site with a few genuine issues (not a perfect site)
- [ ] Browser zoom 110–125% so scores are readable
- [ ] Captions burned in (judges may watch muted)
- [ ] Final export ≤ 2:10, 1080p MP4
