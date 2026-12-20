"""The ONE place the model is called. Swap the model on the Admin page; nothing else changes.

- OpenRouter's OpenAI-compatible chat API, JSON output (response_format=json_object)
- every call is recorded in llm_calls with tokens and cost, against the project
- a monthly cost limit (Admin page) stops calls once reached
"""
import json
import time
from datetime import datetime

import httpx
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import config
from ..models import LlmCall, Setting


class LlmError(Exception):
    pass


def get_setting(db: Session, key: str, default=None):
    s = db.get(Setting, key)
    return s.value.get("v", default) if s else default


def current_model(db: Session) -> str:
    return get_setting(db, "model", config.DEFAULT_MODEL) or config.DEFAULT_MODEL


def month_spend(db: Session) -> float:
    start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return float(db.query(func.coalesce(func.sum(LlmCall.cost_usd), 0)).filter(LlmCall.created_at >= start).scalar() or 0)


def call_json(db: Session, messages: list[dict], purpose: str, project_id=None, model: str | None = None,
              max_tokens: int = 6000, retries: int = 2) -> dict:
    """Send messages, return the parsed JSON object the model replied with."""
    if not config.OPENROUTER_API_KEY:
        raise LlmError("No model API key is configured on the server (OPENROUTER_API_KEY).")
    limit = get_setting(db, "monthly_limit_usd", None)
    if limit not in (None, "", 0) and month_spend(db) >= float(limit):
        raise LlmError(f"This month's model spending limit (USD {limit}) is reached. Raise it on the Admin page.")
    model = model or current_model(db)
    body = {"model": model, "messages": messages, "response_format": {"type": "json_object"},
            "max_tokens": max_tokens, "usage": {"include": True}}
    headers = {"Authorization": f"Bearer {config.OPENROUTER_API_KEY}", "Content-Type": "application/json",
               "X-Title": "DPR Studio"}
    last = None
    for attempt in range(retries + 1):
        t0 = time.time()
        try:
            r = httpx.post(f"{config.OPENROUTER_BASE_URL}/chat/completions", json=body, headers=headers, timeout=300)
            data = r.json()
            if r.status_code != 200 or "error" in data:
                raise LlmError(str(data.get("error", data))[:500])
            usage = data.get("usage") or {}
            content = data["choices"][0]["message"].get("content") or ""
            db.add(LlmCall(project_id=project_id, purpose=purpose, model=data.get("model", model),
                           prompt_tokens=usage.get("prompt_tokens", 0), completion_tokens=usage.get("completion_tokens", 0),
                           cost_usd=float(usage.get("cost") or 0), ok=True))
            db.commit()
            try:
                return json.loads(content)
            except json.JSONDecodeError:
                # some models wrap JSON in prose or fences
                start, end = content.find("{"), content.rfind("}")
                if start >= 0 and end > start:
                    return json.loads(content[start:end + 1])
                raise LlmError("The model did not return JSON")
        except (httpx.HTTPError, LlmError, KeyError, ValueError) as e:
            last = e
            db.add(LlmCall(project_id=project_id, purpose=purpose, model=model, ok=False, error=str(e)[:500]))
            db.commit()
            time.sleep(2 + attempt * 3)
    raise LlmError(f"Model call failed after {retries + 1} tries: {last}")
