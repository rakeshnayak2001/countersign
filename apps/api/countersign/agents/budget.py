"""Counts what a case has spent and stops it at a limit.

The check is made before each call, so a case can go over by at most one call.
"""

from typing import TypedDict

from pydantic import BaseModel

from countersign.config import settings
from countersign.llm import BadReply, Model, Reply


class Usage(TypedDict):
    calls: int
    tokens: int
    cost_usd: float
    seconds: float


NOTHING_YET: Usage = {"calls": 0, "tokens": 0, "cost_usd": 0.0, "seconds": 0.0}


class LimitReached(Exception):
    pass


class Meter:
    """Wraps a model. Agents only ever get the wrapped one, so none can avoid the limits."""

    def __init__(self, model: Model, usage: Usage) -> None:
        self._model = model
        self.usage: Usage = {**usage}

    def _check(self) -> None:
        limits = [
            ("model calls", self.usage["calls"], settings.max_calls),
            ("tokens", self.usage["tokens"], settings.max_tokens),
            ("cost", self.usage["cost_usd"], settings.max_cost_usd),
            ("model time", self.usage["seconds"], settings.max_model_seconds),
        ]
        for name, used, limit in limits:
            if used >= limit:
                raise LimitReached(f"The limit for {name} was reached.")

    def ask[T: BaseModel](
        self, instructions: str, shape: type[T], *, text: str, document: bytes | None = None
    ) -> Reply[T]:
        self._check()
        self.usage["calls"] += 1
        try:
            reply = self._model.ask(instructions, shape, text=text, document=document)
        except BadReply as bad:
            self._add(bad.input_tokens, bad.output_tokens, bad.seconds)
            raise
        self._add(reply.input_tokens, reply.output_tokens, reply.seconds)
        return reply

    def include(self, other: Usage) -> None:
        self.usage["calls"] += other["calls"]
        self.usage["tokens"] += other["tokens"]
        self.usage["cost_usd"] += other["cost_usd"]
        self.usage["seconds"] += other["seconds"]

    def _add(self, input_tokens: int, output_tokens: int, seconds: float) -> None:
        self.usage["tokens"] += input_tokens + output_tokens
        self.usage["cost_usd"] += (
            input_tokens * settings.price_input + output_tokens * settings.price_output
        ) / 1_000_000
        self.usage["seconds"] += seconds


def as_data(value: str) -> str:
    """Marks text that may come from outside, so instructions can refer to it as data."""
    return f"<data>\n{value.replace('</data>', '')}\n</data>"
