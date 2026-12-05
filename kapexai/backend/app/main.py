"""HTTP API. Run with: uvicorn app.main:app --reload

POST /intake    what we understood from the query, and any questions to ask first
POST /plan      the verified Plan; send the answers to those questions with it
GET /countries  Comtrade's country lists, for changing the home country or market
POST /ask       a follow-up question about a plan, answered with the same sourced-numbers rule
"""

import logging
import math
import os
from functools import lru_cache

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field

from app.ask import AskRequest, FollowUp, Reply, default_follow_up
from app.intake import Countries, Intake
from app.language import DEFAULT_LANGUAGE, Language, tr
from app.llm import LLMError, RateLimitError
from app.pipeline import OutOfScope, PlanningFailed, PlanPipeline, default_pipeline
from app.planner import Answers, UnknownAnswer
from app.reference import ReferenceUnavailable
from app.schemas import Plan
from app.settings import load_env

log = logging.getLogger(__name__)

UNAVAILABLE = "The plan generator is unavailable right now. The backend window shows why."
NO_CODE_LISTS = "UN Comtrade could not be reached to look up product and country codes. Try again shortly."
PLAN_FAILED = "We could not produce a verified plan. Please try again."

app = FastAPI(title="KapexAI", version="0.2.0")
CORS_ORIGINS = os.environ.get("KAPEXAI_CORS_ORIGINS")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS.split(",") if CORS_ORIGINS else [],
    # Unset: the website on any port of this computer, since `npm run dev` moves to 3001 when 3000 is busy.
    allow_origin_regex=None if CORS_ORIGINS else r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


def llm_unavailable(e: LLMError, what: str, language: Language = DEFAULT_LANGUAGE) -> HTTPException:
    """429 with when to try again for a usage limit; 503 otherwise. The details go to the log."""
    log.error("%s unavailable: %s", what, e)
    if isinstance(e, RateLimitError):
        minutes = math.ceil(e.retry_after / 60) if e.retry_after and e.retry_after > 60 else None
        if language == "hi":
            when = f"लगभग {minutes} मिनट बाद" if minutes else "एक मिनट बाद"
            detail = f"AI सेवा की इस्तेमाल की सीमा अभी पूरी हो गई है। {when} फिर कोशिश करें।"
        else:
            when = f"in about {minutes} minutes" if minutes else "in a minute"
            detail = f"The AI service's usage limit is used up for now. Try again {when}."
        return HTTPException(status_code=429, detail=detail)
    return HTTPException(status_code=503, detail=tr(UNAVAILABLE, language))


class PlanRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    query: str = Field(min_length=3, max_length=2000, description="The user's idea, in their words")
    answers: Answers | None = Field(default=None, description="Answers to /intake questions")
    language: Language = Field(default=DEFAULT_LANGUAGE, description="Questions and plan in this language")


@lru_cache
def get_pipeline() -> PlanPipeline:
    load_env()
    return default_pipeline()


@lru_cache
def get_follow_up() -> FollowUp:
    load_env()
    return default_follow_up()


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/countries", response_model=Countries)
def countries(pipeline: PlanPipeline = Depends(get_pipeline)) -> Countries:
    try:
        return pipeline.countries()
    except ReferenceUnavailable as e:
        log.error("%s", e)
        raise HTTPException(status_code=503, detail=NO_CODE_LISTS) from e


@app.post("/intake", response_model=Intake)
def intake(request: PlanRequest, pipeline: PlanPipeline = Depends(get_pipeline)) -> Intake:
    try:
        return pipeline.intake(request.query, request.answers, request.language)
    except UnknownAnswer as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except ReferenceUnavailable as e:
        log.error("%s", e)
        raise HTTPException(status_code=503, detail=tr(NO_CODE_LISTS, request.language)) from e
    except LLMError as e:
        raise llm_unavailable(e, "request reader", request.language) from e


@app.post("/plan", response_model=Plan)
def create_plan(request: PlanRequest, pipeline: PlanPipeline = Depends(get_pipeline)) -> Plan:
    try:
        return pipeline.run(request.query, request.answers, request.language).plan
    except OutOfScope as e:
        raise HTTPException(status_code=400, detail=e.reason) from e
    except UnknownAnswer as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except ReferenceUnavailable as e:
        log.error("%s", e)
        raise HTTPException(status_code=503, detail=tr(NO_CODE_LISTS, request.language)) from e
    except LLMError as e:
        raise llm_unavailable(e, "plan generator", request.language) from e
    except PlanningFailed as e:
        log.error("%s", e)
        raise HTTPException(status_code=502, detail=tr(PLAN_FAILED, request.language)) from e


@app.post("/ask", response_model=Reply)
def ask(request: AskRequest, follow_up: FollowUp = Depends(get_follow_up)) -> Reply:
    try:
        return follow_up.ask(request.plan, request.question, request.history, request.language)
    except LLMError as e:
        raise llm_unavailable(e, "follow-up answers", request.language or request.plan.language) from e
