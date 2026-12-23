"""One small interface to any model, so agents never depend on a provider."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel, ValidationError

from countersign.config import settings


class ModelUnavailable(Exception):
    """The provider failed or is not set up. Trying again later may work."""


class BadReply(Exception):
    """The model answered, but not in the shape that was asked for. It still cost something."""

    def __init__(
        self, message: str, input_tokens: int = 0, output_tokens: int = 0, seconds: float = 0
    ) -> None:
        super().__init__(message)
        self.input_tokens, self.output_tokens = input_tokens, output_tokens
        self.seconds = seconds


@dataclass(frozen=True)
class Reply[T: BaseModel]:
    value: T
    model: str
    input_tokens: int
    output_tokens: int
    seconds: float

    @property
    def cost_usd(self) -> float:
        paid = self.input_tokens * settings.price_input + self.output_tokens * settings.price_output
        return paid / 1_000_000


class Model(Protocol):
    def ask[T: BaseModel](
        self, instructions: str, shape: type[T], *, text: str, document: bytes | None = None
    ) -> Reply[T]:
        """Answer in the given shape, reading the PDF if there is one."""
        ...


class GeminiModel:
    def __init__(self, api_key: str, name: str) -> None:
        from google import genai
        from google.genai import types

        retry = types.HttpRetryOptions(attempts=4, initial_delay=2, max_delay=30)
        options = types.HttpOptions(timeout=60_000, retry_options=retry)
        self._client = genai.Client(api_key=api_key, http_options=options)
        self._name = name

    def ask[T: BaseModel](
        self, instructions: str, shape: type[T], *, text: str, document: bytes | None = None
    ) -> Reply[T]:
        import httpx2
        from google.genai import errors, types

        parts = [types.Part.from_text(text=text)]
        if document is not None:
            parts.insert(0, types.Part.from_bytes(data=document, mime_type="application/pdf"))
        started = time.perf_counter()
        try:
            response = self._client.models.generate_content(
                model=self._name,
                contents=types.Content(role="user", parts=parts),
                config=types.GenerateContentConfig(
                    system_instruction=instructions,
                    response_mime_type="application/json",
                    response_json_schema=shape.model_json_schema(),
                ),
            )
        except (errors.APIError, httpx2.HTTPError) as error:
            # Only the type and status: provider messages can repeat parts of the request.
            status = getattr(error, "code", "")
            raise ModelUnavailable(f"{type(error).__name__} {status}".strip()) from error
        usage = response.usage_metadata
        spent = {
            "input_tokens": (usage.prompt_token_count or 0) if usage else 0,
            "output_tokens": (
                (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
                if usage
                else 0
            ),
        }
        seconds = time.perf_counter() - started
        try:
            value = shape.model_validate_json(response.text or "")
        except ValidationError as error:
            message = f"{error.error_count()} fields were wrong or missing"
            raise BadReply(message, **spent, seconds=seconds) from error
        return Reply(value=value, model=self._name, **spent, seconds=seconds)


@dataclass(frozen=True)
class Request:
    instructions: str
    shape: type[BaseModel]
    text: str
    document: bytes | None


class FakeModel:
    """Answers from a function you give it. For tests, with no key and no network."""

    def __init__(self, answer: Callable[[Request], BaseModel]) -> None:
        self._answer = answer
        self.calls = 0

    def ask[T: BaseModel](
        self, instructions: str, shape: type[T], *, text: str, document: bytes | None = None
    ) -> Reply[T]:
        self.calls += 1
        value = shape.model_validate(
            self._answer(Request(instructions, shape, text, document)).model_dump()
        )
        return Reply(value=value, model="fake", input_tokens=0, output_tokens=0, seconds=0.0)


def default_model() -> Model:
    if settings.gemini_api_key is None or not settings.gemini_api_key.get_secret_value():
        raise ModelUnavailable("Set COUNTERSIGN_GEMINI_API_KEY to use a real model.")
    return GeminiModel(settings.gemini_api_key.get_secret_value(), settings.gemini_model)
