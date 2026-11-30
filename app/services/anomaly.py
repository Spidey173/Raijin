import json
import statistics
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from app.config import settings


@dataclass(frozen=True)
class AnomalyFinding:
    rule_name: str
    reason: str
    score: float


class AnomalyRule(Protocol):
    name: str

    def evaluate(
        self,
        transaction: dict[str, Any],
        grouped_amounts: dict[tuple[str, str], list[float]],
    ) -> AnomalyFinding | None: ...


def load_domestic_usd_merchants(path: str | None = None) -> set[str]:
    config_path = Path(path or settings.DOMESTIC_MERCHANTS_CONFIG)
    with config_path.open(encoding="utf-8") as config_file:
        merchants = json.load(config_file)
    if not isinstance(merchants, list) or not all(isinstance(item, str) for item in merchants):
        raise ValueError("Domestic USD merchant configuration must be a JSON array of strings.")
    return {" ".join(item.split()).casefold() for item in merchants}


DOMESTIC_MERCHANTS_USD_RESTRICTED = load_domestic_usd_merchants()


class ModifiedZScoreRule:
    name = "modified_z_score_mad"

    def __init__(self, min_sample_size: int, threshold: float, min_absolute_amount: float) -> None:
        self.min_sample_size = min_sample_size
        self.threshold = threshold
        self.min_absolute_amount = min_absolute_amount

    def evaluate(
        self,
        transaction: dict[str, Any],
        grouped_amounts: dict[tuple[str, str], list[float]],
    ) -> AnomalyFinding | None:
        account_id = transaction.get("account_id")
        amount = transaction.get("amount")
        currency = (transaction.get("currency") or "INR").upper()
        if not account_id or amount is None:
            return None

        amounts = grouped_amounts.get((account_id, currency), [])
        if len(amounts) < self.min_sample_size:
            return None

        median = statistics.median(amounts)
        deviations = [abs(value - median) for value in amounts]
        mad = statistics.median(deviations)
        if mad == 0:
            return None

        absolute_amount = abs(float(amount))
        delta = absolute_amount - median
        if delta < self.min_absolute_amount:
            return None
        modified_z_score = 0.6745 * delta / mad
        if modified_z_score <= self.threshold:
            return None

        return AnomalyFinding(
            rule_name=self.name,
            reason=(
                f"Absolute amount {absolute_amount:.2f} {currency} is a robust outlier "
                f"(modified z-score {modified_z_score:.2f}; median {median:.2f}, MAD {mad:.2f})."
            ),
            score=round(modified_z_score, 4),
        )


class DomesticMerchantUsdRule:
    name = "domestic_merchant_charged_in_usd"

    def __init__(self, merchants: set[str]) -> None:
        self.merchants = merchants

    def evaluate(
        self,
        transaction: dict[str, Any],
        grouped_amounts: dict[tuple[str, str], list[float]],
    ) -> AnomalyFinding | None:
        currency = (transaction.get("currency") or "INR").upper()
        merchant = " ".join(str(transaction.get("merchant") or "").split()).casefold()
        if currency != "USD" or merchant not in self.merchants:
            return None
        return AnomalyFinding(
            rule_name=self.name,
            reason=f"Domestic merchant '{transaction.get('merchant')}' was charged in USD.",
            score=1.0,
        )


def build_anomaly_rules() -> list[AnomalyRule]:
    return [
        ModifiedZScoreRule(
            min_sample_size=settings.ANOMALY_MIN_SAMPLE_SIZE,
            threshold=settings.ANOMALY_MAD_THRESHOLD,
            min_absolute_amount=settings.ANOMALY_MIN_ABSOLUTE_AMOUNT,
        ),
        DomesticMerchantUsdRule(DOMESTIC_MERCHANTS_USD_RESTRICTED),
    ]


ANOMALY_RULES: list[AnomalyRule] = build_anomaly_rules()


def detect_anomalies(transactions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped_amounts: dict[tuple[str, str], list[float]] = defaultdict(list)
    for txn in transactions:
        account_id = txn.get("account_id")
        amount = txn.get("amount")
        currency = (txn.get("currency") or "INR").upper()
        if account_id and amount is not None:
            grouped_amounts[(account_id, currency)].append(abs(float(amount)))

    for txn in transactions:
        findings = [finding for rule in ANOMALY_RULES if (finding := rule.evaluate(txn, grouped_amounts))]
        txn["is_anomaly"] = bool(findings)
        txn["anomaly_rule"] = ",".join(finding.rule_name for finding in findings) or None
        txn["anomaly_reason"] = " | ".join(finding.reason for finding in findings) or None
        txn["anomaly_score"] = max((finding.score for finding in findings), default=None)

    return transactions
