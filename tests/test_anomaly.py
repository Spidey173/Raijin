import pytest

from app.services.anomaly import detect_anomalies, load_domestic_usd_merchants


def transactions_for(account: str, currency: str, amounts: list[float]) -> list[dict]:
    return [
        {"account_id": account, "currency": currency, "amount": amount, "merchant": "Example"}
        for amount in amounts
    ]


def test_modified_z_score_flags_large_amount_with_rule_metadata():
    rows = transactions_for("A1", "INR", [100, 110, 90, 105, 95, 3000])
    results = detect_anomalies(rows)

    assert results[-1]["is_anomaly"] is True
    assert results[-1]["anomaly_rule"] == "modified_z_score_mad"
    assert results[-1]["anomaly_score"] > 3.5
    assert "modified z-score" in results[-1]["anomaly_reason"]
    assert all(not row["is_anomaly"] for row in results[:-1])


@pytest.mark.parametrize(
    "amounts",
    [
        [5000],
        [100, 100, 100, 3000],
        [100, 100, 100, 100, 100],
    ],
)
def test_small_or_zero_mad_groups_are_skipped(amounts):
    rows = transactions_for("small", "INR", amounts)
    results = detect_anomalies(rows)
    assert all(row["is_anomaly"] is False for row in results)


def test_currency_groups_are_scored_independently():
    rows = transactions_for("mixed", "USD", [10, 12, 9, 11, 13, 10000])
    rows.extend(transactions_for("mixed", "INR", [1000, 1100, 900, 1050, 950, 1100]))
    results = detect_anomalies(rows)

    assert results[5]["is_anomaly"] is True
    assert results[5]["anomaly_rule"] == "modified_z_score_mad"
    assert not any(row["is_anomaly"] for row in results[6:])


def test_domestic_usd_rule_uses_configured_merchant_list():
    assert "swiggy" in load_domestic_usd_merchants()
    rows = [{"account_id": "A", "currency": "USD", "amount": 20, "merchant": " Swiggy "}]
    result = detect_anomalies(rows)[0]
    assert result["is_anomaly"] is True
    assert result["anomaly_rule"] == "domestic_merchant_charged_in_usd"
    assert result["anomaly_score"] == 1.0
    assert "charged in USD" in result["anomaly_reason"]
