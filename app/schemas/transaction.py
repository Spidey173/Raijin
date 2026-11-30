import datetime
from typing import Optional
from uuid import UUID
from pydantic import BaseModel

class TransactionResponse(BaseModel):
    id: UUID
    txn_id: Optional[str] = None
    date: Optional[datetime.date] = None
    merchant: Optional[str] = None
    amount: Optional[float] = None
    currency: Optional[str] = None
    status: Optional[str] = None
    category: Optional[str] = None
    account_id: Optional[str] = None
    is_anomaly: bool
    anomaly_reason: Optional[str] = None
    anomaly_rule: Optional[str] = None
    anomaly_score: Optional[float] = None
    possible_duplicate: bool = False
    llm_category: Optional[str] = None
    llm_failed: bool

    model_config = {
        "from_attributes": True
    }
