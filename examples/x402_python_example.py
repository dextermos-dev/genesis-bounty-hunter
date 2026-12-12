"""
Minimal Python client for Genesis Sovereign x402 Gateway.
Supports both free trial calls (3/day per IP, no wallet) and paid x402 Base USDC calls.

Usage:
    python3 examples/x402_python_example.py
    PAYMENT_SIGNATURE=<base64_eip3009_or_tx_hash> python3 examples/x402_python_example.py
"""

import json
import os
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://genesis-x402-gateway.onrender.com"


def call_gateway(endpoint: str, params: dict, payment_signature: str = "") -> dict:
    query = urllib.parse.urlencode(params)
    url = f"{BASE_URL}{endpoint}?{query}"
    headers = {"Accept": "application/json", "User-Agent": "Genesis-Python-Client/1.0"}
    if payment_signature:
        headers["PAYMENT-SIGNATURE"] = payment_signature
    else:
        url = f"{url}&trial=1"

    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return json.loads(err.read().decode("utf-8"))


if __name__ == "__main__":
    sig = os.getenv("PAYMENT_SIGNATURE", "").strip()
    print("1) Checking safe-fetch firewall...")
    res = call_gateway("/api/v1/agent/safe-fetch", {"url": "https://example.org"}, payment_signature=sig)
    print(json.dumps(res, indent=2))
