"""Tri-state (Kleene) evaluation of the rules.json condition DSL.

evaluate() returns a Tri: value is True, False or None (unknown). `unknown_facts` lists the facts
whose unknown value made the result undetermined; it is empty whenever the result is known, so a
known outcome never asks the user to "confirm" a fact it did not depend on.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from app.schemas import UNKNOWN


class ConditionError(ValueError):
    pass


@dataclass(frozen=True)
class Tri:
    value: Optional[bool]
    unknown_facts: tuple[str, ...] = field(default=())

    @property
    def is_true(self) -> bool:
        return self.value is True

    @property
    def is_false(self) -> bool:
        return self.value is False

    @property
    def is_unknown(self) -> bool:
        return self.value is None


TRUE = Tri(True)
FALSE = Tri(False)


def is_unknown_value(value: Any) -> bool:
    return value is None or value == UNKNOWN


def _merge(tris: list[Tri]) -> tuple[str, ...]:
    out: list[str] = []
    for t in tris:
        for f in t.unknown_facts:
            if f not in out:
                out.append(f)
    return tuple(out)


def _compare(op: str, actual: Any, expected: Any) -> bool:
    if op == "eq":
        return actual == expected
    if op == "ne":
        return actual != expected
    if op == "in":
        return actual in expected
    if op == "not_in":
        return actual not in expected
    if op in ("gt", "gte", "lt", "lte"):
        if isinstance(actual, bool) or not isinstance(actual, (int, float)):
            raise ConditionError(f"numeric operator '{op}' applied to non-number {actual!r}")
        return {
            "gt": actual > expected,
            "gte": actual >= expected,
            "lt": actual < expected,
            "lte": actual <= expected,
        }[op]
    raise ConditionError(f"unknown operator '{op}'")


def _leaf(cond: dict[str, Any], facts: dict[str, Any]) -> Tri:
    ops = [k for k in cond if k != "fact"]
    if len(ops) != 1:
        raise ConditionError(f"leaf must have exactly one operator: {cond}")
    op = ops[0]
    name = cond["fact"]
    value = facts.get(name, UNKNOWN)
    if op == "exists":
        return Tri((not is_unknown_value(value)) == bool(cond[op]))
    if is_unknown_value(value):
        return Tri(None, (name,))
    return Tri(_compare(op, value, cond[op]))


def evaluate(cond: Optional[dict[str, Any]], facts: dict[str, Any], *, default: bool = True) -> Tri:
    """Evaluate a condition. A None condition evaluates to `default`."""
    if cond is None:
        return Tri(default)
    if not isinstance(cond, dict):
        raise ConditionError(f"condition must be an object, got {type(cond).__name__}")
    if "fact" in cond:
        return _leaf(cond, facts)
    if "all" in cond:
        parts = [evaluate(c, facts) for c in cond["all"]]
        if any(p.is_false for p in parts):
            return FALSE
        unknown = [p for p in parts if p.is_unknown]
        return Tri(None, _merge(unknown)) if unknown else TRUE
    if "any" in cond:
        parts = [evaluate(c, facts) for c in cond["any"]]
        if any(p.is_true for p in parts):
            return TRUE
        unknown = [p for p in parts if p.is_unknown]
        return Tri(None, _merge(unknown)) if unknown else FALSE
    if "not" in cond:
        inner = evaluate(cond["not"], facts)
        return inner if inner.is_unknown else Tri(not inner.value)
    raise ConditionError(f"unrecognised condition: {cond}")


def describe(cond: Optional[dict[str, Any]]) -> str:
    """Human-readable form, e.g. "package_type = retail AND is_imported = true"."""
    if cond is None:
        return "always"
    if "fact" in cond:
        op = next(k for k in cond if k != "fact")
        sym = {"eq": "=", "ne": "!=", "in": "in", "not_in": "not in", "gt": ">", "gte": ">=", "lt": "<",
               "lte": "<=", "exists": "exists"}[op]
        val = cond[op]
        if isinstance(val, bool):
            val = str(val).lower()
        return f"{cond['fact']} {sym} {val}"
    if "all" in cond:
        return "(" + " AND ".join(describe(c) for c in cond["all"]) + ")"
    if "any" in cond:
        return "(" + " OR ".join(describe(c) for c in cond["any"]) + ")"
    return "NOT " + describe(cond["not"])
