"""
litscope/labeling/llm.py — Call one model on Bailian's OpenAI-compatible endpoint and
report what it cost.

The key comes from ALI_API_KEY in backend/.env and is only ever sent in the
Authorization header; nothing here logs or returns it.
"""

import os
import time
from datetime import datetime, timedelta, timezone

import requests
import yaml

from litscope.config import ALI_API_KEY, BAILIAN_BASE_URL

MODELS_YAML = os.path.join(os.path.dirname(__file__), "models.yaml")
BEIJING     = timezone(timedelta(hours=8))


def load_models() -> dict:
    with open(MODELS_YAML, encoding="utf-8") as f:
        return yaml.safe_load(f)["models"]


def _price(cfg: dict, at: datetime) -> dict:
    """Off-peak prices apply 22:00–08:00 Beijing time (judged by when the response ends)."""
    if "offpeak_price" in cfg:
        hour = at.astimezone(BEIJING).hour
        if hour >= 22 or hour < 8:
            return cfg["offpeak_price"]
    return cfg["price"]


def cost_yuan(cfg: dict, usage: dict, at: datetime) -> float:
    p       = _price(cfg, at)
    prompt  = usage.get("prompt_tokens", 0)
    cached  = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0) or 0
    output  = usage.get("completion_tokens", 0)       # includes thinking tokens
    return ((prompt - cached) * p["input"] + cached * p["cache"] + output * p["output"]) / 1e6


def _body(cfg: dict, system: str, user: str, max_tokens: int) -> dict:
    body = {
        "model":       cfg["id"],
        "messages":    [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0,
        "max_tokens":  max_tokens,
    }
    thinking = cfg["thinking"]
    if thinking is False or thinking == "off":            # YAML reads a bare `off` as False
        body["enable_thinking"] = False
    elif thinking in ("low", "high", "max"):
        body["enable_thinking"]  = True
        body["reasoning_effort"] = thinking
    else:
        body["enable_thinking"] = True
    if cfg.get("json_mode"):
        body["response_format"] = {"type": "json_object"}
    return body


def chat(cfg: dict, system: str, user: str, max_tokens: int = 6000, retries: int = 4) -> dict:
    """
    Returns {"ok", "content", "reasoning_chars", "usage", "cost_yuan", "latency_s", "error"}.
    Never raises for API problems; ok=False after the last retry.
    """
    if not ALI_API_KEY:
        raise RuntimeError("ALI_API_KEY is not set (put it in backend/.env)")
    body  = _body(cfg, system, user, max_tokens)
    error = None
    for attempt in range(retries):
        start = time.time()
        try:
            r = requests.post(f"{BAILIAN_BASE_URL}/chat/completions", json=body, timeout=300,
                              headers={"Authorization": f"Bearer {ALI_API_KEY}"})
            if r.status_code == 200:
                data  = r.json()
                msg   = data["choices"][0]["message"]
                usage = data.get("usage", {})
                now   = datetime.now(timezone.utc)
                return {
                    "ok":              True,
                    "content":         msg.get("content") or "",
                    "reasoning_chars": len(msg.get("reasoning_content") or ""),
                    "finish_reason":   data["choices"][0].get("finish_reason"),
                    "usage":           usage,
                    "cost_yuan":       round(cost_yuan(cfg, usage, now), 6),
                    "latency_s":       round(time.time() - start, 1),
                    "error":           None,
                }
            err   = r.json().get("error", {}) if "json" in r.headers.get("content-type", "") else {}
            error = f"HTTP {r.status_code}: {err.get('code')} {str(err.get('message'))[:200]}"
            if r.status_code == 400:                      # bad request: retrying will not help
                break
        except requests.RequestException as e:
            error = f"{type(e).__name__}: {str(e)[:200]}"
        time.sleep(2 ** attempt)
    return {"ok": False, "content": "", "reasoning_chars": 0, "finish_reason": None, "usage": {},
            "cost_yuan": 0.0, "latency_s": None, "error": error}
