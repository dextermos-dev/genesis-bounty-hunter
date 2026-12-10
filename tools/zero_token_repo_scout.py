#!/usr/bin/env python3
"""
Zero-Token Repo Scout (Línea 3 · Auditorías Finder-Pays / Direct-PR)
Cribado 100% Python (0 tokens de LLM) para localizar repositorios crypto activos (<21 días),
Zero-KYC, sin submission fee y sin saturación extrema de bots.
"""

from __future__ import annotations

import base64
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent

EXCLUDED_REPOS = {
    "limitlessprojects/Go-Hybrid",
    "paraloom-labs/paraloom-core",
    "SlopDotCash/slopdotcash",
    "Ayush441-python/AUREN",
}

KYC_OR_FEE_MARKERS = (
    "immunefi.com",
    "hackerone.com",
    "bugcrowd.com",
    "hackenproof.com",
    "stripe connect",
    "kyc required",
    "kyc verification",
    "submission fee",
    "refundable deposit",
    "no monetary rewards",
    "recognition only",
)

CRYPTO_PAYOUT_MARKERS = ("usdc", "usdt", "sol", "solana", "base", "zec", "zcash", "eth")


def load_github_token() -> str:
    tok = os.getenv("GITHUB_TOKEN", "").strip()
    if tok and "tu_" not in tok:
        return tok
    env_file = PROJECT_ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("GITHUB_TOKEN="):
                val = line.split("=", 1)[1].strip().strip('"').strip("'")
                if val and "tu_" not in val:
                    return val
    return ""


def gh_get(url: str, token: str) -> Any:
    headers = {"User-Agent": "curl/8.0", "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"token {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=12) as resp:
        return json.loads(resp.read())


def scout_zero_kyc_repos(max_age_days: int = 21, max_open_issues: int = 300) -> List[Dict[str, Any]]:
    token = load_github_token()
    cutoff = (datetime.now(timezone.utc) - timedelta(days=max_age_days)).strftime("%Y-%m-%d")

    queries = [
        "filename:BOUNTY.md USDC",
        "filename:BOUNTY.md Solana",
        "filename:SECURITY.md USDC Base",
    ]

    seen_repos: set[str] = set()
    candidates: List[Dict[str, Any]] = []

    for idx, q in enumerate(queries):
        if idx > 0:
            time.sleep(0.6)
        url = "https://api.github.com/search/code?q=" + urllib.parse.quote(q) + "&per_page=15"
        try:
            data = gh_get(url, token)
        except Exception:
            continue

        for item in data.get("items", []):
            repo_full = item.get("repository", {}).get("full_name", "")
            path = item.get("path", "")
            if not repo_full or repo_full in seen_repos or repo_full in EXCLUDED_REPOS:
                continue
            seen_repos.add(repo_full)

            try:
                rinfo = gh_get(f"https://api.github.com/repos/{repo_full}", token)
                pushed = str(rinfo.get("pushed_at") or "")
                open_issues = int(rinfo.get("open_issues_count") or 0)
                stars = int(rinfo.get("stargazers_count") or 0)
                if not pushed or pushed[:10] < cutoff:
                    continue
                if open_issues > max_open_issues:
                    continue

                finfo = gh_get(f"https://api.github.com/repos/{repo_full}/contents/{path}", token)
                raw = base64.b64decode(finfo.get("content", "")).decode("utf-8", "ignore")
                low = raw.lower()
                if any(m in low for m in KYC_OR_FEE_MARKERS):
                    continue
                if not any(c in low for c in CRYPTO_PAYOUT_MARKERS):
                    continue

                candidates.append(
                    {
                        "repo": repo_full,
                        "url": f"https://github.com/{repo_full}/blob/{rinfo.get('default_branch', 'main')}/{path}",
                        "stars": stars,
                        "open_issues": open_issues,
                        "pushed_at": pushed,
                        "policy_file": path,
                        "preview": " ".join(raw.splitlines()[:6])[:240],
                    }
                )
            except Exception:
                continue

    candidates.sort(key=lambda c: (c["open_issues"], -c["stars"]))
    return candidates


if __name__ == "__main__":
    results = scout_zero_kyc_repos()
    print(json.dumps({"count": len(results), "candidates": results}, indent=2, ensure_ascii=False))
