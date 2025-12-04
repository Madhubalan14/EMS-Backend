# app/org_service.py
import logging
import re
from typing import Optional

from .database import run_query
from .org_schemas import OrgQueryResponse, OrgQueryDetails

logger = logging.getLogger(__name__)


# ---------- NLP helpers ----------

def extract_department(question: str) -> Optional[str]:
    """
    Extract department name from natural language.

    Examples:
      "head of it department"   -> "it"
      "IT department head"      -> "it"
      "basic details of it department" -> "it"
    """
    q = question.lower()

    # "head of it department"
    m = re.search(r"head of ([\w\s&]+?) department", q)
    if m:
        return m.group(1).strip()

    # "it department head"
    m = re.search(r"([\w\s&]+?) department head", q)
    if m:
        return m.group(1).strip()

    # generic "<something> department"
    m = re.search(r"([\w\s&]+?) department", q)
    if m:
        return m.group(1).strip()

    return None


def detect_intent(question: str) -> str:
    """
    Super simple rule-based intent detection.
    """
    q = question.lower()
    if "head" in q or "hod" in q or "incharge" in q:
        return "department_head"
    if "contact" in q or "email" in q or "mail" in q or "phone" in q:
        return "contact"
    if "team" in q or "members" in q:
        return "team"
    return "generic"


# ---------- Answer builders ----------

def answer_department_head(question: str) -> OrgQueryResponse:
    dept_fragment = extract_department(question)
    if not dept_fragment:
        return OrgQueryResponse(
            answer=(
                "I couldn't identify the department. Try something like "
                "'Who is the head of IT department?'."
            ),
            details=None,
            error=None,
        )

    # Note: adjust table/column names if needed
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
        details=OrgQueryDetails(headers=headers, rows=rows),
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
    Generic search:
      - Try to find employees by name/role/department using first keyword.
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
