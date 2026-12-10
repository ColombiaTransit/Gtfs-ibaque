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
import time
from pathlib import Path

from shapely.geometry import LineString, Point
from shapely.ops import substring, unary_union, nearest_points
from pyproj import Transformer
from route_changed_shapes_graphhopper import GraphHopper, SOURCE_URL, SOURCE_SHA, HEADERS, source_tables, manifest
from reviewed_patterns import apply_reviewed_patterns

SOURCE = "https://www.ibague.gov.co/portal/noticias/23334-este-lunes-cambiaran-los-recorridos-de-14-rutas-de-busetas-en-ibague-conozca-sus"
ROADS = {
    "2": ("avenida ambala", "calle 69", "calle 64", "carrera 5"),
    "19": ("avenida pedro tafur", "calle 145", "via aeropuerto"),
    "21": ("carrera 5", "carrera 2a", "calle 46", "versalles"),
    "37": ("calle 15", "calle 16", "carrera 1", "carrera 5"),
    "40": ("calle 17", "calle 42", "carrera 5", "avenida ferrocarril"),
    "50": ("avenida santa helena", "calle 42", "carrera 6", "calle 44", "avenida guabinal", "tobogan"),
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
    if road=="via aeropuerto":
        return n in ("via aeropuerto","via al aeropuerto","avenida aeropuerto","avenida al aeropuerto","via aeropuerto perales","via al aeropuerto perales","aeropuerto")
    if road=="calle 145":
        return n in ("calle 145","calle 145 variante","variante calle 145")
    if road=="carrera 2a":
        return n in ("carrera 2a","carrera 2 a","carrera 2a versalles","carrera 2 a versalles")
    if road=="avenida santa helena":
        return n in ("avenida santa helena","avenida santa elena","santa helena","santa elena")
    if road.startswith("avenida "):
        return n in (road,road.removeprefix("avenida "))
    if road.startswith("carrera "):
        return n in (road, "avenida "+road, "avenida "+road.removeprefix("carrera "))
    return n == road


def road_query():
    # OSM names and alternate names differ; use broad regex here, exact
    # normalization locally. Named roads only, no nationwide query.
    rx = "([Cc]alle|[Cc][Ll]|[Cc]arrera|[Cc]ra|[Kk]r|[Qq]uinta|[Aa]venida|[Aa]mbal|[Tt]afur|[Vv]ersalles|[Ff]errocarril|[Gg]uabinal|[Tt]obog|[Aa]eropuerto|[Vv]ariante)"
    return f'[out:json][timeout:90];way["highway"]["name"~"{rx}"]({BBOX});out body geom;'


def landmark_query():
    return f'[out:json][timeout:60];nwr["name"~"[Jj]ord[aá]n.*(9|[Ii][Xx]|[Nn]ovena)|[Vv]ersalles|[Aa]rboleda.*[Cc]ampestre|[Pp]iscinas.*[Oo]l[ií]mpic|[Tt]obog[aá]n"]({BBOX});out body center;'


def fetch_osm(query=None):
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
    req=urllib.request.Request(url,data=urllib.parse.urlencode({"data":query or road_query()}).encode(),headers=headers)
    reason="unknown"
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req,timeout=130) as res:
                data=json.load(res)
            if "remark" not in data and isinstance(data.get("elements"),list):
                return data
            reason="incomplete inventory"
        except Exception as exc:
            # Do not expose URL, credentials or body in CI logs.
            reason=f"HTTP {exc.code}" if hasattr(exc,"code") else type(exc).__name__
        if attempt<2:
            time.sleep(3*(attempt+1))
    raise RuntimeError(f"Organization Overpass query failed after 3 attempts ({reason}); endpoint hidden")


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


def landmark_points(data, pattern):
    """Read candidate named landmarks, with no arbitrary centroid promoted to a stop."""
    results=[]
    for item in data["elements"]:
        tags=item.get("tags",{})
        name=tags.get("name","")
        if not re.search(pattern,norm(name)):
            continue
        if not (tags.get("place") or tags.get("landuse") or tags.get("leisure") or tags.get("amenity") or tags.get("boundary")):
            continue
        p=item if "lat" in item else item.get("center",{})
        if "lat" in p and "lon" in p:
            results.append((name,metric((p["lon"],p["lat"]))))
    return results


def closest_junction_pairs(line, starts, ends, max_distance=45, min_span=200,max_span=4000):
    """Return geographically plausible source-splice endpoints in source order."""
    starts=clustered_junctions(starts,line)
    ends=clustered_junctions(ends,line)
    found=[]
    for akey,a in starts:
        for bkey,b in ends:
            pa,pb=Point(a),Point(b)
            if max(line.distance(pa),line.distance(pb))>max_distance:
                continue
            da,db=line.project(pa),line.project(pb)
            if not min_span<=abs(da-db)<=max_span:
                continue
            reverse=da>db
            found.append({"lo":min(da,db),"hi":max(da,db),"start":b if reverse else a,
                          "end":a if reverse else b,"reverse":reverse,
                          "source_distances":[round(line.distance(pa),1),round(line.distance(pb),1)]})
    return found


def reviewed_splice(tables,pattern,line,lo,hi,middle,description):
    """Keep the original stop IDs and source times, and remove only obsolete local visits."""
    start,end=line.interpolate(lo),line.interpolate(hi)
    if max(start.distance(Point(middle.coords[0])),end.distance(Point(middle.coords[-1])))>25:
        raise ValueError("splice endpoint more than 25m from source")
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
            raise ValueError("unaffected/terminal stop lies more than 50m from candidate")
    if len(kept)<2:
        raise ValueError("no valid stop pattern after splice")
    patch={"trip_id":tid,"expected_shape_id":pattern["source_shape_id"],
           "expected_stop_ids":[r["stop_id"] for r in rows],
           "approved":True,"source_url":SOURCE,
           "review_note":"PROVISIONAL INTERNAL PREVIEW: "+description+"; no new stop IDs or new running times; retained times are provisional.",
           "shape_lon_lat":[lonlat(p) for p in combined.coords],"stop_times":kept}
    return patch,{"trip_id":tid,"removed_stop_ids":removed,"retained_visits":len(kept),
                  "old_segment_m":round(hi-lo,1),"new_segment_m":round(middle.length,1)}


def route2_roundabout_query():
    # Tight window around Jordán IX, Calle 69 and the university corridor.
    return '[out:json][timeout:60];way["highway"]["junction"~"roundabout|circular"](4.435,-75.215,4.459,-75.185);out body geom;'


def roundabout_junctions(data,roads):
    """Use actual roundabout nodes, not a guessed intersection centroid."""
    ambala=union_road(roads,"avenida ambala")
    calle69=union_road(roads,"calle 69")
    if ambala.is_empty or calle69.is_empty:
        return []
    found=[]
    for w in data["elements"]:
        if w.get("tags",{}).get("junction") not in ("roundabout","circular"):
            continue
        coords=[metric((p["lon"],p["lat"])) for p in w.get("geometry",[])]
        if len(coords)<2:
            continue
        ring=LineString(coords)
        if max(ring.distance(ambala),ring.distance(calle69))>65:
            continue
        # The ring must be close to both named roads. Choose its actual node
        # nearest Calle 69; GraphHopper still checks the approach and order.
        idx=min(range(len(coords)),key=lambda i:Point(coords[i]).distance(calle69))
        found.append(("roundabout:"+str(w["id"]),coords[idx]))
    return found


def source_junction_evidence(line,junctions):
    return [{"id":str(n),"lon_lat":lonlat(p),"source_distance_m":round(line.distance(Point(p)),1),
             "source_progress_m":round(line.project(Point(p)),1)} for n,p in junctions]


def route40_candidate(tables,pattern,line,roads,data,other,gh):
    """Try only the documented Ferrocarril-to-Quinta portion of route 40.

    The opposing existing pattern provides a reconnection witness, not a
    replacement shape. Calle 17 remains a separate unresolved correction.
    """
    qa=route40_diagnostic(pattern,line,roads,data)
    old=union_road(roads,"avenida ferrocarril")
    fifth=union_road(roads,"carrera 5")
    landmarks=landmark_points(data,r"\bversalles\b")
    if old.is_empty or fifth.is_empty or not landmarks:
        return None,{**qa,"status":"blocked: named roads or Versalles witness missing"}
    starts=clustered_junctions(intersections(roads,"calle 42","avenida ferrocarril"),line)
    starts=[p for _,p in starts if line.distance(Point(p))<=35]
    if len(starts)!=1:
        return None,{**qa,"status":"blocked: no unique existing Calle 42/Ferrocarril traversal"}
    old_progress=line.project(Point(starts[0]))
    new=clustered_junctions(intersections(roads,"calle 42","carrera 5"),line)
    new=[p for _,p in new if line.distance(Point(p))<=35 and abs(line.project(Point(p))-old_progress)<=400]
    if len(new)!=1:
        return None,{**qa,"status":"blocked: no unique nearby Calle 42/Quinta junction"}
    new_progress=line.project(Point(new[0]))
    # Determine which side of the junction leads to Versalles in original
    # source order; both directions are independently routed.
    lp=[line.project(Point(p)) for _,p in landmarks]
    median=sorted(lp)[len(lp)//2]
    direction=1 if median>old_progress else -1
    if abs(median-old_progress)<100:
        return None,{**qa,"status":"blocked: Versalles source order unclear"}
    # Reconnect at an unchanged portion where the opposing source pattern
    # agrees geographically, after passing the Versalles witness.
    reconnections=[]
    for step in range(0,701,25):
        d=median+direction*step
        if not 80<d<line.length-80 or abs(d-new_progress)<250:
            continue
        p=line.interpolate(d)
        if p.distance(other)<=35 and min(p.distance(Point(w)) for _,w in landmarks)<=650:
            reconnections.append(d)
    if not reconnections:
        return None,{**qa,"status":"blocked: no shared source reconnection beyond Versalles"}
    # Require explicit continuation along Quinta toward Versalles. Candidate
    # road nodes are actual OSM nodes on the named street, not POI centers.
    nodes=[]
    for _,ns,_ in roads.get("carrera 5",[]):
        for _,p in ns.items():
            near=min(Point(p).distance(Point(w)) for _,w in landmarks)
            distance=Point(p).distance(Point(new[0]))
            if near<=350 and 100<=distance<=1000:
                nodes.append((near,p))
    vias=[]
    for _,p in sorted(nodes):
        if all(Point(p).distance(Point(q))>90 for q in vias):
            vias.append(p)
        if len(vias)>=3:
            break
    qa["reconnection_count"]=len(reconnections)
    qa["quinta_witnesses"]=len(vias)
    if not vias:
        return None,{**qa,"status":"blocked: no Quinta road witness toward Versalles"}
    # The source anchor is upstream of the Quinta intersection, not the
    # old Ferrocarril turn. Preserve unchanged source outside the splice.
    upstream=new_progress-direction*80
    downstream=reconnections[0]
    lo,hi=sorted((upstream,downstream))
    if lo<=0 or hi>=line.length:
        return None,{**qa,"status":"blocked: splice approaches source terminal"}
    original=substring(line,lo,hi)
    old_fer=coverage(original,old)*original.length
    if old_fer<40:
        return None,{**qa,"status":"blocked: no meaningful Ferrocarril segment in source splice"}
    valid=[]
    rejections=[]
    for v in vias:
        order=[new[0],v] if direction==1 else [v,new[0]]
        try:
            mid=LineString([metric(p) for p in gh.route([lonlat(line.interpolate(lo).coords[0]),
                *[lonlat(p) for p in order],lonlat(line.interpolate(hi).coords[0])])["coordinates"]])
            pts=[Point(p) for p in order]
            if any(mid.distance(p)>20 for p in pts) or mid.project(pts[0])>=mid.project(pts[1]):
                raise ValueError("Quinta vias absent or out of order")
            named=substring(mid,mid.project(pts[0]),mid.project(pts[1]))
            if coverage(named,fifth)<0.80:
                raise ValueError("candidate does not follow Quinta")
            new_fer=coverage(mid,old)*mid.length
            if new_fer>0.3*old_fer:
                raise ValueError("candidate still follows too much Ferrocarril")
            if mid.length>2.2*original.length:
                raise ValueError("excessive detour")
            patch,result=reviewed_splice(tables,pattern,line,lo,hi,mid,
                "route 40 Calle 42/Ferrocarril to Quinta toward Versalles only; Calle 17 correction still pending")
            apply_reviewed_patterns(tables,{"source_sha256":SOURCE_SHA,"new_stops":[],"patterns":[patch]},SOURCE_SHA)
            valid.append((mid.length,patch,{**result,"old_ferrocarril_m":round(old_fer,1),"new_ferrocarril_m":round(new_fer,1),
                "quinta_coverage":round(coverage(named,fifth),3)}))
        except (ValueError,RuntimeError) as exc:
            rejections.append(str(exc))
    qa["rejections"]=rejections
    if not valid:
        return None,{**qa,"status":"blocked: no candidate passed road and stop gates"}
    _,patch,result=min(valid,key=lambda x:x[0])
    return patch,{**qa,**result,"status":"provisional_partial_correction_passed","calle17_pending":True}


def route2_candidates(tables,pattern,line,roads,data,gh):
    # The announcement specifies Ambalá/Calle 69 -> Jordán etapa 9 ->
    # Calle 64/Carrera Quinta. A named neighborhood witness must be available;
    # it is NOT used as a boarding point or arbitrary waypoint.
    landmarks=landmark_points(data,r"jordan.*(?:\b9\b|\bix\b|novena)")
    start=intersections(roads,"avenida ambala","calle 69")
    direct_count=len(start)
    if not start:
        start=roundabout_junctions(data,roads)
    end=intersections(roads,"calle 64","carrera 5")
    pairs=closest_junction_pairs(line,start,end,max_distance=60,max_span=3500)
    report={"trip_id":pattern["source_trip_id"],"ambala_69_direct_junctions":direct_count,"ambala_69_junctions":len(start),
            "ambala_69_evidence":source_junction_evidence(line,start),"calle64_quinta_evidence":source_junction_evidence(line,end),
            "calle64_quinta_junctions":len(end),"source_pairs":len(pairs),
            "jordan9_landmarks":[{"name":n,"osm_lon_lat":lonlat(p)} for n,p in landmarks],
            "rejections":[]}
    if not landmarks:
        report["status"]="blocked: no OSM Jordán 9 witness"
        return None,report
    if len(pairs)!=1:
        report["status"]="blocked: source splice ambiguous or missing"
        return None,report
    p=pairs[0]
    # Require the route to enter the named neighborhood (within 200m of its
    # mapped representative point) and to follow the specified streets near
    # their junctions. If the shortest road fails, do not claim a match.
    lo=max(0,p["lo"]-80);hi=min(line.length,p["hi"]+80)
    if lo==0 or hi==line.length:
        report["status"]="blocked: change at terminal"
        return None,report
    try:
        # Enumerate candidate OSM road nodes in neighborhood rather than send
        # a non-road neighborhood centroid to GraphHopper.
        nearby=[]
        for key in ("calle 69","calle 64"):
            for _,ns,_ in roads.get(key,[]):
                for _,xy in ns.items():
                    dist=min(Point(xy).distance(Point(w)) for _,w in landmarks)
                    if dist<=200 and min(Point(xy).distance(Point(p[k])) for k in ("start","end"))>30:
                        nearby.append((dist,xy,key))
        nearby=sorted(nearby)
        witnesses=[]
        for _,xy,key in nearby:
            if all(Point(xy).distance(Point(w))>80 for w in witnesses):
                witnesses.append(xy)
            if len(witnesses)>=4:
                break
        if not witnesses:
            raise ValueError("no named-road waypoint near Jordán 9")
        valid=[]
        for w in witnesses:
            try:
                coords=gh.route([lonlat(line.interpolate(lo).coords[0]),lonlat(p["start"]),lonlat(w),
                                 lonlat(p["end"]),lonlat(line.interpolate(hi).coords[0])])["coordinates"]
                middle=LineString([metric(v) for v in coords])
                via=[Point(p["start"]),Point(w),Point(p["end"])]
                if any(middle.distance(v)>20 for v in via):
                    raise ValueError("required via missing")
                progress=[middle.project(v) for v in via]
                if not progress[0]<progress[1]<progress[2]:
                    raise ValueError("required via order incorrect")
                if middle.length>2.2*(hi-lo):
                    raise ValueError("excessive detour")
                if min(middle.distance(Point(w)) for _,w in landmarks)>200:
                    raise ValueError("Jordán 9 not reached")
                corridor=substring(middle,progress[0],progress[2])
                # At least 40m on each named road, not just touching at a junction.
                if any(coverage(corridor,union_road(roads,key))*corridor.length<40 for key in ("calle 69","calle 64")):
                    raise ValueError("missing Calle 69 or Calle 64 alignment")
                patch,qa=reviewed_splice(tables,pattern,line,lo,hi,middle,"official Ambalá/Calle 69–Jordán 9–Calle 64/Carrera Quinta change, OSM witness and GraphHopper")
                apply_reviewed_patterns(tables,{"source_sha256":SOURCE_SHA,"new_stops":[],"patterns":[patch]},SOURCE_SHA)
                valid.append((middle.length,patch,qa))
            except (ValueError,RuntimeError) as exc:
                report["rejections"].append(str(exc))
        if not valid:
            raise ValueError("no candidate met the geometry/stop gates")
        valid.sort(key=lambda t:t[0])
        _,patch,qa=valid[0]
        report.update(status="provisional_preview_candidate_passed",**qa,valid_candidates=len(valid))
        return patch,report
    except (ValueError,RuntimeError) as exc:
        report.update(status="blocked",detail=str(exc))
        return None,report


def route40_diagnostic(pattern,line,roads,data):
    # Route 40 has two distinct changes. Do not equate a nearest Calle 17
    # street with an old terminus, nor assume which direction is affected.
    ferrocarril=union_road(roads,"avenida ferrocarril")
    fifth=union_road(roads,"carrera 5")
    starts=intersections(roads,"calle 42","avenida ferrocarril")
    new=intersections(roads,"calle 42","carrera 5")
    versalles=landmark_points(data,r"\bversalles\b")
    return {"trip_id":pattern["source_trip_id"],"calle42_ferrocarril":[{"lon_lat":lonlat(p),"source_distance_m":round(line.distance(Point(p)),1),"source_progress_m":round(line.project(Point(p)),1)} for _,p in starts],
            "calle42_quinta":[{"lon_lat":lonlat(p),"source_distance_m":round(line.distance(Point(p)),1),"source_progress_m":round(line.project(Point(p)),1)} for _,p in new],
            "versalles":[{"name":n,"lon_lat":lonlat(p),"source_distance_m":round(line.distance(Point(p)),1),"source_progress_m":round(line.project(Point(p)),1)} for n,p in versalles],
            "old_calle17_terminal_distance_m":None if union_road(roads,"calle 17").is_empty else round(min(Point(line.coords[0]).distance(union_road(roads,"calle 17")),Point(line.coords[-1]).distance(union_road(roads,"calle 17"))),1),
            "status":"pending separate Calle 17 removal and verified Versalles reconnection"}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=Path("build/october-corridors"))
    parser.add_argument("--require-route37",action="store_true",help="Fail if the previously accepted provisional route 37 cannot be regenerated")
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
    if not roads.get("calle 15") or not roads.get("calle 16"):
        raise RuntimeError("Named-road query did not return usable way geometry")
    try:
        landmarks=fetch_osm(landmark_query())
    except RuntimeError:
        landmarks={"elements":[]}
    try:
        rings=fetch_osm(route2_roundabout_query())
    except RuntimeError:
        rings={"elements":[]}
    data={"elements":data["elements"]+landmarks["elements"]+rings["elements"]}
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
    from legal_corridor_batch import route19_candidate, remaining_landmark_evidence, legal_chain_candidate
    report["route19"]=[]
    report["route21"]=[]
    report["route50"]=[]
    report["route2"]=[]
    report["route40"]=[]
    for p in patterns:
        line=lines[p["source_trip_id"]]
        if p["route"]=="19":
            try:
                gh=GraphHopper(os.environ["GRAPHHOPPER_URL"],profile=os.getenv("GRAPHHOPPER_PROFILE","bus"))
                patch,qa=route19_candidate(tables,p,line,roads,data,gh)
                if patch:
                    trial={**review,"patterns":review["patterns"]+[patch]}
                    apply_reviewed_patterns(tables,trial,SOURCE_SHA)
                    review=trial
                report["route19"].append(qa)
            except (ValueError,RuntimeError,KeyError) as exc:
                report["route19"].append({"trip_id":p["source_trip_id"],"status":"blocked","detail":str(exc)})
        elif p["route"] in ("21","50"):
            try:
                gh=GraphHopper(os.environ["GRAPHHOPPER_URL"],profile=os.getenv("GRAPHHOPPER_PROFILE","bus"))
                patch,qa=legal_chain_candidate(tables,p,line,roads,data,gh)
                if patch:
                    trial={**review,"patterns":review["patterns"]+[patch]}
                    apply_reviewed_patterns(tables,trial,SOURCE_SHA)
                    review=trial
                report["route"+p["route"]].append(qa)
            except (ValueError,RuntimeError,KeyError) as exc:
                report["route"+p["route"]].append({"trip_id":p["source_trip_id"],"status":"blocked","detail":str(exc)})
        elif p["route"]=="2":
            # Parked until the exact legal street sequence is available.
            report["route2"].append({"trip_id":p["source_trip_id"],"status":"parked: source 576–634m from new roundabout"})
            continue
        elif p["route"]=="40":
            report["route40"].append({"trip_id":p["source_trip_id"],"status":"parked: earlier candidates did not follow Quinta"})
            continue
    report["provisional_pattern_count"]=len(review["patterns"])
    (args.out/"corridor_report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    (args.out/"provisional_pattern_review.json").write_text(json.dumps(review,indent=2)+"\n")
    print(json.dumps(report,ensure_ascii=False,indent=2))
    print("PROVISIONAL PATTERNS:",len(review["patterns"]))
    if args.require_route37 and not any(p["trip_id"]=="TRIP_R48" for p in review["patterns"]):
        raise RuntimeError("Previously passing route 37 candidate could not be regenerated")


if __name__=="__main__":
    main()
