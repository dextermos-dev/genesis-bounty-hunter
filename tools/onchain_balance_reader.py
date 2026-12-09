"""
Lector On-Chain de Saldos (Solo Lectura) — tools/onchain_balance_reader.py
Consulta saldos nativos y USDC en Ethereum, Base y Solana mediante JSON-RPC público.
No maneja claves privadas ni ejecuta transacciones.
"""

from __future__ import annotations

import os
from typing import Any, Dict, Optional

import requests

from constants.wallets import (
    BASE_SETTLEMENT_WALLET,
    METAMASK_GAS_WALLET,
    SOLANA_SETTLEMENT_WALLET,
    assert_official_wallet,
)

DEFAULT_RPCS = {
    "ethereum": os.getenv("ETH_RPC_URL", "https://ethereum-rpc.publicnode.com"),
    "base": os.getenv("BASE_RPC_URL", "https://mainnet.base.org"),
    "solana": os.getenv("SOLANA_RPC_URL", "https://solana-rpc.publicnode.com"),
}

USDC_CONTRACTS = {
    "ethereum": "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
    "base": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
}


class OnChainBalanceReader:
    """Consulta saldos públicos on-chain en modo estrictamente de solo lectura."""

    def __init__(self, rpc_urls: Optional[Dict[str, str]] = None, timeout: int = 8):
        self.rpc_urls = {**DEFAULT_RPCS, **(rpc_urls or {})}
        self.timeout = timeout

    def _post_rpc(self, url: str, method: str, params: list[Any]) -> Dict[str, Any]:
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        resp = requests.post(url, json=payload, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        if "error" in data and data["error"] is not None:
            raise RuntimeError(f"RPC error ({method}): {data['error']}")
        return data

    def get_evm_native_balance(self, network: str, address: str) -> float:
        clean_addr = assert_official_wallet(address, network)
        url = self.rpc_urls[network]
        data = self._post_rpc(url, "eth_getBalance", [clean_addr, "latest"])
        wei = int(data["result"], 16)
        return round(wei / 1e18, 8)

    def get_erc20_usdc_balance(self, network: str, address: str) -> float:
        clean_addr = assert_official_wallet(address, network)
        contract = USDC_CONTRACTS[network]
        # balanceOf(address) selector = 0x70a08231
        call_data = "0x70a08231" + clean_addr.lower().replace("0x", "").zfill(64)
        url = self.rpc_urls[network]
        data = self._post_rpc(url, "eth_call", [{"to": contract, "data": call_data}, "latest"])
        raw = data.get("result", "0x0")
        units = int(raw, 16) if raw and raw != "0x" else 0
        return round(units / 1e6, 6)

    def get_solana_balance(self, address: str) -> float:
        clean_addr = assert_official_wallet(address, "solana")
        url = self.rpc_urls["solana"]
        data = self._post_rpc(url, "getBalance", [clean_addr])
        lamports = int(data["result"]["value"])
        return round(lamports / 1e9, 9)

    def fetch_all_balances(self) -> Dict[str, Any]:
        """
        Obtiene los saldos reales de todas las wallets canónicas registradas
        (Settlement EVM, MetaMask/Gas EVM y Solana).
        """
        evm_settlement = assert_official_wallet(BASE_SETTLEMENT_WALLET, "base")
        evm_gas = assert_official_wallet(METAMASK_GAS_WALLET, "evm")
        sol_wallet = assert_official_wallet(SOLANA_SETTLEMENT_WALLET, "solana")

        balances: Dict[str, Any] = {
            "wallets": {
                "evm": evm_settlement,
                "evm_gas": evm_gas,
                "solana": sol_wallet,
            },
            "wallet_details": {"evm_settlement": {}, "evm_gas": {}},
            "networks": {},
            "total_usdc_liquid": 0.0,
            "errors": {},
        }

        for net in ("ethereum", "base"):
            agg_eth = 0.0
            agg_usdc = 0.0
            for label, addr in (("evm_settlement", evm_settlement), ("evm_gas", evm_gas)):
                try:
                    eth_val = self.get_evm_native_balance(net, addr)
                    usdc_val = self.get_erc20_usdc_balance(net, addr)
                    balances["wallet_details"][label][net] = {"eth": eth_val, "usdc": usdc_val}
                    agg_eth = round(agg_eth + eth_val, 8)
                    agg_usdc = round(agg_usdc + usdc_val, 6)
                except Exception as exc:
                    balances["errors"][f"{label}_{net}"] = str(exc)
            balances["networks"][net] = {"eth": agg_eth, "usdc": agg_usdc}
            balances["total_usdc_liquid"] = round(balances["total_usdc_liquid"] + agg_usdc, 6)

        try:
            sol_bal = self.get_solana_balance(sol_wallet)
            balances["networks"]["solana"] = {"sol": sol_bal}
        except Exception as exc:
            balances["errors"]["solana"] = str(exc)
            balances["networks"]["solana"] = {}

        return balances

    def get_recent_base_usdc_incoming(
        self,
        address: Optional[str] = None,
        lookback_blocks: int = 20000,
        limit: int = 15,
    ) -> list[Dict[str, Any]]:
        """Consulta transferencias USDC entrantes recientes en Base L2 vía eth_getLogs (solo lectura)."""
        target = assert_official_wallet(address or BASE_SETTLEMENT_WALLET, "base")
        url = self.rpc_urls["base"]
        latest_hex = self._post_rpc(url, "eth_blockNumber", [])["result"]
        latest_block = int(latest_hex, 16)
        transfer_topic0 = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
        to_topic = "0x" + target.lower().replace("0x", "").zfill(64)

        logs: list[Dict[str, Any]] = []
        for span in (lookback_blocks, 5000, 1500):
            from_block = max(0, latest_block - span)
            try:
                res = self._post_rpc(
                    url,
                    "eth_getLogs",
                    [
                        {
                            "fromBlock": hex(from_block),
                            "toBlock": "latest",
                            "address": USDC_CONTRACTS["base"],
                            "topics": [transfer_topic0, None, to_topic],
                        }
                    ],
                )
                logs = res.get("result") or []
                break
            except Exception:
                continue

        out: list[Dict[str, Any]] = []
        for log in reversed(logs[-limit:]):
            tx_hash = str(log.get("transactionHash") or "")
            raw_val = str(log.get("data") or "0x0")
            amount_usdc = round(int(raw_val, 16) / 1e6, 6)
            block_num = int(log.get("blockNumber", "0x0"), 16) if log.get("blockNumber") else 0
            topics = log.get("topics") or []
            from_addr = ("0x" + topics[1][-40:]) if len(topics) >= 2 and len(topics[1]) >= 42 else "unknown"
            out.append(
                {
                    "amount_usdc": amount_usdc,
                    "token": "USDC",
                    "source": f"Base L2 USDC (de {from_addr[:6]}...{from_addr[-4:]})",
                    "method": "x402 / Direct Base L2",
                    "age": f"Bloque #{block_num}",
                    "block_number": block_num,
                    "from_address": from_addr,
                    "tx_hash": tx_hash,
                    "basescan_url": f"https://basescan.org/tx/{tx_hash}",
                }
            )
        return out
