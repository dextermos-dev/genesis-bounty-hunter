// Minimal x402 v2 client example for Genesis Sovereign x402 Gateway
// Usage:
//   npm install @x402/fetch viem
//   EVM_PRIVATE_KEY=0x... node examples/x402_fetch_example.mjs

import { wrapFetchWithPayment } from "@x402/fetch";
import { privateKeyToAccount } from "viem/accounts";

const account = privateKeyToAccount(process.env.EVM_PRIVATE_KEY);
const fetchWithPay = wrapFetchWithPayment(fetch, account);

const target = "https://genesis-x402-gateway.onrender.com/api/v1/agent/safe-fetch?url=https://example.org";
const res = await fetchWithPay(target, { method: "GET" });
console.log("HTTP", res.status, await res.json());
