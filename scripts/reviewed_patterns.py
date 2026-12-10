"""Explicit, fail-closed pattern replacements for the unpublished Ibagué preview."""
from __future__ import annotations

import copy
import math
from collections import defaultdict
from route_changed_shapes_graphhopper import snapped_distance, valid_xy, meters


def provisional_direction_correction(source):
    """Correct the documented R11 anomaly for the pinned route-8 family only.

    The official map and ordered-stop overlap support the geographic direction.
    The two-pattern-per-direction split remains provisional, not verified service.
    """
    trips = {t["trip_id"]: t for t in source["trips.txt"]}
    route_ids = {r["route_id"] for r in source["routes.txt"]
                 if r["route_short_name"].strip().upper() in ("8", "RUTA 8")}
    ids = ("TRIP_R9", "TRIP_R10", "TRIP_R11", "TRIP_R12")
    if not all(i in trips and trips[i]["route_id"] in route_ids for i in ids):
        return source, []
    if [trips[i].get("direction_id") for i in ids] != ["0", "1", "1", "1"]:
        return source, []
    out = copy.deepcopy(source)
    next(t for t in out["trips.txt"] if t["trip_id"] == "TRIP_R11")["direction_id"] = "0"
    return out, [{"trip_id": "TRIP_R11", "old": "1", "new": "0",
                  "status": "provisional_geographic_direction",
                  "source": "research/variant_review_details.md",
                  "allocation": "equal split within each geographic direction remains provisional"}]


def _seconds(value):
    h, m, s = map(int, value.split(":"))
    if h < 0 or h > 47 or not 0 <= m < 60 or not 0 <= s < 60:
        raise ValueError("Invalid reviewed stop time")
    return h * 3600 + m * 60 + s


def _evidence(row):
    if row.get("approved") is not True or not str(row.get("source_url", "")).startswith("https://") or not str(row.get("review_note", "")).strip():
        raise ValueError("Missing approval, source URL or review note")


def _xy(row):
    xy = [float(row["stop_lon"]), float(row["stop_lat"])]
    if not valid_xy(xy):
        raise ValueError("Stop outside Ibagué boundary")
    return xy


def _ordered(points, line, limit=50):
    """Require each boarding point to have a <=50m segment at/after the prior projection."""
    progress = 0.0
    lengths = [meters(a, b) for a, b in zip(line, line[1:])]
    cumulative = [0.0]
    for length in lengths:
        cumulative.append(cumulative[-1] + length)
    for p in points:
        best = None
        scale = math.cos(math.radians(p[1]))
        for i, (a, b) in enumerate(zip(line, line[1:])):
            dx, dy = (b[0]-a[0])*scale, b[1]-a[1]
            den = dx*dx + dy*dy
            t = max(0, min(1, (((p[0]-a[0])*scale)*dx + (p[1]-a[1])*dy)/den)) if den else 0
            pos = cumulative[i] + t*lengths[i]
            q = [a[0]+t*(b[0]-a[0]), a[1]+t*(b[1]-a[1])]
            if pos + 0.01 >= progress and meters(p,q) <= limit:
                best = pos
                break
        if best is None:
            raise ValueError("Reviewed stop order or distance does not match shape")
        progress = best


def apply_reviewed_patterns(source, review, expected_sha):
    if review is None:
        return source, []
    if review.get("source_sha256") != expected_sha:
        raise ValueError("Pattern review has wrong pinned source checksum")
    out = copy.deepcopy(source)
    trips = {t["trip_id"]:t for t in out["trips.txt"]}
    stops = {s["stop_id"]:s for s in out["stops.txt"]}
    visits = defaultdict(list)
    for v in out["stop_times.txt"]:
        visits[v["trip_id"]].append(v)
    new_ids = set()
    for entry in review.get("new_stops", []):
        _evidence(entry)
        stop = dict(entry["stop"])
        sid = stop["stop_id"]
        if not sid.startswith("CT_IBG_") or sid in stops or not stop.get("stop_name"):
            raise ValueError("Invalid or colliding new stop ID/name")
        _xy(stop)
        stops[sid] = stop
        new_ids.add(sid)
        out["stops.txt"].append(stop)
    applied, seen, used_new = [], set(), set()
    for patch in review.get("patterns", []):
        _evidence(patch)
        tid = patch["trip_id"]
        if tid in seen or tid not in trips:
            raise ValueError("Duplicate or unknown source trip")
        seen.add(tid)
        trip = trips[tid]
        if trip.get("shape_id") != patch["expected_shape_id"]:
            raise ValueError("Source shape identity mismatch")
        original_ids = [v["stop_id"] for v in sorted(visits[tid], key=lambda v:int(v["stop_sequence"]))]
        if original_ids != patch["expected_stop_ids"]:
            raise ValueError("Source stop sequence mismatch")
        line = patch["shape_lon_lat"]
        if len(line) < 2 or not all(valid_xy(p) for p in line) or sum(meters(a,b) for a,b in zip(line,line[1:])) <= 0:
            raise ValueError("Invalid reviewed geometry")
        rows = []
        last = -1
        for seq, row in enumerate(patch["stop_times"], 1):
            sid = row["stop_id"]
            if sid not in stops:
                raise ValueError("Unknown reviewed stop")
            arr, dep = _seconds(row["arrival_time"]), _seconds(row["departure_time"])
            if arr < last or dep < arr:
                raise ValueError("Nonmonotonic reviewed times")
            last = dep
            if sid in new_ids:
                used_new.add(sid)
            rows.append({**row, "trip_id":tid, "stop_sequence":str(seq)})
        if len(rows) < 2:
            raise ValueError("Reviewed pattern has fewer than two stops")
        points = [_xy(stops[r["stop_id"]]) for r in rows]
        if any(snapped_distance(p,line) > 50 for p in points):
            raise ValueError("Reviewed stop more than 50m from shape")
        _ordered(points,line)
        shape_id = "CT_IBG_REVIEW_" + tid
        if any(s["shape_id"] == shape_id for s in out["shapes.txt"]):
            raise ValueError("Reviewed shape ID collision")
        out["shapes.txt"].extend({"shape_id":shape_id,"shape_pt_lat":str(p[1]),
                                   "shape_pt_lon":str(p[0]),"shape_pt_sequence":str(i)}
                                  for i,p in enumerate(line,1))
        trip["shape_id"] = shape_id
        if "direction_id" in patch:
            if patch["direction_id"] not in ("0","1"):
                raise ValueError("Invalid reviewed direction")
            trip["direction_id"] = patch["direction_id"]
        out["stop_times.txt"] = [r for r in out["stop_times.txt"] if r["trip_id"] != tid] + rows
        applied.append({"trip_id":tid,"source_url":patch["source_url"],"review_note":patch["review_note"],
                        "stop_visits":len(rows),"shape_id":shape_id})
    if new_ids != used_new:
        raise ValueError("Reviewed new stops must be used by a reviewed pattern")
    # Keep shared source shapes, drop only unreferenced originals after replacement.
    used = {t.get("shape_id") for t in out["trips.txt"]}
    if applied:
        out["shapes.txt"] = [s for s in out["shapes.txt"] if s["shape_id"] in used]
    return out, applied
