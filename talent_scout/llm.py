"""Model construction plus a reliable structured-output helper.

structured_call():
  1. asks the model for a Pydantic object (with_structured_output),
  2. runs an optional semantic validator and, on failure, re-prompts with the error,
  3. retries on malformed output / transient errors,
  4. falls back to a second model before giving up.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, Type, TypeVar

from langchain_core.messages import BaseMessage, HumanMessage
from pydantic import BaseModel, ValidationError

from .config import Settings, get_settings

T = TypeVar("T", bound=BaseModel)


class StructuredOutputError(RuntimeError):
    """Raised when a structured call cannot be completed. `rate_limited` means the provider's quota was the cause."""

    def __init__(self, message: str, rate_limited: bool = False):
        super().__init__(message)
        self.rate_limited = rate_limited


MAX_RATE_LIMIT_WAIT = 65      # seconds: free tiers reset their per-minute window within about a minute
RATE_LIMIT_RETRIES = 3        # waits per model before giving up on it


def is_rate_limit(e: Exception) -> bool:
    text = f"{type(e).__name__} {e}".lower()
    return "ratelimit" in text or "resource_exhausted" in text or "quota" in text or "429" in text


def retry_delay(e: Exception, default: float) -> float:
    """Seconds the provider asked us to wait ('Please retry in 23.5s' / retryDelay: '23s'), else `default`."""
    m = re.search(r"retry in ([\d.]+)\s*s", str(e), re.I) or re.search(r"retryDelay['\"]?:\s*['\"]?([\d.]+)s", str(e))
    return min(float(m.group(1)) + 1, MAX_RATE_LIMIT_WAIT) if m else min(default, MAX_RATE_LIMIT_WAIT)


def build_chat_model(provider: str, model: str, temperature: float = 0.0):
    provider = provider.lower()
    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(model=model, temperature=temperature, max_tokens=4096, timeout=120, max_retries=2)
    if provider == "openai":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model=model, temperature=temperature, timeout=120, max_retries=2)
    if provider == "google":
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(model=model, temperature=temperature, max_retries=2)
    raise ValueError(f"Unknown LLM_PROVIDER '{provider}' (use anthropic | openai | google)")


@dataclass
class Models:
    """Primary model + optional fallback. Tests / mock mode inject their own."""

    primary: Any
    fallback: Any = None
    log: list[str] = field(default_factory=list)

    @classmethod
    def from_settings(cls, s: Optional[Settings] = None) -> "Models":
        s = s or get_settings()
        primary = build_chat_model(s.provider, s.model)
        fallback = None
        if s.fallback_model and (s.fallback_provider, s.fallback_model) != (s.provider, s.model):
            fallback = build_chat_model(s.fallback_provider, s.fallback_model)
        return cls(primary=primary, fallback=fallback)

    def chain(self) -> list[Any]:
        return [m for m in (self.primary, self.fallback) if m is not None]


def structured_call(models: Models, schema: Type[T], messages: list[BaseMessage], *,
                    validator: Optional[Callable[[T], Optional[str]]] = None,
                    attempts_per_model: int = 2, sleep=None) -> T:
    """Return a validated `schema` instance or raise StructuredOutputError.

    Quota / rate-limit errors (HTTP 429) are handled separately from bad output: the call waits for the
    delay the provider asks for and retries (they do not use up the normal attempts), and if the model stays
    rate-limited the next model in the chain is tried.
    """
    sleep = sleep or time.sleep   # resolved at call time so tests can patch it
    errors: list[str] = []
    rate_limited = False
    chain = models.chain()
    for mi, model in enumerate(chain):
        msgs = list(messages)
        attempt = waits = 0
        while attempt < attempts_per_model:
            try:
                out = model.with_structured_output(schema).invoke(msgs)
                if isinstance(out, dict):
                    out = schema.model_validate(out)
                if out is None:
                    raise ValueError("model returned no structured output")
                if validator:
                    problem = validator(out)
                    if problem:
                        errors.append(f"model{mi}/try{attempt}: {problem}")
                        msgs = list(messages) + [HumanMessage(
                            content=f"Your previous answer was rejected: {problem}\nFix it and answer again.")]
                        attempt += 1
                        continue
                if mi or attempt or waits:
                    models.log.append(f"{schema.__name__}: recovered on model {mi}, attempt {attempt + 1}"
                                      f"{f' after {waits} rate-limit wait(s)' if waits else ''}")
                return out
            except (ValidationError, ValueError, TypeError) as e:
                errors.append(f"model{mi}/try{attempt}: {type(e).__name__}: {str(e)[:200]}")
                msgs = list(messages) + [HumanMessage(
                    content=f"Your previous answer was malformed ({type(e).__name__}). "
                            f"Return exactly the requested schema.")]
                attempt += 1
            except Exception as e:  # network / rate limit / provider errors
                if is_rate_limit(e):
                    rate_limited = True
                    waits += 1
                    errors.append(f"model{mi}: rate limited (quota exceeded), wait {waits}")
                    if waits > RATE_LIMIT_RETRIES or (waits >= 2 and mi < len(chain) - 1):
                        break  # this model is out of quota: move on to the fallback model, if any
                    sleep(retry_delay(e, 15 * waits))
                    continue  # waiting for quota does not use up a normal attempt
                errors.append(f"model{mi}/try{attempt}: {type(e).__name__}: {str(e)[:200]}")
                sleep(min(2 ** attempt, 8))
                attempt += 1
    msg = f"{schema.__name__} failed: {'; '.join(errors[-3:])}"
    models.log.append(f"{schema.__name__}: FAILED ({'; '.join(errors[-3:])})")
    raise StructuredOutputError(msg, rate_limited=rate_limited and not any("model" in x and "try" in x for x in errors))
