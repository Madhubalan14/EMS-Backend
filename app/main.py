# app/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .database import run_query
from .org_schemas import OrgQueryRequest, OrgQueryResponse
from .org_service import answer_org_question


app = FastAPI(
    title="Org Assistant API",
    version="1.0.0",
)

# Allow your React dev URLs
origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {"message": "Org Assistant backend running"}


@app.get("/api/org/health")
def health_check():
    """
    Health check for React frontend.
    Just does a simple SELECT 1 on Azure DB.
    """
    try:
        _, _ = run_query("SELECT 1 AS Ok", ())
        return JSONResponse(
            content={"status": "ready", "service": "org_assistant"},
            status_code=200,
        )
    except Exception as e:
        return JSONResponse(
            content={
                "status": "error",
                "service": "org_assistant",
                "error": str(e),
            },
            status_code=500,
        )


@app.post("/api/org/query", response_model=OrgQueryResponse)
def query_org(payload: OrgQueryRequest):
    """
    Main endpoint your React OrgAssistant hits.

    Request:
      { "question": "Who is head of IT department?" }

    Response:
      {
        "answer": "Ajith, Head of IT Department, ajith@organization.com",
        "details": {
          "headers": ["Name","Role","Email","Department","Location"],
          "rows": [["Ajith", "Head of IT Department", "ajith@organization.com", "IT", "Chennai"]]
        },
        "error": null
      }
    """
    question = (payload.question or "").strip()
    if not question:
        return OrgQueryResponse(
            answer="Please ask a question about the organization.",
            details=None,
            error=None,
        )

    try:
        return answer_org_question(question)
    except Exception as e:
        return OrgQueryResponse(
            answer="Something went wrong while processing your request.",
            details=None,
            error=str(e),
        )
