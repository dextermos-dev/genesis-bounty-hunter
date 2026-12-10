#!/usr/bin/env bash
set -euo pipefail

cd /Users/Administrador/Documents/Genesis_Autonomo_Bounties
python3 tools/run_crypto_hunter_cycle.py >> logs/zero_token_cycle.log 2>&1 || true
python3 tools/sync_dashboard_live.py >> logs/zero_token_cycle.log 2>&1 || true
