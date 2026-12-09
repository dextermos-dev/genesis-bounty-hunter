"""
Unit Tests for LiveX402MicroServiceServer (RFC-x402 M2M Monetization)
"""

import os
import tempfile
import unittest
from unittest.mock import patch

from tools.live_x402_api_server import LiveX402MicroServiceServer, create_fastapi_app


class TestLiveX402MicroServiceServer(unittest.TestCase):
    def setUp(self):
        self.server = LiveX402MicroServiceServer()

    def test_01_http_402_challenge(self):
        res = self.server.handle_request("/api/v1/shield/url", {"url": "https://example.com"})
        self.assertEqual(res["status"], 402)
        self.assertIn("x402_quote", res)
        self.assertEqual(res["x402_quote"]["recipient_wallet"], "0x8366bCe3a2D379De7656D7A67015789FaF999f20")
        self.assertEqual(res["x402_quote"]["cost_usdc"], 0.005)

    def test_02_paid_request_execution(self):
        valid_tx = "0x" + "b" * 64
        res = self.server.handle_request(
            endpoint="/api/v1/shield/url",
            payload={"url": "https://github.com/dextermos-dev/genesis-bounty-hunter"},
            auth_payment_header=f"Base-x402 {valid_tx}"
        )
        self.assertEqual(res["status"], 200)
        self.assertTrue(res["data"]["is_safe"])
        self.assertEqual(res["receipt"]["beneficiary"], "0x8366bCe3a2D379De7656D7A67015789FaF999f20")
        self.assertEqual(res["receipt"]["cost_usdc"], 0.005)
        self.assertEqual(self.server.total_revenue_collected, 0.005)

    def test_03_onchain_base_usdc_verification_and_replay_protection(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = os.path.join(tmp_dir, "x402_test.sqlite")
            srv = LiveX402MicroServiceServer(verify_onchain=True, db_path=db_path)
            tx_hash = "0x" + "a" * 64
            to_topic = "0x" + srv.OFFICIAL_SETTLEMENT_WALLET.lower().replace("0x", "").zfill(64)

            class FakeRpcResp:
                def raise_for_status(self):
                    return None

                def json(self):
                    return {
                        "result": {
                            "status": "0x1",
                            "logs": [
                                {
                                    "address": srv.BASE_USDC_CONTRACT,
                                    "topics": [srv.TRANSFER_TOPIC0, "0x" + "0" * 64, to_topic],
                                    "data": hex(5_000),  # 0.005 USDC
                                }
                            ],
                        }
                    }

            with patch("tools.live_x402_api_server.requests.post", return_value=FakeRpcResp()):
                res1 = srv.handle_request(
                    "/api/v1/shield/url",
                    {"url": "https://example.org"},
                    auth_payment_header=f"Base-x402 {tx_hash}",
                )
                self.assertEqual(res1["status"], 200)

                # Replay del mismo tx_hash debe rechazarse con 402
                res2 = srv.handle_request(
                    "/api/v1/shield/url",
                    {"url": "https://example.org"},
                    auth_payment_header=f"Base-x402 {tx_hash}",
                )
                self.assertEqual(res2["status"], 402)
                self.assertIn("replay", res2["error"].lower())

    def test_04_fastapi_app_routes(self):
        from fastapi.testclient import TestClient

        app = create_fastapi_app(verify_onchain=False)
        client = TestClient(app)
        h = client.get("/health")
        self.assertEqual(h.status_code, 200)
        self.assertEqual(h.json()["status"], "ONLINE")

        c = client.post("/api/v1/shield/url", json={"url": "https://example.com"})
        self.assertEqual(c.status_code, 402)
        self.assertIn("PAYMENT-REQUIRED", c.headers)

        wk = client.get("/.well-known/x402")
        self.assertEqual(wk.status_code, 200)
        self.assertEqual(len(wk.json()["resources"]), 6)

        fav = client.get("/favicon.ico")
        self.assertEqual(fav.status_code, 200)

        g402 = client.get("/api/v1/market/funding-board")
        self.assertEqual(g402.status_code, 402)
        self.assertIn("PAYMENT-REQUIRED", g402.headers)
        self.assertEqual(g402.json()["x402Version"], 2)
        self.assertEqual(g402.json()["accepts"][0]["extra"]["name"], "USD Coin")

        oa = client.get("/openapi.json")
        self.assertEqual(oa.status_code, 200)
        spec = oa.json()
        self.assertIn("email", spec["info"].get("contact", {}))
        self.assertIn("x-guidance", spec["info"])
        for free_p in ["/", "/.well-known/x402", "/health", "/favicon.ico"]:
            self.assertEqual(spec["paths"][free_p]["get"].get("security"), [])
        paid_paths = [
            "/api/v1/market/funding-board",
            "/api/v1/market/signals-15m",
            "/api/v1/market/early-protocols",
            "/api/v1/shield/url",
            "/api/v1/shield/threat",
            "/api/v1/audit/anchor",
        ]
        for p in paid_paths:
            post_op = spec["paths"][p]["post"]
            self.assertIn("x-payment-info", post_op)
            self.assertIn("402", post_op["responses"])
            self.assertIn("requestBody", post_op)

    def test_05_market_endpoints_live_data_mocked(self):
        valid_tx = "0x" + "c" * 64
        with patch.object(
            self.server,
            "_fetch_hyperliquid_funding_board",
            return_value={"source": "hyperliquid_live", "total_assets": 235, "top_funding_extremes": []},
        ), patch.object(
            self.server,
            "_fetch_validated_15m_signals",
            return_value={"strategy": "15m_mean_reversion_365d_validated", "signals": []},
        ):
            r1 = self.server.handle_request("/api/v1/market/funding-board", {}, auth_payment_header=valid_tx)
            r2 = self.server.handle_request("/api/v1/market/signals-15m", {}, auth_payment_header=valid_tx)

        self.assertEqual(r1["status"], 200)
        self.assertEqual(r1["receipt"]["cost_usdc"], 0.008)
        self.assertEqual(r2["status"], 200)
        self.assertEqual(r2["receipt"]["cost_usdc"], 0.010)


if __name__ == "__main__":
    unittest.main()
