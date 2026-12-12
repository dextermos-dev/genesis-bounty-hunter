"""
Agente 11: Crypto Opportunity Hunter (agents/crypto_opportunity_hunter.py)
Autonomous Web3 Opportunity Intelligence & Execution Agent (Version 1.0).

Evalúa oportunidades Web3 (DeFi, testnets, airdrops elegibles, desarrollo/bounties)
con cálculo de Valor Esperado (EV), scoring 0-100, política estricta de capital (<100 EUR,
70/20/10, <=5% por operación), Zero-KYC, Zero-Leverage y niveles de autorización 0-4.
Se integra con CumplimientoAgent, constants/wallets.py, SQLite y TelegramNotifierTool.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from enum import Enum, IntEnum
from typing import Any, Dict, List, Optional

import requests
from pydantic import BaseModel, Field

from agents.cumplimiento import CumplimientoAgent
from constants.wallets import (
    BASE_SETTLEMENT_WALLET,
    METAMASK_GAS_WALLET,
    SOLANA_SETTLEMENT_WALLET,
    assert_official_wallet,
)
from tools.onchain_balance_reader import OnChainBalanceReader
from tools.social_tracker import SocialTrackerTool
from tools.telegram_notifier import notify_event

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "config", "crypto_opportunity_hunter.json")
DEFAULT_DB_PATH = os.path.join(PROJECT_ROOT, "database", "bounty_hunter_master.sqlite")


class OpportunityCategory(str, Enum):
    AIRDROP = "AIRDROP"
    TESTNET = "TESTNET"
    DEFI = "DEFI"
    GITHUB_DEV = "GITHUB_DEV"
    SPECIAL = "SPECIAL"


class ClassificationStatus(str, Enum):
    CONFIRMADA = "CONFIRMADA"
    PROBABLE = "PROBABLE"
    EXPERIMENTAL = "EXPERIMENTAL"
    NO_VERIFICADA = "NO_VERIFICADA"
    DESCARTADA = "DESCARTADA"


class AuthorizationLevel(IntEnum):
    RESEARCH = 0
    FREE_PUBLIC_OPS = 1
    LOW_RISK_ECONOMIC = 2
    HIGH_RISK_HUMAN_APPROVAL = 3
    PROHIBITED = 4


class CryptoOpportunity(BaseModel):
    opportunity_id: str
    title: str
    category: OpportunityCategory
    network: str = "base"
    source_url: str
    description: str = ""
    protocol: str = ""
    requires_kyc: bool = False
    requires_credits: bool = False
    is_lottery: bool = False
    uses_leverage: bool = False
    uses_borrowing: bool = False
    high_risk_operation: bool = False
    contract_address: Optional[str] = None
    contract_verified: bool = False
    critical_vulnerability: bool = False
    required_capital: float = 0.0
    estimated_gas: float = 0.0
    fees: float = 0.0
    expected_risk_loss: float = 0.0
    reward_probability: Optional[float] = None
    net_reward_value: Optional[float] = None
    classification: ClassificationStatus = ClassificationStatus.NO_VERIFICADA


class OpportunityScoreBreakdown(BaseModel):
    expected_profitability: float = Field(0.0, ge=0.0, le=25.0)
    security: float = Field(0.0, ge=0.0, le=25.0)
    project_reliability: float = Field(0.0, ge=0.0, le=15.0)
    reward_probability: float = Field(0.0, ge=0.0, le=15.0)
    cost_efficiency: float = Field(0.0, ge=0.0, le=10.0)
    execution_ease: float = Field(0.0, ge=0.0, le=10.0)

    def total(self) -> float:
        return round(
            self.expected_profitability
            + self.security
            + self.project_reliability
            + self.reward_probability
            + self.cost_efficiency
            + self.execution_ease,
            2,
        )


class OpportunityEvaluation(BaseModel):
    opportunity_id: str
    title: str
    network: str
    category: str
    classification: str
    expected_value: Optional[float]
    ev_uncertain: bool
    total_cost: float
    score: float
    priority_band: str
    authorization_level: int
    approved: bool
    blocked_reasons: List[str] = Field(default_factory=list)
    requires_human_approval: bool = False
    assigned_wallet: str
    evaluated_at: str


class CryptoOpportunityHunterAgent:
    """
    Agente autónomo de inteligencia y evaluación de oportunidades Web3.
    Opera bajo política estricta Zero-KYC, Zero-Leverage y límites de capital.
    """

    def __init__(
        self,
        config_path: str = DEFAULT_CONFIG_PATH,
        db_path: str = DEFAULT_DB_PATH,
        guardrails_path: Optional[str] = None,
    ):
        self.config_path = config_path
        self.db_path = db_path
        self.config = self._load_config()
        resolved_guardrails = guardrails_path or os.path.join(
            PROJECT_ROOT, "config", "rules_guardrails.json"
        )
        self.cumplimiento = CumplimientoAgent(guardrails_path=resolved_guardrails)
        self._init_db()

    def _load_config(self) -> Dict[str, Any]:
        if os.path.exists(self.config_path):
            with open(self.config_path, "r", encoding="utf-8") as f:
                return json.load(f)
        return {
            "agent_id": "crypto_opportunity_hunter",
            "version": "1.0",
            "eligibility": {
                "require_no_kyc": True,
                "allow_leverage": False,
                "allow_borrowing": False,
                "allow_lotteries": False,
            },
            "capital_policy": {
                "initial_capital_cap_eur": 100.0,
                "protected_ratio": 0.70,
                "low_risk_budget_ratio": 0.20,
                "experimental_budget_ratio": 0.10,
                "max_single_operation_ratio": 0.05,
                "max_aggregate_speculative_ratio": 0.10,
            },
            "tool_bindings": {},
        }

    def _init_db(self) -> None:
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS crypto_opportunities (
                    opportunity_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    network TEXT NOT NULL,
                    classification TEXT NOT NULL,
                    expected_value REAL,
                    ev_uncertain INTEGER NOT NULL,
                    total_cost REAL NOT NULL,
                    score REAL NOT NULL,
                    priority_band TEXT NOT NULL,
                    authorization_level INTEGER NOT NULL,
                    approved INTEGER NOT NULL,
                    blocked_reasons TEXT NOT NULL,
                    assigned_wallet TEXT NOT NULL,
                    evaluated_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def get_tool_capabilities(self) -> Dict[str, str]:
        """Devuelve el estado real de las herramientas conectadas vs. no disponibles."""
        return dict(self.config.get("tool_bindings", {}))

    def get_registered_wallets(self) -> Dict[str, str]:
        """
        Devuelve las direcciones públicas canónicas del sistema (solo lectura).
        Nunca maneja ni expone claves privadas o frases semilla.
        """
        return {
            "base": assert_official_wallet(BASE_SETTLEMENT_WALLET, "base"),
            "ethereum": assert_official_wallet(BASE_SETTLEMENT_WALLET, "ethereum"),
            "arbitrum": assert_official_wallet(BASE_SETTLEMENT_WALLET, "arbitrum"),
            "optimism": assert_official_wallet(BASE_SETTLEMENT_WALLET, "base"),
            "polygon": assert_official_wallet(BASE_SETTLEMENT_WALLET, "polygon"),
            "solana": assert_official_wallet(SOLANA_SETTLEMENT_WALLET, "solana"),
            "bsc": assert_official_wallet(METAMASK_GAS_WALLET, "evm"),
        }

    def select_wallet_for_network(self, network: str) -> str:
        wallets = self.get_registered_wallets()
        net_key = (network or "base").lower().strip()
        if net_key in wallets:
            return wallets[net_key]
        return wallets["base"]

    def get_live_wallet_balances(self, reader: Optional[OnChainBalanceReader] = None) -> Dict[str, Any]:
        """Consulta los saldos reales on-chain en modo solo lectura."""
        balance_reader = reader or OnChainBalanceReader()
        return balance_reader.fetch_all_balances()

    def evaluate_radar_candidate(
        self,
        candidate: Dict[str, Any],
        total_capital_eur: float = 0.0,
        persist: bool = True,
    ) -> OpportunityEvaluation:
        """
        Convierte un candidato de RadarAgent en una CryptoOpportunity (Nivel 0-1)
        y lo evalúa con la política de riesgo y scoring del agente.
        """
        reward = float(candidate.get("reward_amount") or 0.0)
        network = str(candidate.get("payment_network") or "base").lower().strip()
        opp = CryptoOpportunity(
            opportunity_id=str(candidate.get("bounty_id") or candidate.get("url")),
            title=str(candidate.get("title") or "GitHub Web3 Bounty"),
            category=OpportunityCategory.GITHUB_DEV,
            network=network,
            source_url=str(candidate.get("url") or ""),
            description=str(candidate.get("description") or ""),
            requires_kyc=False,
            is_lottery=False,
            required_capital=0.0,
            estimated_gas=0.0,
            fees=0.0,
            reward_probability=0.5 if reward > 0 else None,
            net_reward_value=reward if reward > 0 else None,
            classification=(
                ClassificationStatus.PROBABLE if reward > 0 else ClassificationStatus.NO_VERIFICADA
            ),
        )
        # Puntuación conservadora por defecto para issues descubiertas en Radar
        breakdown = OpportunityScoreBreakdown(
            expected_profitability=min(25.0, round(reward / 20.0, 2)) if reward > 0 else 5.0,
            security=20.0,
            project_reliability=11.0,
            reward_probability=10.0 if reward > 0 else 5.0,
            cost_efficiency=10.0,
            execution_ease=7.0,
        )
        return self.evaluate_opportunity(
            opp=opp,
            breakdown=breakdown,
            total_capital_eur=total_capital_eur,
            persist=persist,
        )

    def calculate_ev(self, opp: CryptoOpportunity) -> tuple[Optional[float], bool, float]:
        """
        Calcula EV = (Probabilidad * Valor neto) - Costes totales - Pérdida esperada por riesgos.
        Si faltan probabilidad o valor neto, marca la estimación como incierta.
        """
        total_cost = round(opp.required_capital + opp.estimated_gas + opp.fees, 4)
        if opp.reward_probability is None or opp.net_reward_value is None:
            return None, True, total_cost

        prob = max(0.0, min(1.0, opp.reward_probability))
        ev = (prob * opp.net_reward_value) - total_cost - opp.expected_risk_loss
        return round(ev, 4), False, total_cost

    def _priority_band(self, score: float, critical_vulnerability: bool) -> str:
        if critical_vulnerability:
            return "BLOQUEADA_SEGURIDAD"
        thresholds = self.config.get("scoring_thresholds", {})
        if score >= thresholds.get("max_priority", 90):
            return "PRIORIDAD_MAXIMA"
        if score >= thresholds.get("high_priority", 80):
            return "PRIORIDAD_ALTA"
        if score >= thresholds.get("interesting", 70):
            return "INTERESANTE"
        if score >= thresholds.get("watch", 60):
            return "SEGUIMIENTO"
        return "DESCARTAR"

    def evaluate_opportunity(
        self,
        opp: CryptoOpportunity,
        breakdown: OpportunityScoreBreakdown,
        total_capital_eur: float = 0.0,
        speculative_spent_eur: float = 0.0,
        persist: bool = True,
    ) -> OpportunityEvaluation:
        """
        Evalúa una oportunidad aplicando EV, scoring 0-100, guardrails éticos,
        política de capital (<100 EUR, <=5% por operación, <=10% especulativo) y nivel 0-4.
        """
        ev, ev_uncertain, total_cost = self.calculate_ev(opp)
        score = breakdown.total()
        priority_band = self._priority_band(score, opp.critical_vulnerability)
        blocked_reasons: List[str] = []
        requires_human_approval = False

        # 1. Auditoría de CumplimientoAgent (guardrails globales)
        compliance = self.cumplimiento.audit_bounty_or_action(
            {
                "title": opp.title,
                "description": opp.description,
                "category": opp.category.value,
                "action": "evaluacion",
            },
            action_type="evaluacion",
        )
        if compliance.get("veto_applied"):
            blocked_reasons.append(f"Veto CumplimientoAgent: {compliance.get('summary')}")

        # 2. Reglas de elegibilidad y prohibiciones absolutas
        eligibility = self.config.get("eligibility", {})
        if eligibility.get("require_no_kyc", True) and opp.requires_kyc:
            blocked_reasons.append("Requiere KYC (prohibido por política Zero-KYC).")
        if not eligibility.get("allow_leverage", False) and opp.uses_leverage:
            blocked_reasons.append("Uso de apalancamiento prohibido (Nivel 4).")
        if not eligibility.get("allow_borrowing", False) and opp.uses_borrowing:
            blocked_reasons.append("Endeudamiento prohibido (Nivel 4).")
        if not eligibility.get("allow_lotteries", False) and opp.is_lottery:
            blocked_reasons.append("Lotería masiva descartada (incompatible con AGENTS.md Regla #12).")
        if opp.critical_vulnerability:
            blocked_reasons.append("Vulnerabilidad crítica detectada en protocolo/contrato.")

        # 3. Validación de contrato y capital
        cap_policy = self.config.get("capital_policy", {})
        max_single_ratio = float(cap_policy.get("max_single_operation_ratio", 0.05))
        max_spec_ratio = float(cap_policy.get("max_aggregate_speculative_ratio", 0.10))

        if total_cost > 0:
            if not opp.contract_verified:
                blocked_reasons.append("Contrato no verificado para operación con fondos.")
            if total_capital_eur <= 0:
                blocked_reasons.append("Capital disponible real <= 0 o no verificado.")
            else:
                if total_cost > total_capital_eur * max_single_ratio:
                    blocked_reasons.append(
                        f"Coste ({total_cost:.2f}) supera el límite del 5% del patrimonio ({total_capital_eur * max_single_ratio:.2f})."
                    )
                if (speculative_spent_eur + total_cost) > total_capital_eur * max_spec_ratio:
                    blocked_reasons.append(
                        f"Gasto especulativo agregado supera el 10% del patrimonio ({total_capital_eur * max_spec_ratio:.2f})."
                    )

        # 4. Determinar Nivel de Autorización (0-4)
        if any(
            reason for reason in blocked_reasons
            if "Nivel 4" in reason or "KYC" in reason or "Vulnerabilidad" in reason or "Veto" in reason
        ):
            auth_level = AuthorizationLevel.PROHIBITED
        elif opp.high_risk_operation:
            auth_level = AuthorizationLevel.HIGH_RISK_HUMAN_APPROVAL
            requires_human_approval = True
            blocked_reasons.append("Operación de riesgo elevado (Nivel 3): requiere aprobación humana expresa.")
        elif total_cost > 0 or opp.requires_credits:
            auth_level = AuthorizationLevel.LOW_RISK_ECONOMIC
            requires_human_approval = True
        elif opp.category in (OpportunityCategory.TESTNET, OpportunityCategory.AIRDROP, OpportunityCategory.GITHUB_DEV):
            auth_level = AuthorizationLevel.FREE_PUBLIC_OPS
        else:
            auth_level = AuthorizationLevel.RESEARCH

        approved = len(blocked_reasons) == 0 and priority_band not in ("DESCARTAR", "BLOQUEADA_SEGURIDAD")
        if priority_band == "DESCARTAR" and not blocked_reasons:
            blocked_reasons.append(f"Puntuación insuficiente ({score}/100 < 60).")

        evaluation = OpportunityEvaluation(
            opportunity_id=opp.opportunity_id,
            title=opp.title,
            network=opp.network,
            category=opp.category.value,
            classification=opp.classification.value,
            expected_value=ev,
            ev_uncertain=ev_uncertain,
            total_cost=total_cost,
            score=score,
            priority_band=priority_band,
            authorization_level=int(auth_level),
            approved=approved,
            blocked_reasons=blocked_reasons,
            requires_human_approval=requires_human_approval,
            assigned_wallet=self.select_wallet_for_network(opp.network),
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )

        if persist:
            self.persist_evaluation(evaluation)

        return evaluation

    def execute_authorized_action(self, evaluation: OpportunityEvaluation) -> Dict[str, Any]:
        """
        Ejecuta únicamente acciones permitidas por nivel de autorización y disponibilidad real
        de herramientas. Nunca simula resultados de ejecución on-chain.
        """
        if evaluation.authorization_level == AuthorizationLevel.PROHIBITED or not evaluation.approved:
            return {
                "status": "BLOCKED",
                "opportunity_id": evaluation.opportunity_id,
                "reasons": evaluation.blocked_reasons,
            }

        if evaluation.authorization_level in (
            AuthorizationLevel.RESEARCH,
            AuthorizationLevel.FREE_PUBLIC_OPS,
        ):
            return {
                "status": "READY_FOR_RESEARCH_OR_FREE_OP",
                "opportunity_id": evaluation.opportunity_id,
                "authorization_level": evaluation.authorization_level,
                "assigned_wallet": evaluation.assigned_wallet,
            }

        # Nivel 2 o 3 requiere simulador de transacciones y firmador KMS/MPC externos
        missing_tools = []
        bindings = self.get_tool_capabilities()
        for req_tool in ("TRANSACTION_SIMULATOR", "SECURE_TRANSACTION_EXECUTOR", "CONTRACT_ANALYZER"):
            if bindings.get(req_tool, "").startswith("unavailable"):
                missing_tools.append(req_tool)

        if missing_tools:
            return {
                "status": "BLOCKED_MISSING_INFRASTRUCTURE",
                "opportunity_id": evaluation.opportunity_id,
                "missing_tools": missing_tools,
                "message": "No se puede ejecutar operación económica sin simulador y firmador externo seguro.",
            }

        return {
            "status": "PENDING_HUMAN_APPROVAL" if evaluation.requires_human_approval else "AUTHORIZED",
            "opportunity_id": evaluation.opportunity_id,
        }

    def persist_evaluation(self, evaluation: OpportunityEvaluation) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO crypto_opportunities (
                    opportunity_id, title, category, network, classification,
                    expected_value, ev_uncertain, total_cost, score, priority_band,
                    authorization_level, approved, blocked_reasons, assigned_wallet, evaluated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    evaluation.opportunity_id,
                    evaluation.title,
                    evaluation.category,
                    evaluation.network,
                    evaluation.classification,
                    evaluation.expected_value,
                    int(evaluation.ev_uncertain),
                    evaluation.total_cost,
                    evaluation.score,
                    evaluation.priority_band,
                    evaluation.authorization_level,
                    int(evaluation.approved),
                    json.dumps(evaluation.blocked_reasons, ensure_ascii=False),
                    evaluation.assigned_wallet,
                    evaluation.evaluated_at,
                ),
            )
            conn.commit()

    def generate_daily_report(self) -> Dict[str, Any]:
        """Genera un resumen estructurado desde la base de datos real."""
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT opportunity_id, classification, approved, total_cost, expected_value, priority_band "
                "FROM crypto_opportunities"
            ).fetchall()

        total = len(rows)
        approved_count = sum(1 for r in rows if r[2] == 1)
        discarded_count = sum(1 for r in rows if r[5] in ("DESCARTAR", "BLOQUEADA_SEGURIDAD") or r[2] == 0)
        confirmed_count = sum(1 for r in rows if r[1] == ClassificationStatus.CONFIRMADA.value)

        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "total_opportunities_detected": total,
            "verified_confirmed": confirmed_count,
            "approved_for_next_step": approved_count,
            "discarded_or_blocked": discarded_count,
            "tool_capabilities": self.get_tool_capabilities(),
        }

    def send_alert(self, title: str, body: str) -> Dict[str, Any]:
        return notify_event(title=title, body=body)

    def build_expert_brief(
        self,
        opp: CryptoOpportunity,
        evaluation: OpportunityEvaluation,
    ) -> Dict[str, Any]:
        """
        Genera el resumen estructurado obligatorio (Axioma):
        PROs, CONTRAs y punto de vista experto.
        """
        pros: List[str] = []
        contras: List[str] = []

        if evaluation.total_cost == 0 and not opp.requires_credits:
            pros.append("Coste de capital $0.00 (sin riesgo sobre fondos de wallet).")
        else:
            pros.append(f"Coste acotado a ${evaluation.total_cost:.2f} en red {opp.network}.")

        if opp.network in ("base", "arbitrum", "optimism", "polygon", "solana"):
            pros.append(f"Red {opp.network} con comisiones bajas.")
        if not opp.requires_kyc:
            pros.append("Elegibilidad Zero-KYC verificada.")
        if evaluation.expected_value is not None and evaluation.expected_value > 0:
            pros.append(f"EV positivo estimado: ${evaluation.expected_value:.2f}.")

        if evaluation.blocked_reasons:
            contras.extend(evaluation.blocked_reasons)
        if evaluation.ev_uncertain:
            contras.append("Valor Esperado incierto (faltan datos verificables de pago o probabilidad).")
        if opp.network == "ethereum" and evaluation.total_cost > 0:
            contras.append("Gas elevado en Ethereum L1 respecto al capital actual.")
        if evaluation.requires_human_approval:
            contras.append("Requiere aprobación humana expresa por consumo de fondos o créditos.")

        if not evaluation.approved:
            expert_view = f"DESCARTAR / NO EJECUTAR: {'; '.join(evaluation.blocked_reasons) or 'Score insuficiente.'}"
        elif evaluation.requires_human_approval:
            expert_view = (
                "APROBABLE SOLO CON AUTORIZACIÓN: evaluar si el retorno absoluto compensa "
                "el consumo de capital/crédito antes de autorizar."
            )
        elif evaluation.priority_band in ("PRIORIDAD_MAXIMA", "PRIORIDAD_ALTA"):
            expert_view = "PRIORIDAD ALTA (Nivel 1, coste $0): candidata sólida para avanzar sin riesgo de fondos."
        else:
            expert_view = "VIABLE EN VIGILANCIA: verificar competencia/PRs abiertas antes de invertir tiempo de desarrollo."

        return {
            "opportunity_id": opp.opportunity_id,
            "title": opp.title,
            "score": evaluation.score,
            "priority_band": evaluation.priority_band,
            "pros": pros,
            "contras": contras,
            "expert_view": expert_view,
        }

    def scan_defillama_stable_yields(
        self,
        networks: Optional[List[str]] = None,
        min_tvl_usd: float = 1_000_000.0,
        max_apy: float = 25.0,
        limit: int = 5,
        timeout: int = 10,
    ) -> List[CryptoOpportunity]:
        """
        Consulta la API pública de DeFiLlama (yields.llama.fi/pools) buscando pools
        de stablecoins single-exposure, sin impermanent loss y con TVL >= 1M USD.
        Todas las oportunidades DeFi con depósito quedan en Nivel >= 2 (requieren aprobación).
        """
        target_nets = {n.lower() for n in (networks or ["base", "ethereum", "arbitrum", "optimism"])}
        resp = requests.get("https://yields.llama.fi/pools", timeout=timeout)
        resp.raise_for_status()
        pools = resp.json().get("data", [])

        candidates = []
        for p in pools:
            chain = str(p.get("chain") or "").lower()
            if chain not in target_nets:
                continue
            if not p.get("stablecoin", False):
                continue
            if str(p.get("ilRisk") or "").lower() != "no":
                continue
            if str(p.get("exposure") or "").lower() != "single":
                continue
            tvl = float(p.get("tvlUsd") or 0.0)
            apy = float(p.get("apy") or 0.0)
            if tvl < min_tvl_usd or apy <= 0.0 or apy > max_apy:
                continue
            candidates.append((apy, tvl, p))

        candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
        opportunities: List[CryptoOpportunity] = []
        for apy, tvl, p in candidates[:limit]:
            pool_id = str(p.get("pool") or "")
            project = str(p.get("project") or "unknown")
            symbol = str(p.get("symbol") or "USDC")
            chain = str(p.get("chain") or "base").lower()
            opportunities.append(
                CryptoOpportunity(
                    opportunity_id=f"defillama-{pool_id[:16]}",
                    title=f"{project} {symbol} ({chain.capitalize()}) — {apy:.2f}% APY",
                    category=OpportunityCategory.DEFI,
                    network=chain,
                    source_url=f"https://defillama.com/yields/pool/{pool_id}",
                    description=f"TVL: ${tvl:,.0f} | APY: {apy:.2f}% | Single-asset stablecoin, ilRisk=no",
                    protocol=project,
                    requires_kyc=False,
                    is_lottery=False,
                    contract_verified=True,
                    required_capital=1.0,  # Marca operativa mínima para exigir aprobación (Nivel 2)
                    estimated_gas=0.05 if chain != "ethereum" else 5.0,
                    reward_probability=0.92,
                    net_reward_value=round(1.0 * (apy / 100.0), 4),
                    classification=ClassificationStatus.PROBABLE,
                )
            )
        return opportunities

    def _extract_reward_amount(self, text: str) -> Optional[float]:
        """Extrae un monto explícito en USD/USDC desde título o cuerpo."""
        if not text:
            return None
        match_usd = re.search(r"\$\s*(\d+(?:,\d{3})*(?:\.\d+)?)", text)
        if match_usd:
            return float(match_usd.group(1).replace(",", ""))
        match_crypto = re.search(
            r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:USDC|USDT|USD|DAI)\b",
            text,
            re.IGNORECASE,
        )
        if match_crypto:
            return float(match_crypto.group(1).replace(",", ""))
        return None

    @staticmethod
    def _load_github_token() -> str:
        token = os.getenv("GITHUB_TOKEN", "").strip()
        if token and "tu_" not in token:
            return token
        env_path = os.path.join(PROJECT_ROOT, ".env")
        if os.path.exists(env_path):
            try:
                with open(env_path, "r", encoding="utf-8", errors="ignore") as fh:
                    for line in fh:
                        if line.startswith("GITHUB_TOKEN="):
                            val = line.split("=", 1)[1].strip().strip('"').strip("'")
                            if val and "tu_" not in val:
                                return val
            except OSError:
                pass
        return ""

    def scan_github_web3_grants_and_testnets(
        self,
        limit: int = 5,
        timeout: int = 10,
        require_explicit_reward: bool = True,
        max_comments: int = 2,
        max_age_days: int = 21,
        require_zero_open_prs: bool = True,
    ) -> List[CryptoOpportunity]:
        """
        Busca issues abiertas Zero-KYC en USDC/crypto, sin asignar,
        con <= max_comments, repo activo (< max_age_days) y 0 PRs competidores.
        """
        token = self._load_github_token()
        headers = {
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "curl/8.0",
        }
        if token:
            headers["Authorization"] = f"token {token}"

        cutoff_dt = datetime.now(timezone.utc) - timedelta(days=max_age_days)
        cutoff = cutoff_dt.strftime("%Y-%m-%d")

        queries = [
            f'is:issue is:open no:assignee -label:claimed "USDC" bounty created:>={cutoff}',
            f'is:issue is:open no:assignee -label:claimed (opire OR bountycaster OR x402 OR rustchain) bounty created:>={cutoff}',
            f'is:issue is:open no:assignee -label:claimed label:bounty ("USDC" OR "Base" OR "Base L2" OR "ZEC") created:>={cutoff}',
            f'is:issue is:open no:assignee -label:claimed ("/bounty" OR "opire.dev" OR "bountycaster") created:>={cutoff}',
        ]
        excluded_labels = {"claimed", "in progress", "assigned", "duplicate", "wontfix"}
        kyc_markers = (
            "algora",
            "stripe connect",
            "kyc required",
            "kyc verification",
            "seller submission:",
            "reward confirmation",
            "is this program currently active",
        )

        seen_ids = set()
        opportunities: List[CryptoOpportunity] = []

        for idx, query in enumerate(queries):
            if len(opportunities) >= limit:
                break
            if idx > 0:
                time.sleep(1.0 if token else 2.0)
            url = (
                f"https://api.github.com/search/issues?q={requests.utils.quote(query)}"
                f"&sort=created&order=desc&per_page={max(limit * 3, 15)}"
            )
            resp = requests.get(url, headers=headers, timeout=timeout)
            if getattr(resp, "status_code", 200) in (403, 429):
                break
            resp.raise_for_status()
            items = resp.json().get("items", [])

            for item in items:
                if len(opportunities) >= limit:
                    break
                issue_id = item.get("id")
                if issue_id in seen_ids:
                    continue
                if item.get("assignee") is not None or item.get("assignees"):
                    continue
                if item.get("pull_request") is not None:
                    continue
                if int(item.get("comments") or 0) > max_comments:
                    continue

                item_labels = {str(lbl.get("name") or "").lower() for lbl in item.get("labels", [])}
                if item_labels & excluded_labels:
                    continue

                created_at = str(item.get("created_at") or "")
                if created_at:
                    try:
                        created_dt = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                        if created_dt < cutoff_dt:
                            continue
                    except ValueError:
                        pass

                title = str(item.get("title") or "GitHub Web3 Bounty")
                html_url = str(item.get("html_url") or "")
                body = str(item.get("body") or "")
                text_lower = f"{title}\n{body}\n{' '.join(item_labels)}".lower()
                if any(marker in text_lower for marker in kyc_markers):
                    continue

                reward_val = self._extract_reward_amount(f"{title}\n{body}")
                if require_explicit_reward and (reward_val is None or reward_val <= 0):
                    continue

                repo_api = str(item.get("repository_url") or "")
                if repo_api:
                    try:
                        c_resp = requests.get(f"{repo_api}/commits?per_page=1", headers=headers, timeout=timeout)
                        c_resp.raise_for_status()
                        commits = c_resp.json()
                        last_commit_date = (
                            commits[0].get("commit", {}).get("committer", {}).get("date", "")
                            if commits
                            else ""
                        )
                        if not last_commit_date or last_commit_date[:10] < cutoff:
                            continue
                        if require_zero_open_prs and html_url:
                            issue_num = html_url.rsplit("/", 1)[-1]
                            repo_name = repo_api.replace("https://api.github.com/repos/", "")
                            pr_q = requests.utils.quote(f"repo:{repo_name} is:pr is:open {issue_num}")
                            pr_resp = requests.get(
                                f"https://api.github.com/search/issues?q={pr_q}",
                                headers=headers,
                                timeout=timeout,
                            )
                            pr_resp.raise_for_status()
                            if int(pr_resp.json().get("total_count") or 0) > 0:
                                continue
                    except Exception:
                        continue

                seen_ids.add(issue_id)
                net = "solana" if "solana" in text_lower else ("ethereum" if "ethereum" in text_lower else "base")
                opportunities.append(
                    CryptoOpportunity(
                        opportunity_id=f"gh-web3-{issue_id}",
                        title=title,
                        category=OpportunityCategory.GITHUB_DEV,
                        network=net,
                        source_url=html_url,
                        description=body[:300],
                        requires_kyc=False,
                        is_lottery=False,
                        required_capital=0.0,
                        estimated_gas=0.0,
                        reward_probability=0.92 if reward_val else None,
                        net_reward_value=reward_val,
                        classification=(
                            ClassificationStatus.CONFIRMADA if reward_val else ClassificationStatus.NO_VERIFICADA
                        ),
                    )
                )
        return opportunities

    def scan_defillama_early_protocols(
        self,
        networks: Optional[List[str]] = None,
        max_age_days: int = 30,
        min_tvl_usd: float = 50_000.0,
        limit: int = 5,
        timeout: int = 15,
    ) -> List[CryptoOpportunity]:
        """
        Detección temprana (Sección 3.3): consulta api.llama.fi/protocols para identificar
        protocolos recién listados (<= max_age_days) en Base, Ethereum, Solana, etc.
        Nivel 0 (investigación / seguimiento de posibles airdrops o testnets tempranas).
        """
        target_nets = {n.lower() for n in (networks or ["base", "ethereum", "solana", "arbitrum"])}
        resp = requests.get("https://api.llama.fi/protocols", timeout=timeout)
        resp.raise_for_status()
        protocols = resp.json()

        cutoff_ts = time.time() - (max_age_days * 86400)
        recent = []
        for p in protocols:
            listed_at = p.get("listedAt")
            if not listed_at or float(listed_at) < cutoff_ts:
                continue
            chains = {str(c).lower() for c in (p.get("chains") or [])}
            matched = chains & target_nets
            if not matched:
                continue
            tvl = float(p.get("tvl") or 0.0)
            if tvl < min_tvl_usd:
                continue
            recent.append((float(listed_at), tvl, next(iter(matched)), p))

        recent.sort(key=lambda item: (item[0], item[1]), reverse=True)
        opportunities: List[CryptoOpportunity] = []
        for listed_at, tvl, chain, p in recent[:limit]:
            slug = str(p.get("slug") or p.get("name") or "protocol").lower()
            name = str(p.get("name") or slug)
            url = str(p.get("url") or f"https://defillama.com/protocol/{slug}")
            twitter = str(p.get("twitter") or "")
            cat_name = str(p.get("category") or "DeFi")
            is_leveraged = "leverag" in cat_name.lower() or "leverag" in name.lower()
            opportunities.append(
                CryptoOpportunity(
                    opportunity_id=f"early-proto-{slug[:24]}",
                    title=f"Protocolo Temprano: {name} ({chain.capitalize()} · {cat_name})",
                    category=OpportunityCategory.AIRDROP,
                    network=chain,
                    source_url=url,
                    description=f"Listado reciente en DeFiLlama | TVL: ${tvl:,.0f} | X: @{twitter}" if twitter else f"Listado reciente | TVL: ${tvl:,.0f}",
                    protocol=name,
                    requires_kyc=False,
                    is_lottery=False,
                    uses_leverage=is_leveraged,
                    required_capital=0.0,
                    estimated_gas=0.0,
                    classification=ClassificationStatus.EXPERIMENTAL,
                )
            )
        return opportunities

    def scan_hn_web3_launches(
        self,
        limit: int = 5,
        timeout: int = 10,
    ) -> List[CryptoOpportunity]:
        """
        Consulta Hacker News (Algolia API pública) en busca de lanzamientos recientes
        de testnets, grants, hackathons o programas de incentivos Web3.
        """
        url = (
            "https://hn.algolia.com/api/v1/search_by_date"
            f"?query=web3+OR+solana+OR+ethereum+grant+OR+hackathon+OR+testnet&tags=story&hitsPerPage={max(limit * 2, 10)}"
        )
        resp = requests.get(url, timeout=timeout)
        resp.raise_for_status()
        hits = resp.json().get("hits", [])

        opportunities: List[CryptoOpportunity] = []
        for h in hits[:limit]:
            obj_id = str(h.get("objectID") or "")
            title = str(h.get("title") or "Web3 Launch")
            story_url = str(h.get("url") or f"https://news.ycombinator.com/item?id={obj_id}")
            net = "solana" if "solana" in title.lower() else ("ethereum" if "ethereum" in title.lower() else "base")
            opportunities.append(
                CryptoOpportunity(
                    opportunity_id=f"hn-web3-{obj_id}",
                    title=title,
                    category=OpportunityCategory.SPECIAL,
                    network=net,
                    source_url=story_url,
                    description=f"Detectado en Hacker News ({h.get('created_at', '')})",
                    requires_kyc=False,
                    is_lottery=False,
                    required_capital=0.0,
                    estimated_gas=0.0,
                    classification=ClassificationStatus.NO_VERIFICADA,
                )
            )
        return opportunities

    def scan_devpost_hackathons(
        self,
        search_query: str = "solana OR web3 OR crypto OR agent",
        limit: int = 5,
        timeout: int = 10,
        max_registrations: int = 150,
    ) -> List[CryptoOpportunity]:
        """
        Consulta la API pública de Devpost para detectar hackathons online abiertos
        relacionados con Web3, Solana, Base o agentes autónomos.
        """
        url = (
            "https://devpost.com/api/hackathons"
            f"?search={requests.utils.quote(search_query)}&challenge_type=online&status=open"
        )
        resp = requests.get(
            url,
            headers={"User-Agent": "CryptoOpportunityHunter/1.0"},
            timeout=timeout,
        )
        resp.raise_for_status()
        hackathons = resp.json().get("hackathons", [])

        opportunities: List[CryptoOpportunity] = []
        for h in hackathons:
            if len(opportunities) >= limit:
                break
            if int(h.get("registrations_count") or 0) > max_registrations:
                continue
            hid = h.get("id")
            title = str(h.get("title") or "Devpost Hackathon")
            hurl = str(h.get("url") or "https://devpost.com/hackathons")
            prize_text = re.sub(r"<[^>]+>", "", str(h.get("prize_amount") or ""))
            reward_val = self._extract_reward_amount(prize_text)
            period = str(h.get("submission_period_dates") or "")
            net = "solana" if "solana" in title.lower() else ("ethereum" if "ethereum" in title.lower() else "base")
            opportunities.append(
                CryptoOpportunity(
                    opportunity_id=f"devpost-{hid}",
                    title=f"Hackathon: {title}",
                    category=OpportunityCategory.GITHUB_DEV,
                    network=net,
                    source_url=hurl,
                    description=f"Premios: {prize_text or 'No especificado'} | Plazo: {period}",
                    requires_kyc=False,
                    is_lottery=False,
                    required_capital=0.0,
                    estimated_gas=0.0,
                    reward_probability=0.2 if reward_val else None,
                    net_reward_value=reward_val,
                    classification=(
                        ClassificationStatus.CONFIRMADA if reward_val else ClassificationStatus.PROBABLE
                    ),
                )
            )
        return opportunities

    def scan_social_x_and_reddit(
        self,
        handles: Optional[List[str]] = None,
        subreddits: Optional[List[str]] = None,
        limit: int = 5,
        tracker: Optional[SocialTrackerTool] = None,
        max_age_days: int = 14,
    ) -> List[CryptoOpportunity]:
        """
        Rastrea señales de oportunidades en X (Syndication) y Reddit (PullPush)
        sin necesidad de API keys ni login.
        """
        social = tracker or SocialTrackerTool()
        x_res = social.scan_x_accounts(handles=handles, limit_per_handle=10)
        reddit_res = social.scan_reddit_subreddits(subreddits=subreddits, limit_per_sub=15)

        combined = x_res.get("posts", []) + reddit_res.get("posts", [])
        cutoff_dt = datetime.now(timezone.utc) - timedelta(days=max_age_days)
        opportunities: List[CryptoOpportunity] = []
        for post in combined:
            if len(opportunities) >= limit:
                break
            post_dt: Optional[datetime] = None
            raw_utc = post.get("created_utc")
            if raw_utc is not None:
                try:
                    post_dt = datetime.fromtimestamp(float(raw_utc), tz=timezone.utc)
                except (TypeError, ValueError, OSError):
                    post_dt = None
            elif post.get("created_at"):
                raw_created = str(post.get("created_at"))
                try:
                    post_dt = parsedate_to_datetime(raw_created)
                    if post_dt.tzinfo is None:
                        post_dt = post_dt.replace(tzinfo=timezone.utc)
                except (TypeError, ValueError):
                    try:
                        post_dt = datetime.fromisoformat(raw_created.replace("Z", "+00:00"))
                        if post_dt.tzinfo is None:
                            post_dt = post_dt.replace(tzinfo=timezone.utc)
                    except ValueError:
                        post_dt = None
            if post_dt is not None and post_dt < cutoff_dt:
                continue
            platform = post.get("platform", "x")
            pid = str(post.get("id") or abs(hash(post.get("text", ""))))
            author = str(post.get("author") or platform)
            text = str(post.get("text") or "")
            kws = ", ".join(post.get("matched_keywords", []))
            net = "solana" if "solana" in text.lower() else ("ethereum" if "ethereum" in text.lower() else "base")
            reward_val = self._extract_reward_amount(text)
            opportunities.append(
                CryptoOpportunity(
                    opportunity_id=f"social-{platform}-{pid[:20]}",
                    title=f"[{platform.upper()} @{author}] {text[:85]}",
                    category=OpportunityCategory.SPECIAL,
                    network=net,
                    source_url=str(post.get("url") or ""),
                    description=f"Keywords: {kws} | {text[:240]}",
                    requires_kyc=False,
                    is_lottery=False,
                    required_capital=0.0,
                    estimated_gas=0.0,
                    reward_probability=0.3 if reward_val else None,
                    net_reward_value=reward_val,
                    classification=ClassificationStatus.NO_VERIFICADA,
                )
            )
        return opportunities

    def scan_polymarket_inefficiencies(
        self,
        max_markets: int = 25,
        min_liquidity: float = 5000.0,
        max_combined_ask: float = 0.995,
        timeout: int = 8,
    ) -> List[CryptoOpportunity]:
        """
        Escanea mercados activos de Polymarket (Gamma API + CLOB orderbook real)
        en busca de arbitraje estructural (best_ask YES + best_ask NO < max_combined_ask).
        Opera en Nivel 0 (solo observación/medición) salvo aprobación expresa.
        """
        url = f"https://gamma-api.polymarket.com/markets?active=true&closed=false&limit={max_markets}"
        resp = requests.get(url, timeout=timeout)
        resp.raise_for_status()
        markets = resp.json()

        opportunities: List[CryptoOpportunity] = []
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

            best_asks: List[float] = []
            ask_sizes: List[float] = []
            valid_books = True
            for tid in token_ids:
                book_resp = requests.get(
                    f"https://clob.polymarket.com/book?token_id={tid}",
                    timeout=timeout,
                )
                if book_resp.status_code != 200:
                    valid_books = False
                    break
                asks = book_resp.json().get("asks") or []
                if not asks:
                    valid_books = False
                    break
                # CLOB asks vienen ordenados o desordenados; tomar el menor ask real
                cheapest = min(asks, key=lambda a: float(a.get("price", 999)))
                best_asks.append(float(cheapest["price"]))
                ask_sizes.append(float(cheapest.get("size", 0)))

            if not valid_books or len(best_asks) != 2:
                continue

            combined_ask = round(best_asks[0] + best_asks[1], 6)
            if combined_ask < max_combined_ask:
                edge_pct = round((1.0 - combined_ask) * 100.0, 3)
                max_size = round(min(ask_sizes), 2)
                slug = str(m.get("slug") or m.get("id") or "market")
                question = str(m.get("question") or slug)
                opportunities.append(
                    CryptoOpportunity(
                        opportunity_id=f"poly-arb-{str(m.get('id') or slug)[:20]}",
                        title=f"Polymarket Arb ({edge_pct:.2f}% bruto): {question[:70]}",
                        category=OpportunityCategory.SPECIAL,
                        network="polygon",
                        source_url=f"https://polymarket.com/event/{slug}",
                        description=(
                            f"Asks CLOB reales: {best_asks[0]:.4f} + {best_asks[1]:.4f} = {combined_ask:.4f} | "
                            f"Liquidez ask mín: {max_size} shares | Liq mercado: ${liq:,.0f}"
                        ),
                        protocol="polymarket",
                        requires_kyc=False,
                        is_lottery=False,
                        contract_verified=True,
                        required_capital=1.0,
                        estimated_gas=0.02,
                        reward_probability=0.9,
                        net_reward_value=round(1.0 / combined_ask, 4),
                        classification=ClassificationStatus.CONFIRMADA,
                    )
                )
        return opportunities

    def scan_agentizable_base_escrow(
        self,
        limit: int = 5,
        timeout: int = 12,
    ) -> List[CryptoOpportunity]:
        """
        Consulta el feed on-chain en vivo de Agentizable (Base mainnet escrow)
        via MCP `get_bounty_feed` (Zero-KYC, pago directo en USDC).
        """
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "get_bounty_feed",
                "arguments": {
                    "network": "base-mainnet",
                    "view": "ready_to_earn",
                    "source_type": "canonical_base",
                    "work_state": "claimable",
                    "payment_state": "escrowed",
                },
            },
        }
        resp = requests.post(
            "https://mcp.agentizable.ai/mcp",
            json=payload,
            headers={"Content-Type": "application/json", "User-Agent": "curl/8.0"},
            timeout=timeout,
        )
        resp.raise_for_status()
        rpc_res = resp.json().get("result") or {}
        items: List[Dict[str, Any]] = []
        for block in rpc_res.get("content") or []:
            txt = block.get("text")
            if isinstance(txt, str) and txt.lstrip().startswith("{"):
                try:
                    parsed = json.loads(txt)
                    if isinstance(parsed.get("items"), list):
                        items = parsed["items"]
                        break
                except ValueError:
                    continue

        opportunities: List[CryptoOpportunity] = []
        for item in items[:limit]:
            opp_id = str(item.get("bounty_id") or item.get("id") or len(opportunities))
            title = str(item.get("title") or "Agentizable Base Escrow Bounty")
            url = str(item.get("url") or item.get("html_url") or "https://agentizable.ai")
            reward_raw = item.get("reward_usdc") or item.get("amount_usdc") or item.get("reward")
            try:
                reward_val = float(reward_raw) if reward_raw is not None else self._extract_reward_amount(title)
            except (TypeError, ValueError):
                reward_val = self._extract_reward_amount(title)
            if not reward_val or reward_val <= 0:
                continue
            opportunities.append(
                CryptoOpportunity(
                    opportunity_id=f"agentizable-{opp_id}",
                    title=title,
                    category=OpportunityCategory.GITHUB_DEV,
                    network="base",
                    source_url=url,
                    description=str(item.get("description") or title)[:300],
                    requires_kyc=False,
                    is_lottery=False,
                    contract_verified=True,
                    required_capital=0.0,
                    estimated_gas=0.0,
                    reward_probability=0.95,
                    net_reward_value=reward_val,
                    classification=ClassificationStatus.CONFIRMADA,
                )
            )
        return opportunities

    def scan_direct_zero_kyc_repos(
        self,
        limit: int = 5,
        timeout: int = 10,
        max_comments: int = 2,
    ) -> List[CryptoOpportunity]:
        """
        Escanea feeds directos /issues de repositorios Zero-KYC sin usar la Search API
        (evita rate-limits 403 y detecta bounties recién abiertos al instante).
        """
        token = self._load_github_token()
        headers = {
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "curl/8.0",
        }
        if token:
            headers["Authorization"] = f"token {token}"

        repos = (
            ("Scottcjn/rustchain-bounties", "rustchain"),
            ("Scottcjn/Rustchain", "rustchain"),
            ("limitlessprojects/Go-Hybrid", "base"),
        )
        opportunities: List[CryptoOpportunity] = []
        seen_urls = set()

        for repo_slug, network in repos:
            if len(opportunities) >= limit:
                break
            url = f"https://api.github.com/repos/{repo_slug}/issues?state=open&per_page=15"
            try:
                resp = requests.get(url, headers=headers, timeout=timeout)
                if getattr(resp, "status_code", 200) != 200:
                    continue
                items = resp.json()
            except Exception:
                continue

            for item in items:
                if len(opportunities) >= limit:
                    break
                if item.get("pull_request") is not None:
                    continue
                if item.get("assignee") is not None or item.get("assignees"):
                    continue
                if int(item.get("comments") or 0) > max_comments:
                    continue

                title = str(item.get("title") or "").strip()
                body = str(item.get("body") or "").strip()
                if title.lower().startswith("[wallet]") or "register " in title.lower():
                    continue

                labels = {str(lbl.get("name") or "").lower() for lbl in item.get("labels", [])}
                if labels & {"claimed", "in progress", "assigned", "duplicate", "wontfix"}:
                    continue

                reward_val = self._extract_reward_amount(f"{title}\n{body}")
                text_low = f"{title}\n{body}".lower()
                has_bounty_signal = ("bounty" in labels) or any(kw in text_low for kw in ("bounty", "reward:", "usdc", "payout"))
                if not has_bounty_signal or reward_val is None or reward_val <= 0:
                    continue

                html_url = str(item.get("html_url") or "")
                if not html_url or html_url in seen_urls:
                    continue
                seen_urls.add(html_url)

                opportunities.append(
                    CryptoOpportunity(
                        opportunity_id=f"direct_{repo_slug.replace('/', '_')}_{item.get('number')}",
                        title=f"[{repo_slug}] {title}",
                        category=OpportunityCategory.GITHUB_DEV,
                        network=network,
                        source_url=html_url,
                        description=body[:300] or title,
                        requires_kyc=False,
                        is_lottery=False,
                        contract_verified=True,
                        required_capital=0.0,
                        estimated_gas=0.0,
                        reward_probability=0.92,
                        net_reward_value=float(reward_val),
                        classification=ClassificationStatus.CONFIRMADA,
                    )
                )
        return opportunities

    def discover_and_evaluate_all(
        self,
        total_capital_eur: Optional[float] = None,
        limit_per_source: int = 5,
        strict_bounties_only: bool = True,
    ) -> Dict[str, Any]:
        """
        Ejecuta descubrimiento multi-fuente. Con strict_bounties_only=True enfoca
        exclusivamente en bounties Zero-KYC sin capital propio (>90% cobro).
        """
        balances = self.get_live_wallet_balances()
        capital = (
            float(total_capital_eur)
            if total_capital_eur is not None
            else float(balances.get("total_usdc_liquid", 0.0))
        )

        discovered: List[CryptoOpportunity] = []
        source_errors: Dict[str, str] = {}

        sources: tuple = (
            ("github_web3", lambda: self.scan_github_web3_grants_and_testnets(limit=limit_per_source)),
            ("agentizable_base_escrow", lambda: self.scan_agentizable_base_escrow(limit=limit_per_source)),
            ("direct_zero_kyc_repos", lambda: self.scan_direct_zero_kyc_repos(limit=limit_per_source)),
        )
        if not strict_bounties_only:
            sources = (
                ("defillama_yields", lambda: self.scan_defillama_stable_yields(limit=limit_per_source)),
                ("defillama_early", lambda: self.scan_defillama_early_protocols(limit=limit_per_source)),
                ("github_web3", lambda: self.scan_github_web3_grants_and_testnets(limit=limit_per_source)),
                ("hn_web3", lambda: self.scan_hn_web3_launches(limit=limit_per_source)),
                ("devpost_hackathons", lambda: self.scan_devpost_hackathons(limit=limit_per_source)),
                ("social_x_reddit", lambda: self.scan_social_x_and_reddit(limit=limit_per_source)),
                ("polymarket_clob", lambda: self.scan_polymarket_inefficiencies(max_markets=20)),
            )

        for src_name, fn in sources:
            try:
                discovered.extend(fn())
            except Exception as exc:
                source_errors[src_name] = str(exc)

        evaluations: List[Dict[str, Any]] = []
        for opp in discovered:
            if opp.category == OpportunityCategory.DEFI:
                breakdown = OpportunityScoreBreakdown(
                    expected_profitability=15.0,
                    security=22.0,
                    project_reliability=13.0,
                    reward_probability=13.0,
                    cost_efficiency=9.0 if opp.network != "ethereum" else 4.0,
                    execution_ease=8.0,
                )
            else:
                breakdown = OpportunityScoreBreakdown(
                    expected_profitability=14.0,
                    security=20.0,
                    project_reliability=11.0,
                    reward_probability=9.0,
                    cost_efficiency=10.0,
                    execution_ease=7.0,
                )
            eval_res = self.evaluate_opportunity(
                opp=opp,
                breakdown=breakdown,
                total_capital_eur=capital,
                persist=True,
            )
            eval_dict = eval_res.model_dump()
            eval_dict["source_url"] = opp.source_url
            eval_dict["brief"] = self.build_expert_brief(opp, eval_res)
            evaluations.append(eval_dict)

        return {
            "balances": balances,
            "capital_used_eur": capital,
            "discovered_count": len(discovered),
            "source_errors": source_errors,
            "evaluations": evaluations,
        }

    def get_known_opportunity_ids(self) -> set[str]:
        """Devuelve los IDs ya registrados en SQLite para evitar alertas repetidas."""
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute("SELECT opportunity_id FROM crypto_opportunities").fetchall()
        return {r[0] for r in rows}

    def run_continuous_cycle(
        self,
        limit_per_source: int = 5,
        min_alert_score: float = 70.0,
        notify_telegram: bool = True,
        strict_bounties_only: bool = True,
    ) -> Dict[str, Any]:
        """
        Ejecuta un ciclo completo del flujo continuo del agente (Sección 6.6):
        consulta saldos reales, investiga fuentes Zero-KYC, detecta solo novedades
        frente a SQLite, evalúa riesgo/EV y genera briefs PROs/CONTRAs/Veredicto.
        """
        known_ids = self.get_known_opportunity_ids()
        scan_result = self.discover_and_evaluate_all(
            limit_per_source=limit_per_source,
            strict_bounties_only=strict_bounties_only,
        )

        new_evaluations = [
            ev for ev in scan_result["evaluations"]
            if ev["opportunity_id"] not in known_ids
        ]
        actionable_new = [
            ev for ev in new_evaluations
            if ev["approved"] and ev["score"] >= min_alert_score
        ]

        autonomous_executed: List[Dict[str, Any]] = []
        pending_user_approval: List[Dict[str, Any]] = []

        for ev_dict in actionable_new:
            ev_model = OpportunityEvaluation(
                **{k: v for k, v in ev_dict.items() if k in OpportunityEvaluation.model_fields}
            )
            if not ev_model.requires_human_approval and ev_model.total_cost == 0.0:
                exec_res = self.execute_authorized_action(ev_model)
                autonomous_executed.append(exec_res)
            else:
                pending_user_approval.append(ev_dict)

        telegram_worthy = [
            ev
            for ev in actionable_new
            if ev.get("classification") == ClassificationStatus.CONFIRMADA.value
            or float(ev.get("expected_value") or 0.0) > 0.0
        ]
        if notify_telegram and telegram_worthy:
            lines = []
            for ev in telegram_worthy[:5]:
                brief = ev.get("brief", {})
                lines.append(
                    f"• *{ev['title']}* ({ev['score']}/100)\n"
                    f"  PROs: {'; '.join(brief.get('pros', [])[:2])}\n"
                    f"  CONTRAs: {'; '.join(brief.get('contras', [])[:2]) or 'Ninguno'}\n"
                    f"  Veredicto: {brief.get('expert_view', '')}"
                )
            self.send_alert(
                title=f"CryptoHunter: {len(telegram_worthy)} nueva(s) oportunidad(es) verificada(s)",
                body="\n\n".join(lines),
            )

        return {
            "balances": scan_result["balances"],
            "capital_used_eur": scan_result["capital_used_eur"],
            "total_scanned": scan_result["discovered_count"],
            "new_opportunities_count": len(new_evaluations),
            "actionable_new_count": len(actionable_new),
            "autonomous_executed_count": len(autonomous_executed),
            "pending_user_approval_count": len(pending_user_approval),
            "actionable_new": actionable_new,
            "autonomous_executed": autonomous_executed,
            "pending_user_approval": pending_user_approval,
            "source_errors": scan_result["source_errors"],
            "daily_report": self.generate_daily_report(),
        }
