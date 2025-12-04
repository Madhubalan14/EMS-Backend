# app/routers/org.py
"""
Org Assistant API router.

This is a simple text-based org helper to support the React OrgAssistant widget.
It reads from Azure DB and returns basic details like department head, contacts, etc.
"""

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import List, Optional, Tuple
import os
import re
import pyodbc
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/org", tags=["org"])

AZURE_CONN_STR = os.getenv("AZURE_DB_CONNECTION_STRING")


# ==================== Pydantic models (match frontend) ====================

class OrgQueryRequest(BaseModel):
    question: str


class OrgQueryDetails(BaseModel):
    headers: List[str]
    rows: List[List[str]]


class OrgQueryResponse(BaseModel):
    answer: str
    details: Optional[OrgQueryDetails] = None
    error: Optional[str] = None


# ==================== DB helpers ====================

def get_connection():
    if not AZURE_CONN_STR:
        raise RuntimeError(
            "AZURE_DB_CONNECTION_STRING is not set. "
            "Add it to your environment or .env file."
        )
    return pyodbc.connect(AZURE_CONN_STR)


def run_query(sql: str, params: Tuple = ()) -> Tuple[List[str], List[List[str]]]:
    """
    Execute a read-only query on Azure SQL and return headers + rows.
    All values are converted to strings for JSON safety.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        headers = [col[0] for col in cursor.description] if cursor.description else []
        # Convert all row values to string (or empty string)
        parsed_rows: List[List[str]] = []
        for row in rows:
            parsed_rows.append([("" if v is None else str(v)) for v in row])
        return headers, parsed_rows
    finally:
        conn.close()


# ==================== Simple NLP for questions ====================

def extract_department(question: str) -> Optional[str]:
    """
    Extract department name from question text.

    Examples handled:
    - 'head of it department'  -> 'it'
    - 'IT department head'     -> 'it'
    - 'basic details of it department' -> 'it'
    """
    q = question.lower()

    # 'head of it department'
    m = re.search(r"head of ([\w\s&]+?) department", q)
    if m:
        return m.group(1).strip()

    # 'it department head'
    m = re.search(r"([\w\s&]+?) department head", q)
    if m:
        return m.group(1).strip()

    # generic '<something> department'
    m = re.search(r"([\w\s&]+?) department", q)
    if m:
        return m.group(1).strip()

    return None


def detect_intent(question: str) -> str:
    """
    Very simple rule-based intent detection.
    """
    q = question.lower()
    if "head" in q or "hod" in q or "incharge" in q:
        return "department_head"
    if "contact" in q or "email" in q or "mail" in q or "phone" in q:
        return "contact"
    if "team" in q or "members" in q:
        return "team"
    return "generic"


# ==================== Business logic ====================

def answer_department_head(question: str) -> OrgQueryResponse:
    dept_fragment = extract_department(question)
    if not dept_fragment:
        return OrgQueryResponse(
            answer=(
                "I couldn't identify the department. Try something like "
                "'Who is the head of IT department?'"
            ),
            details=None,
            error=None,
        )

    # Example: Employees table as described earlier
    sql = """
        SELECT TOP 1 Name, Role, Email, Department, Location
        FROM Employees
        WHERE Department LIKE ? AND IsHead = 1
        ORDER BY Name
    """
    param = f"%{dept_fragment}%"

    try:
        headers, rows = run_query(sql, (param,))
    except Exception as e:
        logger.error(f"Error fetching department head: {e}")
        return OrgQueryResponse(
            answer="Sorry, I could not fetch the department head from the database.",
            details=None,
            error=str(e),
        )

    if not rows:
        return OrgQueryResponse(
            answer=f"I couldn't find a head for the '{dept_fragment}' department.",
            details=None,
            error=None,
        )

    name, role, email, dept, location = rows[0]
    answer = f"{name}, {role}, {email}"

    return OrgQueryResponse(
        answer=answer,
        details=OrgQueryDetails(
            headers=headers,
            rows=rows,
        ),
        error=None,
    )


def answer_department_contacts(question: str) -> OrgQueryResponse:
    dept_fragment = extract_department(question)
    if not dept_fragment:
        return OrgQueryResponse(
            answer=(
                "I couldn't identify the department. "
                "Try: 'Show contact details of IT department'."
            ),
            details=None,
            error=None,
        )

    sql = """
        SELECT Name, Role, Email, Department, Location
        FROM Employees
        WHERE Department LIKE ?
        ORDER BY IsHead DESC, Name
    """
    param = f"%{dept_fragment}%"

    try:
        headers, rows = run_query(sql, (param,))
    except Exception as e:
        logger.error(f"Error fetching department contacts: {e}")
        return OrgQueryResponse(
            answer="Sorry, I could not fetch contact details from the database.",
            details=None,
            error=str(e),
        )

    if not rows:
        return OrgQueryResponse(
            answer=f"No employees found for '{dept_fragment}' department.",
            details=None,
            error=None,
        )

    answer = f"I found {len(rows)} employee(s) in the {rows[0][3]} department."

    return OrgQueryResponse(
        answer=answer,
        details=OrgQueryDetails(headers=headers, rows=rows),
        error=None,
    )


def answer_generic(question: str) -> OrgQueryResponse:
    """
    Very simple generic search:
    - Try to find employee by name mentioned in the question
    - Else try a loose search over Name/Role/Department.
    """
    q = question.strip()
    if not q:
        return OrgQueryResponse(
            answer="Please ask a question about employees or departments.",
            details=None,
            error=None,
        )

    tokens = [t for t in re.findall(r"\w+", q) if len(t) > 2]
    if not tokens:
        return OrgQueryResponse(
            answer="I couldn't understand the query. Try mentioning a name or department.",
            details=None,
            error=None,
        )

    # Priority token (first meaningful word)
    term = tokens[0]
    sql = """
        SELECT TOP 20 Name, Role, Email, Department, Location
        FROM Employees
        WHERE Name LIKE ?
           OR Role LIKE ?
           OR Department LIKE ?
        ORDER BY Name
    """
    like = f"%{term}%"

    try:
        headers, rows = run_query(sql, (like, like, like))
    except Exception as e:
        logger.error(f"Error executing generic employee search: {e}")
        return OrgQueryResponse(
            answer="Sorry, something went wrong while searching.",
            details=None,
            error=str(e),
        )

    if not rows:
        return OrgQueryResponse(
            answer=f"I couldn't find any records related to '{term}'.",
            details=None,
            error=None,
        )

    answer = f"I found {len(rows)} record(s) related to '{term}'."

    return OrgQueryResponse(
        answer=answer,
        details=OrgQueryDetails(headers=headers, rows=rows),
        error=None,
    )


def answer_org_question(question: str) -> OrgQueryResponse:
    intent = detect_intent(question)
    if intent == "department_head":
        return answer_department_head(question)
    if intent in ("contact", "team"):
        return answer_department_contacts(question)
    return answer_generic(question)


# ==================== FastAPI endpoints ====================

@router.get("/health")
async def health_check():
    """
    Health check for the org assistant.
    Tries a simple SELECT 1 on Azure DB.
    """
    try:
        headers, rows = run_query("SELECT 1 AS Ok", ())
        return JSONResponse(
            content={"status": "ready", "service": "org_assistant"},
            status_code=200,
        )
    except Exception as e:
        logger.error(f"Org health check failed: {e}")
        return JSONResponse(
            content={"status": "error", "service": "org_assistant", "error": str(e)},
            status_code=500,
        )


@router.post("/query", response_model=OrgQueryResponse)
async def query_org(request: OrgQueryRequest):
    """
    Main endpoint used by the React OrgAssistant widget.

    Request (JSON):
        { "question": "Who is head of IT department?" }

    Response (JSON):
        {
          "answer": "...",
          "details": { "headers": [...], "rows": [[...], ...] },
          "error": null
        }
    """
    question = (request.question or "").strip()
    if not question:
        return OrgQueryResponse(
            answer="Please ask a question about the organization.",
            details=None,
            error=None,
        )

    try:
        return answer_org_question(question)
    except Exception as e:
        logger.error(f"Error answering org question: {e}")
        return OrgQueryResponse(
            answer="Something went wrong while processing your request.",
            details=None,
            error=str(e),
        )
