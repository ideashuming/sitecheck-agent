#!/usr/bin/env python3
"""Tests for snapshot input mode (host-fetched HTML, no sandbox fetching).

Run:  python3 -m unittest discover -s tests -v

Snapshot mode exists for network-restricted sandboxes (Luxor
NEVER_PURCHASED): the host fetches the page, the sandbox analyses the
snapshot. These tests pin the honesty contract:
  - HTML-only snapshot: 12 checks run, 7 network checks are
    "not_checked", excluded from scoring and from top_fixes.
  - Scores are computed only over checks that ran (recomputed here
    independently) - no invented pass/fail for unreachable resources.
  - Full bundle (host also fetched robots/sitemap/llms + status/ms):
    all 19 checks run; reachability/speed labelled host-observed;
    a host-observed 404 still fails honestly.
  - Empty snapshot: reachable=False, summary refuses to present a score.
  - Live mode is untouched: input_mode "live", every check checked.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["SITECHECK_ALLOW_PRIVATE"] = "1"  # local fixture only

from sitecheck import run_checkup, run_checkup_snapshot, summarize, to_html  # noqa: E402
from ai_plan import rule_based_plan  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
FIXTURE_DIR = os.path.join(ROOT, "fixture")

NETWORK_CHECKS = {
    "Site reachable",
    "Fast first response (<1500 ms)",
    "robots.txt allows AI crawlers",
    "robots.txt declares sitemap",
    "sitemap.xml present",
    "sitemap has <lastmod>",
    "llms.txt for AI assistants",
}

_SENTENCE = ("We build business websites and mini programs for growing companies "
             "that want more inquiries from search engines and AI answers every week. ")
GOOD_HTML = """<!DOCTYPE html><html lang="en"><head>
<title>Shenzhen Website Design Company - Yibaixun</title>
<meta name="description" content="Shenzhen website design company building business websites and mini programs since 2010. Get a free proposal today.">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta property="og:title" content="Yibaixun"><meta property="og:description" content="Website design in Shenzhen">
<link rel="canonical" href="https://example.com/">
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Organization","name":"Demo Co","foundingDate":"2010"}</script>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"FAQPage","mainEntity":[{"@type":"Question","name":"How long?","acceptedAnswer":{"@type":"Answer","text":"Four weeks."}}]}</script>
</head><body><h1>Business website design in Shenzhen</h1><h2>Services</h2>
<p>__BODY__</p>
<img src="a.jpg" alt="Office"><img src="b.jpg" alt="Team">
</body></html>""".replace("__BODY__", _SENTENCE * 30)

MINIMAL_HTML = "<html><body><p>hi</p></body></html>"

ROBOTS_OK = "User-agent: *\nAllow: /\nSitemap: https://example.com/sitemap.xml\n"
SITEMAP_OK = ('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
              "<url><loc>https://example.com/</loc><lastmod>2026-12-01</lastmod></url></urlset>")


def recompute_scores(report):
    """Independent score recomputation over checked checks only."""
    out = {}
    for cat, key in (("seo", "seo"), ("ai", "ai_visibility")):
        total = sum(c["points"] for c in report["checks"] if c["category"] == cat and c["checked"])
        got = sum(c["points"] for c in report["checks"]
                  if c["category"] == cat and c["checked"] and c["ok"])
        out[key] = round(100 * got / total) if total else 0
    out["overall"] = round((out["seo"] + out["ai_visibility"]) / 2)
    return out


class SnapshotHtmlOnly(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.good = run_checkup_snapshot("https://example.com/", GOOD_HTML)
        cls.good_by_name = {c["name"]: c for c in cls.good["checks"]}
        cls.minimal = run_checkup_snapshot("https://example.com/", MINIMAL_HTML)
        cls.min_by_name = {c["name"]: c for c in cls.minimal["checks"]}

    def test_report_shape_and_mode(self):
        self.assertEqual(self.good["input_mode"], "snapshot")
        self.assertEqual(len(self.good["checks"]), 19)
        self.assertEqual(self.good["checks_total"], 19)
        self.assertEqual(self.good["checks_checked"], 12)
        self.assertTrue(self.good["reachable"])
        self.assertIn("Snapshot mode", self.good["score_basis"])
        self.assertTrue(self.good["snapshot_source"])

    def test_network_checks_not_checked(self):
        for name in NETWORK_CHECKS:
            c = self.good_by_name[name]
            self.assertFalse(c["checked"], name)
            self.assertEqual(c["status"], "not_checked", name)
            self.assertFalse(c["ok"], name)
            self.assertIn("snapshot mode: not checked", c["detail"], name)
        checked_names = {c["name"] for c in self.good["checks"] if c["checked"]}
        self.assertEqual(len(checked_names), 12)
        self.assertFalse(checked_names & NETWORK_CHECKS)

    def test_good_page_scores_only_over_checked(self):
        # All 12 HTML/scheme checks pass on the good page -> 100s, and the
        # score must equal an independent recomputation that excludes
        # the 7 not_checked checks from every denominator.
        self.assertEqual(self.good["scores"], recompute_scores(self.good))
        self.assertEqual(self.good["scores"], {"overall": 100, "seo": 100, "ai_visibility": 100})
        self.assertEqual(self.good["top_fixes"], [])

    def test_minimal_page_fails_honestly(self):
        for name in ("Title tag present & sized (10-60 chars)",
                     "Meta description (50-160 chars)", "Exactly one H1",
                     "Canonical URL", "Mobile viewport", "Open Graph tags",
                     "Crawlable body text (>=300 words/chars)",
                     "Structured data (JSON-LD)", "FAQ schema for AI answers",
                     "Organization / LocalBusiness entity"):
            self.assertTrue(self.min_by_name[name]["checked"], name)
            self.assertFalse(self.min_by_name[name]["ok"], name)
        self.assertTrue(self.min_by_name["HTTPS"]["ok"])  # https URL
        self.assertEqual(self.minimal["scores"], recompute_scores(self.minimal))
        self.assertLess(self.minimal["scores"]["overall"], 50)
        # top_fixes must never blame the user for un-checked resources.
        fix_names = {f["name"] for f in self.minimal["top_fixes"]}
        self.assertFalse(fix_names & NETWORK_CHECKS)

    def test_no_invented_llms_or_robots_verdict(self):
        # The good page would score 100 only because llms/robots/sitemap
        # are excluded - they must not appear as passes anywhere.
        for name in ("llms.txt for AI assistants", "robots.txt allows AI crawlers",
                     "sitemap.xml present"):
            self.assertNotEqual(self.good_by_name[name]["status"], "pass", name)
        text = summarize(self.good)
        self.assertIn("snapshot mode", text)
        self.assertIn("12 of 19", text)
        self.assertIn("Not checked in snapshot mode", text)
        plan = rule_based_plan(self.good)
        self.assertIn("snapshot mode", plan)
        self.assertIn("12 of 19", plan)

    def test_html_report_marks_snapshot(self):
        html = to_html(self.good)
        self.assertIn("Snapshot mode", html)
        self.assertIn("not checked", html)
        self.assertIn("https://www.yibaixun.com/", html)  # CTA kept


class SnapshotFullBundle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run_checkup_snapshot(
            "https://example.com/", GOOD_HTML,
            robots=ROBOTS_OK,                       # str asserts host-fetched 200
            sitemap={"status": 200, "body": SITEMAP_OK},
            llms={"status": 404, "body": ""},       # host really observed a 404
            page_status=200, page_ms=320,
            final_url="https://example.com/home",
            source_note="unit test bundle",
        )
        cls.by_name = {c["name"]: c for c in cls.report["checks"]}

    def test_all_nineteen_checked(self):
        self.assertEqual(self.report["checks_checked"], 19)
        self.assertTrue(all(c["checked"] for c in self.report["checks"]))
        self.assertEqual(self.report["scores"], recompute_scores(self.report))
        self.assertEqual(self.report["snapshot_source"], "unit test bundle")
        self.assertEqual(self.report["final_url"], "https://example.com/home")

    def test_host_observed_labelling(self):
        self.assertTrue(self.by_name["Site reachable"]["ok"])
        self.assertIn("host-observed", self.by_name["Site reachable"]["detail"])
        self.assertTrue(self.by_name["Fast first response (<1500 ms)"]["ok"])
        self.assertIn("host-observed", self.by_name["Fast first response (<1500 ms)"]["detail"])
        self.assertIn("host-fetched snapshot", self.by_name["robots.txt allows AI crawlers"]["detail"])

    def test_bundle_checks_evaluate_real_content(self):
        self.assertTrue(self.by_name["robots.txt allows AI crawlers"]["ok"])
        self.assertTrue(self.by_name["robots.txt declares sitemap"]["ok"])
        self.assertTrue(self.by_name["sitemap.xml present"]["ok"])
        self.assertTrue(self.by_name["sitemap has <lastmod>"]["ok"])
        # Host-observed 404 must fail, not be papered over.
        self.assertFalse(self.by_name["llms.txt for AI assistants"]["ok"])
        self.assertIn("llms.txt for AI assistants",
                      {f["name"] for f in self.report["top_fixes"]})


class SnapshotEdgeCases(unittest.TestCase):
    def test_empty_snapshot_no_fake_score(self):
        rep = run_checkup_snapshot("https://example.com/", "")
        self.assertFalse(rep["reachable"])
        self.assertIn("no score is invented", summarize(rep))

    def test_none_html_rejected(self):
        with self.assertRaises(ValueError):
            run_checkup_snapshot("https://example.com/", None)

    def test_bad_resource_type_rejected(self):
        with self.assertRaises(TypeError):
            run_checkup_snapshot("https://example.com/", GOOD_HTML, robots=42)

    def test_http_url_https_check_still_runs(self):
        rep = run_checkup_snapshot("http://example.com/", GOOD_HTML)
        by_name = {c["name"]: c for c in rep["checks"]}
        self.assertTrue(by_name["HTTPS"]["checked"])
        self.assertFalse(by_name["HTTPS"]["ok"])
        self.assertIn("certificate not verified", by_name["HTTPS"]["detail"])


class SnapshotCli(unittest.TestCase):
    def test_cli_snapshot_html_file(self):
        with tempfile.TemporaryDirectory() as td:
            page = os.path.join(td, "page.html")
            out = os.path.join(td, "report.json")
            with open(page, "w", encoding="utf-8") as f:
                f.write(GOOD_HTML)
            proc = subprocess.run(
                [sys.executable, os.path.join(ROOT, "sitecheck.py"),
                 "https://example.com/", "--snapshot-html", page, "--json", out],
                capture_output=True, text=True, timeout=60)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("snapshot mode", proc.stdout)
            with open(out, encoding="utf-8") as f:
                report = json.load(f)
            self.assertEqual(report["input_mode"], "snapshot")
            self.assertEqual(report["checks_checked"], 12)

    def test_cli_snapshot_stdin_and_resources(self):
        with tempfile.TemporaryDirectory() as td:
            robots = os.path.join(td, "robots.txt")
            out = os.path.join(td, "report.json")
            with open(robots, "w", encoding="utf-8") as f:
                f.write(ROBOTS_OK)
            proc = subprocess.run(
                [sys.executable, os.path.join(ROOT, "sitecheck.py"),
                 "https://example.com/", "--snapshot-html", "-",
                 "--snapshot-robots", robots, "--snapshot-status", "200",
                 "--snapshot-ms", "250", "--json", out],
                input=GOOD_HTML, capture_output=True, text=True, timeout=60)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            with open(out, encoding="utf-8") as f:
                report = json.load(f)
            # HTML + robots (2) + reachable + speed = 16 checked.
            self.assertEqual(report["checks_checked"], 16)
            by_name = {c["name"]: c for c in report["checks"]}
            self.assertTrue(by_name["robots.txt allows AI crawlers"]["ok"])
            self.assertEqual(by_name["llms.txt for AI assistants"]["status"], "not_checked")


class LuxorBundleRoundTrip(unittest.TestCase):
    """Simulate the Luxor flow locally: host fetch -> bundle -> sandbox-side
    analysis. No Luxor SDK or network beyond the local fixture server."""

    PORT = 8798

    @classmethod
    def setUpClass(cls):
        class Quiet(SimpleHTTPRequestHandler):
            def log_message(self, *args):
                pass

        handler = partial(Quiet, directory=FIXTURE_DIR)
        cls.server = ThreadingHTTPServer(("127.0.0.1", cls.PORT), handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def test_fetch_snapshot_then_sandbox_analysis(self):
        import luxor_run

        url = f"http://127.0.0.1:{self.PORT}/"
        bundle = luxor_run.fetch_snapshot(url)
        self.assertEqual(bundle["page_status"], 200)
        self.assertIn("Shenzhen Website Design", bundle["html"])
        self.assertEqual(bundle["robots"]["status"], 200)
        self.assertEqual(bundle["llms"]["status"], 200)

        with tempfile.TemporaryDirectory() as td:
            bundle_path = os.path.join(td, "snapshot.json")
            with open(bundle_path, "w", encoding="utf-8") as f:
                json.dump(bundle, f)
            cwd = os.getcwd()
            os.chdir(td)
            try:
                report = luxor_run.sandbox_main_snapshot(bundle_path)
            finally:
                os.chdir(cwd)
            self.assertTrue(os.path.exists(os.path.join(td, "report.json")))
            self.assertTrue(os.path.exists(os.path.join(td, "report.html")))

        self.assertEqual(report["input_mode"], "snapshot")
        self.assertEqual(report["checks_checked"], 19)
        self.assertIn("snapshot input mode", report["execution"])
        by_name = {c["name"]: c for c in report["checks"]}
        # Same planted fixture defects the live suite asserts.
        self.assertFalse(by_name["Image alt text >= 80%"]["ok"])
        self.assertFalse(by_name["sitemap has <lastmod>"]["ok"])
        self.assertTrue(by_name["llms.txt for AI assistants"]["ok"])

    def test_live_mode_untouched(self):
        rep = run_checkup(f"http://127.0.0.1:{self.PORT}/")
        self.assertEqual(rep["input_mode"], "live")
        self.assertEqual(rep["checks_checked"], 19)
        self.assertTrue(all(c["checked"] for c in rep["checks"]))
        self.assertIsNone(rep["snapshot_source"])
        self.assertNotIn("snapshot mode", summarize(rep))


if __name__ == "__main__":
    unittest.main()
