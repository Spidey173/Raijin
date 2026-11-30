import os
import tempfile
from datetime import date
from app.services.cleaning import parse_date, parse_amount, clean_csv

def test_parse_date():
    assert parse_date("04-09-2024") == date(2024, 9, 4)
    assert parse_date("2024/02/05") == date(2024, 2, 5)
    assert parse_date("2024-07-15") == date(2024, 7, 15)
    assert parse_date("  17-02-2024  ") == date(2024, 2, 17)
    assert parse_date("invalid-date") is None
    assert parse_date("") is None

def test_parse_amount():
    assert parse_amount("10882.55") == 10882.55
    assert parse_amount("10,882.55") == 10882.55
    assert parse_amount("$11,325.79") == 11325.79
    assert parse_amount("  ₹12,092.64 ") == 12092.64
    assert parse_amount("-45.50") == -45.50
    assert parse_amount("(45.50)") == -45.50
    assert parse_amount("invalid-amount") is None
    assert parse_amount("") is None

def test_clean_csv():
    csv_content = """txn_id,date,merchant,amount,currency,status,category,account_id,notes
TXN1000,04-09-2024,Flipkart,100.50,INR,SUCCESS,Shopping,ACC001,notes1
TXN1000,04-09-2024,Flipkart,100.50,INR,SUCCESS,Shopping,ACC001,notes1
TXN1001,2024/02/05,Swiggy,$200.00,inr,success,,ACC002,notes2
"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as temp_file:
        temp_file.write(csv_content)
        temp_path = temp_file.name

    try:
        cleaned_rows, raw_count, cleaned_count, dropped_count, flagged_count = clean_csv(temp_path)
        
        # Verify deduplication
        assert raw_count == 3
        assert cleaned_count == 2
        assert dropped_count == 1
        assert flagged_count == 0
        
        # Verify row 1
        row1 = cleaned_rows[0]
        assert row1["txn_id"] == "TXN1000"
        assert row1["date"] == date(2024, 9, 4)
        assert row1["merchant"] == "Flipkart"
        assert row1["amount"] == 100.50
        assert row1["currency"] == "INR"
        assert row1["status"] == "SUCCESS"
        assert row1["category"] == "Shopping"
        
        # Verify row 2 (with missing category and dollar amount)
        row2 = cleaned_rows[1]
        assert row2["txn_id"] == "TXN1001"
        assert row2["date"] == date(2024, 2, 5)
        assert row2["amount"] == 200.00
        assert row2["currency"] == "INR"
        assert row2["status"] == "SUCCESS"
        assert row2["category"] == "Uncategorized"
        
    finally:
        os.remove(temp_path)

def test_clean_csv_deduplication_different_notes_and_whitespace_headers():
    csv_content = """ txn_id , date , merchant , amount , currency , status , category , account_id , notes 
TXN999,01-01-2024,Amazon,"1,000.00",INR,SUCCESS,Shopping,ACC01,First note
TXN999,01-01-2024,Amazon,"1,000.00",INR,SUCCESS,Shopping,ACC01,Duplicate note?
TXN888,02-01-2024,Zomato,25.00,USD,SUCCESS,Food,ACC01,Normal txn
"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as temp_file:
        temp_file.write(csv_content)
        temp_path = temp_file.name

    try:
        cleaned_rows, raw_count, cleaned_count, dropped_count, flagged_count = clean_csv(temp_path)
        assert raw_count == 3
        assert cleaned_count == 2
        assert dropped_count == 1
        assert flagged_count == 0
        assert cleaned_rows[0]["txn_id"] == "TXN999"
        assert cleaned_rows[0]["amount"] == 1000.00
        assert cleaned_rows[1]["txn_id"] == "TXN888"
    finally:
        os.remove(temp_path)


def test_unreferenced_same_day_repeats_are_kept_and_flagged():
    csv_content = """date,merchant,amount,currency,account_id
2024-06-01,Coffee Shop,8.50,USD,ACC01
2024-06-01, coffee   shop ,8.50,usd,ACC01
"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as temp_file:
        temp_file.write(csv_content)
        temp_path = temp_file.name

    try:
        rows, raw_count, clean_count, dropped_count, flagged_count = clean_csv(temp_path)
        assert (raw_count, clean_count, dropped_count, flagged_count) == (2, 2, 0, 1)
        assert rows[0]["possible_duplicate"] is False
        assert rows[1]["possible_duplicate"] is True
    finally:
        os.remove(temp_path)


def test_reference_id_only_deduplicates_when_full_signature_matches():
    csv_content = """txn_id,date,merchant,amount,currency,account_id
TXN-1,2024-06-01,Coffee Shop,8.50,USD,ACC01
TXN-1,2024-06-01,Coffee Shop,9.50,USD,ACC01
TXN-1,2024-06-01,Coffee Shop,8.50,USD,ACC01
"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as temp_file:
        temp_file.write(csv_content)
        temp_path = temp_file.name

    try:
        rows, raw_count, clean_count, dropped_count, flagged_count = clean_csv(temp_path)
        assert (raw_count, clean_count, dropped_count, flagged_count) == (3, 2, 1, 0)
        assert [row["amount"] for row in rows] == [8.5, 9.5]
    finally:
        os.remove(temp_path)
