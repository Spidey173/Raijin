#!/usr/bin/env python3
"""Generate a CSV and measure authenticated upload-to-completion time."""

import argparse
import csv
import json
import os
import tempfile
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4


MERCHANTS = ("Market", "Cafe", "Rail", "Utilities", "Books", "Pharmacy")
CATEGORIES = ("Groceries", "Dining", "Travel", "Bills", "Shopping", "Health")


def request(
    base_url: str,
    path: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    data: bytes | None = None,
) -> tuple[int, dict[str, str], bytes]:
    http_request = urllib.request.Request(
        f"{base_url.rstrip('/')}{path}", data=data, headers=headers or {}, method=method
    )
    try:
        with urllib.request.urlopen(http_request, timeout=30) as response:
            return response.status, dict(response.headers.items()), response.read()
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers.items()), error.read()


def authenticate(base_url: str, username: str, password: str) -> str:
    credentials = json.dumps({"username": username, "password": password}).encode()
    status_code, _, body = request(
        base_url,
        "/auth/register",
        method="POST",
        headers={"Content-Type": "application/json"},
        data=credentials,
    )
    if status_code == 409:
        status_code, _, body = request(
            base_url,
            "/auth/login",
            method="POST",
            headers={"Content-Type": "application/json"},
            data=credentials,
        )
    if status_code not in {200, 201}:
        raise RuntimeError(f"Authentication failed with HTTP {status_code}: {body.decode(errors='replace')}")
    return json.loads(body)["access_token"]


def generate_csv(path: Path, rows: int) -> None:
    fields = (
        "txn_id",
        "date",
        "merchant",
        "amount",
        "currency",
        "status",
        "category",
        "account_id",
    )
    start_date = date(2025, 1, 1)
    with path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fields)
        writer.writeheader()
        for index in range(rows):
            merchant_index = index % len(MERCHANTS)
            writer.writerow(
                {
                    "txn_id": f"BENCH-{index:07d}",
                    "date": (start_date + timedelta(days=index % 365)).isoformat(),
                    "merchant": MERCHANTS[merchant_index],
                    "amount": f"{50 + (index % 10000) / 10:.2f}",
                    "currency": "USD" if index % 10 == 0 else "INR",
                    "status": "SUCCESS",
                    "category": CATEGORIES[merchant_index],
                    "account_id": f"ACC{index % 5:03d}",
                }
            )


def run_benchmark(base_url: str, username: str, password: str, rows: int, timeout: int) -> dict:
    token = authenticate(base_url, username, password)
    with tempfile.TemporaryDirectory(prefix="raijin-benchmark-") as temp_dir:
        csv_path = Path(temp_dir) / "benchmark.csv"
        generate_csv(csv_path, rows)
        csv_bytes = csv_path.read_bytes()
        boundary = f"RaijinBenchmark{uuid4().hex}"
        multipart_body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="benchmark.csv"\r\n'
            "Content-Type: text/csv\r\n\r\n"
        ).encode() + csv_bytes + f"\r\n--{boundary}--\r\n".encode()

        started_at = time.perf_counter()
        status_code, _, body = request(
            base_url,
            "/jobs/upload",
            method="POST",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "X-Request-ID": f"benchmark-{uuid4()}",
            },
            data=multipart_body,
        )
        if status_code != 201:
            raise RuntimeError(f"Upload failed with HTTP {status_code}: {body.decode(errors='replace')}")
        job_id = json.loads(body)["job_id"]
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            status_code, _, body = request(
                base_url,
                f"/jobs/{job_id}/status",
                headers={"Authorization": f"Bearer {token}"},
            )
            if status_code != 200:
                raise RuntimeError(f"Status request failed with HTTP {status_code}: {body.decode(errors='replace')}")
            job_status = json.loads(body)
            if job_status["status"] in {"completed", "failed"}:
                elapsed_seconds = time.perf_counter() - started_at
                if job_status["status"] != "completed":
                    raise RuntimeError(f"Benchmark job failed: {job_status.get('error_message')}")
                return {
                    "job_id": str(job_id),
                    "status": job_status["status"],
                    "rows_requested": rows,
                    "rows_raw": job_status["row_count_raw"],
                    "rows_clean": job_status["row_count_clean"],
                    "csv_bytes": len(csv_bytes),
                    "upload_to_completion_seconds": round(elapsed_seconds, 3),
                }
            time.sleep(1)
        raise TimeoutError(f"Job {job_id} did not finish within {timeout} seconds")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=os.getenv("RAIJIN_URL", "http://localhost:8000"))
    parser.add_argument("--rows", type=int, default=50_000)
    parser.add_argument("--timeout", type=int, default=1800, help="Maximum job wait in seconds")
    args = parser.parse_args()
    if args.rows < 1:
        parser.error("--rows must be positive")

    username = os.getenv("RAIJIN_BENCHMARK_USERNAME", "")
    password = os.getenv("RAIJIN_BENCHMARK_PASSWORD", "")
    if not username or not password:
        parser.error("Set RAIJIN_BENCHMARK_USERNAME and RAIJIN_BENCHMARK_PASSWORD")

    result = run_benchmark(args.base_url, username, password, args.rows, args.timeout)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
