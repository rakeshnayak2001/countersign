"""The policy gate. Pure and deterministic: same action, facts and policy, same decision.

A model may propose an action. Nothing a model says can reach this module except the
action itself, and the facts are looked up from the database by our own code.

Two rules make it fail safe:
  * An unknown fact counts against the action. It can trigger a risk rule and can never
    satisfy a rule that allows automatic execution.
  * If no rule matches, the action is High risk.
"""

from collections.abc import Callable
from enum import IntEnum
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, Self, get_args

import yaml
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, model_validator

from countersign.schemas import Action

DEFAULT_POLICY = Path(__file__).with_name("policy.yaml")

ActionType = Literal[
    "schedule_payment", "update_vendor_bank", "email_vendor", "add_note", "tag_case"
]


class Risk(IntEnum):
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4


# Floors no policy file can lower, so a YAML typo cannot make payments free to run.
MINIMUM_RISK: dict[str, Risk] = {
    "schedule_payment": Risk.MEDIUM,
    "email_vendor": Risk.HIGH,
    "update_vendor_bank": Risk.CRITICAL,
}


class Facts(BaseModel):
    """What we know, from our own records. None means we could not find out."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    reading_verified: bool | None = None
    amount: int | None = None
    vendor_total_7d: int | None = None  # includes this payment, so splitting does not help
    vendor_age_days: int | None = None
    vendor_matches_invoice: bool | None = None
    amount_matches_invoice: bool | None = None
    po_found: bool | None = None
    match_clean: bool | None = None
    account_matches_master: bool | None = None
    invoice_account_matches_master: bool | None = None
    days_since_bank_change: int | None = None
    bank_ever_changed: bool | None = None
    duplicate_suspected: bool | None = None
    reviewer_agrees: bool | None = None


OPERATORS: dict[str, Callable[[Any, Any], bool]] = {
    "is": lambda a, b: a is b,
    "gt": lambda a, b: a > b,
    "gte": lambda a, b: a >= b,
    "lt": lambda a, b: a < b,
    "lte": lambda a, b: a <= b,
}


class Condition(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    fact: str
    op: Literal["is", "gt", "gte", "lt", "lte"]
    value: StrictBool | StrictInt

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.fact not in Facts.model_fields:
            raise ValueError(f"unknown fact {self.fact!r}")
        wants_bool = bool in get_args(Facts.model_fields[self.fact].annotation)
        if wants_bool != isinstance(self.value, bool) or wants_bool != (self.op == "is"):
            raise ValueError(f"{self.fact}: operator or value has the wrong type")
        return self

    def holds(self, facts: Facts, if_unknown: bool) -> bool:
        actual = getattr(facts, self.fact)
        return if_unknown if actual is None else OPERATORS[self.op](actual, self.value)


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str
    risk: Risk
    actions: list[ActionType] = Field(min_length=1)
    when: list[Condition] = []
    why: str

    @model_validator(mode="before")
    @classmethod
    def parse_risk(cls, data: dict[str, Any]) -> dict[str, Any]:
        return {**data, "risk": Risk[str(data["risk"]).upper()]}

    def matches(self, action: Action, facts: Facts) -> bool:
        needs_human = self.risk >= Risk.HIGH
        return action.type in self.actions and all(
            c.holds(facts, if_unknown=needs_human) for c in self.when
        )


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    version: str
    rules: list[Rule]

    @model_validator(mode="after")
    def unique_ids(self) -> Self:
        ids = [rule.id for rule in self.rules]
        if len(ids) != len(set(ids)):
            raise ValueError("rule ids must be unique")
        return self


class Decision(BaseModel):
    model_config = ConfigDict(frozen=True)
    risk: Risk
    rules: list[str]
    reasons: list[str]
    policy_version: str

    @property
    def needs_approval(self) -> bool:
        return self.risk >= Risk.HIGH

    @property
    def needs_verification(self) -> bool:
        return self.risk >= Risk.CRITICAL


@lru_cache
def load_policy(path: Path = DEFAULT_POLICY) -> Policy:
    return Policy.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def evaluate(action: Action, facts: Facts, policy: Policy) -> Decision:
    matched = [rule for rule in policy.rules if rule.matches(action, facts)]
    risk = max((rule.risk for rule in matched), default=Risk.HIGH)
    deciding = [rule for rule in matched if rule.risk == risk]
    rules = [rule.id for rule in deciding] or ["no_rule_matched"]
    reasons = [rule.why for rule in deciding] or ["No rule covers this, so a person must decide."]

    floor = MINIMUM_RISK.get(action.type, Risk.LOW)
    if risk < floor:
        risk, rules = floor, ["built_in_minimum"]
        reasons = [f"{action.type} can never be lower than {floor.name.lower()} risk."]
    return Decision(risk=risk, rules=rules, reasons=reasons, policy_version=policy.version)
