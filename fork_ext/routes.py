"""API for the operator instructions (self-host only).

GET/PUT ``/api/fork/instructions`` read and save the global instructions;
``read_job_instructions`` takes the per-job ``clip_instructions`` field out of
a ``/api/process`` request. With ``BILLING_ENABLED`` (the hosted edition)
none of this exists: the routes answer 404 and the field is ignored.
"""
import os

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from fork_ext import instructions

router = APIRouter(prefix="/api/fork")


def _hosted() -> bool:
    return os.environ.get("BILLING_ENABLED", "").lower() in ("1", "true", "yes")


def _limits() -> dict:
    return {"max_chars": instructions.GLOBAL_MAX_CHARS,
            "job_max_chars": instructions.JOB_MAX_CHARS}


class GlobalInstructions(BaseModel):
    instructions: str = ""


@router.get("/instructions")
def get_instructions():
    if _hosted():
        raise HTTPException(status_code=404, detail="Not Found")
    return {"instructions": instructions.load_global(), **_limits()}


@router.put("/instructions")
def put_instructions(body: GlobalInstructions):
    if _hosted():
        raise HTTPException(status_code=404, detail="Not Found")
    try:
        saved = instructions.save_global(body.instructions)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Instructions: {e}")
    return {"instructions": saved, **_limits()}


async def read_job_instructions(request: Request) -> str:
    """The cleaned ``clip_instructions`` of a /api/process request, JSON or
    form alike ("" when absent). Raises 400 when it is too long. Starlette
    caches the parsed body, so reading it again here is free."""
    if _hosted():
        return ""
    try:
        if "application/json" in request.headers.get("content-type", ""):
            body = await request.json()
            value = body.get("clip_instructions") if isinstance(body, dict) else None
        else:
            value = (await request.form()).get("clip_instructions")
    except Exception:
        # A body the endpoint itself cannot read is refused there, not here.
        return ""
    try:
        return instructions.clean(value, instructions.JOB_MAX_CHARS)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"clip_instructions: {e}")
