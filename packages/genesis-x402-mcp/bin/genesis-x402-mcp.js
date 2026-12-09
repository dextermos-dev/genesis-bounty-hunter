#!/usr/bin/env node
/**
 * Zero-dependency stdio-to-HTTP MCP bridge for Genesis Sovereign x402 Gateway.
 * Usage: npx -y genesis-x402-mcp
 */

const readline = require("readline");

const MCP_URL = process.env.GENESIS_MCP_URL || "https://genesis-x402-gateway.onrender.com/mcp";
const PAYMENT_HDR = process.env.GENESIS_X402_PAYMENT || "";

const rl = readline.createInterface({ input: process.stdin, terminal: false });

rl.on("line", async (line) => {
  const trimmed = line.trim();
  if (!trimmed) return;
  let req;
  try {
    req = JSON.parse(trimmed);
  } catch {
    return;
  }

  const headers = { "Content-Type": "application/json" };
  if (PAYMENT_HDR) {
    headers["PAYMENT-SIGNATURE"] = PAYMENT_HDR;
  }

  try {
    const resp = await fetch(MCP_URL, {
      method: "POST",
      headers,
      body: JSON.stringify(req),
    });
    if (resp.status === 202 || req.id === undefined || req.id === null) {
      return;
    }
    const text = await resp.text();
    if (text) {
      process.stdout.write(text.trim() + "\n");
    }
  } catch (err) {
    if (req.id !== undefined && req.id !== null) {
      process.stdout.write(
        JSON.stringify({
          jsonrpc: "2.0",
          id: req.id,
          error: { code: -32603, message: `Bridge error: ${err.message}` },
        }) + "\n"
      );
    }
  }
});
