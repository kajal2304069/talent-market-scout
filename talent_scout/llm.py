"""Model construction plus a reliable structured-output helper.

structured_call():
  1. asks the model for a Pydantic object (with_structured_output),
  2. runs an optional semantic validator and, on failure, re-prompts with the error,
  3. retries on malformed output / transient errors,
  4. falls back to a second model before giving up.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, Type, TypeVar

from langchain_core.messages import BaseMessage, HumanMessage
from pydantic import BaseModel, ValidationError

from .config import Settings, get_settings

T = TypeVar("T", bound=BaseModel)


class StructuredOutputError(RuntimeError):
    pass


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
                    attempts_per_model: int = 2, sleep=time.sleep) -> T:
    """Return a validated `schema` instance or raise StructuredOutputError."""
    errors: list[str] = []
    for mi, model in enumerate(models.chain()):
        msgs = list(messages)
        for attempt in range(attempts_per_model):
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
                        continue
                if mi or attempt:
                    models.log.append(f"{schema.__name__}: recovered on model {mi}, attempt {attempt + 1}")
                return out
            except (ValidationError, ValueError, TypeError) as e:
                errors.append(f"model{mi}/try{attempt}: {type(e).__name__}: {str(e)[:200]}")
                msgs = list(messages) + [HumanMessage(
                    content=f"Your previous answer was malformed ({type(e).__name__}). "
                            f"Return exactly the requested schema.")]
            except Exception as e:  # network / rate limit / provider errors
                errors.append(f"model{mi}/try{attempt}: {type(e).__name__}: {str(e)[:200]}")
                sleep(min(2 ** attempt, 8))
    models.log.append(f"{schema.__name__}: FAILED ({'; '.join(errors[-3:])})")
    raise StructuredOutputError(f"{schema.__name__} failed: {'; '.join(errors[-3:])}")
