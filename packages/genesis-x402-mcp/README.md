# genesis-x402-mcp

Zero-config MCP bridge for **Genesis Sovereign x402 Data & Security Gateway** (`https://genesis-x402-gateway.onrender.com`).

## Claude Desktop / Cursor Config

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

## Available Tools (Base L2 USDC via RFC-x402 v2)
- `api_v1_x402_ping` ($0.001)
- `api_v1_agent_injection_check` ($0.002)
- `api_v1_agent_web_search` ($0.002)
- `api_v1_shield_url` ($0.002)
- `api_v1_agent_web_extract` ($0.003)
- `api_v1_shield_threat` ($0.003)
- `api_v1_market_early_protocols` ($0.005)
- `api_v1_market_funding_board` ($0.008)
- `api_v1_market_signals_15m` ($0.010)
- `api_v1_market_token_verdict` ($0.015)
- `api_v1_audit_anchor` ($0.020)
