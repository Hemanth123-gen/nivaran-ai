"""Model gateway: one place that talks to LLM providers (PRD NFR-SC-7, 10.4).

- `LLM_PROVIDER=auto` tries every provider that has a key, in the order below; `rules` forces offline mode.
- Each call has a hard timeout (default 6 s). Any error or timeout moves to the next provider; the caller falls back to
  the rule-based method when all fail, so a model outage never blocks a citizen.
- Prompts put the citizen's text inside <complaint> tags and say it is data, not instructions (prompt-injection
  hygiene). Outputs are JSON and are validated by the caller against allowed values.

STATUS: the HTTP adapters follow each provider's documented REST API but are UNTESTED until the team adds keys.
Model names are set in .env; check them against the provider's current model list when keys arrive.
"""

import json
import logging
import time
from dataclasses import dataclass

import httpx

from ..config import settings

log = logging.getLogger("nivaran.ai")


class ProviderError(Exception):
    pass


@dataclass
class Completion:
    data: dict
    provider: str
    model: str
    ms: float


def _parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):]
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        raise ProviderError("no JSON object in model output")
    return json.loads(text[start:end + 1])


def _gemini(system: str, user: str, timeout: float) -> tuple[dict, str]:
    model = settings.gemini_model
    r = httpx.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        headers={"x-goog-api-key": settings.gemini_api_key},  # key in a header, never in the URL
        json={
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1, "maxOutputTokens": 600},
        },
        timeout=timeout,
    )
    r.raise_for_status()
    parts = r.json()["candidates"][0]["content"]["parts"]
    return _parse_json("".join(p.get("text", "") for p in parts)), model


def _anthropic(system: str, user: str, timeout: float) -> tuple[dict, str]:
    model = settings.anthropic_model
    r = httpx.post(
        "https://api.anthropic.com/v1/messages",
        headers={"x-api-key": settings.anthropic_api_key, "anthropic-version": "2023-06-01"},
        json={"model": model, "max_tokens": 600, "temperature": 0.1, "system": system,
              "messages": [{"role": "user", "content": user + "\n\nAnswer with one JSON object only."}]},
        timeout=timeout,
    )
    r.raise_for_status()
    return _parse_json("".join(b.get("text", "") for b in r.json()["content"])), model


def _openai_compatible(base_url: str, key_header: dict, model: str, system: str, user: str, timeout: float) -> tuple[dict, str]:
    r = httpx.post(
        f"{base_url.rstrip('/')}/chat/completions",
        headers=key_header,
        json={"model": model, "temperature": 0.1, "max_tokens": 600, "response_format": {"type": "json_object"},
              "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
        timeout=timeout,
    )
    r.raise_for_status()
    return _parse_json(r.json()["choices"][0]["message"]["content"]), model


def _openai(system: str, user: str, timeout: float) -> tuple[dict, str]:
    return _openai_compatible(settings.openai_base_url, {"Authorization": f"Bearer {settings.openai_api_key}"},
                              settings.openai_model, system, user, timeout)


def _sarvam(system: str, user: str, timeout: float) -> tuple[dict, str]:
    return _openai_compatible("https://api.sarvam.ai/v1", {"api-subscription-key": settings.sarvam_api_key},
                              settings.sarvam_model, system, user, timeout)


PROVIDERS = {
    "gemini": (_gemini, lambda: bool(settings.gemini_api_key)),
    "anthropic": (_anthropic, lambda: bool(settings.anthropic_api_key)),
    "openai": (_openai, lambda: bool(settings.openai_api_key)),
    "sarvam": (_sarvam, lambda: bool(settings.sarvam_api_key)),
}


def configured() -> list[str]:
    if settings.llm_provider == "rules":
        return []
    if settings.llm_provider != "auto":
        name = settings.llm_provider
        return [name] if name in PROVIDERS and PROVIDERS[name][1]() else []
    return [name for name, (_, has_key) in PROVIDERS.items() if has_key()]


def complete_json(system: str, user: str, timeout: float | None = None) -> Completion:
    """Ask the first working provider for a JSON object. Raises ProviderError if none is configured or all fail."""
    errors = []
    for name in configured():
        fn = PROVIDERS[name][0]
        started = time.perf_counter()
        try:
            data, model = fn(system, user, timeout or settings.llm_timeout_s)
            return Completion(data, name, model, round((time.perf_counter() - started) * 1000, 1))
        except Exception as exc:  # timeout, HTTP error, bad JSON: try the next provider
            log.warning("provider %s failed: %s", name, type(exc).__name__)
            errors.append(f"{name}: {type(exc).__name__}")
    raise ProviderError("; ".join(errors) or "no provider configured")
