"""Relevant Run #158 routing_rules.py excerpt, pinned for candidate regression tests.

Source PBF: kanto-261217.osm.pbf (2026-12-17)
Workflow run: 50313478924
Original full source SHA-256:
57734b58c76d7df298655c2333be269c294efcc7a1af4bf06e0db5de7ccfead4

Only the routing-tag functions exercised by this candidate test are copied here.
This fixture is not production source and is not used by any Chiba build.
"""
from __future__ import annotations
import re

SPEED = {
    "motorway": 90, "motorway_link": 45, "trunk": 70, "trunk_link": 40,
    "primary": 50, "primary_link": 35, "secondary": 40, "secondary_link": 30,
    "tertiary": 35, "tertiary_link": 25, "unclassified": 30,
    "residential": 25, "living_street": 10, "service": 15, "road": 20,
}
EXCLUDED = {"footway", "path", "cycleway", "bridleway", "steps", "pedestrian", "construction", "proposed"}
DENIED = {"no", "private", "agricultural", "forestry"}
ALLOWED = {"yes", "permissive", "designated", "destination", "delivery", "customers"}


def access_allowed(tags: dict) -> bool:
    if any(k in tags for k in ("access:conditional", "vehicle:conditional",
                               "motor_vehicle:conditional", "motorcar:conditional")):
        return False
    for key in ("motorcar", "motor_vehicle", "vehicle", "access"):
        value = str(tags.get(key, "")).strip().lower()
        if not value:
            continue
        return value in ALLOWED
    return True


def oneway_direction(tags: dict) -> str:
    if any(k in tags for k in ("oneway:conditional", "oneway:vehicle:conditional",
                               "oneway:motorcar:conditional", "oneway:motor_vehicle:conditional")):
        return "unsupported"
    raw = ""
    for key in ("oneway:motorcar", "oneway:motor_vehicle", "oneway:vehicle", "oneway"):
        if tags.get(key) not in (None, ""):
            raw = str(tags[key]).strip().lower()
            break
    if not raw and (tags.get("junction") == "roundabout" or tags.get("highway") == "motorway"):
        raw = "yes"
    if raw in ("yes", "1", "true"):
        return "forward"
    if raw == "-1":
        return "reverse"
    if raw in ("no", "0", "false", ""):
        return "both"
    return "unsupported"


def speed_kmh(tags: dict, direction: str = "forward") -> float:
    raw = str(tags.get(f"maxspeed:{direction}") or tags.get("maxspeed") or "").lower().strip()
    if raw:
        match = re.search(r"\d+(?:\.\d+)?", raw)
        if match:
            value = float(match.group())
            return value * 1.60934 if "mph" in raw else value
    return float(SPEED.get(tags.get("highway"), 25))


def _haversine_km(a, b):
    import math
    lon1, lat1 = a; lon2, lat2 = b; radius = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2-lat1); dl = math.radians(lon2-lon1)
    value = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*radius*math.asin(math.sqrt(value))


def compile_way_segments(way_id: str, tags: dict, coordinates: list, contains) -> tuple[dict, list]:
    """Compile one OSM way into directed edges; contains(lon, lat) clips safely."""
    if not tags.get("highway") or tags.get("highway") in EXCLUDED or not access_allowed(tags):
        return {}, []
    direction = oneway_direction(tags)
    if direction == "unsupported":
        return {}, []
    speed_forward = speed_kmh(tags, "forward")
    speed_backward = speed_kmh(tags, "backward")
    kept=[]
    for coordinate in coordinates:
        if coordinate is None:
            kept.append(None)
            continue
        ref, lon, lat = coordinate
        kept.append((str(ref), lon, lat) if contains(lon, lat) else None)
    nodes={}; edges=[]
    for a,b in zip(kept,kept[1:]):
        if not a or not b: continue
        km=_haversine_km((a[1],a[2]),(b[1],b[2]))
        if km<=0: continue
        nodes[a[0]]={"lon":a[1],"lat":a[2]}
        nodes[b[0]]={"lon":b[1],"lat":b[2]}
        forward={"from":a[0],"to":b[0],"km":km,"speed":speed_forward,
          "highway":tags["highway"],"name":tags.get("name",""),"way_id":str(way_id),
          "oneway":direction in ("forward","reverse"),"bridge":tags.get("bridge","no"),
          "tunnel":tags.get("tunnel","no"),"layer":tags.get("layer","0"),
          "toll":tags.get("toll")=="yes"}
        if direction=="reverse":
            forward["from"],forward["to"]=forward["to"],forward["from"]
            forward["speed"]=speed_backward
            edges.append(forward)
        else:
            edges.append(forward)
            if direction=="both":
                backward=dict(forward)
                backward["from"],backward["to"]=forward["to"],forward["from"]
                backward["speed"]=speed_backward
                edges.append(backward)
    return nodes, edges
