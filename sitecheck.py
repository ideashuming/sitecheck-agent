#!/usr/bin/env python3
"""SiteCheck - instant SEO + AI-visibility checkup for business websites.

Stdlib only, so it runs unchanged in a Luxor sandbox, on a laptop, or in CI.

Usage:
    python3 sitecheck.py https://example.com [--json out.json] [--html out.html]

Snapshot input mode (for network-restricted sandboxes such as Luxor,
where ordinary websites are unreachable): the host fetches the page and
passes the HTML in; the engine runs every check that works on fetched
HTML and marks network-dependent checks "snapshot mode: not checked"
instead of failing them or inventing scores. Optionally the host can
also pass robots.txt / sitemap.xml / llms.txt snapshots plus the
host-observed HTTP status and timing, in which case all 19 checks run
on host-fetched content.

    python3 sitecheck.py https://example.com --snapshot-html page.html
    python3 sitecheck.py https://example.com --snapshot-html page.html \
        --snapshot-robots robots.txt --snapshot-sitemap sitemap.xml \
        --snapshot-llms llms.txt --snapshot-status 200 --snapshot-ms 320

Safety: by default the fetcher refuses private / loopback / link-local
targets (SSRF guard) because this engine also runs behind a public chat
agent. Set SITECHECK_ALLOW_PRIVATE=1 only for local fixture testing.
Snapshot mode performs no fetching at all, so the SSRF guard is not
involved; the host-side fetch keeps using fetch() and its guard.
"""
import argparse
import html as html_lib
import ipaddress
import json
import os
import re
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

UA = "SiteCheck/1.0 (+https://www.yibaixun.com/) Python-urllib"
AI_BOTS = ["GPTBot", "ClaudeBot", "Bytespider", "PerplexityBot", "Google-Extended", "CCBot"]
MAX_BYTES = 2_000_000


def _host_is_public(hostname: str) -> bool:
    """SSRF guard: True only if every resolved address is globally routable."""
    if os.getenv("SITECHECK_ALLOW_PRIVATE") == "1":
        return True
    try:
        infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        # 198.18.0.0/15 is the benchmarking range used by fake-IP DNS
        # proxies (e.g. this VM's resolver): connections still egress to
        # the real public host, so do not treat it as a private target.
        if ip in ipaddress.ip_network("198.18.0.0/15"):
            continue
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


def fetch(url, timeout=15):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return {"status": None, "final_url": url, "headers": {}, "body": "",
                "ms": 0, "error": "invalid URL"}
    if not _host_is_public(parsed.hostname):
        return {"status": None, "final_url": url, "headers": {}, "body": "",
                "ms": 0, "error": "blocked: non-public host (SSRF guard)"}
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r:
            body = r.read(MAX_BYTES)
            return {
                "status": r.status,
                "final_url": r.geturl(),
                "headers": dict(r.headers.items()),
                "body": body.decode("utf-8", "replace"),
                "ms": round((time.time() - t0) * 1000),
                "error": None,
            }
    except urllib.error.HTTPError as e:
        return {"status": e.code, "final_url": url, "headers": {}, "body": "",
                "ms": round((time.time() - t0) * 1000), "error": str(e)}
    except Exception as e:  # noqa: BLE001 - report, don't crash the checkup
        # One retry: transient TLS handshake timeouts are common behind CDNs.
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r:
                body = r.read(MAX_BYTES)
                return {
                    "status": r.status,
                    "final_url": r.geturl(),
                    "headers": dict(r.headers.items()),
                    "body": body.decode("utf-8", "replace"),
                    "ms": round((time.time() - t0) * 1000),
                    "error": None,
                }
        except Exception:
            return {"status": None, "final_url": url, "headers": {}, "body": "",
                    "ms": round((time.time() - t0) * 1000), "error": str(e)}


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self._in_title = False
        self.meta = {}
        self.h1 = []
        self.h2_count = 0
        self.canonical = None
        self.jsonld_types = []
        self._in_jsonld = False
        self._jsonld_buf = []
        self.images = 0
        self.images_with_alt = 0
        self.text_chunks = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            key = (a.get("name") or a.get("property") or "").lower()
            if key:
                self.meta[key] = a.get("content", "")
        elif tag == "link" and (a.get("rel") or "").lower() == "canonical":
            self.canonical = a.get("href")
        elif tag == "h1":
            self.h1.append("")
        elif tag == "h2":
            self.h2_count += 1
        elif tag == "img":
            self.images += 1
            if (a.get("alt") or "").strip():
                self.images_with_alt += 1
        elif tag == "script":
            if (a.get("type") or "").lower() == "application/ld+json":
                self._in_jsonld = True
                self._jsonld_buf = []
            else:
                self._skip += 1
        elif tag in ("style", "noscript"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag == "script" and self._in_jsonld:
            self._in_jsonld = False
            raw = "".join(self._jsonld_buf)
            try:
                data = json.loads(raw)
                stack = data if isinstance(data, list) else [data]
                for item in stack:
                    if isinstance(item, dict):
                        if "@graph" in item:
                            stack.extend(item["@graph"])
                        t = item.get("@type")
                        if t:
                            self.jsonld_types.extend(t if isinstance(t, list) else [t])
            except Exception:
                self.jsonld_types.append("(unparseable JSON-LD)")
        elif tag in ("script", "style", "noscript") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._in_jsonld:
            self._jsonld_buf.append(data)
            return
        if self._in_title:
            self.title += data
        if not self._skip and data.strip():
            self.text_chunks.append(data.strip())


def check(name, ok, detail, fix, points, category, checked=True):
    """One check result. checked=False means snapshot mode could not run
    this check (it needs a network fetch that was not supplied); such
    checks carry status "not_checked", are excluded from scoring and
    from top_fixes, and never count as a pass or a fail."""
    ok = bool(ok) and checked
    return {"name": name, "ok": ok, "detail": detail, "fix": fix,
            "points": points, "category": category, "checked": bool(checked),
            "status": ("not_checked" if not checked else ("pass" if ok else "fail"))}


def _not_checked(name, fix, points, category, reason):
    return check(name, False, f"snapshot mode: not checked - {reason}",
                 fix, points, category, checked=False)


def _assemble_report(raw_url, page, robots, sitemap, llms, input_mode, source_note=None):
    """Build the 19-check report from fetch-shaped inputs.

    page/robots/sitemap/llms are dicts like fetch() returns, or None in
    snapshot mode when the host did not supply that resource (the
    dependent checks are then marked not_checked). page["ms"] may be
    None in snapshot mode when the host did not observe timing.
    Live mode passes real fetch() results and behaves exactly as before.
    """
    parsed = urllib.parse.urlparse(raw_url)
    snapshot = input_mode == "snapshot"
    checks = []
    page = page or {"status": None, "final_url": raw_url, "headers": {},
                    "body": "", "ms": None, "error": None}

    if snapshot and page["status"] is None:
        checks.append(_not_checked(
            "Site reachable", "Fix server errors / redirects so the homepage returns 200.",
            10, "seo", "the host supplied HTML without an HTTP status"))
    elif snapshot:
        detail = f"HTTP {page['status']}"
        if page["ms"] is not None:
            detail += f" in {page['ms']} ms"
        detail += " (host-observed; sandbox analysed the fetched snapshot)"
        checks.append(check("Site reachable", page["status"] == 200, detail,
                            "Fix server errors / redirects so the homepage returns 200.", 10, "seo"))
    else:
        checks.append(check("Site reachable", page["status"] == 200,
                            f"HTTP {page['status']} in {page['ms']} ms" + (f" ({page['error']})" if page["error"] else ""),
                            "Fix server errors / redirects so the homepage returns 200.", 10, "seo"))
    https_detail = f"Scheme: {parsed.scheme}"
    if snapshot:
        https_detail += " (from the target URL; certificate not verified in snapshot mode)"
    checks.append(check("HTTPS", parsed.scheme == "https", https_detail,
                        "Serve the site over HTTPS with a valid certificate.", 5, "seo"))
    if snapshot and page["ms"] is None:
        checks.append(_not_checked(
            "Fast first response (<1500 ms)",
            "Enable caching/CDN and compress images to cut load time.",
            5, "seo", "response timing was not supplied with the snapshot"))
    elif snapshot:
        checks.append(check("Fast first response (<1500 ms)",
                            page["status"] is not None and page["ms"] < 1500,
                            f"{page['ms']} ms (host-observed)",
                            "Enable caching/CDN and compress images to cut load time.", 5, "seo"))
    else:
        checks.append(check("Fast first response (<1500 ms)", page["status"] is not None and page["ms"] < 1500,
                            f"{page['ms']} ms",
                            "Enable caching/CDN and compress images to cut load time.", 5, "seo"))

    p = PageParser()
    if page["body"]:
        p.feed(page["body"])
    title = p.title.strip()
    checks.append(check("Title tag present & sized (10-60 chars)", 10 <= len(title) <= 60,
                        f'"{title[:80]}" ({len(title)} chars)',
                        "Write a 10-60 char title: core keyword + brand.", 8, "seo"))
    desc = p.meta.get("description", "").strip()
    checks.append(check("Meta description (50-160 chars)", 50 <= len(desc) <= 160,
                        f"{len(desc)} chars",
                        "Add a 50-160 char meta description with your core keyword and a reason to click.", 8, "seo"))
    checks.append(check("Exactly one H1", len(p.h1) == 1, f"{len(p.h1)} H1 tag(s)",
                        "Keep one H1 that states the page topic; demote others to H2.", 6, "seo"))
    checks.append(check("Canonical URL", bool(p.canonical), p.canonical or "missing",
                        "Add <link rel=\"canonical\"> pointing to the preferred URL.", 4, "seo"))
    checks.append(check("Mobile viewport", "viewport" in p.meta, p.meta.get("viewport", "missing")[:60],
                        "Add a viewport meta tag so mobile search renders correctly.", 4, "seo"))
    checks.append(check("Open Graph tags", "og:title" in p.meta and "og:description" in p.meta,
                        f"og:title={'yes' if 'og:title' in p.meta else 'no'}, og:description={'yes' if 'og:description' in p.meta else 'no'}",
                        "Add og:title / og:description / og:image for shareable previews.", 4, "seo"))
    alt_ratio = (p.images_with_alt / p.images) if p.images else 1.0
    checks.append(check("Image alt text >= 80%", bool(page["body"]) and alt_ratio >= 0.8,
                        f"{p.images_with_alt}/{p.images} images have alt text",
                        "Give every meaningful image descriptive alt text.", 4, "seo"))
    words = len(re.findall(r"[\w\u4e00-\u9fff]+", " ".join(p.text_chunks)))
    checks.append(check("Crawlable body text (>=300 words/chars)", words >= 300,
                        f"~{words} words/chars of visible text",
                        "Put key facts in real text, not only inside images, so search and AI can read them.", 6, "ai"))

    snap_suffix = " (from host-fetched snapshot)" if snapshot else ""
    if robots is None:
        checks.append(_not_checked(
            "robots.txt allows AI crawlers",
            "Allow GPTBot, ClaudeBot, Bytespider, PerplexityBot in robots.txt so AI answers can cite you.",
            8, "ai", "robots.txt was not included in the snapshot"))
        checks.append(_not_checked(
            "robots.txt declares sitemap",
            "Add 'Sitemap: https://your-site/sitemap.xml' to robots.txt.",
            3, "seo", "robots.txt was not included in the snapshot"))
    else:
        robots_body = robots["body"] if robots["status"] == 200 else ""
        blocked = []
        for bot in AI_BOTS:
            m = re.search(rf"(?is)User-agent:\s*{re.escape(bot)}\s*\n(.*?)(?=\nUser-agent:|\Z)", robots_body)
            if m and re.search(r"(?im)^Disallow:\s*/\s*$", m.group(1)):
                blocked.append(bot)
        global_block = bool(re.search(r"(?is)User-agent:\s*\*\s*\n(.*?)(?=\nUser-agent:|\Z)", robots_body)) and bool(
            re.search(r"(?im)^Disallow:\s*/\s*$", robots_body))
        checks.append(check("robots.txt allows AI crawlers", robots["status"] == 200 and not blocked and not global_block,
                            ("robots.txt missing" if robots["status"] != 200 else
                             (f"blocked: {', '.join(blocked)}" if blocked else "AI bots not blocked")) + snap_suffix,
                            "Allow GPTBot, ClaudeBot, Bytespider, PerplexityBot in robots.txt so AI answers can cite you.", 8, "ai"))
        checks.append(check("robots.txt declares sitemap", "sitemap:" in robots_body.lower(),
                            ("Sitemap line present" if "sitemap:" in robots_body.lower() else "no Sitemap line") + snap_suffix,
                            "Add 'Sitemap: https://your-site/sitemap.xml' to robots.txt.", 3, "seo"))

    if sitemap is None:
        checks.append(_not_checked(
            "sitemap.xml present", "Publish /sitemap.xml listing your key pages.",
            6, "seo", "sitemap.xml was not included in the snapshot"))
        checks.append(_not_checked(
            "sitemap has <lastmod>", "Add <lastmod> dates so search engines see content freshness.",
            3, "seo", "sitemap.xml was not included in the snapshot"))
    else:
        has_lastmod = "<lastmod>" in sitemap["body"]
        checks.append(check("sitemap.xml present", sitemap["status"] == 200,
                            f"HTTP {sitemap['status']}" + snap_suffix,
                            "Publish /sitemap.xml listing your key pages.", 6, "seo"))
        checks.append(check("sitemap has <lastmod>", has_lastmod,
                            ("lastmod present" if has_lastmod else "no lastmod dates") + snap_suffix,
                            "Add <lastmod> dates so search engines see content freshness.", 3, "seo"))

    if llms is None:
        checks.append(_not_checked(
            "llms.txt for AI assistants",
            "Publish /llms.txt summarising who you are and your key pages for AI tools.",
            5, "ai", "llms.txt was not included in the snapshot"))
    else:
        checks.append(check("llms.txt for AI assistants", llms["status"] == 200,
                            f"HTTP {llms['status']}" + snap_suffix,
                            "Publish /llms.txt summarising who you are and your key pages for AI tools.", 5, "ai"))
    types = sorted(set(p.jsonld_types))
    checks.append(check("Structured data (JSON-LD)", bool(types), ", ".join(types) if types else "none found",
                        "Add Organization/LocalBusiness JSON-LD with name, founding date, address, contact.", 7, "ai"))
    checks.append(check("FAQ schema for AI answers", any("FAQ" in t for t in types),
                        "FAQPage found" if any("FAQ" in t for t in types) else "no FAQPage schema",
                        "Mark up Q&A content with FAQPage schema - AI answers love citing it.", 5, "ai"))
    checks.append(check("Organization / LocalBusiness entity",
                        any(t in types for t in ("Organization", "LocalBusiness", "Corporation")),
                        ", ".join(types) if types else "none",
                        "One consistent entity block (legal name, address, phone) helps AI identify your business.", 5, "ai"))

    def score(cat):
        # Only checks that actually ran count toward the denominator;
        # not_checked checks are excluded, never scored as pass or fail.
        total = sum(c["points"] for c in checks if c["category"] == cat and c["checked"])
        got = sum(c["points"] for c in checks if c["category"] == cat and c["checked"] and c["ok"])
        return round(100 * got / total) if total else 0

    seo, ai = score("seo"), score("ai")
    overall = round((seo + ai) / 2)
    fixes = [c for c in checks if c["checked"] and not c["ok"]]
    checked_n = sum(1 for c in checks if c["checked"])
    unchecked_n = len(checks) - checked_n
    if snapshot:
        reachable = bool(page["body"] and page["body"].strip()) or page["status"] == 200
        if unchecked_n:
            score_basis = (f"Snapshot mode: scores cover {checked_n} of {len(checks)} checks. "
                           f"{unchecked_n} network check(s) were not checked and are excluded "
                           "from scoring - no score is invented for them.")
        else:
            score_basis = ("Snapshot mode (full bundle): all 19 checks ran on host-fetched "
                           "content; reachability and speed are host-observed.")
        snapshot_source = source_note or (
            "HTML snapshot supplied by the host fetch; the analysis environment "
            "did not fetch the site itself.")
    else:
        reachable = page["status"] == 200
        score_basis = "All 19 checks ran against the live site."
        snapshot_source = None
    return {
        "url": raw_url,
        "final_url": page["final_url"],
        "checked_at": time.strftime("%Y-%m-%d %H:%M:%S %Z"),
        "input_mode": input_mode,
        "snapshot_source": snapshot_source,
        "reachable": reachable,
        "scores": {"overall": overall, "seo": seo, "ai_visibility": ai},
        "checks_checked": checked_n,
        "checks_total": len(checks),
        "score_basis": score_basis,
        "checks": checks,
        "top_fixes": [{"name": c["name"], "fix": c["fix"]} for c in fixes[:5]],
    }


def run_checkup(raw_url):
    """Run the 19-check SEO + AI-visibility audit against the live site.

    Returns a report dict (input_mode "live"). Unchanged behaviour:
    fetches the page, /robots.txt, /sitemap.xml and /llms.txt itself.
    """
    if not re.match(r"^https?://", raw_url):
        raw_url = "https://" + raw_url
    parsed = urllib.parse.urlparse(raw_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    return _assemble_report(
        raw_url,
        fetch(raw_url),
        fetch(origin + "/robots.txt"),
        fetch(origin + "/sitemap.xml"),
        fetch(origin + "/llms.txt"),
        input_mode="live",
    )


def _as_fetch_result(value, what):
    """Normalise a snapshot resource to a fetch()-shaped dict or None.

    None  -> resource not supplied; dependent checks are not_checked.
    str   -> host fetched this body successfully (asserts HTTP 200).
    dict  -> fetch()-shaped ({"status": ..., "body": ...}); use this to
             represent e.g. a host-observed 404 honestly.
    """
    if value is None:
        return None
    if isinstance(value, str):
        return {"status": 200, "final_url": "", "headers": {}, "body": value,
                "ms": 0, "error": None}
    if isinstance(value, dict):
        return {"status": value.get("status"), "final_url": value.get("final_url", ""),
                "headers": {}, "body": value.get("body", "") or "",
                "ms": value.get("ms", 0), "error": value.get("error")}
    raise TypeError(f"{what} snapshot must be None, str, or a fetch-shaped dict")


def run_checkup_snapshot(raw_url, html, *, robots=None, sitemap=None, llms=None,
                         page_status=None, page_ms=None, final_url=None,
                         source_note=None):
    """Run the checkup on a host-fetched HTML snapshot (no fetching here).

    For network-restricted sandboxes (e.g. Luxor) that cannot fetch
    ordinary websites: the host fetches the page and passes the HTML in.
    Every check that operates on fetched HTML runs normally; checks that
    need resources not supplied are marked "snapshot mode: not checked",
    excluded from scoring, and never given an invented pass/fail.

    Args:
        raw_url: target URL the snapshot was fetched from.
        html: page HTML as a string (required; None raises ValueError).
        robots/sitemap/llms: optional snapshots of /robots.txt,
            /sitemap.xml, /llms.txt - None (not checked), a body string
            (asserts host fetched HTTP 200), or a fetch-shaped dict
            {"status": ..., "body": ...} to represent other statuses.
        page_status/page_ms: optional host-observed HTTP status and
            first-response timing; without them the reachability and
            speed checks are not_checked.
        final_url: optional post-redirect URL observed by the host.
        source_note: optional annotation recorded as snapshot_source.

    Returns the same report structure as run_checkup(), with
    input_mode "snapshot", per-check "checked"/"status" fields,
    checks_checked/checks_total counts and a score_basis note.
    """
    if html is None:
        raise ValueError("snapshot mode requires HTML content (got None)")
    if not isinstance(html, str):
        raise TypeError("snapshot html must be a string")
    if not re.match(r"^https?://", raw_url):
        raw_url = "https://" + raw_url
    page = {"status": page_status, "final_url": final_url or raw_url,
            "headers": {}, "body": html, "ms": page_ms, "error": None}
    return _assemble_report(
        raw_url,
        page,
        _as_fetch_result(robots, "robots"),
        _as_fetch_result(sitemap, "sitemap"),
        _as_fetch_result(llms, "llms"),
        input_mode="snapshot",
        source_note=source_note,
    )


def to_html(report):
    esc = html_lib.escape

    def row(c):
        if not c.get("checked", True):
            return (f'<tr class="na"><td>–</td><td>{esc(c["name"])}</td>'
                    f'<td>{esc(c["detail"])}</td><td></td></tr>')
        return (f'<tr class="{"ok" if c["ok"] else "bad"}"><td>{"✓" if c["ok"] else "✗"}</td>'
                f'<td>{esc(c["name"])}</td><td>{esc(c["detail"])}</td><td>{"" if c["ok"] else esc(c["fix"])}</td></tr>')

    rows = "\n".join(row(c) for c in report["checks"])
    snapshot_banner = ""
    if report.get("input_mode") == "snapshot":
        snapshot_banner = (
            f'<div class="snap"><b>Snapshot mode.</b> {esc(report.get("score_basis", ""))}'
            f'<br><span class="src">Source: {esc(report.get("snapshot_source") or "")}</span></div>')
    s = report["scores"]
    ai_note = report.get("ai_plan_source", "")
    ai_block = ""
    if report.get("ai_plan"):
        ai_block = (f'<h2>Your fix-it plan</h2><div class="plan">{esc(report["ai_plan"]).replace(chr(10), "<br>")}</div>'
                    f'<p class="src">Plan generated by: {esc(ai_note)}</p>')
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SiteCheck report - {esc(report['url'])}</title>
<style>body{{font-family:system-ui,sans-serif;max-width:880px;margin:40px auto;padding:0 20px;color:#14213d}}
.score{{display:flex;gap:16px;flex-wrap:wrap}}.card{{background:#f4f6fb;border-radius:12px;padding:16px 22px;text-align:center}}
.card b{{font-size:34px;display:block}}table{{width:100%;border-collapse:collapse;margin-top:20px}}
td{{padding:8px;border-bottom:1px solid #e3e7f0;font-size:14px;vertical-align:top}}
tr.bad td{{background:#fdf1f1}}tr.na td{{background:#f1f3f8;color:#556}}
.snap{{background:#eef4ff;border:1px solid #b9cdf5;border-radius:12px;padding:14px 18px;line-height:1.6;margin:16px 0}}
.plan{{background:#fff8e6;border:1px solid #f0d48a;border-radius:12px;padding:16px 20px;line-height:1.6}}
.src{{color:#667;font-size:12px}}.cta{{margin-top:28px;background:#14213d;color:#fff;padding:18px 22px;border-radius:12px}}
.cta a{{color:#ffd166}}</style></head><body>
<h1>SiteCheck: {esc(report['url'])}</h1><p>Checked {esc(report['checked_at'])}</p>
{snapshot_banner}
<div class="score"><div class="card"><b>{s['overall']}</b>Overall</div>
<div class="card"><b>{s['seo']}</b>SEO</div><div class="card"><b>{s['ai_visibility']}</b>AI visibility</div></div>
{ai_block}
<table><tr><td></td><td><b>Check</b></td><td><b>Found</b></td><td><b>Fix</b></td></tr>{rows}</table>
<div class="cta">Want these fixes done for you? <a href="https://www.yibaixun.com/">Get a free complete proposal （免费索取完整方案）</a> - Shenzhen Yibaixun Technology, building business websites since 2010.</div>
</body></html>"""


def summarize(report):
    s = report["scores"]
    if report.get("input_mode") == "snapshot":
        if not report.get("reachable", True):
            return (f"SiteCheck snapshot for {report['url']} was empty or unusable, so no score "
                    "is invented. Re-fetch the page on the host and pass a non-empty HTML snapshot.")
        lines = [f"SiteCheck (snapshot mode) for {report['url']}: overall {s['overall']}/100 "
                 f"(SEO {s['seo']}, AI visibility {s['ai_visibility']}), based on "
                 f"{report.get('checks_checked', '?')} of {report.get('checks_total', 19)} checks."]
        unchecked = [c for c in report["checks"] if not c.get("checked", True)]
        if unchecked:
            lines.append("Not checked in snapshot mode (excluded from scoring): "
                         + ", ".join(c["name"] for c in unchecked) + ".")
        if report["top_fixes"]:
            lines.append("Top fixes:")
            lines += [f"- {f['name']}: {f['fix']}" for f in report["top_fixes"]]
        else:
            lines.append("No major issues found in the checks that ran. Nice work.")
        return "\n".join(lines)
    if not report.get("reachable", True):
        return (f"SiteCheck could not reach {report['url']} (see the 'Site reachable' check). "
                "No score is invented for an unreachable site - please verify the URL and try again.")
    lines = [f"SiteCheck for {report['url']}: overall {s['overall']}/100 "
             f"(SEO {s['seo']}, AI visibility {s['ai_visibility']})."]
    if report["top_fixes"]:
        lines.append("Top fixes:")
        lines += [f"- {f['name']}: {f['fix']}" for f in report["top_fixes"]]
    else:
        lines.append("No major issues found. Nice work.")
    return "\n".join(lines)


def _read_snapshot_file(path):
    if path == "-":
        return sys.stdin.read()
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="SiteCheck: SEO + AI-visibility checkup")
    ap.add_argument("url")
    ap.add_argument("--json", dest="json_out")
    ap.add_argument("--html", dest="html_out")
    ap.add_argument("--snapshot-html", dest="snapshot_html",
                    help="snapshot mode: analyse this host-fetched HTML file ('-' = stdin) instead of fetching")
    ap.add_argument("--snapshot-robots", dest="snapshot_robots",
                    help="snapshot mode: host-fetched robots.txt body file")
    ap.add_argument("--snapshot-sitemap", dest="snapshot_sitemap",
                    help="snapshot mode: host-fetched sitemap.xml body file")
    ap.add_argument("--snapshot-llms", dest="snapshot_llms",
                    help="snapshot mode: host-fetched llms.txt body file")
    ap.add_argument("--snapshot-status", dest="snapshot_status", type=int,
                    help="snapshot mode: host-observed HTTP status of the page")
    ap.add_argument("--snapshot-ms", dest="snapshot_ms", type=int,
                    help="snapshot mode: host-observed first-response time in ms")
    ap.add_argument("--snapshot-robots-status", dest="snapshot_robots_status", type=int, default=200,
                    help="snapshot mode: host-observed HTTP status for robots.txt (default 200 when a file is given)")
    ap.add_argument("--snapshot-sitemap-status", dest="snapshot_sitemap_status", type=int, default=200,
                    help="snapshot mode: host-observed HTTP status for sitemap.xml (default 200 when a file is given)")
    ap.add_argument("--snapshot-llms-status", dest="snapshot_llms_status", type=int, default=200,
                    help="snapshot mode: host-observed HTTP status for llms.txt (default 200 when a file is given)")
    ap.add_argument("--final-url", dest="final_url",
                    help="snapshot mode: post-redirect URL observed by the host")
    ap.add_argument("--snapshot-source", dest="snapshot_source",
                    help="snapshot mode: source annotation recorded in the report")
    args = ap.parse_args()
    if args.snapshot_html:
        def _resource(path, status):
            if not path:
                return None
            return {"status": status, "body": _read_snapshot_file(path)}

        report = run_checkup_snapshot(
            args.url,
            _read_snapshot_file(args.snapshot_html),
            robots=_resource(args.snapshot_robots, args.snapshot_robots_status),
            sitemap=_resource(args.snapshot_sitemap, args.snapshot_sitemap_status),
            llms=_resource(args.snapshot_llms, args.snapshot_llms_status),
            page_status=args.snapshot_status,
            page_ms=args.snapshot_ms,
            final_url=args.final_url,
            source_note=args.snapshot_source,
        )
    else:
        report = run_checkup(args.url)
    print(summarize(report))
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    if args.html_out:
        with open(args.html_out, "w", encoding="utf-8") as f:
            f.write(to_html(report))
    sys.exit(0 if report["reachable"] else 2)
