#!/usr/bin/env python3
"""Luxor sandbox execution for SiteCheck (Luxor Power-Up).

Two entry points:

1. Host side - run_in_sandbox(url):
   Creates a disposable Luxor sandbox, uploads sitecheck.py + ai_plan.py,
   runs the checkup inside the sandbox, downloads report.json/report.html,
   and returns (report_dict, session_id). The session id + the sandbox
   preview URL are the Power-Up evidence that the agent really executes
   on Luxor.

2. Sandbox side - `python3 luxor_run.py <url>`:
   Runs inside the sandbox: executes the checkup, writes report.json and
   report.html to the working directory, and serves report.html on port
   8000 so Luxor preview-url can expose it as a shareable link.

Requires (host side): pip install luxor-ai  and  LUXOR_API_KEY env.
Sandbox side needs only the Python standard library.

Snapshot input mode (for sandboxes whose network cannot reach ordinary
websites - e.g. a NEVER_PURCHASED Luxor account): the host fetches the
page plus robots.txt / sitemap.xml / llms.txt with the SSRF-guarded
fetcher, bundles them into snapshot.json, and the sandbox analyses the
bundle with sitecheck.run_checkup_snapshot. Every check still runs on
real fetched content; reachability and speed are labelled
host-observed. Host side: run_snapshot_in_sandbox(url).
Sandbox side: `python3 luxor_run.py --snapshot snapshot.json`.
Host-only bundle writer (no Luxor needed, handy for debugging):
`python3 luxor_run.py --fetch-snapshot <url> snapshot.json`.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def sandbox_main(url: str):
    """Executed inside the Luxor sandbox."""
    sys.path.insert(0, HERE)
    from sitecheck import run_checkup, to_html

    report = run_checkup(url)
    try:
        from ai_plan import ai_plan

        plan, source = ai_plan(report)
        report["ai_plan"] = plan
        report["ai_plan_source"] = source
    except Exception as e:  # noqa: BLE001
        report["ai_plan_source"] = f"unavailable in sandbox ({type(e).__name__})"
    report["execution"] = "Luxor sandbox"

    with open("report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    with open("report.html", "w", encoding="utf-8") as f:
        f.write(to_html(report))
    print(json.dumps({"scores": report["scores"], "reachable": report["reachable"]}))
    return report


def fetch_snapshot(url: str) -> dict:
    """Host side: fetch page + robots/sitemap/llms into a snapshot bundle.

    Uses sitecheck.fetch (SSRF-guarded) on the host, where ordinary
    websites are reachable. The bundle is plain JSON so it can be
    written into a network-restricted sandbox and analysed there.
    A resource the host could not fetch keeps its real status/body
    (e.g. llms.txt 404), so sandbox checks stay honest.
    """
    import re
    import urllib.parse

    sys.path.insert(0, HERE)
    from sitecheck import fetch

    if not re.match(r"^https?://", url):
        url = "https://" + url
    parsed = urllib.parse.urlparse(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    page = fetch(url)
    bundle = {
        "url": url,
        "html": page["body"],
        "page_status": page["status"],
        "page_ms": page["ms"] if page["status"] is not None else None,
        "final_url": page["final_url"],
        "source_note": ("Host fetched the page and site resources, then passed the "
                        "snapshot into the Luxor sandbox for analysis (sandbox "
                        "network cannot reach ordinary websites)."),
    }
    for key, path in (("robots", "/robots.txt"), ("sitemap", "/sitemap.xml"),
                      ("llms", "/llms.txt")):
        res = fetch(origin + path)
        bundle[key] = {"status": res["status"], "body": res["body"]}
    return bundle


def sandbox_main_snapshot(bundle_path: str):
    """Executed inside the Luxor sandbox: analyse a snapshot bundle."""
    sys.path.insert(0, HERE)
    from sitecheck import run_checkup_snapshot, to_html

    with open(bundle_path, encoding="utf-8") as f:
        bundle = json.load(f)
    report = run_checkup_snapshot(
        bundle["url"],
        bundle.get("html", ""),
        robots=bundle.get("robots"),
        sitemap=bundle.get("sitemap"),
        llms=bundle.get("llms"),
        page_status=bundle.get("page_status"),
        page_ms=bundle.get("page_ms"),
        final_url=bundle.get("final_url"),
        source_note=bundle.get("source_note"),
    )
    try:
        from ai_plan import ai_plan

        plan, source = ai_plan(report)
        report["ai_plan"] = plan
        report["ai_plan_source"] = source
    except Exception as e:  # noqa: BLE001
        report["ai_plan_source"] = f"unavailable in sandbox ({type(e).__name__})"
    report["execution"] = ("Luxor sandbox (snapshot input mode: host fetched the "
                           "site; sandbox analysed the snapshot)")

    with open("report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    with open("report.html", "w", encoding="utf-8") as f:
        f.write(to_html(report))
    print(json.dumps({"scores": report["scores"], "reachable": report["reachable"],
                      "input_mode": report["input_mode"],
                      "checks_checked": report["checks_checked"]}))
    return report


def run_snapshot_in_sandbox(url: str):
    """Host side: snapshot-mode checkup in a fresh Luxor sandbox.

    Fetches the site on the host, uploads the engine plus the snapshot
    bundle, runs the analysis inside the sandbox, and returns
    (report_dict, session_id). Raises on SDK/sandbox errors - the
    caller decides on fallback. Use this when the sandbox network
    cannot fetch ordinary websites.
    """
    from luxor_ai import Sandbox  # pip install luxor-ai

    bundle = fetch_snapshot(url)
    with Sandbox.create(name="sitecheck", cpu=2, memory_mb=4096, max_duration="10m") as sb:
        for name in ("sitecheck.py", "ai_plan.py", "luxor_run.py"):
            with open(os.path.join(HERE, name), encoding="utf-8") as f:
                sb.write_file(f"/home/tenki/{name}", f.read())
        sb.write_file("/home/tenki/snapshot.json", json.dumps(bundle, ensure_ascii=False))
        env = ""
        if os.getenv("NEBIUS_API_KEY"):
            env = f"NEBIUS_API_KEY={os.environ['NEBIUS_API_KEY']} "
        result = sb.exec(f"cd /home/tenki && {env}python3 luxor_run.py --snapshot snapshot.json")
        raw = sb.read_file("/home/tenki/report.json")
        report = json.loads(raw)
        session = getattr(sb, "id", None) or getattr(sb, "session_id", "unknown")
        report["luxor_session"] = str(session)
        report["luxor_stdout"] = (result.stdout or "")[-2000:]
        return report, str(session)


def serve_report(port=8000):
    """Serve report.html so `luxor sandbox preview-url` can share it."""
    import http.server
    import socketserver

    handler = http.server.SimpleHTTPRequestHandler
    with socketserver.TCPServer(("0.0.0.0", port), handler) as httpd:
        print(f"Serving report on :{port} (Ctrl-C to stop)")
        httpd.serve_forever()


def run_in_sandbox(url: str):
    """Host side: run one checkup in a fresh Luxor sandbox.

    Returns (report_dict, session_id). Raises on SDK/sandbox errors -
    the caller (agent.py) falls back to a local run and labels it.
    """
    from luxor_ai import Sandbox  # pip install luxor-ai

    with Sandbox.create(name="sitecheck", cpu=2, memory_mb=4096, max_duration="10m") as sb:
        for name in ("sitecheck.py", "ai_plan.py", "luxor_run.py"):
            with open(os.path.join(HERE, name), encoding="utf-8") as f:
                sb.write_file(f"/home/tenki/{name}", f.read())
        env = ""
        if os.getenv("NEBIUS_API_KEY"):
            env = f"NEBIUS_API_KEY={os.environ['NEBIUS_API_KEY']} "
        result = sb.exec(f"cd /home/tenki && {env}python3 luxor_run.py {url}")
        raw = sb.read_file("/home/tenki/report.json")
        report = json.loads(raw)
        session = getattr(sb, "id", None) or getattr(sb, "session_id", "unknown")
        report["luxor_session"] = str(session)
        report["luxor_stdout"] = (result.stdout or "")[-2000:]
        return report, str(session)


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--serve":
        serve_report()
    elif len(sys.argv) >= 3 and sys.argv[1] == "--snapshot":
        sandbox_main_snapshot(sys.argv[2])
        if "--serve" in sys.argv:
            serve_report()
    elif len(sys.argv) >= 4 and sys.argv[1] == "--fetch-snapshot":
        bundle = fetch_snapshot(sys.argv[2])
        with open(sys.argv[3], "w", encoding="utf-8") as f:
            json.dump(bundle, f, ensure_ascii=False, indent=2)
        print(json.dumps({"url": bundle["url"], "page_status": bundle["page_status"],
                          "html_bytes": len(bundle["html"].encode("utf-8"))}))
    elif len(sys.argv) >= 2:
        sandbox_main(sys.argv[1])
        if "--serve" in sys.argv:
            serve_report()
    else:
        print(__doc__)
        sys.exit(1)
