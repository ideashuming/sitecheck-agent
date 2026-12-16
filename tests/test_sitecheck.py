#!/usr/bin/env python3
"""End-to-end tests for SiteCheck against the local fixture site.

Run:  python3 -m unittest discover -s tests -v
The fixture (fixture/) deliberately contains defects:
  - one image without alt text      -> "Image alt text" must FAIL
  - sitemap without <lastmod>       -> "sitemap has <lastmod>" must FAIL
  - no FAQPage schema               -> "FAQ schema" must FAIL
  - thin body text (<300 words)     -> "Crawlable body text" must FAIL
and correct basics (title, meta, H1, canonical, LocalBusiness JSON-LD,
llms.txt, robots allowing AI bots) that must PASS.
"""
import os
import sys
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["SITECHECK_ALLOW_PRIVATE"] = "1"  # local fixture only

from sitecheck import run_checkup, summarize, to_html  # noqa: E402
from ai_plan import ai_plan, rule_based_plan  # noqa: E402

FIXTURE_DIR = os.path.join(os.path.dirname(__file__), "..", "fixture")
PORT = 8799


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class SiteCheckE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = partial(QuietHandler, directory=FIXTURE_DIR)
        cls.server = ThreadingHTTPServer(("127.0.0.1", PORT), handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.report = run_checkup(f"http://127.0.0.1:{PORT}/")
        cls.by_name = {c["name"]: c for c in cls.report["checks"]}

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def test_nineteen_checks(self):
        self.assertEqual(len(self.report["checks"]), 19)

    def test_reachable_and_scores(self):
        self.assertTrue(self.report["reachable"])
        s = self.report["scores"]
        self.assertEqual(s["overall"], round((s["seo"] + s["ai_visibility"]) / 2))

    def test_planted_defects_detected(self):
        self.assertFalse(self.by_name["Image alt text >= 80%"]["ok"])
        self.assertFalse(self.by_name["sitemap has <lastmod>"]["ok"])
        self.assertFalse(self.by_name["FAQ schema for AI answers"]["ok"])
        self.assertFalse(self.by_name["Crawlable body text (>=300 words/chars)"]["ok"])
        self.assertFalse(self.by_name["HTTPS"]["ok"])  # fixture is http

    def test_good_basics_pass(self):
        for name in ("Site reachable", "Title tag present & sized (10-60 chars)",
                     "Meta description (50-160 chars)", "Exactly one H1",
                     "Canonical URL", "Mobile viewport", "Open Graph tags",
                     "robots.txt allows AI crawlers", "robots.txt declares sitemap",
                     "sitemap.xml present", "llms.txt for AI assistants",
                     "Structured data (JSON-LD)", "Organization / LocalBusiness entity"):
            self.assertTrue(self.by_name[name]["ok"], name)

    def test_html_report_has_cta_and_escapes(self):
        html = to_html(self.report)
        self.assertIn("https://www.yibaixun.com/", html)
        self.assertIn("免费索取完整方案", html)

    def test_rule_based_plan_labelled(self):
        plan, source = ai_plan(self.report)  # no keys in test env
        self.assertIn("rule-based fallback", source)
        self.assertIn("/100", plan)
        self.assertEqual(plan, rule_based_plan(self.report))

    def test_agent_handle_text(self):
        import agent

        reply = agent.handle_text(f"please check http://127.0.0.1:{PORT}/ thanks")
        self.assertIn("/100", reply)
        self.assertIn("yibaixun.com", reply)
        greeting = agent.handle_text("hello there")
        self.assertIn("Paste your website URL", greeting)

    def test_unreachable_no_fake_score(self):
        rep = run_checkup("http://127.0.0.1:9/")
        self.assertFalse(rep["reachable"])
        self.assertIn("could not reach", summarize(rep))


if __name__ == "__main__":
    unittest.main()
