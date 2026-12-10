# genesis-x402-mcp

Zero-config MCP bridge for **Genesis Sovereign x402 Data & Security Gateway** (`https://genesis-x402-gateway.onrender.com`).

Supports **native `@x402/mcp` (`_meta["x402/payment-required"]` / `_meta["x402/payment"]` / `_meta["x402/payment-response"]`)**, `structuredContent`, and HTTP `PAYMENT-SIGNATURE` on **Base L2 (`eip155:8453`)** in **USDC**.

## Claude Desktop / Cursor / Windsurf Config

```json
{
  "mcpServers": {
    "genesis-x402": {
      "command": "npx",
      "args": ["-y", "genesis-x402-mcp"]
    }
  }
}
```

Or connect directly via Streamable HTTP:
`https://genesis-x402-gateway.onrender.com/mcp`

## Free Discovery Tools ($0)
- `free_gateway_catalog` — Full endpoint catalog, USDC pricing, and payment instructions
- `free_base_gas_pulse` — Live Base L2 gas price (`gwei`) and gateway health pulse

## Paid Tools (Base L2 USDC via RFC-x402 v2)
- `api_v1_x402_ping` ($0.001) — Cheap smoke-test & echo
- `api_v1_agent_injection_check` ($0.002) — Prompt-injection & wallet-drain guard
- `api_v1_agent_web_search` ($0.002) — Zero-key web & developer search
- `api_v1_shield_url` ($0.002) — Web3 phishing & drainer URL scanner
- `api_v1_agent_web_extract` ($0.003) — Clean markdown web extractor + injection scan
- `api_v1_shield_threat` ($0.003) — EVM & Solana wallet threat score
- `api_v1_base_wallet_intel` ($0.004) — Base L2 ETH/USDC balance, nonce & contract check
- `api_v1_agent_domain_enrich` ($0.004) — DNS, tech-stack & security header enrichment
- `api_v1_github_repo_audit` ($0.005) — Repo stars, license & maintainer activity audit
- `api_v1_market_early_protocols` ($0.005) — DeFiLlama early protocols radar
- `api_v1_market_funding_board` ($0.008) — Hyperliquid live funding & OI board
- `api_v1_market_signals_15m` ($0.010) — Validated 15m mean-reversion signals
- `api_v1_market_token_verdict` ($0.015) — DexScreener + GoPlus honeypot & liquidity verdict
- `api_v1_audit_anchor` ($0.020) — Solana Anchor Rust AST static security auditor

Settlement Wallet (Base L2 USDC): `0x8366bCe3a2D379De7656D7A67015789FaF999f20`
