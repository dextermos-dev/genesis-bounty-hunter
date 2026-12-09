"""
Rastreador Social Sin API Key (X/Twitter & Reddit) — tools/social_tracker.py
Usa el endpoint público de timeline de X Syndication (sin login ni API key)
y PullPush API para Reddit, con filtrado por palabras clave de oportunidades Web3.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

import requests

DEFAULT_X_ACCOUNTS = [
    "base",
    "solana",
    "Layer3xyz",
    "Galxe",
    "superteam",
    "DefiLlama",
    "AirdropAlertcom",
    "coingecko",
    "RetroValix",
    "dexorynlabs",
    "BrainGMI",
]

DEFAULT_X_CLEAN_SEARCH_QUERIES = [
    "polymarket bot -grok -pump.fun -fomo",
    "x402 earn USDC -grok",
    "base builder rewards -airdrop -giveaway",
    "complete-set arbitrage polymarket -grok",
]

DEFAULT_SPAM_EXCLUSIONS = [
    "grok bot",
    "pump.fun",
    "apple pay",
    "41.93x",
    "overnight",
    "turned $",
    "copying wallets",
    "exit liquidity",
]

DEFAULT_REDDIT_SUBREDDITS = [
    "solana",
    "ethdev",
    "defi",
    "CryptoCurrency",
]

DEFAULT_OPPORTUNITY_KEYWORDS = [
    "bounty",
    "grant",
    "hackathon",
    "testnet",
    "airdrop",
    "points",
    "incentive",
    "ambassador",
    "depin",
    "faucet",
    "usdc",
    "reward",
    "x402",
    "earn",
]


class SocialTrackerTool:
    """Rastrea señales de oportunidades en X (Twitter) y Reddit sin API keys."""

    def __init__(self, timeout: int = 10):
        self.timeout = timeout
        self.headers = {"User-Agent": "Mozilla/5.0 (compatible; CryptoOpportunityHunter/1.0)"}

    def fetch_x_profile_timeline(self, handle: str, limit: int = 10) -> List[Dict[str, Any]]:
        clean_handle = handle.lstrip("@").strip()
        url = f"https://syndication.twitter.com/srv/timeline-profile/screen-name/{clean_handle}"
        resp = requests.get(url, headers=self.headers, timeout=self.timeout)
        resp.raise_for_status()

        match = re.search(
            r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
            resp.text,
        )
        if not match:
            return []

        data = json.loads(match.group(1))
        entries = (
            data.get("props", {})
            .get("pageProps", {})
            .get("timeline", {})
            .get("entries", [])
        )

        posts: List[Dict[str, Any]] = []
        for entry in entries[:limit]:
            tweet = entry.get("content", {}).get("tweet", {})
            if not tweet:
                continue
            tweet_id = str(tweet.get("id_str") or tweet.get("id") or "")
            text = str(tweet.get("full_text") or tweet.get("text") or "").strip()
            created_at = str(tweet.get("created_at") or "")
            if not text:
                continue
            posts.append(
                {
                    "platform": "x",
                    "id": tweet_id,
                    "author": clean_handle,
                    "created_at": created_at,
                    "text": text,
                    "url": f"https://x.com/{clean_handle}/status/{tweet_id}" if tweet_id else f"https://x.com/{clean_handle}",
                }
            )
        return posts

    def _match_keywords(self, text: str, patterns: List[re.Pattern]) -> List[str]:
        return [p.pattern.replace(r"\b", "") for p in patterns if p.search(text)]

    def _compile_patterns(self, keywords: Optional[List[str]]) -> List[re.Pattern]:
        kw_list = [k.lower().strip() for k in (keywords or DEFAULT_OPPORTUNITY_KEYWORDS) if k.strip()]
        return [re.compile(rf"\b{re.escape(k)}\b", re.IGNORECASE) for k in kw_list]

    def _is_viral_hype_spam(self, text: str) -> bool:
        lower = text.lower()
        return any(term in lower for term in DEFAULT_SPAM_EXCLUSIONS)

    def scan_x_accounts(
        self,
        handles: Optional[List[str]] = None,
        keywords: Optional[List[str]] = None,
        limit_per_handle: int = 10,
        filter_viral_spam: bool = True,
    ) -> Dict[str, Any]:
        target_handles = handles or DEFAULT_X_ACCOUNTS
        patterns = self._compile_patterns(keywords)
        matched: List[Dict[str, Any]] = []
        filtered_spam_count = 0
        errors: Dict[str, str] = {}

        for handle in target_handles:
            try:
                tweets = self.fetch_x_profile_timeline(handle, limit=limit_per_handle)
                for tw in tweets:
                    if filter_viral_spam and self._is_viral_hype_spam(tw["text"]):
                        filtered_spam_count += 1
                        continue
                    hits = self._match_keywords(tw["text"], patterns)
                    if hits:
                        tw["matched_keywords"] = hits
                        matched.append(tw)
            except Exception as exc:
                errors[handle] = str(exc)

        return {"posts": matched, "filtered_spam_count": filtered_spam_count, "errors": errors}

    def scan_reddit_subreddits(
        self,
        subreddits: Optional[List[str]] = None,
        keywords: Optional[List[str]] = None,
        limit_per_sub: int = 15,
    ) -> Dict[str, Any]:
        target_subs = subreddits or DEFAULT_REDDIT_SUBREDDITS
        patterns = self._compile_patterns(keywords)
        matched: List[Dict[str, Any]] = []
        errors: Dict[str, str] = {}

        for sub in target_subs:
            try:
                url = f"https://api.pullpush.io/reddit/search/submission/?subreddit={sub}&size={limit_per_sub}"
                resp = requests.get(url, headers=self.headers, timeout=self.timeout)
                resp.raise_for_status()
                items = resp.json().get("data", [])
                for item in items:
                    title = str(item.get("title") or "")
                    selftext = str(item.get("selftext") or "")
                    combined = f"{title} {selftext}"
                    hits = self._match_keywords(combined, patterns)
                    if hits:
                        permalink = item.get("permalink") or ""
                        full_link = item.get("full_link") or (
                            f"https://www.reddit.com{permalink}" if permalink else f"https://www.reddit.com/r/{sub}"
                        )
                        matched.append(
                            {
                                "platform": "reddit",
                                "id": str(item.get("id") or ""),
                                "subreddit": sub,
                                "author": str(item.get("author") or ""),
                                "created_utc": item.get("created_utc"),
                                "title": title,
                                "text": (title + " — " + selftext[:240]).strip(),
                                "url": full_link,
                                "matched_keywords": hits,
                            }
                        )
            except Exception as exc:
                errors[sub] = str(exc)

        return {"posts": matched, "errors": errors}
