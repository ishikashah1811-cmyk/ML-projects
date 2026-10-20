"""HTTP API. Run with: uvicorn app.main:app --reload"""

import logging
import os
from functools import lru_cache

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field

from app.fetchers import ComtradeFetcher
from app.generator import ActionPathGenerator, LLMError
from app.pipeline import PlanningFailed, PlanPipeline
from app.schemas import Plan
from app.settings import load_env

log = logging.getLogger(__name__)

app = FastAPI(title="KapexAI", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("KAPEXAI_CORS_ORIGINS", "http://localhost:3000").split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class PlanRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    query: str = Field(min_length=3, max_length=2000, description="The user's idea, in their words")


@lru_cache
def get_pipeline() -> PlanPipeline:
    load_env()
    return PlanPipeline(ComtradeFetcher(), ActionPathGenerator())


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/plan", response_model=Plan)
def create_plan(request: PlanRequest, pipeline: PlanPipeline = Depends(get_pipeline)) -> Plan:
    try:
        return pipeline.run(request.query).plan
    except LLMError as e:
        log.error("plan generator unavailable: %s", e)
        raise HTTPException(status_code=503, detail="The plan generator is unavailable right now.") from e
    except PlanningFailed as e:
        log.error("%s", e)
        raise HTTPException(
            status_code=502, detail="We could not produce a verified plan. Please try again."
        ) from e
