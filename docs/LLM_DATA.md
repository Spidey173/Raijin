# LLM Data Handling

Category prompts send only the transaction's safe, local numeric row ID, merchant, amount, currency, and notes. They do not send transaction IDs or database IDs. Account IDs are omitted by default (`LLM_REDACT_ACCOUNT_IDS=true`); setting it to `false` explicitly includes an account ID in the category prompt.

Summary prompts send deterministic aggregate fields (`total_spend_by_currency`, `top_3_merchants`), anomaly count, total row count, and a baseline risk level. They do not send transaction-level rows, account IDs, or transaction references.

The local numeric ID mapping associates provider output with in-memory rows and is not persisted or sent as a financial identifier. Provider calls use `LLM_TIMEOUT_SECONDS` and malformed category output falls back to `Uncategorized`.
