#!/usr/bin/env python3
"""
Runner Continuo para CryptoOpportunityHunterAgent (Agente 11).
Ejecuta un ciclo completo de investigación multi-fuente, lectura de saldos reales
de todas las wallets canónicas, evaluación EV/riesgo y alertas PROs/CONTRAs.
"""

import json
import os
import sys

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from agents import CryptoOpportunityHunterAgent
from tools.sync_dashboard_live import sync_dashboard_live


def main() -> None:
    agent = CryptoOpportunityHunterAgent()
    result = agent.run_continuous_cycle(limit_per_source=5, min_alert_score=70.0, notify_telegram=True)
    try:
        sync_dashboard_live()
    except Exception:
        pass
    summary = {
        "balances": result["balances"],
        "capital_used_eur": result["capital_used_eur"],
        "total_scanned": result["total_scanned"],
        "new_opportunities_count": result["new_opportunities_count"],
        "actionable_new_count": result["actionable_new_count"],
        "autonomous_executed_count": result["autonomous_executed_count"],
        "pending_user_approval_count": result["pending_user_approval_count"],
        "source_errors": result["source_errors"],
        "daily_report": result["daily_report"],
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
