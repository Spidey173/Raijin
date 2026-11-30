import csv

from scripts.benchmark import generate_csv


def test_benchmark_generator_writes_requested_transaction_count(tmp_path):
    csv_path = tmp_path / "benchmark.csv"
    generate_csv(csv_path, 12)

    with csv_path.open(encoding="utf-8", newline="") as csv_file:
        rows = list(csv.DictReader(csv_file))

    assert len(rows) == 12
    assert len({row["txn_id"] for row in rows}) == 12
    assert {"date", "merchant", "amount", "currency", "category", "account_id"}.issubset(
        rows[0]
    )
