"""Offline analysis and hypothesis generation for single-expression FastExpr."""

import ast
import math
from collections import Counter
from dataclasses import dataclass
from typing import Mapping

from brain_simulation_engine import BrainExpressionValidator, BrainValidationError


_BINARY = {
    ast.Add: "add", ast.Sub: "subtract", ast.Mult: "multiply", ast.Div: "divide",
    ast.Pow: "power", ast.Mod: "mod",
}
_UNARY = {ast.USub: "negate", ast.UAdd: "unary_plus"}


@dataclass(frozen=True)
class ResearchProfile:
    """An account-scoped snapshot for one category and settings combination."""

    version: str
    category: str
    source: str
    operators: frozenset[str]
    field_datasets: Mapping[str, str]
    settings: Mapping[str, object]
    required_checks: frozenset[str] = frozenset()
    operator_arities: Mapping[str, int] | None = None
    eligibility_verified: bool = False
    max_operator_occurrences: int | None = None
    max_unique_operators: int | None = None
    max_unique_fields: int | None = None
    max_unique_datasets: int | None = None
    min_instrument_coverage: int | None = None


def analyze_expression(expression: str, profile: ResearchProfile) -> dict:
    """Parse a bounded expression without executing it or inferring coverage."""
    if len(expression) > 4096 or "#" in expression:
        raise BrainValidationError("Unsupported FastExpr input.")
    try:
        root = ast.parse(expression.strip(), mode="eval").body
    except (SyntaxError, ValueError, RecursionError) as exc:
        raise BrainValidationError("Invalid FastExpr expression.") from exc

    operators = Counter()
    fields = set()

    def visit(node):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            names = [keyword.arg for keyword in node.keywords]
            if None in names or len(names) != len(set(names)):
                raise BrainValidationError("Unsupported or duplicate FastExpr keyword.")
            operator = node.func.id
            arity = (profile.operator_arities or {}).get(operator)
            if arity is not None and len(node.args) + len(node.keywords) != arity:
                raise BrainValidationError(f"Invalid argument count for {operator}.")
            children = [visit(arg) for arg in node.args]
            keywords = sorted((kw.arg, visit(kw.value)) for kw in node.keywords)
        elif isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            operator = _BINARY[type(node.op)]
            children = [visit(node.left), visit(node.right)]
            keywords = []
        elif isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
            operator = _UNARY[type(node.op)]
            children = [visit(node.operand)]
            keywords = []
        elif isinstance(node, ast.Name) and node.id in profile.field_datasets:
            fields.add(node.id)
            return ("field", node.id)
        elif isinstance(node, ast.Name) and node.id in {"true", "false"}:
            return ("boolean", node.id)
        elif isinstance(node, ast.Constant) and type(node.value) in (int, float):
            try:
                if math.isfinite(node.value):
                    return ("number", node.value)
            except OverflowError:
                pass
            raise BrainValidationError("FastExpr number is outside the supported range.")
        else:
            raise BrainValidationError("Unsupported syntax or field outside the profile.")

        if operator not in profile.operators:
            raise BrainValidationError(f"Operator outside the profile: {operator}.")
        operators[operator] += 1
        return ("operator", operator, tuple(children), tuple(keywords))

    try:
        structure = visit(root)
    except RecursionError as exc:
        raise BrainValidationError("FastExpr nesting exceeds the analyzer limit.") from exc
    datasets = sorted({profile.field_datasets[field] for field in fields if profile.field_datasets[field]})
    dataset_provenance_complete = all(profile.field_datasets[field] for field in fields)
    return {
        "structure": structure,
        "operator_occurrences": sum(operators.values()),
        "unique_operators": sorted(operators),
        "unique_fields": sorted(fields),
        "unique_datasets": datasets,
        "dataset_provenance_complete": dataset_provenance_complete,
        "instrument_coverage": None,
    }


def _within_profile(analysis: dict, profile: ResearchProfile) -> bool:
    bounds = (
        (analysis["operator_occurrences"], profile.max_operator_occurrences),
        (len(analysis["unique_operators"]), profile.max_unique_operators),
        (len(analysis["unique_fields"]), profile.max_unique_fields),
        (len(analysis["unique_datasets"]), profile.max_unique_datasets),
    )
    return all(limit is None or count <= limit for count, limit in bounds)


_HYPOTHESES = (
    ("momentum", "Medium-term winners may continue to outperform as information diffuses.",
     ("rank(ts_sum(returns, 60))", "rank(ts_sum(returns, 120))")),
    ("reversal", "Short-lived liquidity pressure can reverse after a recent price move.",
     ("rank(subtract(0, ts_sum(returns, 5)))", "rank(subtract(0, ts_sum(returns, 10)))")),
    ("risk", "Lower realized volatility may identify stocks with more stable relative performance.",
     ("rank(subtract(0, ts_std(returns, 20)))",)),
    ("price_volume", "The volume accompanying returns can distinguish sustained buying from isolated moves.",
     ("rank(ts_corr(returns, volume, 20))",)),
    ("value", "A lower price relative to book value may indicate a cross-sectional valuation discount.",
     ("rank(subtract(0, pb))",)),
    ("quality", "Firms with stronger returns on assets may command persistent relative strength.",
     ("rank(roa)",)),
)


def first_candidate_preview() -> dict:
    """Prepare one offline candidate, with no assumptions about account access."""
    _, rationale, variations = _HYPOTHESES[0]
    expression = BrainExpressionValidator.validate_expression(variations[0])
    settings = BrainExpressionValidator.validate_settings({
        "region": "USA", "universe": "TOP3000", "delay": 1, "neutralization": "INDUSTRY",
    })
    profile = ResearchProfile(
        version="first-run-preview-v1",
        category="REGULAR",
        source="offline candidate",
        operators=frozenset({"rank", "ts_sum"}),
        operator_arities={"rank": 1, "ts_sum": 2},
        field_datasets={"returns": ""},
        settings=settings,
    )
    analysis = analyze_expression(expression, profile)
    del analysis["structure"]
    return {
        "status": "ACCOUNT_EVIDENCE_REQUIRED",
        "hypothesis": rationale,
        "first_run_risk": "Momentum can reverse sharply. Turnover, coverage and trading costs are unmeasured.",
        "local_validation": "PASSED",
        "consultant_eligibility": "NOT_EVALUATED",
        "analysis": analysis,
        "payload": {"type": profile.category, "settings": settings, "regular": expression},
    }


def generate_candidates(profile: ResearchProfile) -> list[dict]:
    """Return a small deterministic catalog using the supplied field and operator access."""
    candidates = []
    seen = set()
    for hypothesis, rationale, variations in _HYPOTHESES:
        for version, expression in enumerate(variations, start=1):
            try:
                analysis = analyze_expression(expression, profile)
            except BrainValidationError:
                continue
            structure = analysis["structure"]
            if structure in seen or not _within_profile(analysis, profile):
                continue
            seen.add(structure)
            candidates.append({
                "hypothesis": hypothesis,
                "hypothesis_version": version,
                "rationale": rationale,
                "expression": expression,
                "settings": dict(profile.settings),
                "category": profile.category,
                "profile_version": profile.version,
                "analysis": analysis,
            })
    return candidates


def classify_candidate(
    profile: ResearchProfile, analysis: dict, official_checks: Mapping[str, str], *,
    authenticated_terminal_result: bool, instrument_coverage: int | None = None,
) -> str:
    """Evaluate explicit provider check statuses under a verified account profile."""
    if not authenticated_terminal_result:
        return "UNKNOWN"
    if not _within_profile(analysis, profile):
        return "FAILED"
    results = {name: official_checks.get(name) for name in profile.required_checks}
    if "FAIL" in results.values():
        return "FAILED"
    if (not profile.eligibility_verified or not profile.source or not results
            or not analysis["dataset_provenance_complete"]):
        return "REQUIRES_REVIEW"
    if profile.min_instrument_coverage is not None:
        if instrument_coverage is None:
            return "REQUIRES_REVIEW"
        if instrument_coverage < profile.min_instrument_coverage:
            return "FAILED"
    if all(result == "PASS" for result in results.values()):
        return "SUBMISSION_ELIGIBLE"
    return "REQUIRES_REVIEW"
