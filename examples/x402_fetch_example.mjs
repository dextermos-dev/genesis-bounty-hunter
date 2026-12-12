// Minimal x402 v2 client example for Genesis Sovereign x402 Gateway
// Usage:
//   npm install @x402/fetch @x402/evm viem
//   EVM_PRIVATE_KEY=0x... node examples/x402_fetch_example.mjs

import { wrapFetchWithPayment, x402Client } from "@x402/fetch";
import { registerExactEvmScheme } from "@x402/evm/exact/client";
import { privateKeyToAccount } from "viem/accounts";

const rawKey = (process.env.EVM_PRIVATE_KEY || "").trim();
if (!rawKey) {
  console.error("Missing EVM_PRIVATE_KEY env var");
  process.exit(1);
}
const pk = rawKey.startsWith("0x") ? rawKey : `0x${rawKey}`;
const account = privateKeyToAccount(pk);

const client = new x402Client();
registerExactEvmScheme(client, { signer: account });
const fetchWithPay = wrapFetchWithPayment(fetch, client);

const target =
  process.env.X402_TARGET ||
  "https://genesis-x402-gateway.onrender.com/api/v1/x402/ping?ping=hello";
const res = await fetchWithPay(target, { method: "GET" });
console.log("HTTP", res.status, await res.json());
