import json
import re
from typing import Any

import httpx

from app.config import get_settings


class OllamaError(Exception):
    pass


def _strip_think_tags(text: str) -> str:
    """Remove QwQ/DeepSeek reasoning blocks from model output."""
    tag_open = "<" + "think" + ">"
    tag_close = "<" + "/" + "think" + ">"
    pattern = re.escape(tag_open) + r"[\s\S]*?" + re.escape(tag_close)
    return re.sub(pattern, "", text, flags=re.IGNORECASE).strip()


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = _strip_think_tags(text)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence:
        return json.loads(fence.group(1))

    brace = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if brace:
        return json.loads(brace.group(0))

    raise OllamaError(f"Could not parse JSON from model output: {cleaned[:500]}")


async def ollama_generate(
    prompt: str,
    *,
    model: str | None = None,
    system: str | None = None,
    json_mode: bool = False,
    timeout: float | None = None,
    num_predict: int = 2048,
) -> str:
    settings = get_settings()
    model = model or settings.ollama_model_qa
    timeout = timeout if timeout is not None else float(settings.ollama_timeout_seconds)
    url = f"{settings.ollama_base_url.rstrip('/')}/api/generate"

    payload: dict[str, Any] = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "keep_alive": "30m",
        "options": {"num_predict": num_predict},
    }
    if system:
        payload["system"] = system
    if json_mode:
        payload["format"] = "json"

    httpx_timeout = httpx.Timeout(connect=30.0, read=timeout, write=30.0, pool=30.0)
    async with httpx.AsyncClient(timeout=httpx_timeout) as client:
        try:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            detail = (exc.response.text or "")[:400]
            raise OllamaError(
                f"Ollama HTTP {exc.response.status_code} for model '{model}': {detail}"
            ) from exc
        except httpx.HTTPError as exc:
            raise OllamaError(f"Ollama request failed: {exc}") from exc

    data = resp.json()
    return (data.get("response") or "").strip()


async def ollama_generate_with_fallback(
    prompt: str,
    *,
    model: str | None = None,
    fallback_model: str | None = None,
    system: str | None = None,
    json_mode: bool = False,
    num_predict: int = 2048,
) -> tuple[str, str]:
    """Try primary model, then fallback if DGX returns an error (e.g. GPU OOM on large models)."""
    settings = get_settings()
    primary = model or settings.ollama_model_qa
    fallback = fallback_model or settings.ollama_model_fallback
    models_to_try = [primary]
    if fallback and fallback not in models_to_try:
        models_to_try.append(fallback)

    last_error: OllamaError | None = None
    for current in models_to_try:
        try:
            text = await ollama_generate(
                prompt,
                model=current,
                system=system,
                json_mode=json_mode,
                num_predict=num_predict,
            )
            return text, current
        except OllamaError as exc:
            last_error = exc

    raise last_error or OllamaError("All Ollama models failed")


async def ollama_generate_json(
    prompt: str,
    *,
    model: str | None = None,
    system: str | None = None,
    num_predict: int = 1024,
) -> dict[str, Any]:
    raw = await ollama_generate(
        prompt, model=model, system=system, json_mode=True, num_predict=num_predict
    )
    return _extract_json(raw)


async def ollama_generate_json_with_fallback(
    prompt: str,
    *,
    model: str | None = None,
    fallback_model: str | None = None,
    system: str | None = None,
    num_predict: int = 512,
) -> tuple[dict[str, Any], str]:
    settings = get_settings()
    primary = model or settings.ollama_model_extract
    fallback = fallback_model or settings.ollama_model_fallback
    models = [primary]
    if fallback and fallback not in models:
        models.append(fallback)

    last_error: OllamaError | None = None
    for current in models:
        try:
            data = await ollama_generate_json(
                prompt, model=current, system=system, num_predict=num_predict
            )
            return data, current
        except OllamaError as exc:
            last_error = exc

    raise last_error or OllamaError("All Ollama models failed for JSON extraction")


async def check_ollama_health() -> dict[str, Any]:
    settings = get_settings()
    url = f"{settings.ollama_base_url.rstrip('/')}/api/tags"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            models = [m.get("name") for m in resp.json().get("models", [])]
            return {"ok": True, "url": settings.ollama_base_url, "models": models}
    except Exception as exc:
        return {"ok": False, "url": settings.ollama_base_url, "error": str(exc)}
