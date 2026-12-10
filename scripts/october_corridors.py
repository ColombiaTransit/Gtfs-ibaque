#!/usr/bin/env python3
"""Targeted October corridor audit, plus surgical provisional route 37 reroute.

Only the original source and official road descriptions are used. Coordinates
are derived at runtime from OSM nodes; no invented points or source-derived
geometry is committed. A route37 candidate is NOT an official stop inventory.
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import os
import re
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

from shapely.geometry import LineString, Point
from shapely.ops import substring, unary_union, nearest_points
from pyproj import Transformer
from route_changed_shapes_graphhopper import GraphHopper, SOURCE_URL, SOURCE_SHA, HEADERS, source_tables, manifest
from reviewed_patterns import apply_reviewed_patterns

SOURCE = "https://www.ibague.gov.co/portal/noticias/23334-este-lunes-cambiaran-los-recorridos-de-14-rutas-de-busetas-en-ibague-conozca-sus"
ROADS = {
    "2": ("avenida ambala", "calle 69", "calle 64", "carrera 5"),
    "19": ("avenida pedro tafur",),
    "21": ("carrera 5", "versalles"),
    "37": ("calle 15", "calle 16", "carrera 1", "carrera 5"),
    "40": ("calle 17", "calle 42", "carrera 5", "avenida ferrocarril"),
    "50": ("calle 42", "avenida guabinal", "tobogan"),
}
# Search only a city-sized bbox around the existing urban routes.
BBOX = "4.375,-75.275,4.478,-75.13"
FORWARD = Transformer.from_crs("EPSG:4326", "EPSG:32618", always_xy=True)
BACK = Transformer.from_crs("EPSG:32618", "EPSG:4326", always_xy=True)


def norm(name):
    name = "".join(c for c in unicodedata.normalize("NFD", name.lower()) if unicodedata.category(c) != "Mn")
    name = re.sub(r"[^a-z0-9 ]+", " ", name)
    name = " ".join(name.split())
    name = re.sub(r"^cl\s+", "calle ", name)
    name = re.sub(r"^(cra|cr|kr|kra)\s+", "carrera ", name)
    name = re.sub(r"^av\s+", "avenida ", name)
    names = {"primera":"1","quinta":"5","quince":"15","dieciseis":"16"}
    name = " ".join(names.get(w,w) for w in name.split())
    return name


def matches(name, road):
    n = norm(name)
    if road in ("versalles","tobogan"):
        return bool(re.search(r"\b"+road+r"\b",n))
    if road.startswith("avenida "):
        return n in (road,road.removeprefix("avenida "))
    if road.startswith("carrera "):
        return n in (road, "avenida "+road, "avenida "+road.removeprefix("carrera "))
    return n == road


def road_query():
    # OSM names and alternate names differ; use broad regex here, exact
    # normalization locally. Named roads only, no nationwide query.
    rx = "([Cc]alle|[Cc][Ll]|[Cc]arrera|[Cc]ra|[Kk]r|[Qq]uinta|[Aa]venida|[Aa]mbal|[Tt]afur|[Vv]ersalles|[Ff]errocarril|[Gg]uabinal|[Tt]obog)"
    return f'[out:json][timeout:90];way["highway"]["name"~"{rx}"]({BBOX});out body geom;'


def fetch_osm():
    url = os.environ.get("API_OVERPASS","").strip().rstrip("/")
    if not url:
        raise RuntimeError("API_OVERPASS is not configured")
    if not url.endswith("/interpreter"):
        url += "/interpreter"
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise RuntimeError("Invalid organization Overpass endpoint")
    headers={"Content-Type":"application/x-www-form-urlencoded","Accept":"application/json","User-Agent":"ColombiaTransit-Ibague-Corridors/1.0"}
    ident, secret = os.getenv("CF_ACCESS_CLIENT_ID"),os.getenv("CF_ACCESS_CLIENT_SECRET")
    if bool(ident) != bool(secret):
        raise RuntimeError("Incomplete Cloudflare token")
    if ident:
        headers.update({"CF-Access-Client-Id":ident,"CF-Access-Client-Secret":secret})
    req=urllib.request.Request(url,data=urllib.parse.urlencode({"data":road_query()}).encode(),headers=headers)
    try:
        with urllib.request.urlopen(req,timeout=130) as res:
            data=json.load(res)
    except Exception as exc:
        raise RuntimeError("Organization Overpass query failed; endpoint hidden") from None
    if "remark" in data or not isinstance(data.get("elements"),list):
        raise RuntimeError("Overpass did not provide complete road inventory")
    return data


def metric(xy):
    return FORWARD.transform(*xy)


def lonlat(xy):
    return list(BACK.transform(*xy))


def road_index(data):
    roads=collections.defaultdict(list)
    for way in data["elements"]:
        tags=way.get("tags",{})
        names=[tags.get(k,"") for k in ("name","alt_name","official_name")]
        if not way.get("nodes") or len(way["nodes"])!=len(way.get("geometry",[])):
            continue
        coords=[metric((p["lon"],p["lat"])) for p in way["geometry"]]
        if len(coords)<2:
            continue
        for key in sorted(set(r for rs in ROADS.values() for r in rs)):
            if any(matches(name,key) for name in names):
                roads[key].append((way["id"],dict(zip(way["nodes"],coords)),LineString(coords)))
    return roads


def intersections(roads,a,b):
    na={n:p for _,ns,_ in roads.get(a,[]) for n,p in ns.items()}
    nb={n for _,ns,_ in roads.get(b,[]) for n in ns}
    shared=sorted((n,na[n]) for n in na.keys() & nb)
    if shared:
        return shared
    # Some divided-road junctions are represented by short connector ways.
    # A geometric fallback is a routing waypoint, not a topology assertion:
    # only named-road segments within 12m, then GraphHopper must traverse both.
    candidates=[]
    for wa,_,la in roads.get(a,[]):
        for wb,_,lb in roads.get(b,[]):
            if la.distance(lb)>12:
                continue
            p,q=nearest_points(la,lb)
            candidates.append((f"near:{wa}:{wb}",((p.x+q.x)/2,(p.y+q.y)/2)))
    return sorted(candidates)


def clustered_junctions(entries, reference=None):
    """Consolidate divided carriageway nodes of one junction, not distinct blocks."""
    ranked=sorted(entries,key=lambda x:(Point(x[1]).distance(reference) if reference is not None else 0,str(x[0])))
    kept=[]
    for key,point in ranked:
        if all(Point(point).distance(Point(other))>25 for _,other in kept):
            kept.append((key,point))
    return kept


def union_road(roads,key):
    return unary_union([line for _,_,line in roads.get(key,[])])


def coverage(line,road,step=5,tol=18):
    if line.length<=0 or road.is_empty:
        return 0.0
    count=max(1,math.ceil(line.length/step))
    return sum(line.interpolate((i+0.5)/count,normalized=True).distance(road)<=tol for i in range(count))/count


def source_line(tables,shape_id):
    rows=sorted((r for r in tables["shapes.txt"] if r["shape_id"]==shape_id),key=lambda r:int(r["shape_pt_sequence"]))
    return LineString([metric((float(r["shape_pt_lon"]),float(r["shape_pt_lat"]))) for r in rows])


def find_old_crossing(line,roads):
    old=union_road(roads,"calle 16")
    new=union_road(roads,"calle 15")
    if old.is_empty or new.is_empty:
        return None
    candidates=[]
    for _,a in clustered_junctions(intersections(roads,"calle 16","carrera 1"),line):
        for _,b in clustered_junctions(intersections(roads,"calle 16","carrera 5"),line):
            pa,pb=Point(a),Point(b)
            if max(line.distance(pa),line.distance(pb))>35:
                continue
            da,db=line.project(pa),line.project(pb)
            lo,hi=sorted((da,db))
            seg=substring(line,lo,hi)
            if not 100<=seg.length<=700 or coverage(seg,old)<0.70:
                continue
            # Find the new intersections nearest to the corresponding old ones,
            # rejecting ambiguous/missing alternatives.
            options=[]
            for oldp,carrera in ((pa,"carrera 1"),(pb,"carrera 5")):
                ranked=sorted((oldp.distance(Point(p)),str(n),p) for n,p in clustered_junctions(intersections(roads,"calle 15",carrera),oldp))
                if not ranked or ranked[0][0]>220 or (len(ranked)>1 and ranked[1][0]-ranked[0][0]<15):
                    break
                options.append(ranked[0][2])
            if len(options)!=2:
                continue
            if da>db:
                options.reverse()
            candidates.append({"lo":lo,"hi":hi,"via":options,"old_coverage":coverage(seg,old)})
    if len(candidates)!=1:
        return None
    return candidates[0]


def extract_candidate(tables,pattern,line,crossing,roads,gh):
    # Anchor on existing source geometry outside the changed block. Preserve
    # the complete unchanged prefix/suffix rather than rerouting the whole bus.
    lo=max(0,crossing["lo"]-120)
    hi=min(line.length,crossing["hi"]+120)
    if lo==0 or hi==line.length:
        raise ValueError("Changed corridor too close to source terminal")
    start,end=line.interpolate(lo),line.interpolate(hi)
    vias=[Point(v) for v in crossing["via"]]
    result=gh.route([lonlat(start.coords[0]),*[lonlat(v.coords[0]) for v in vias],lonlat(end.coords[0])])
    middle=LineString([metric(v) for v in result["coordinates"]])
    if max(start.distance(Point(middle.coords[0])),end.distance(Point(middle.coords[-1])))>25:
        raise ValueError("GraphHopper splice endpoint more than 25m from original")
    if any(middle.distance(p)>15 for p in vias):
        raise ValueError("GraphHopper skipped a required Calle 15 intersection")
    va,vb=[middle.project(p) for p in vias]
    if va>=vb:
        raise ValueError("Calle 15 vias out of order")
    street=substring(middle,va,vb)
    if coverage(street,union_road(roads,"calle 15"))<0.85:
        raise ValueError("GraphHopper did not follow Calle 15")
    if middle.length>2.5*(hi-lo):
        raise ValueError("Unexpected detour length")
    combined=LineString(list(substring(line,0,lo).coords)+list(middle.coords)+list(substring(line,hi,line.length).coords))
    tid=pattern["source_trip_id"]
    rows=sorted((r for r in tables["stop_times.txt"] if r["trip_id"]==tid),key=lambda r:int(r["stop_sequence"]))
    kept,removed=[],[]
    points={s["stop_id"]:Point(metric((float(s["stop_lon"]),float(s["stop_lat"])))) for s in tables["stops.txt"]}
    for index,row in enumerate(rows):
        p=points[row["stop_id"]]
        if p.distance(combined)<=50:
            kept.append(row)
        elif index not in (0,len(rows)-1) and lo<=line.project(p)<=hi and p.distance(line)<=50:
            removed.append(row["stop_id"])
        else:
            raise ValueError("An unaffected/terminal stop lies more than 50m from the candidate")
    if len(kept)<2:
        raise ValueError("No valid stop pattern after splice")
    patch={"trip_id":tid,"expected_shape_id":pattern["source_shape_id"],
           "expected_stop_ids":[r["stop_id"] for r in rows],
           "approved":True,"source_url":SOURCE,
           "review_note":"PROVISIONAL INTERNAL PREVIEW: official Calle 16 to Calle 15 change, OSM intersections and GraphHopper bus segment; obsolete source visits removed only within the splice when >50m from new shape; no new stop IDs or new running times; retained source times are estimates for changed route.",
           "shape_lon_lat":[lonlat(p) for p in combined.coords],"stop_times":kept}
    return patch,{"trip_id":tid,"removed_stop_ids":removed,"retained_visits":len(kept),
                  "old_segment_m":round(hi-lo,1),"new_segment_m":round(middle.length,1),
                  "calle15_coverage":round(coverage(street,union_road(roads,"calle 15")),3)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=Path("build/october-corridors"))
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    req=urllib.request.Request(SOURCE_URL,headers=HEADERS)
    with urllib.request.urlopen(req,timeout=90) as res:
        tables=source_tables(res.read())
    # source_tables intentionally returns only pattern tables; enough for review
    # and later generator uses its own SHA-verified full source reader.
    patterns=manifest(tables,set(ROADS))["patterns"]
    data=fetch_osm()
    roads=road_index(data)
    report={"source_url":SOURCE,"source_sha256":SOURCE_SHA,"route_corridors":{},
            "route37":{"status":"blocked","detail":"No unique old-direction crossing"},
            "publication_ready":False}
    lines={}
    for p in patterns:
        route=p["route"]
        line=source_line(tables,p["source_shape_id"])
        lines[p["source_trip_id"]]=line
        measurements=[]
        for name in ROADS[route]:
            road=union_road(roads,name)
            measurements.append({"name":name,"osm_ways":len(roads.get(name,[])),
                                 "old_shape_min_distance_m":None if road.is_empty else round(line.distance(road),1),
                                 "old_shape_fraction_near_road":round(coverage(line,road,step=20),4)})
        report["route_corridors"].setdefault(route,[]).append({"trip_id":p["source_trip_id"],"roads":measurements})
    # Detailed junction diagnostics: distinguish missing OSM topology, source
    # shape offset, duplicate candidates and a genuinely absent old street.
    diag=[]
    for p in patterns:
        if p["route"]!="37":
            continue
        line=lines[p["source_trip_id"]]
        js={}
        for street in ("calle 15","calle 16"):
            for carrera in ("carrera 1","carrera 5"):
                key=street+"/"+carrera
                js[key]=[{"osm_node":n,"xy":lonlat(pt),
                          "source_distance_m":round(line.distance(Point(pt)),1),
                          "source_progress_m":round(line.project(Point(pt)),1)}
                         for n,pt in intersections(roads,street,carrera)]
        pairs=[]
        for na,a in intersections(roads,"calle 16","carrera 1"):
            for nb,b in intersections(roads,"calle 16","carrera 5"):
                if max(line.distance(Point(a)),line.distance(Point(b)))>150:
                    continue
                lo,hi=sorted([line.project(Point(a)),line.project(Point(b))])
                seg=substring(line,lo,hi)
                pairs.append({"nodes":[na,nb],"length_m":round(hi-lo,1),
                    "old_coverage":round(coverage(seg,union_road(roads,"calle 16")),3),
                    "endpoint_distances_m":[round(line.distance(Point(x)),1) for x in (a,b)]})
        diag.append({"trip_id":p["source_trip_id"],"junctions":js,"old_pairs":pairs})
    report["route37_junction_diagnostics"]=diag
    matches37=[]
    for p in patterns:
        if p["route"]=="37":
            line=lines[p["source_trip_id"]]
            match=find_old_crossing(line,roads)
            if match:
                matches37.append((p,line,match))
    review={"source_sha256":SOURCE_SHA,"new_stops":[],"patterns":[]}
    if len(matches37)==1:
        p,line,match=matches37[0]
        try:
            gh=GraphHopper(os.environ["GRAPHHOPPER_URL"],profile=os.getenv("GRAPHHOPPER_PROFILE","bus"))
            gh.check_bus_profile()
            patch,qa=extract_candidate(tables,p,line,match,roads,gh)
            trial={**review,"patterns":[patch]}
            apply_reviewed_patterns(tables,trial,SOURCE_SHA)
            review=trial
            report["route37"]={"status":"provisional_preview_candidate_passed",**qa}
        except (ValueError,RuntimeError,KeyError) as exc:
            report["route37"]={"status":"blocked","detail":str(exc)}
    else:
        report["route37"]["matching_patterns"]=len(matches37)
    report["provisional_pattern_count"]=len(review["patterns"])
    (args.out/"corridor_report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    (args.out/"provisional_pattern_review.json").write_text(json.dumps(review,indent=2)+"\n")
    print(json.dumps(report,ensure_ascii=False,indent=2))
    print("PROVISIONAL PATTERNS:",len(review["patterns"]))


if __name__=="__main__":
    main()
