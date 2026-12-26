import logging
import math
from time import monotonic

import httpx

from . import config

logger = logging.getLogger(__name__)
_readiness = None


class OllamaError(RuntimeError):
    """Lỗi tại ranh giới HTTP hoặc hợp đồng phản hồi của Ollama."""


def _request(path, validate, *, body=None):
    started = monotonic()
    url = f"{config.OLLAMA_URL.rstrip('/')}{path}"
    try:
        if body is None:
            response = httpx.get(url, timeout=config.OLLAMA_CONNECT_TIMEOUT)
        else:
            timeout = httpx.Timeout(config.OLLAMA_READ_TIMEOUT, connect=config.OLLAMA_CONNECT_TIMEOUT)
            response = httpx.post(url, json=body, timeout=timeout)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise OllamaError("invalid_response")
        result = validate(payload)
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, RecursionError, OllamaError) as exc:
        if isinstance(exc, httpx.HTTPStatusError):
            reason = f"http_{exc.response.status_code}"
        elif isinstance(exc, (ValueError, RecursionError)):
            reason = "invalid_json"
        elif isinstance(exc, OllamaError):
            reason = str(exc)
        else:
            reason = type(exc).__name__
        logger.warning("Ollama path=%s latency_ms=%.1f error=%s",
                       path, (monotonic() - started) * 1000, reason)
        raise OllamaError(reason) from exc
    logger.info("Ollama path=%s latency_ms=%.1f", path, (monotonic() - started) * 1000)
    return result


def _check_model(payload, model):
    models = payload.get("models")
    if not isinstance(models, list) or any(
        not isinstance(item, dict) or not isinstance(item.get("name"), str)
        for item in models
    ):
        raise OllamaError("invalid_response")
    tag = model if ":" in model.rsplit("/", 1)[-1] else f"{model}:latest"
    if not any(item["name"] in (model, tag) for item in models):
        raise OllamaError("model_not_loaded")


def co_ollama() -> bool:
    global _readiness
    if config.LLM_MODE == "offline":
        return False
    key = (config.OLLAMA_URL, config.MO_HINH_SINH)
    cached = _readiness
    if cached and cached[0] == key and monotonic() < cached[1]:
        error = cached[2]
    else:
        error = None
        try:
            _request("/api/tags", lambda payload: _check_model(payload, key[1]))
        except OllamaError as exc:
            error = str(exc)
        _readiness = (key, monotonic() + (2 if error else 30), error)
    if error and config.LLM_MODE == "ollama":
        raise OllamaError(error)
    return error is None


def _chat_response(payload):
    message = payload.get("message")
    if not isinstance(message, dict):
        raise OllamaError("invalid_response")
    calls = message.get("tool_calls")
    if ((calls is not None and not isinstance(calls, list))
            or (not isinstance(message.get("content"), str) and not calls)):
        raise OllamaError("invalid_response")
    return payload


def chat(messages: list, tools: list | None = None, *, schema: dict | None = None) -> dict:
    global _readiness
    body = {"model": config.MO_HINH_SINH, "messages": messages, "stream": False,
            "options": {"temperature": 0}}
    # Dành ngân sách token cho JSON và lệnh gọi công cụ, không cho phần suy luận.
    if config.MO_HINH_SINH.startswith("qwen3.5:"):
        body["think"] = False
    if tools:
        body["tools"] = tools
    else:
        body["format"] = schema or "json"
    if tools or schema:
        body["options"]["num_predict"] = 192
    try:
        return _request("/api/chat", _chat_response, body=body)
    except OllamaError:
        _readiness = None
        raise


def embed(texts: list[str]) -> list[list[float]]:
    def embeddings(payload):
        vectors = payload.get("embeddings")
        if (not isinstance(vectors, list) or len(vectors) != len(texts)
                or any(not isinstance(vector, list) or not vector or any(
                    type(value) not in (int, float)
                    or (isinstance(value, float) and not math.isfinite(value))
                    for value in vector
                ) for vector in vectors)
                or len({len(vector) for vector in vectors}) > 1):
            raise OllamaError("invalid_response")
        return vectors

    return _request("/api/embed", embeddings, body={"model": config.MO_HINH_NHUNG, "input": texts})
