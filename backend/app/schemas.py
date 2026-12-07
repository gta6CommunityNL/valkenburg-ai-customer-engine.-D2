from typing import Literal
from pydantic import BaseModel, HttpUrl

class RunCreate(BaseModel):
    target_url: HttpUrl
    mode: Literal["read_only"] = "read_only"

class ApprovalDecision(BaseModel):
    decision: Literal["approve_for_staging", "reject"]
