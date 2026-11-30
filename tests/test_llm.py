from unittest.mock import patch, MagicMock
import json
import pytest
from app.services.llm import (
    classify_categories_batch,
    generate_job_summary,
    clean_json_response,
    get_active_provider,
    _call_groq,
    _call_google,
    _call_anthropic,
    _call_openai,
    call_llm_api_with_retry,
    is_valid_key,
    RetryableLLMError,
)
from app.config import settings

def test_classify_categories_batch_with_mock_api():
    # Mock response returning a JSON array of classifications
    mock_response = json.dumps([
        {"index": 0, "category": "Food"},
        {"index": 1, "category": "Transport"}
    ])

    transactions = [
        {"index": 0, "merchant": "Swiggy", "amount": 150.0, "currency": "INR", "category": ""},
        {"index": 1, "merchant": "Uber", "amount": 250.0, "currency": "INR", "category": ""}
    ]

    with patch("app.services.llm.call_gemini_api_with_retry", return_value=mock_response):
        results = classify_categories_batch(transactions)
        
        assert len(results) == 2
        assert results[0][0] == 0
        assert results[0][1] == "Food"
        assert results[0][3] is False
        assert results[1][0] == 1
        assert results[1][1] == "Transport"
        assert results[1][3] is False

def test_malformed_category_output_falls_back_to_uncategorized():
    transaction = {"id": 5, "merchant": "Unknown", "amount": 10.0, "currency": "INR"}
    with patch("app.services.llm.call_gemini_api_with_retry", return_value='{"invalid": true}'):
        results = classify_categories_batch([transaction])
    assert results == [(5, "Uncategorized", '{"invalid": true}', True)]

def test_account_id_is_redacted_from_provider_prompt_by_default(monkeypatch):
    monkeypatch.setattr(settings, "LLM_REDACT_ACCOUNT_IDS", True)
    with patch("app.services.llm.call_gemini_api_with_retry", return_value='{"classifications": [{"id": 0, "category": "Food"}]}') as provider:
        classify_categories_batch([{
            "id": 0,
            "merchant": "Cafe",
            "amount": 10,
            "currency": "USD",
            "account_id": "sensitive-account-number",
        }])
    assert "sensitive-account-number" not in provider.call_args.args[0]

def test_generate_job_summary_with_mock_api():
    mock_summary_response = json.dumps({
        "total_spend_by_currency": {"INR": 10000.0, "USD": 50.0},
        "top_3_merchants": [
            {"merchant": "Amazon", "spend": 5000.0, "currency": "INR"}
        ],
        "anomaly_count": 1,
        "narrative": "A test spending narrative from the LLM.",
        "risk_level": "medium"
    })

    stats_summary = {
        "total_spend_by_currency": {"INR": 10000.0, "USD": 50.0},
        "top_3_merchants": [
            {"merchant": "Amazon", "spend": 5000.0, "currency": "INR"}
        ]
    }
    
    transactions = [
        {"merchant": "Amazon", "amount": 5000.0, "currency": "INR"}
    ]

    with patch("app.services.llm.call_gemini_api_with_retry", return_value=mock_summary_response):
        result = generate_job_summary(stats_summary, transactions, 1)
        
        assert result["risk_level"] == "medium"
        assert result["anomaly_count"] == 1
        assert result["narrative"] == "A test spending narrative from the LLM."
        assert "Amazon" in result["top_3_merchants"][0]["merchant"]

def test_summary_provider_failure_is_left_for_celery_retry():
    with patch("app.services.llm.call_gemini_api_with_retry", side_effect=RetryableLLMError("provider down")):
        try:
            generate_job_summary({}, [], 0)
        except RetryableLLMError:
            pass
        else:
            raise AssertionError("retryable provider error was swallowed")

def test_clean_json_response_with_markdown_fences():
    fenced_input = "```json\n[{\"index\": 0, \"category\": \"Food\"}]\n```"
    cleaned = clean_json_response(fenced_input)
    assert json.loads(cleaned) == [{"index": 0, "category": "Food"}]

def test_clean_json_response_with_conversational_text():
    noisy_input = "Here is the response:\n{\"risk_level\": \"high\", \"anomaly_count\": 3}\nHope this helps!"
    cleaned = clean_json_response(noisy_input)
    assert json.loads(cleaned) == {"risk_level": "high", "anomaly_count": 3}

def test_provider_selection():
    with patch.object(settings, "LLM_PROVIDER", "groq"):
        assert get_active_provider() == "groq"
    with patch.object(settings, "LLM_PROVIDER", "claude"):
        assert get_active_provider() == "anthropic"
    with patch.object(settings, "LLM_PROVIDER", "google"):
        assert get_active_provider() == "google"

def test_call_groq_mocked():
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "choices": [{"message": {"content": "{\"status\": \"ok\"}"}}]
    }
    
    with patch.object(settings, "GROQ_API_KEY", "gsk_valid_key_12345678"):
        with patch("requests.post", return_value=mock_resp):
            res = _call_groq("test prompt", response_json=True)
            assert res == "{\"status\": \"ok\"}"

def test_call_anthropic_mocked():
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "content": [{"text": "{\"status\": \"ok\"}"}]
    }
    
    with patch.object(settings, "ANTHROPIC_API_KEY", "sk-ant-valid_key_12345678"):
        with patch("requests.post", return_value=mock_resp):
            res = _call_anthropic("test prompt", response_json=True)
            assert res == "{\"status\": \"ok\"}"


@pytest.mark.parametrize(
    ("key_name", "expected_provider"),
    [
        (None, "mock"),
        ("GROQ_API_KEY", "groq"),
        ("GEMINI_API_KEY", "google"),
        ("ANTHROPIC_API_KEY", "anthropic"),
        ("OPENAI_API_KEY", "openai"),
    ],
)
def test_auto_provider_detection_uses_first_configured_key(monkeypatch, key_name, expected_provider):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "auto")
    for provider_key in ("GROQ_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.setattr(settings, provider_key, "")
    if key_name:
        monkeypatch.setattr(settings, key_name, "valid-provider-key-123")
    assert get_active_provider() == expected_provider


@pytest.mark.parametrize("key", ["your_groq_api_key_here", "placeholder", "api_key_here", "short"])
def test_placeholder_or_short_api_keys_are_rejected(key):
    assert is_valid_key(key) is False


def test_google_provider_parses_text_response(monkeypatch):
    response = MagicMock()
    response.json.return_value = {
        "candidates": [{"content": {"parts": [{"text": '{"ok": true}'}]}}]
    }
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "valid-gemini-key-123")
    with patch("app.services.llm.requests.post", return_value=response) as post:
        result = _call_google("prompt", response_json=True)
    assert result == '{"ok": true}'
    assert post.call_args.kwargs["timeout"] == settings.LLM_TIMEOUT_SECONDS


def test_openai_provider_parses_chat_response(monkeypatch):
    response = MagicMock()
    response.json.return_value = {"choices": [{"message": {"content": "valid output"}}]}
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "valid-openai-key-123")
    with patch("app.services.llm.requests.post", return_value=response) as post:
        result = _call_openai("prompt", response_json=False)
    assert result == "valid output"
    assert "response_format" not in post.call_args.kwargs["json"]


def test_retryable_provider_error_retries_then_succeeds():
    with (
        patch("app.services.llm.get_active_provider", return_value="groq"),
        patch("app.services.llm._call_groq", side_effect=[TimeoutError("temporary"), "recovered"]),
        patch("app.services.llm.time.sleep") as sleep,
        patch("app.services.llm.random.uniform", return_value=0.25),
    ):
        assert call_llm_api_with_retry("prompt") == "recovered"
    sleep.assert_called_once_with(1.75)


def test_provider_retry_exhaustion_raises_celery_retry_error():
    with (
        patch("app.services.llm.get_active_provider", return_value="groq"),
        patch("app.services.llm._call_groq", side_effect=TimeoutError("provider down")) as provider,
        patch("app.services.llm.time.sleep"),
        patch("app.services.llm.random.uniform", return_value=0.25),
        pytest.raises(RetryableLLMError, match="provider failed after 4 attempts"),
    ):
        call_llm_api_with_retry("prompt")
    assert provider.call_count == 4


def test_partial_classification_marks_missing_ids_as_uncategorized():
    response = json.dumps({"classifications": [{"id": 0, "category": "Food"}]})
    transactions = [{"id": 0, "merchant": "Cafe"}, {"id": 1, "merchant": "Rail"}]
    with patch("app.services.llm.call_gemini_api_with_retry", return_value=response):
        results = classify_categories_batch(transactions)
    assert results[0] == (0, "Food", response, False)
    assert results[1] == (1, "Uncategorized", response, True)


def test_malformed_summary_uses_deterministic_fallback():
    with patch("app.services.llm.call_gemini_api_with_retry", return_value="not-json"):
        result = generate_job_summary({}, [{"merchant": "Cafe"}], anomaly_count=4)
    assert result["risk_level"] == "high"
    assert result["anomaly_count"] == 4
