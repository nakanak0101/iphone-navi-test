"""Executable contract simulations for V1.6.3 routing constraints.

These tests deliberately exercise specification rules independently of the current
production router. They do NOT claim the production implementation supports these
features yet. Run: python tests/test_v163_routing_contracts.py
"""
from __future__ import annotations

import math
import unittest
from dataclasses import dataclass
from typing import FrozenSet, Iterable


@dataclass(frozen=True)
class ParsedLimit:
    status: str
    value: float | None
    unit: str | None
    raw: str
    reason: str


def parse_measurement(raw: str, dimension: str) -> ParsedLimit:
    """Strict reference parser for the initial V1.6.3 contract.

    dimension is one of height/width/length/weight/axle_load.
    This is a contract fixture, not production parser code.
    """
    value = raw.strip()
    if not value:
        return ParsedLimit("unparseable", None, None, raw, "empty")
    if "@" in value or ":" in value:
        return ParsedLimit("conditional", None, None, raw, "conditional_expression")
    if dimension in {"height", "width", "length"}:
        unit = "m"
        factors = {"m": 1.0, "ft": 0.3048}
        default = "m"
    elif dimension in {"weight", "axle_load"}:
        unit = "t"
        factors = {"t": 1.0, "kg": 0.001}
        default = "t"
    else:
        raise ValueError(f"unsupported dimension: {dimension}")

    token = value.lower()
    suffix = next((s for s in ("ft", "kg", "m", "t") if token.endswith(s)), None)
    if suffix is not None:
        number = token[:-len(suffix)].strip()
        if suffix not in factors:
            return ParsedLimit("unparseable", None, None, raw, "unit_not_allowed")
        unit = suffix
    else:
        number = token
        unit = default
    try:
        amount = float(number)
    except ValueError:
        return ParsedLimit("unparseable", None, None, raw, "invalid_number")
    if not math.isfinite(amount) or amount <= 0:
        return ParsedLimit("unparseable", None, None, raw, "non_positive_or_non_finite")
    normalized = amount * factors[unit]
    return ParsedLimit("known_limit", normalized, default, raw, "parsed")


def evaluate_limit(profile_value: float | None, parsed: ParsedLimit) -> str:
    if parsed.status == "unparseable" or parsed.status == "conditional":
        return "unknown"
    if parsed.status == "no_limit_tag":
        return "not_applicable"
    if profile_value is None:
        return "unknown"
    if not math.isfinite(profile_value) or profile_value <= 0:
        raise ValueError("profile value must be finite and positive")
    return "pass" if profile_value <= parsed.value else "block"


def intersect_only_exits(exit_sets: Iterable[Iterable[str]]) -> FrozenSet[str]:
    sets = [set(x) for x in exit_sets]
    if not sets:
        return frozenset()
    result = sets[0]
    for current in sets[1:]:
        result &= current
    return frozenset(result)


@dataclass(frozen=True)
class Matcher:
    relation_id: str
    from_way: str
    via_ways: tuple[str, ...]
    to_way: str
    prohibited: bool = True


@dataclass(frozen=True)
class MatcherState:
    relation_id: str
    index: int


def advance_matchers(
    matchers: tuple[Matcher, ...],
    states: FrozenSet[MatcherState],
    way_id: str,
) -> tuple[FrozenSet[MatcherState], bool]:
    """Advance relation-local directed way-sequence matchers.

    Each fixture edge is represented by a directed way ID. A production matcher
    must additionally validate edge IDs, direction, junction/segment continuity,
    and from/via/to endpoint identity.
    """
    next_states: set[MatcherState] = set()
    prohibited_completion = False
    active_by_id = {s.relation_id: s for s in states}
    matcher_by_id = {m.relation_id: m for m in matchers}

    for relation_id, state in active_by_id.items():
        matcher = matcher_by_id[relation_id]
        expected = matcher.via_ways + (matcher.to_way,)
        if state.index < len(expected) and way_id == expected[state.index]:
            if state.index == len(expected) - 1:
                prohibited_completion = prohibited_completion or matcher.prohibited
            else:
                next_states.add(MatcherState(relation_id, state.index + 1))
        # Any deviation intentionally drops only this relation-local state.

    for matcher in matchers:
        if way_id == matcher.from_way:
            next_states.add(MatcherState(matcher.relation_id, 0))

    return frozenset(next_states), prohibited_completion


def route_state_key(node: str, incoming_edge: str, active: FrozenSet[MatcherState]):
    return node, incoming_edge, tuple(sorted((s.relation_id, s.index) for s in active))


def constrained_search(start: str, goal: str, graph: dict[str, list[tuple[str, str]]],
                       matchers: tuple[Matcher, ...], state_budget: int = 10000):
    """Small breadth-first reference search demonstrating no unrestricted fallback."""
    queue = [(start, frozenset(), (start,))]
    visited = set()
    expanded = 0
    while queue:
        node, active, path = queue.pop(0)
        state_key = (node, tuple(sorted((s.relation_id, s.index) for s in active)))
        if state_key in visited:
            continue
        visited.add(state_key)
        expanded += 1
        if expanded > state_budget:
            return {"status": "budget_exceeded", "path": None}
        if node == goal:
            return {"status": "route", "path": path}
        for nxt, way_id in graph.get(node, []):
            new_states, forbidden = advance_matchers(matchers, active, way_id)
            if not forbidden:
                queue.append((nxt, new_states, path + (nxt,)))
    return {"status": "no_route", "path": None}


class VehicleParserTests(unittest.TestCase):
    def test_supported_height_units(self):
        self.assertAlmostEqual(parse_measurement("2.1", "height").value, 2.1)
        self.assertAlmostEqual(parse_measurement("6 ft", "height").value, 1.8288)
        self.assertAlmostEqual(parse_measurement("2m", "height").value, 2.0)

    def test_supported_weight_units(self):
        self.assertAlmostEqual(parse_measurement("2.5t", "weight").value, 2.5)
        self.assertAlmostEqual(parse_measurement("1500kg", "weight").value, 1.5)

    def test_rejects_ambiguous_or_invalid_values(self):
        for raw in ("2,1", "default", "none", "unsigned", "2 cm", "0", "-1", "inf", "nan"):
            with self.subTest(raw=raw):
                self.assertEqual(parse_measurement(raw, "height").status, "unparseable")

    def test_conditional_is_not_numeric_or_inactive(self):
        parsed = parse_measurement("2.1 @ (Mo-Fr)", "height")
        self.assertEqual(parsed.status, "conditional")
        self.assertEqual(evaluate_limit(2.0, parsed), "unknown")

    def test_boundary_and_unknown_profile(self):
        limit = parse_measurement("2.1", "height")
        self.assertEqual(evaluate_limit(2.0, limit), "pass")
        self.assertEqual(evaluate_limit(2.1, limit), "pass")
        self.assertEqual(evaluate_limit(2.10001, limit), "block")
        self.assertEqual(evaluate_limit(None, limit), "unknown")


class TurnRestrictionContractTests(unittest.TestCase):
    def test_only_restrictions_intersect(self):
        self.assertEqual(intersect_only_exits([{"A", "B"}, {"B", "C"}]), frozenset({"B"}))
        self.assertEqual(intersect_only_exits([{"A"}, {"B"}]), frozenset())

    def test_relation_local_matcher_drops_on_deviation(self):
        matcher = Matcher("r1", "from", ("via1", "via2"), "to")
        states = frozenset()
        states, blocked = advance_matchers((matcher,), states, "from")
        self.assertFalse(blocked)
        states, blocked = advance_matchers((matcher,), states, "via1")
        self.assertFalse(blocked)
        states, blocked = advance_matchers((matcher,), states, "detour")
        self.assertFalse(blocked)
        self.assertEqual(states, frozenset())
        states, blocked = advance_matchers((matcher,), states, "via2")
        self.assertFalse(blocked)
        self.assertEqual(states, frozenset())

    def test_same_way_sequence_elsewhere_does_not_reuse_dropped_state(self):
        matcher = Matcher("r1", "from", ("via",), "to")
        states, _ = advance_matchers((matcher,), frozenset(), "from")
        states, _ = advance_matchers((matcher,), states, "detour")
        self.assertEqual(states, frozenset())
        # Seeing via/to later cannot complete the earlier, abandoned approach.
        states, blocked = advance_matchers((matcher,), states, "via")
        self.assertFalse(blocked)
        states, blocked = advance_matchers((matcher,), states, "to")
        self.assertFalse(blocked)

    def test_prohibited_ordered_sequence_is_rejected_and_detour_survives(self):
        matcher = Matcher("r1", "from", ("via",), "to")
        graph = {
            "S": [("X", "from")],
            "X": [("Y", "via"), ("D", "detour")],
            "Y": [("G", "to")],
            "D": [("G", "safe")],
        }
        result = constrained_search("S", "G", graph, (matcher,))
        self.assertEqual(result["status"], "route")
        self.assertEqual(result["path"], ("S", "X", "D", "G"))

    def test_no_compliant_route_is_not_retried_unrestricted(self):
        matcher = Matcher("r1", "from", ("via",), "to")
        graph = {"S": [("X", "from")], "X": [("Y", "via")], "Y": [("G", "to")]}
        result = constrained_search("S", "G", graph, (matcher,))
        self.assertEqual(result["status"], "no_route")
        self.assertIsNone(result["path"])

    def test_state_budget_fails_explicitly(self):
        result = constrained_search("S", "G", {"S": [("A", "x")], "A": [("G", "y")]},
                                    (), state_budget=1)
        self.assertEqual(result["status"], "budget_exceeded")
        self.assertIsNone(result["path"])

    def test_search_identity_includes_active_relation_state(self):
        a = frozenset({MatcherState("r1", 1)})
        b = frozenset({MatcherState("r1", 2)})
        self.assertNotEqual(route_state_key("N", "E", a), route_state_key("N", "E", b))


if __name__ == "__main__":
    unittest.main(verbosity=2)
