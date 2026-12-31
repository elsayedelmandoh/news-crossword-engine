"""One client for every model call: Gemini by default, provider picked from the environment.

The key never lives in the repo. It is read from GEMINI_API_KEY (or GOOGLE_API_KEY)
and every call is logged by purpose, model, tokens and outcome, without the prompt body.
"""

from __future__ import annotations

import json
import os
import time

import requests

BASE = os.environ.get("GEMINI_BASE", "https://generativelanguage.googleapis.com/v1beta")
MIN_INTERVAL = float(os.environ.get("LLM_MIN_INTERVAL", "1.0"))
LOG_PATH = os.environ.get("LLM_LOG", "runs/llm_calls.jsonl")
CACHE_PATH = os.environ.get("LLM_CACHE", "runs/llm_cache.jsonl")

_last_call = [0.0]
_model_cache = [None]


class LLMError(RuntimeError):
    pass


def api_key():
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key:
        raise LLMError("GEMINI_API_KEY is not set")
    return key


def _pace():
    wait = MIN_INTERVAL - (time.time() - _last_call[0])
    if wait > 0:
        time.sleep(wait)
    _last_call[0] = time.time()


def model_chain():
    """The models to try, in order. A 429 on one moves to the next for that call."""
    chain = []
    explicit = os.environ.get("GEMINI_MODEL")
    if explicit:
        chain.append(explicit)
    chain += [
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite-preview",
        "gemini-flash-lite-latest",
        "gemini-flash-latest",
    ]
    seen = []
    for name in chain:
        if name not in seen:
            seen.append(name)
    return seen


def resolve_model():
    if _model_cache[0]:
        return _model_cache[0]
    explicit = os.environ.get("GEMINI_MODEL")
    if explicit:
        _model_cache[0] = explicit
        return explicit
    response = requests.get(
        f"{BASE}/models", params={"pageSize": 100}, headers={"x-goog-api-key": api_key()}, timeout=60
    )
    response.raise_for_status()
    names = []
    for model in response.json().get("models", []):
        methods = model.get("supportedGenerationMethods", [])
        name = model.get("name", "").replace("models/", "")
        if "generateContent" in methods and "flash" in name and "thinking" not in name:
            names.append(name)
    if not names:
        raise LLMError("no generateContent flash model available")
    preference = ["gemini-flash-latest", "gemini-2.5-flash", "gemini-3-flash-preview"]

    def rank(name):
        if name in preference:
            return preference.index(name)
        return len(preference) + (1 if "lite" in name else 0) + (1 if "preview" in name else 0)

    names.sort(key=rank)
    _model_cache[0] = names[0]
    return names[0]


def _log(record):
    try:
        os.makedirs(os.path.dirname(LOG_PATH) or ".", exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")
    except OSError:
        pass


_cache = {}


def _cache_key(prompt, purpose, temperature):
    import hashlib

    digest = hashlib.sha256(f"{purpose}\x00{temperature}\x00{prompt}".encode("utf-8")).hexdigest()
    return digest


def _cache_load():
    if _cache:
        return
    try:
        with open(CACHE_PATH, encoding="utf-8") as handle:
            for line in handle:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                _cache[row["key"]] = row["value"]
    except OSError:
        pass


def _cache_store(key, value):
    _cache[key] = value
    try:
        os.makedirs(os.path.dirname(CACHE_PATH) or ".", exist_ok=True)
        with open(CACHE_PATH, "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"key": key, "value": value}) + "\n")
    except OSError:
        pass


def generate(prompt, purpose="general", temperature=0.0, json_mode=True, max_retries=4):
    """Return the model's text, or parsed JSON when json_mode is on.

    Answers are cached by prompt, so re-running a round costs nothing and a retry never
    spends quota twice on the same question.
    """
    _cache_load()
    key = _cache_key(prompt, purpose, temperature)
    if key in _cache:
        return _cache[key]
    model = resolve_model()
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature, "maxOutputTokens": 8192},
    }
    if json_mode:
        payload["generationConfig"]["responseMimeType"] = "application/json"
    models = [model] + [name for name in model_chain() if name != model]
    started = time.time()
    last_error = None
    attempt = 0
    while attempt < max_retries:
        model = models[min(attempt, len(models) - 1)]
        url = f"{BASE}/models/{model}:generateContent"
        _pace()
        try:
            response = requests.post(
                url, json=payload, headers={"x-goog-api-key": api_key()}, timeout=60
            )
        except requests.RequestException as error:
            last_error = str(error)
            attempt += 1
            time.sleep(3 * attempt)
            continue
        if response.status_code == 429:
            last_error = "HTTP 429 (quota)"
            attempt += 1
            continue
        if response.status_code in (500, 502, 503, 504):
            last_error = f"HTTP {response.status_code}"
            attempt += 1
            time.sleep(4 * attempt)
            continue
        if response.status_code != 200:
            last_error = f"HTTP {response.status_code}: {response.text[:300]}"
            attempt += 1
            continue
        body = response.json()
        candidates = body.get("candidates") or []
        text = ""
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            text = "".join(part.get("text", "") for part in parts)
        usage = body.get("usageMetadata", {})
        _log(
            {
                "purpose": purpose,
                "model": model,
                "seconds": round(time.time() - started, 2),
                "prompt_chars": len(prompt),
                "in": usage.get("promptTokenCount"),
                "out": usage.get("candidatesTokenCount"),
                "ok": bool(text),
            }
        )
        if not text:
            last_error = "empty response"
            attempt += 1
            continue
        if not json_mode:
            _cache_store(key, text)
            return text
        try:
            parsed = json.loads(text)
            _cache_store(key, parsed)
            return parsed
        except json.JSONDecodeError:
            cleaned = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            try:
                parsed = json.loads(cleaned)
                _cache_store(key, parsed)
                return parsed
            except json.JSONDecodeError as error:
                last_error = f"bad json: {error}"
                attempt += 1
                continue
    raise LLMError(f"{purpose}: {last_error}")
