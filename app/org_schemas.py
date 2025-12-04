# app/org_schemas.py
from typing import List, Optional
from pydantic import BaseModel


class OrgQueryRequest(BaseModel):
    question: str


class OrgQueryDetails(BaseModel):
    headers: List[str]
    rows: List[List[str]]


class OrgQueryResponse(BaseModel):
    answer: str
    details: Optional[OrgQueryDetails] = None
    error: Optional[str] = None
