# app/database.py
import os
import pyodbc
from dotenv import load_dotenv

load_dotenv()  # loads .env from project root

AZURE_CONN_STR = os.getenv("AZURE_DB_CONNECTION_STRING")


def get_connection() -> pyodbc.Connection:
    if not AZURE_CONN_STR:
        raise RuntimeError(
            "AZURE_DB_CONNECTION_STRING is not set. "
            "Please set it in environment or .env file."
        )
    return pyodbc.connect(AZURE_CONN_STR)


def run_query(sql: str, params: tuple = ()):
    """
    Execute a SELECT query and return (headers, rows).
    All values are converted to strings for JSON safety.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        headers = [col[0] for col in cursor.description] if cursor.description else []
        parsed_rows = []
        for row in rows:
            parsed_rows.append([("" if v is None else str(v)) for v in row])
        return headers, parsed_rows
    finally:
        conn.close()
