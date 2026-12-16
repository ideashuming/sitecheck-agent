#!/usr/bin/env python3
"""Register SiteCheck as a mailbox agent on Agentverse.

Flow (uAgents mailbox connect, programmatic):
  1. GET  /v2/identity/{address}/challenge   (Bearer: Agentverse API key)
  2. POST /v2/identity                       (signed challenge proof)
  3. POST /v2/agents                         (RegistrationRequest, type=mailbox)

The API key is never read directly: requests carry a Muse surrogate
(custom.agentverse connection) which is swapped for the real key on
egress to agentverse.ai. Run with the project venv:

  .venv/bin/python deploy_agentverse.py
"""
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response

from uagents_core.config import AgentverseConfig
from uagents_core.contrib.protocols.chat import chat_protocol_spec
from uagents_core.identity import Identity
from uagents_core.registration import (AgentEndpoint, AgentProfile,
                                       IdentityProof, RegistrationRequest)

SEED = os.getenv("AGENT_SEED", "sitecheck-merry-shipmas-2026")
CFG = AgentverseConfig()
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("redirect refused, verify the endpoint")


def call(method: str, url: str, body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("User-Agent", UA)
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    add_surrogate_to_request(req, "custom.agentverse2",
                             allowed_hosts=["agentverse.ai"])
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=60) as r:
            return r.status, read_json_response(r)
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except json.JSONDecodeError:
            return e.code, {"raw": raw[:1000]}


def main() -> int:
    identity = Identity.from_seed(SEED, 0)
    address = identity.address
    print(f"agent address: {address}")

    status, payload = call("GET", f"{CFG.identity_api}/{address}/challenge")
    print(f"challenge: HTTP {status}")
    if status != 200:
        print(json.dumps(payload, indent=2)[:1000])
        return 1
    challenge = payload["challenge"]

    proof = IdentityProof(
        address=address,
        challenge=challenge,
        challenge_response=identity.sign(challenge.encode()),
    )
    status, payload = call("POST", CFG.identity_api,
                           json.loads(proof.model_dump_json()))
    print(f"identity proof: HTTP {status}")
    if status != 200:
        print(json.dumps(payload, indent=2)[:1000])
        return 1

    registration = RegistrationRequest(
        address=address,
        name="SiteCheck",
        agent_type="mailbox",
        profile=AgentProfile(
            description=("Instant SEO + AI-visibility checkup for business "
                         "websites: 19 checks, a score out of 100, and a "
                         "plain-language fix-it plan."),
            readme=(
                "# SiteCheck\n\nPaste your website URL and get an instant "
                "SEO + AI-visibility checkup with clear fix-it steps. "
                "Built for small businesses that want more inquiries from "
                "search and AI answers.\n\n## Try it\n\nSend a message like "
                "`Check https://example.com` and SiteCheck returns scores, "
                "a prioritised fix-it plan, and a link to the full "
                "19-check report.\n"),
            starter_prompts=[
                "Check https://example.com",
                "Run an SEO and AI-visibility checkup on my website",
            ],
        ),
        endpoints=[AgentEndpoint(url=CFG.mailbox_endpoint, weight=1)],
        protocols=[chat_protocol_spec.digest],
    )
    status, payload = call("POST", CFG.agents_api,
                           json.loads(registration.model_dump_json()))
    print(f"register: HTTP {status}")
    print(json.dumps(payload, indent=2)[:2000])
    if status == 200:
        print(f"ASI:One / Agentverse agent page: "
              f"https://agentverse.ai/agents/{address}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
