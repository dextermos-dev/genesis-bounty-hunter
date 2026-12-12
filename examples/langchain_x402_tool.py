"""
Drop-in LangChain / CrewAI / OpenAI Agents Python tool wrapper
for Genesis Sovereign x402 Security & Preflight Firewall.

Works with 3 free trials/day per IP (?trial=1) or paid x402 PAYMENT-SIGNATURE.
"""

import json
import os
import urllib.parse
import urllib.request
from typing import Any, Dict

GATEWAY_URL = "https://genesis-x402-gateway.onrender.com"


def _call_firewall(endpoint: str, payload: Dict[str, Any]) -> str:
    sig = os.getenv("X402_PAYMENT_SIGNATURE", "").strip()
    url = f"{GATEWAY_URL}{endpoint}" if sig else f"{GATEWAY_URL}{endpoint}?trial=1"
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "Genesis-Agent-Tool/1.0",
    }
    if sig:
        headers["PAYMENT-SIGNATURE"] = sig
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read().decode("utf-8")


def audit_agent_skill(repo_or_skill_url: str) -> str:
    """Audit a GitHub repo or SKILL.md URL before installing it in an AI agent."""
    return _call_firewall("/api/v1/agent/skill-audit", {"url": repo_or_skill_url})


def safe_fetch_markdown(url: str) -> str:
    """Fetch any web page as clean Markdown with SSRF guard and prompt-injection quarantine."""
    return _call_firewall("/api/v1/agent/safe-fetch", {"url": url})


def preflight_base_tx(to_address: str, calldata: str = "0x") -> str:
    """Check a Base L2 transaction for unlimited ERC-20 approvals before signing."""
    return _call_firewall("/api/v1/base/tx-preflight", {"to": to_address, "data": calldata})


if __name__ == "__main__":
    print("Audit demo:", audit_agent_skill("https://github.com/dextermos-dev/genesis-bounty-hunter"))
