"""Allow-list of OSM highway values admitted to the passenger-car routing graph.

The default track policy is "all" to preserve current behavior until real Chiba
golden-route comparisons have been run for stricter policies.
"""
from __future__ import annotations
import os

DRIVABLE_HIGHWAYS = frozenset({
    "motorway", "trunk", "primary", "secondary", "tertiary", "unclassified",
    "residential", "living_street", "service", "road",
})
LINK_BASES = frozenset({
    "motorway", "trunk", "primary", "secondary", "tertiary",
    "unclassified", "residential",
})
SERVICE_AREA_HIGHWAYS = frozenset({"rest_area", "services"})
PAVED_SURFACES = frozenset({
    "asphalt", "paved", "concrete", "concrete:plates", "concrete:lanes",
    "paving_stones", "sett", "cobblestone", "metal", "wood",
})
TRACK_POLICIES = ("all", "paved_or_good", "none")


def track_policy() -> str:
    value = os.environ.get("NAVI_TRACK_POLICY", "all").strip().lower()
    return value if value in TRACK_POLICIES else "all"


def _track_allowed(tags: dict, policy: str) -> bool:
    if policy == "all":
        return True
    if policy == "none":
        return False
    if str(tags.get("tracktype", "")).strip().lower() in {"grade1", "grade2"}:
        return True
    if str(tags.get("surface", "")).strip().lower() in PAVED_SURFACES:
        return True
    return any(str(tags.get(key, "")).strip().lower() in {"yes", "designated"}
               for key in ("motorcar", "motor_vehicle"))


def classify_highway(tags: dict, policy: str | None = None) -> str:
    """Return 'ok' or a machine-readable exclusion reason."""
    value = str(tags.get("highway", "")).strip().lower()
    if not value:
        return "missing"
    if value in DRIVABLE_HIGHWAYS or value in SERVICE_AREA_HIGHWAYS:
        return "ok"
    if value.endswith("_link") and value[:-5] in LINK_BASES:
        return "ok"
    if value == "track":
        active = policy if policy in TRACK_POLICIES else track_policy()
        return "ok" if _track_allowed(tags, active) else "track-policy:" + active
    return "not-car:" + value


def is_car_routable_highway(tags: dict, policy: str | None = None) -> bool:
    return classify_highway(tags, policy) == "ok"
