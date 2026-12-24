"""Load, validate and index backend/rules/rules.json (read-only; this module never writes it)."""
from __future__ import annotations

import hashlib
import json
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

import jsonschema

from app.config import get_settings

COMBINATORS = ("all", "any", "not")
OPERATORS = ("eq", "ne", "in", "not_in", "gt", "gte", "lt", "lte", "exists")
STATUSES = ("DETECTED", "MISSING", "REVIEW_REQUIRED", "NOT_APPLICABLE", "OCR_UNCERTAIN")
NON_AUTOMATIC_TYPES = ("visual_check", "manual_review")

# check_params keys whose values are regular expressions
_REGEX_LIST_KEYS = ("patterns", "forbidden_patterns", "flag_patterns", "sheet_patterns", "non_si_units_flag")
_REGEX_STR_KEYS = ("pattern", "phone_pattern", "email_pattern")


class RulesValidationError(Exception):
    """rules.json failed schema or semantic validation."""

    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("rules.json is invalid:\n  - " + "\n  - ".join(errors))


@dataclass
class RuleSet:
    raw: dict[str, Any]
    path: Path
    sha256: str
    rules: list[dict[str, Any]] = field(default_factory=list)
    by_id: dict[str, dict[str, Any]] = field(default_factory=dict)
    anchors_by_field: dict[str, list[str]] = field(default_factory=dict)

    @property
    def metadata(self) -> dict[str, Any]:
        return self.raw["metadata"]

    @property
    def rules_version(self) -> str:
        return self.raw["metadata"]["rules_version"]

    @property
    def schema_version(self) -> str:
        return self.raw["metadata"]["schema_version"]

    @property
    def fact_definitions(self) -> dict[str, dict[str, Any]]:
        return self.raw["fact_definitions"]

    @property
    def status_definitions(self) -> dict[str, str]:
        return self.raw["status_definitions"]

    @property
    def exemptions(self) -> list[dict[str, Any]]:
        return self.raw["exemptions"]

    @property
    def chapter_applicability(self) -> list[dict[str, Any]]:
        return self.raw["chapter_applicability"]

    @property
    def reference_tables(self) -> dict[str, Any]:
        return self.raw["reference_tables"]

    def rule(self, rule_id: str) -> dict[str, Any]:
        return self.by_id[rule_id]


def iter_leaves(cond: Any) -> Iterator[dict[str, Any]]:
    """Yield every leaf ({'fact': ..., <op>: ...}) in a condition tree."""
    if not isinstance(cond, dict):
        return
    if "fact" in cond:
        yield cond
        return
    for key in ("all", "any"):
        for child in cond.get(key, []) or []:
            yield from iter_leaves(child)
    if "not" in cond:
        yield from iter_leaves(cond["not"])


def condition_facts(cond: Any) -> list[str]:
    seen: list[str] = []
    for leaf in iter_leaves(cond):
        if leaf["fact"] not in seen:
            seen.append(leaf["fact"])
    return seen


def _load_schema(schema_path: Path) -> dict[str, Any]:
    with schema_path.open(encoding="utf-8") as fh:
        return json.load(fh)


def _schema_errors(data: dict[str, Any], schema: dict[str, Any]) -> list[str]:
    validator = jsonschema.Draft202012Validator(schema)
    errors = []
    for err in sorted(validator.iter_errors(data), key=lambda e: list(e.absolute_path)):
        loc = "/".join(str(p) for p in err.absolute_path) or "<root>"
        errors.append(f"schema: {loc}: {err.message[:300]}")
    return errors


def _check_condition(cond: Any, where: str, facts: dict[str, Any], errors: list[str]) -> None:
    for leaf in iter_leaves(cond):
        name = leaf["fact"]
        if name not in facts:
            errors.append(f"{where}: condition references undefined fact '{name}'")
            continue
        fdef = facts[name]
        op = next(k for k in leaf if k != "fact")
        value = leaf[op]
        if fdef["type"] == "enum" and op in ("eq", "ne", "in", "not_in"):
            allowed = set(fdef["values"])
            values = value if isinstance(value, list) else [value]
            bad = [v for v in values if v not in allowed]
            if bad:
                errors.append(f"{where}: fact '{name}' has no value(s) {bad}")
        if fdef["type"] == "boolean" and op in ("eq", "ne") and not isinstance(value, bool):
            errors.append(f"{where}: boolean fact '{name}' compared with non-boolean {value!r}")
        if op in ("gt", "gte", "lt", "lte") and fdef["type"] != "number":
            errors.append(f"{where}: numeric operator '{op}' on non-number fact '{name}'")


def _check_regexes(params: dict[str, Any], where: str, errors: list[str]) -> None:
    def try_compile(pat: str, key: str) -> None:
        try:
            re.compile(pat, re.IGNORECASE)
        except re.error as exc:
            errors.append(f"{where}: check_params.{key} regex {pat!r} does not compile: {exc}")

    for key in _REGEX_LIST_KEYS:
        for pat in params.get(key, []) or []:
            try_compile(pat, key)
    for key in _REGEX_STR_KEYS:
        if isinstance(params.get(key), str):
            try_compile(params[key], key)
    for fc in params.get("format_checks", []) or []:
        if isinstance(fc, dict) and isinstance(fc.get("pattern"), str):
            try_compile(fc["pattern"], "format_checks.pattern")


def _semantic_errors(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    facts = data["fact_definitions"]

    for name, fdef in facts.items():
        if fdef["type"] == "enum" and "default" in fdef:
            if fdef["default"] != "unknown" and fdef["default"] not in fdef["values"]:
                errors.append(f"fact '{name}': default {fdef['default']!r} not in values")

    ids: list[str] = []
    for item in data["chapter_applicability"]:
        ids.append(item["id"])
        _check_condition(item["not_applicable_when"], item["id"], facts, errors)
    for item in data["exemptions"]:
        ids.append(item["id"])
        _check_condition(item["exempt_when"], item["id"], facts, errors)

    rule_ids = [r["id"] for r in data["rules"]]
    ids.extend(rule_ids)
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        errors.append(f"duplicate ids: {dupes}")

    tables = data["reference_tables"]
    for rule in data["rules"]:
        rid = rule["id"]
        _check_condition(rule["applicable_when"], f"{rid}.applicable_when", facts, errors)
        if rule["exempt_when"] is not None:
            _check_condition(rule["exempt_when"], f"{rid}.exempt_when", facts, errors)
        for i, case in enumerate(rule.get("special_cases", []) or []):
            _check_condition(case["when"], f"{rid}.special_cases[{i}]", facts, errors)

        params = rule["check_params"]
        _check_regexes(params, rid, errors)
        for target in (params.get("overrides") or {}):
            if target not in rule_ids:
                errors.append(f"{rid}: overrides unknown rule '{target}'")
        for rel in params.get("related_rules", []) or []:
            if rel not in rule_ids:
                errors.append(f"{rid}: related_rules references unknown rule '{rel}'")
        if params.get("reference_table") and params["reference_table"] not in tables:
            errors.append(f"{rid}: reference_table '{params['reference_table']}' not in reference_tables")
        for fact_name in params.get("requires_facts", []) or []:
            if fact_name not in facts:
                errors.append(f"{rid}: requires_facts references undefined fact '{fact_name}'")

        emap = rule.get("exempt_reason_map")
        if emap and rule["exempt_when"] is not None:
            referenced = set(condition_facts(rule["exempt_when"]))
            values: set[Any] = set()
            for leaf in iter_leaves(rule["exempt_when"]):
                op = next(k for k in leaf if k != "fact")
                values.update(leaf[op] if isinstance(leaf[op], list) else [leaf[op]])
            for key in emap:
                if key not in referenced and key not in values:
                    errors.append(f"{rid}: exempt_reason_map key '{key}' matches no fact or value in exempt_when")
    return errors


def _index(data: dict[str, Any], path: Path, digest: str) -> RuleSet:
    rs = RuleSet(raw=data, path=path, sha256=digest)
    rs.rules = [r for r in data["rules"] if r["in_force"]]
    rs.by_id = {r["id"]: r for r in rs.rules}
    for rule in rs.rules:
        anchors = rule["check_params"].get("accept_anchors")
        if anchors:
            bucket = rs.anchors_by_field.setdefault(rule["field"], [])
            for a in anchors:
                if a.lower() not in bucket:
                    bucket.append(a.lower())
    return rs


def load_rules(path: Path | None = None, schema_path: Path | None = None) -> RuleSet:
    """Read and validate rules.json. Raises RulesValidationError on any problem."""
    settings = get_settings()
    path = Path(path) if path else settings.resolve(settings.rules_path)
    schema_path = Path(schema_path) if schema_path else settings.resolve(settings.rules_schema_path)

    raw_bytes = path.read_bytes()
    try:
        data = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RulesValidationError([f"cannot parse {path.name}: {exc}"]) from exc

    errors = _schema_errors(data, _load_schema(schema_path))
    if not errors:
        errors = _semantic_errors(data)
    if errors:
        raise RulesValidationError(errors)
    return _index(data, path, hashlib.sha256(raw_bytes).hexdigest())


_lock = threading.Lock()
_current: RuleSet | None = None


def get_ruleset() -> RuleSet:
    global _current
    if _current is None:
        with _lock:
            if _current is None:
                _current = load_rules()
    return _current


def reload_ruleset() -> RuleSet:
    """Re-read rules.json. On failure the previously loaded rules stay active."""
    global _current
    fresh = load_rules()
    with _lock:
        _current = fresh
    return fresh
