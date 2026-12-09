"""
Simulador Paper-Trading (Coste $0) de Polymarket Complete-Set Assembly
tools/polymarket_paper_trader.py

Mide en tiempo real sobre el orderbook CLOB de Polymarket si la variación temporal
de precios permite completar pares YES + NO por debajo de $1.00 (asynchronous complete-set)
sin arriesgar capital real.
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import requests

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEFAULT_OUTPUT_PATH = os.path.join(PROJECT_ROOT, "outputs", "polymarket_paper_sim.json")


class PolymarketPaperTrader:
    """Simulador de arbitraje temporal/estático sobre CLOB real de Polymarket ($0 riesgo)."""

    CRYPTO_KEYWORDS = ("btc", "bitcoin", "eth", "ethereum", "sol", "solana", "up or down", "crypto")
    NICHE_WEATHER_KEYWORDS = ("weather", "temperature", "rain", "snow", "degrees", "celsius", "fahrenheit", "hurricane")

    def __init__(self, timeout: int = 8):
        self.timeout = timeout

    def fetch_candidate_markets(self, limit: int = 40, min_liquidity: float = 1000.0) -> List[Dict[str, Any]]:
        url = f"https://gamma-api.polymarket.com/markets?active=true&closed=false&limit={limit}"
        resp = requests.get(url, timeout=self.timeout)
        resp.raise_for_status()
        markets = resp.json()

        candidates: List[Dict[str, Any]] = []
        for m in markets:
            liq = float(m.get("liquidity") or 0.0)
            if liq < min_liquidity:
                continue
            raw_tokens = m.get("clobTokenIds")
            if isinstance(raw_tokens, str):
                try:
                    token_ids = json.loads(raw_tokens)
                except Exception:
                    token_ids = []
            elif isinstance(raw_tokens, list):
                token_ids = raw_tokens
            else:
                token_ids = []

            if len(token_ids) != 2:
                continue

            question = str(m.get("question") or "")
            q_lower = question.lower()
            is_crypto = any(kw in q_lower for kw in self.CRYPTO_KEYWORDS)
            is_niche = any(kw in q_lower for kw in self.NICHE_WEATHER_KEYWORDS)
            candidates.append(
                {
                    "id": str(m.get("id") or ""),
                    "slug": str(m.get("slug") or ""),
                    "question": question,
                    "liquidity": liq,
                    "token_ids": token_ids,
                    "is_crypto": is_crypto,
                    "is_niche_weather": is_niche,
                }
            )

        # Priorizar mercados de clima/nicho y crypto cortos, luego mayor liquidez
        candidates.sort(key=lambda x: (x["is_niche_weather"], x["is_crypto"], x["liquidity"]), reverse=True)
        return candidates

    def fetch_best_asks(self, token_ids: List[str]) -> Optional[Dict[str, float]]:
        asks_out: List[float] = []
        sizes_out: List[float] = []
        for tid in token_ids:
            resp = requests.get(f"https://clob.polymarket.com/book?token_id={tid}", timeout=self.timeout)
            if resp.status_code != 200:
                return None
            asks = resp.json().get("asks") or []
            if not asks:
                return None
            cheapest = min(asks, key=lambda a: float(a.get("price", 999)))
            asks_out.append(float(cheapest["price"]))
            sizes_out.append(float(cheapest.get("size", 0)))

        return {
            "ask_yes": asks_out[0],
            "ask_no": asks_out[1],
            "size_yes": sizes_out[0],
            "size_no": sizes_out[1],
            "static_combined": round(asks_out[0] + asks_out[1], 6),
        }

    def run_observation_window(
        self,
        max_markets: int = 8,
        snapshots: int = 3,
        interval_seconds: float = 2.0,
        target_combined: float = 0.99,
        save_path: Optional[str] = DEFAULT_OUTPUT_PATH,
    ) -> Dict[str, Any]:
        """
        Observa `max_markets` mercados durante `snapshots` muestras y evalúa:
        - Arbitraje estático simultáneo (static_combined < target_combined)
        - Arbitraje temporal asíncrono (min_ask_yes + min_ask_no < target_combined)
        """
        markets = self.fetch_candidate_markets(limit=40)[:max_markets]
        tracked: Dict[str, Dict[str, Any]] = {}

        for snap_idx in range(snapshots):
            for m in markets:
                mid = m["id"]
                book = self.fetch_best_asks(m["token_ids"])
                if not book:
                    continue
                if mid not in tracked:
                    tracked[mid] = {
                        "id": mid,
                        "question": m["question"],
                        "is_crypto": m["is_crypto"],
                        "liquidity": m["liquidity"],
                        "min_ask_yes": book["ask_yes"],
                        "min_ask_no": book["ask_no"],
                        "min_static_combined": book["static_combined"],
                        "samples": [],
                    }
                entry = tracked[mid]
                entry["min_ask_yes"] = min(entry["min_ask_yes"], book["ask_yes"])
                entry["min_ask_no"] = min(entry["min_ask_no"], book["ask_no"])
                entry["min_static_combined"] = min(entry["min_static_combined"], book["static_combined"])
                entry["samples"].append(book)

            if snap_idx < snapshots - 1 and interval_seconds > 0:
                time.sleep(interval_seconds)

        results: List[Dict[str, Any]] = []
        static_hits = 0
        async_hits = 0
        for item in tracked.values():
            async_combined = round(item["min_ask_yes"] + item["min_ask_no"], 6)
            is_static_arb = item["min_static_combined"] < target_combined
            is_async_arb = async_combined < target_combined
            if is_static_arb:
                static_hits += 1
            if is_async_arb:
                async_hits += 1
            results.append(
                {
                    "id": item["id"],
                    "question": item["question"],
                    "is_crypto": item["is_crypto"],
                    "liquidity": item["liquidity"],
                    "min_ask_yes": item["min_ask_yes"],
                    "min_ask_no": item["min_ask_no"],
                    "min_static_combined": item["min_static_combined"],
                    "async_min_combined": async_combined,
                    "static_arb": is_static_arb,
                    "async_arb": is_async_arb,
                    "samples_count": len(item["samples"]),
                }
            )

        summary = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "markets_observed": len(results),
            "snapshots_per_market": snapshots,
            "target_combined": target_combined,
            "static_arb_hits": static_hits,
            "async_arb_hits": async_hits,
            "results": results,
        }

        if save_path:
            os.makedirs(os.path.dirname(save_path), exist_ok=True)
            with open(save_path, "w", encoding="utf-8") as f:
                json.dump(summary, f, indent=2, ensure_ascii=False)

        return summary
