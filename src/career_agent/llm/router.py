"""No tool execution. Hosts, models and schemas are allowlisted."""

import asyncio
import json
import os
import time
from hashlib import sha256

import httpx
from pydantic import TypeAdapter

from .base import LOCAL, MODELS, Mode, Request, Result

ROOTS = {
    "groq": "https://api.groq.com/openai/v1",
    "google": "https://generativelanguage.googleapis.com/v1beta",
    "ollama": "http://127.0.0.1:11434/api",
}
KEYS = {"groq": "GROQ_API_KEY", "google": "GEMINI_API_KEY"}


def configured(provider):
    if provider not in KEYS:
        return True
    key = os.getenv(KEYS[provider], "")
    return bool(
        key and key.isascii() and key.isprintable() and not any(c.isspace() for c in key)
    )


def headers(provider):
    if provider == "groq":
        return {"Authorization": "Bearer " + os.environ["GROQ_API_KEY"]}
    if provider == "google":
        return {"x-goog-api-key": os.environ["GEMINI_API_KEY"]}
    return {}


def approval(req):
    """Bind reviewed messages, provider, task and generation settings to one approval."""
    return sha256(req.model_dump_json().encode()).hexdigest()


def payload(req):
    model = req.model
    provider = MODELS[model]
    schema = req.schema_type.model_json_schema()
    messages = [m.model_dump() for m in req.messages]
    if provider == "groq":
        data = dict(
            model=model,
            messages=messages,
            max_completion_tokens=req.output,
            temperature=req.temperature,
            response_format=dict(
                type="json_schema", json_schema=dict(name=req.task, strict=True, schema=schema)
            ),
        )
        if model.startswith("openai/"):
            data["reasoning_effort"] = "low"
        return "/chat/completions", data
    if provider == "google":
        config = dict(maxOutputTokens=req.output, temperature=req.temperature)
        if model.startswith("gemini"):
            config.update(
                responseMimeType="application/json",
                responseJsonSchema=schema,
                thinkingConfig={"thinkingLevel": "minimal"},
            )
        text = "\n".join(m.content for m in req.messages)
        return f"/models/{model}:generateContent", dict(
            contents=[dict(role="user", parts=[dict(text=text)])], generationConfig=config
        )
    return "/chat", dict(
        model=model,
        messages=messages,
        stream=False,
        think=False,
        format=schema,
        options=dict(temperature=req.temperature, num_predict=req.output, num_ctx=4096),
    )


def validate(result, req, raw):
    try:
        if result.provider in KEYS and isinstance(raw, str):
            secret = os.getenv(KEYS[result.provider])
            if secret and secret in raw:
                result.error = "unsafe response"
                return
        decoded = json.loads(raw)
        result.json_valid = True
        result.value = req.schema_type.model_validate(decoded, strict=True)
        result.valid = True
    except (ValueError, TypeError):
        result.error = "invalid schema" if result.json_valid else "invalid JSON"


def normalize(result, req, data):
    provider = result.provider
    if provider == "google":
        usage = data.get("usageMetadata", {})
        result.input_tokens = usage.get("promptTokenCount")
        if "totalTokenCount" in usage and result.input_tokens is not None:
            result.output_tokens = usage["totalTokenCount"] - result.input_tokens
        item = data["candidates"][0]
        reason = item.get("finishReason")
        actual = data.get("modelVersion")
        raw = "".join(
            p.get("text", "")
            for p in item.get("content", {}).get("parts", [])
            if not p.get("thought")
        )
    elif provider == "groq":
        usage = data.get("usage", {})
        result.input_tokens = usage.get("prompt_tokens")
        result.output_tokens = usage.get("completion_tokens")
        item = data["choices"][0]
        reason = item.get("finish_reason")
        actual = data.get("model")
        raw = item["message"].get("content")
    else:
        result.input_tokens = data.get("prompt_eval_count")
        result.output_tokens = data.get("eval_count")
        reason = data.get("done_reason")
        actual = data.get("model")
        raw = data["message"]["content"]
    if (
        actual == req.model
        or isinstance(actual, str)
        and actual.startswith(req.model + "-")
        and (actual.removeprefix(req.model + "-").replace("-", "").isdigit())
    ):
        result.actual = actual
    else:
        result.error = "model mismatch"
        return
    result.finish = reason if reason in ("stop", "STOP", "MAX_TOKENS", "length") else "other"
    if reason in ("length", "MAX_TOKENS"):
        result.error = "truncated"
    elif reason not in ("stop", "STOP"):
        result.error = "incomplete"
    else:
        validate(result, req, raw)


def http_error(response):
    code = response.status_code
    if code == 429:
        low = response.content.lower()
        if any(
            x in low
            for x in (
                b"limit: 0",
                b"perday",
                b"per day",
                b"insufficient_quota",
                b"billing",
                b"quota exhausted",
            )
        ):
            return "quota exhausted"
    return {
        400: "bad request",
        401: "unauthorized",
        402: "billing",
        403: "forbidden",
        404: "unavailable",
        429: "rate limited",
    }.get(code, "downtime" if code >= 500 else "HTTP error")


class Router:
    def __init__(self, client, ledger, mode: Mode = "LOCAL_ONLY"):
        self.client = client
        self.ledger = ledger
        self.mode = TypeAdapter(Mode).validate_python(mode)
        self.local_gate = asyncio.Lock()
        self.installed = False

    async def available(self, provider):
        if provider not in ROOTS:
            return [provider], ""
        if provider in KEYS and (self.mode == "LOCAL_ONLY" or not configured(provider)):
            return [], "local only" if self.mode == "LOCAL_ONLY" else "missing credentials"
        try:
            suffix = {"google": "/models?pageSize=1000", "groq": "/models", "ollama": "/tags"}
            r = await self.client.get(
                ROOTS[provider] + suffix[provider],
                headers=headers(provider),
                follow_redirects=False,
                timeout=20,
            )
            if not r.is_success:
                return [], http_error(r)
            data = r.json()
            if provider == "groq":
                names = [x["id"] for x in data["data"] if x.get("active", True)]
            elif provider == "google":
                names = [
                    x["name"].removeprefix("models/")
                    for x in data["models"]
                    if "generateContent" in x.get("supportedGenerationMethods", [])
                ]
            else:
                names = [
                    x["name"]
                    for x in data["models"]
                    if not x.get("remote_host") and not x.get("remote_model")
                ]
                self.installed = LOCAL in names
            return [n for n in names if MODELS.get(n) == provider], ""
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            return [], "catalog unavailable"

    async def run(
        self, req: Request, *, reviewed=None, offline=None, retries=0, local_fallback=False
    ):
        provider = MODELS.get(req.model, "unknown")
        result = Result(provider=provider, requested=req.model, task=req.task)
        if provider == "unknown":
            return result.model_copy(update={"error": "unknown model"})
        if provider in KEYS:
            if (
                self.mode == "LOCAL_ONLY"
                or req.privacy == "private"
                or (
                    req.privacy == "redacted"
                    and (self.mode != "CLOUD_APPROVED" or reviewed != approval(req))
                )
            ):
                return result.model_copy(update={"error": "privacy denied"})
            if not configured(provider):
                result.error = "missing credentials"
            if req.model == "gemini-3.8-flash":
                result.error = "reserved model"
        if provider in ("rules", "mock"):
            if offline is None:
                result.error = "missing fixture"
            else:
                start = time.monotonic()
                validate(result, req, offline())
                result.seconds = time.monotonic() - start
                result.actual = req.model
            return result
        start = time.monotonic()
        if provider == "ollama":
            async with self.local_gate:
                if not self.installed:
                    await self.available(provider)
                if not self.installed:
                    result.error = "local unavailable"
                else:
                    await self._send(req, result)
        elif not result.error:
            await self._send(req, result)
            if retries > 0 and result.error == "downtime":
                await asyncio.sleep(1)
                result = Result(
                    provider=provider, requested=req.model, task=req.task, retries=1
                )
                await self._send(req, result)
        if result.error and local_fallback and provider in KEYS:
            self.ledger.record_fallback(req.model, result.error)
            local = await self.run(req.model_copy(update={"model": LOCAL}))
            local.requested = req.model
            local.fallback = result.error
            result = local
        result.seconds = round(time.monotonic() - start, 4)
        return result

    async def _send(self, req, result):
        suffix, body = payload(req)
        estimate = len(json.dumps(body, ensure_ascii=False).encode()) + req.output
        key, error = self.ledger.reserve(req.model, estimate)
        if error:
            result.error = error
            return
        start = time.monotonic()
        metadata = {}
        try:
            async with asyncio.timeout(req.timeout):
                r = await self.client.post(
                    ROOTS[result.provider] + suffix,
                    headers=headers(result.provider),
                    json=body,
                    timeout=req.timeout,
                    follow_redirects=False,
                )
            metadata = r.headers
            if r.is_success:
                normalize(result, req, r.json())
            else:
                result.error = http_error(r)
        except (TimeoutError, httpx.TimeoutException):
            result.error = "timeout"
        except (httpx.HTTPError, UnicodeError):
            result.error = "transport"
        except (KeyError, ValueError, IndexError, TypeError, AttributeError):
            result.error = "invalid response"
        result.seconds = round(time.monotonic() - start, 4)
        for field in ("input_tokens", "output_tokens"):
            count = getattr(result, field)
            if type(count) is not int or not 0 <= count <= 10000000:
                setattr(result, field, None)
        self.ledger.finish(key, result, metadata)
