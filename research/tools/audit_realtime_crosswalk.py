"""Offline crosswalk between published source and ColombiaTransit static GTFS."""
import argparse
import csv
import hashlib
import io
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile


def read_feed(path):
    with ZipFile(path) as z:
        def rows(n):
            with io.TextIOWrapper(z.open(n), encoding="utf-8-sig") as f:
                return list(csv.DictReader(f))
        return {n: rows(n + ".txt") for n in
                ("routes", "stops", "trips", "stop_times", "frequencies", "calendar", "feed_info")}


def label(text):
    return re.sub(r"^RUTA\s+", "", text.strip().upper())


def distance(a, b):
    # Local approximation at mean latitude, suitable for 10 m screening.
    lat1, lat2 = float(a["stop_lat"]), float(b["stop_lat"])
    lon1, lon2 = float(a["stop_lon"]), float(b["stop_lon"])
    x = math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    y = math.radians(lat2 - lat1)
    return 6371000 * math.hypot(x, y)


def route_stops(feed):
    tr = {r["trip_id"]: r["route_id"] for r in feed["trips"]}
    result = defaultdict(set)
    for r in feed["stop_times"]:
        result[tr[r["trip_id"]]].add(r["stop_id"])
    return result


def summarize(feed):
    freq = {r["trip_id"] for r in feed["frequencies"]}
    trips = {r["trip_id"] for r in feed["trips"]}
    return {
        "feed_info": feed["feed_info"],
        "route_count": len(feed["routes"]), "stop_count": len(feed["stops"]),
        "trip_count": len(trips), "frequency_rows": len(feed["frequencies"]),
        "trip_templates_with_freq": len(freq & trips),
        "trips_without_freq": len(trips - freq),
        "calendar_service_ids": [r["service_id"] for r in feed["calendar"]],
    }


def audit(source, target):
    a, b = read_feed(source), read_feed(target)
    target_codes = defaultdict(list)
    for r in b["routes"]:
        target_codes[label(r["route_short_name"])].append(r)
    source_stops = {r["stop_id"]: r for r in a["stops"]}
    target_stops = {r["stop_id"]: r for r in b["stops"]}
    shared = source_stops.keys() & target_stops.keys()
    near = {k for k in shared if distance(source_stops[k], target_stops[k]) <= 10}
    a_route, b_route = route_stops(a), route_stops(b)
    rows = []
    matched_target = set()
    for r in a["routes"]:
        code = label(r["route_short_name"])
        matches = target_codes[code]
        target_id = matches[0]["route_id"] if len(matches) == 1 else None
        row = dict(source_route_id=r["route_id"], source_label=code,
                   target_route_id=target_id, candidate_count=len(matches),
                   source_stop_count=len(a_route[r["route_id"]]))
        if target_id is not None:
            matched_target.add(target_id)
            overlap = a_route[r["route_id"]] & b_route[target_id] & near
            row.update(target_stop_count=len(b_route[target_id]),
                       shared_stop_id_within_10m=len(overlap),
                       same_route_id=r["route_id"] == target_id)
        rows.append(row)
    return {
        "source_sha256": hashlib.sha256(Path(source).read_bytes()).hexdigest(),
        "target_sha256": hashlib.sha256(Path(target).read_bytes()).hexdigest(),
        "source": summarize(a), "target": summarize(b),
        "exact_unique_label_matches": sum(r["target_route_id"] is not None for r in rows),
        "same_id_among_matched_labels": sum(r.get("same_route_id", False) for r in rows),
        "target_only_route_ids": sorted(r["route_id"] for r in b["routes"] if r["route_id"] not in matched_target),
        "shared_stop_ids": len(shared), "shared_stop_ids_within_10m": len(near),
        "route_crosswalk": rows,
        "limitations": "Static labels only, not verified realtime IDs. Same stop ID/coordinate is a candidate, not platform or trip equivalence. No alias for 4/7.",
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--target", type=Path, required=True)
    args = p.parse_args()
    print(json.dumps(audit(args.source, args.target), indent=2, ensure_ascii=False))
