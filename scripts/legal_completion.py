#!/usr/bin/env python3
"""One bounded completion pass for every legal October route and outstanding case.

Legal OCR establishes street order, not stop authorizations. Only existing
visits can be retained or removed inside a documented changed segment.
No conditional branch is applied to an unconditional template.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import math
import os
import re
import urllib.request
from pathlib import Path

from shapely.geometry import LineString, Point, box
from shapely.ops import nearest_points, substring, unary_union

from october_corridors import (metric, lonlat, norm, coverage, fetch_osm,
    source_line, reviewed_splice, GraphHopper, SOURCE_URL, SOURCE_SHA, HEADERS,
    source_tables, manifest)
from reviewed_patterns import apply_reviewed_patterns

ROOT=Path(__file__).resolve().parents[1]
SPEC=ROOT/"research/legal_completion_cases.json"
BBOX="4.375,-75.275,4.478,-75.125"


def canonical(name):
    n=norm(str(name))
    n=re.sub(r"^calle\s+(\d+)\s+([a-z])\b",r"calle \1\2",n)
    n=re.sub(r"^carrera\s+(\d+)\s+([a-z])\b",r"carrera \1\2",n)
    n=re.sub(r"^cll\s+","calle ",n)
    return n


def aliases(name,key):
    n=canonical(name)
    if n==key:
        return True
    special={
        "avenida ambala":{"ambala","avenida ambala"},
        "avenida jordan":{"jordan","avenida jordan","avenida del jordan","avenida jordan carrera 5","avenida jordan cra 5"},
        "avenida 69":{"avenida 69","av 69","calle 69","avenida calle 69"},
        "avenida pedro tafur":{"pedro tafur","avenida pedro tafur"},
        "avenida santa helena":{"santa helena","santa elena","avenida santa helena","avenida santa elena"},
        "avenida guabinal":{"guabinal","avenida guabinal","avenida el guabinal"},
        "avenida ferrocarril":{"ferrocarril","avenida ferrocarril","avenida del ferrocarril"},
        "via aeropuerto":{"via aeropuerto","via al aeropuerto","avenida aeropuerto","avenida al aeropuerto","via aeropuerto perales","via al aeropuerto perales","aeropuerto","via perales"},
        "calle 145":{"calle 145","calle 145 variante","variante calle 145"},
        "carrera 2a":{"carrera 2a","carrera 2 a","carrera 2a versalles","carrera 2 a versalles"},
        "carrera 5":{"carrera 5","avenida 5","avenida carrera 5","avenida jordan carrera 5"},
    }
    return n in special.get(key,set())


def query_named():
    # One city query, only named highways and alternative names.  Avoid
    # combining 'geom' and 'center' output modes (which loses road geometry).
    return f'[out:json][timeout:120];(way["highway"]["name"]({BBOX});way["highway"]["alt_name"]({BBOX});way["highway"]["official_name"]({BBOX}););out body geom;'


def query_stops():
    return f'[out:json][timeout:90];(nwr["highway"="bus_stop"]({BBOX});nwr["public_transport"="platform"]({BBOX});nwr["public_transport"="stop_position"]({BBOX}););out body center;'


def query_relations():
    return f'[out:json][timeout:90];relation["type"="route"]["route"="bus"]({BBOX});out tags;'


def road_features(data):
    result=[]
    seen=set()
    for w in data["elements"]:
        if w.get("type")!="way" or w["id"] in seen:
            continue
        tags=w.get("tags",{})
        if tags.get("highway") in ("footway","path","steps","cycleway","pedestrian","construction","proposed","track"):
            continue
        pts=[metric((p["lon"],p["lat"])) for p in w.get("geometry",[])]
        if len(pts)<2 or len(pts)!=len(w.get("nodes",[])):
            continue
        names=[]
        for k in ("name","alt_name","official_name","loc_name"):
            names.extend(x.strip() for x in tags.get(k,"").split(";") if x.strip())
        if not names:
            continue
        seen.add(w["id"])
        result.append((w["id"],names,dict(zip(w["nodes"],pts)),LineString(pts)))
    return result


def indexed_roads(features,keys):
    roads=collections.defaultdict(list)
    for wid,names,nodes,line in features:
        for key in keys:
            if any(aliases(n,key) for n in names):
                roads[key].append((wid,nodes,line))
    return roads


def union(roads,key):
    return unary_union([line for _,_,line in roads.get(key,[])])


def local_bounds(raw):
    if not raw:
        return None
    south,west,north,east=raw
    a=metric((west,south));b=metric((east,north))
    return box(a[0],a[1],b[0],b[1])


def close_pairs(roads,a,b,source,region=None):
    """Actual shared junctions and bounded connector candidates.

    Each candidate retains BOTH actual road points, rather than inventing a
    midpoint. GraphHopper must prove a drivable connector between them.
    """
    left=roads.get(a,[]);right=roads.get(b,[])
    out=[]
    for wa,na,la in left:
        for wb,nb,lb in right:
            if wa==wb:
                continue
            if la.distance(lb)>90:
                continue
            shared=na.keys() & nb.keys()
            if shared:
                pts=[(Point(na[n]),Point(nb[n]),"shared:"+str(n)) for n in shared]
            else:
                p,q=nearest_points(la,lb)
                pts=[(p,q,"connector:"+str(wa)+":"+str(wb))]
            for p,q,kind in pts:
                if region is not None and not (region.covers(p) and region.covers(q)):
                    continue
                if max(p.distance(source),q.distance(source))>1250:
                    continue
                out.append((p,q,kind))
    out.sort(key=lambda t:(t[0].distance(t[1]),t[0].distance(source)+t[1].distance(source),t[2]))
    kept=[]
    for row in out:
        if all(max(row[0].distance(x[0]),row[1].distance(x[1]))>25 for x in kept):
            kept.append(row)
        if len(kept)>=20:
            break
    return kept


def chain_options(groups,source):
    """Bounded beam over adjacent road junctions, avoiding arbitrary city-wide joins."""
    beam=[([],0.0)]
    for group in groups:
        next_beam=[]
        for seq,cost in beam:
            for a,b,kind in group:
                gap=a.distance(b)
                dist=seq[-1][1].distance(a) if seq else 0
                if seq and not 15<=dist<=2400:
                    continue
                if seq and any(a.distance(x[0])<15 for x in seq):
                    continue
                next_beam.append((seq+[(a,b,kind)],cost+gap*2+dist+0.18*(a.distance(source)+b.distance(source))))
        beam=sorted(next_beam,key=lambda x:x[1])[:40]
        if not beam:
            break
    return beam


def anchor_choices(line,road,near,side):
    """Find old shape points on the same legally named outer road.

    Allows a diversion hundreds of meters from the OLD shape, but does not
    relax the 50m boarding-stop check. Source anchor is itself on the old
    source and on the legal road corridor, with direction checked below.
    """
    if road.is_empty:
        return []
    found=[]
    step=20
    for i in range(math.ceil(line.length/step)+1):
        d=min(line.length,i*step)
        if not 30<d<line.length-30:
            continue
        p=line.interpolate(d)
        if p.distance(road)>22 or p.distance(near)>900:
            continue
        # Prefer an anchor before/after junction projection when meaningful.
        proj=line.project(near)
        if side=="start" and d>proj+250:
            continue
        if side=="end" and d<proj-250:
            continue
        found.append((d,p,p.distance(near)+p.distance(road)*2))
    found.sort(key=lambda x:x[2])
    kept=[]
    for row in found:
        if all(abs(row[0]-x[0])>=100 for x in kept):
            kept.append(row)
        if len(kept)>=4:
            break
    return kept


def route_in_chunks(gh,points):
    coords=[]
    for i in range(0,len(points)-1,10):
        part=points[i:i+11]
        result=gh.route([lonlat(p.coords[0]) for p in part])
        xy=[metric(v) for v in result["coordinates"]]
        if coords and Point(coords[-1]).distance(Point(xy[0]))>25:
            raise ValueError("GraphHopper chunk gap >25m")
        coords.extend(xy[1:] if coords and xy[0]==coords[-1] else xy)
    return LineString(coords)


def ordered_progress(line,points,limit=20):
    """Monotonic occurrence search handles an intersection visited twice."""
    progress=[]
    previous=-0.01
    coords=list(line.coords)
    cumulative=0.0
    segments=[]
    for a,b in zip(coords,coords[1:]):
        seg=LineString([a,b])
        segments.append((cumulative,seg))
        cumulative+=seg.length
    for p in points:
        options=[]
        for base,seg in segments:
            if base+seg.length+0.01<previous:
                continue
            if p.distance(seg)<=limit:
                d=base+seg.project(p)
                if d+0.01>=previous:
                    options.append((p.distance(seg),d))
        if not options:
            raise ValueError("legal via not reached in order")
        # Earliest eligible occurrence within the 20m gate, then nearest
        # among occurrences in the same local cluster.
        first=min(d for _,d in options)
        best=min((e,d) for e,d in options if d<=first+30)[1]
        previous=best
        progress.append(best)
    return progress


def choose_route(tables,pattern,line,roads,case,gh):
    keys=case["chain"]
    qa={"case":case["id"],"trip_id":pattern["source_trip_id"],"page":case["page"],
        "chain":keys,"policy":case["policy"],"status":"blocked"}
    if not keys:
        return None,{**qa,"status":"external_evidence_required","reason":case.get("reason")}
    region=local_bounds(case.get("bbox"))
    unions={k:union(roads,k) for k in set(keys)}
    qa["named_ways"]={k:len(roads.get(k,[])) for k in keys}
    missing=[k for k in keys if unions[k].is_empty]
    if missing:
        return None,{**qa,"reason":"missing named roads: "+", ".join(missing)}
    groups=[close_pairs(roads,a,b,line,region) for a,b in zip(keys,keys[1:])]
    qa["junction_counts"]=[len(x) for x in groups]
    if any(not x for x in groups):
        return None,{**qa,"reason":"missing adjacent road junction or bounded connector"}
    beam=chain_options(groups,line)
    qa["coherent_chain_count"]=len(beam)
    if not beam:
        return None,{**qa,"reason":"no coherent local street sequence"}
    if case["policy"] in ("audit_only","existing","conditional_only"):
        return None,{**qa,"status":"geometry_evidence_only","reason":case.get("reason")}
    candidates=[]
    for seq,cost in beam[:12]:
        starts=anchor_choices(line,unions[keys[0]],seq[0][0],"start")
        ends=anchor_choices(line,unions[keys[-1]],seq[-1][1],"end")
        for a,p,c1 in starts:
            for b,q,c2 in ends:
                if not 150<=b-a<=6000:
                    continue
                direct=p.distance(seq[0][0])+sum(x.distance(y) for x,y,_ in seq)+sum(x[1].distance(y[0]) for x,y in zip(seq,seq[1:]))+seq[-1][1].distance(q)
                if not direct<=2.4*(b-a):
                    continue
                candidates.append((cost+c1+c2+0.25*abs(direct-(b-a)),a,b,p,q,seq))
    qa["source_anchor_candidates"]=len(candidates)
    if not candidates:
        return None,{**qa,"reason":"no direction-compatible source anchors on legal roads"}
    candidates.sort(key=lambda x:x[0])
    # Deduplicate near-identical anchor/junction choices; try a bounded
    # set. A materially different second solution remains a blocker.
    selected=[]
    for c in candidates:
        if any(abs(c[1]-x[1])<80 and abs(c[2]-x[2])<80 and
               all(max(a[0].distance(b[0]),a[1].distance(b[1]))<70 for a,b in zip(c[5],x[5])) for x in selected):
            continue
        selected.append(c)
        if len(selected)>=4:
            break
    rejections=[]
    valid=[]
    for _,lo,hi,start,end,seq in selected:
        # Keep road-specific interval endpoints, including two distinct
        # points for a short unnamed connector. Consecutive duplicates OK
        # in the witness list but omit them from the router request.
        witness=[start]
        for a,b,_ in seq:
            witness.extend((a,b))
        witness.append(end)
        points=[]
        for p in witness:
            if not points or p.distance(points[-1])>2:
                points.append(p)
        if len(points)<2:
            continue
        try:
            original=substring(line,lo,hi)
            try:
                old_progress=ordered_progress(original,witness)
                old_ratios=[coverage(substring(original,old_progress[2*i],old_progress[2*i+1]),unions[key])
                            for i,key in enumerate(keys) if old_progress[2*i+1]-old_progress[2*i]>=30]
                if len(old_ratios)==len(keys) and min(old_ratios)>=0.85:
                    return None,{**qa,"status":"source_already_matches_legal_subsequence",
                                 "old_street_coverage":[round(r,3) for r in old_ratios]}
            except ValueError:
                pass
            mid=route_in_chunks(gh,points)
            if mid.length>2.2*(hi-lo) or mid.length<0.25*(hi-lo):
                raise ValueError("implausible changed segment length")
            progress=ordered_progress(mid,witness)
            ratios=[]
            for i,key in enumerate(keys):
                a,b=progress[2*i],progress[2*i+1]
                if b-a<25:
                    raise ValueError("named road leg too short to establish coverage")
                ratio=coverage(substring(mid,a,b),unions[key])
                if ratio<(0.75 if i in (0,len(keys)-1) else 0.85):
                    raise ValueError("road coverage insufficient: "+key+" "+str(round(ratio,3)))
                ratios.append(round(ratio,3))
            connectors=[progress[2*i+2]-progress[2*i+1] for i in range(len(seq))]
            if any(x>200 for x in connectors):
                raise ValueError("unnamed connector detour >200m")
            patch,result=reviewed_splice(tables,pattern,line,lo,hi,mid,
                "Resolution 005549 page "+str(case["page"])+"; legal OCR street sequence; "+
                " / ".join(keys)+"; actual named-road anchors and GraphHopper bus, pending visual/boarding review")
            patch["source_url"]=json.loads(SPEC.read_text())["source"]
            apply_reviewed_patterns(tables,{"source_sha256":SOURCE_SHA,"new_stops":[],"patterns":[patch]},SOURCE_SHA)
            valid.append((mid.length,patch,{**result,"street_coverage":ratios,
                "max_connector_m":round(max(connectors,default=0),1),
                "source_anchor_distances_m":[round(start.distance(unions[keys[0]]),1),round(end.distance(unions[keys[-1]]),1)]},
                lo,hi,mid))
        except (ValueError,RuntimeError) as exc:
            rejections.append(str(exc))
    qa["rejections"]=rejections
    if not valid:
        return None,{**qa,"reason":"no candidate passed all named-road, anchor and boarding gates"}
    valid.sort(key=lambda x:x[0])
    best=valid[0]
    for v in valid[1:]:
        # Same corridor with alternative anchor lengths is OK. Separate
        # street alignments or substantially different splice endpoints are not.
        if abs(v[3]-best[3])>350 or abs(v[4]-best[4])>350 or v[5].hausdorff_distance(best[5])>400:
            return None,{**qa,"reason":"multiple materially different passing alternatives"}
    return best[1],{**qa,**best[2],"status":"provisional_preview_candidate_passed"}


def geographic_stop_labels(tables,features,osm):
    """Describe location of original placeholder stops, not official names.

    Never move points, merge stops, copy physical sign IDs or assert service.
    Require unique nearby road (or named OSM boarding feature).
    """
    platforms=[]
    for item in osm.get("elements",[]):
        t=item.get("tags",{})
        name=t.get("name","").strip()
        p=item if "lat" in item else item.get("center",{})
        if name and "lat" in p and "lon" in p and not re.fullmatch(r"[\d\s-]+",name):
            platforms.append((item["type"],item["id"],name,Point(metric((p["lon"],p["lat"])))))
    labels=[];unresolved=[]
    for stop in tables["stops.txt"]:
        if "marcador de local" not in stop["stop_name"].lower():
            continue
        sid=stop["stop_id"]
        p=Point(metric((float(stop["stop_lon"]),float(stop["stop_lat"]))))
        nearby=sorted((p.distance(q),typ,oid,name) for typ,oid,name,q in platforms if p.distance(q)<=20)
        if nearby and (len(nearby)==1 or all(x[3]==nearby[0][3] for x in nearby)):
            d,typ,oid,name=nearby[0]
            labels.append({"stop_id":sid,"stop_name":name+" (referencia OSM)","approved":"yes",
                           "source_url":f"https://www.openstreetmap.org/{typ}/{oid}","basis":"geographic_reference_not_official_name","distance_m":round(d,1)})
            continue
        candidates={}
        for wid,names,_,line in features:
            d=p.distance(line)
            if d>18:
                continue
            name=names[0]
            key=canonical(name)
            old=candidates.get(key)
            if old is None or d<old[0]:
                candidates[key]=(d,wid,name)
        ranked=sorted(candidates.values())
        if ranked and (len(ranked)==1 or ranked[1][0]-ranked[0][0]>=8):
            d,wid,name=ranked[0]
            labels.append({"stop_id":sid,"stop_name":"Paradero en "+name,"approved":"yes",
                           "source_url":f"https://www.openstreetmap.org/way/{wid}","basis":"descriptive_street_label_not_official_name","distance_m":round(d,1)})
        else:
            unresolved.append(sid)
    return labels,unresolved


def route22_stop64_candidate(tables,gh):
    """Repair the one documented upstream stop-to-shape warning, fail closed.

    The pinned source explicitly serves stop 64 in R31 and four other
    patterns. Preserve all original stop visits, IDs, positions and times.
    Only splice the affected segment via the preceding and following stops.
    """
    pattern=next(p for p in manifest(tables,{"22"})["patterns"]
                 if p["source_trip_id"]=="TRIP_R31")
    qa={"route":"22","trip_id":"TRIP_R31","stop_id":"64","status":"blocked"}
    if pattern["source_shape_id"]!="31":
        return None,{**qa,"reason":"source shape identity changed"}
    rows=sorted((r for r in tables["stop_times.txt"] if r["trip_id"]=="TRIP_R31"),
                key=lambda r:int(r["stop_sequence"]))
    ids=[r["stop_id"] for r in rows]
    if ids.count("64")!=1:
        return None,{**qa,"reason":"source visit identity changed"}
    i=ids.index("64")
    if i<1 or i>=len(ids)-1 or ids[i-1:i+2]!=["72","64","63"]:
        return None,{**qa,"reason":"source neighbor order changed"}
    stops={r["stop_id"]:r for r in tables["stops.txt"]}
    coords={k:Point(metric((float(stops[k]["stop_lon"]),float(stops[k]["stop_lat"])))) for k in ids}
    line=source_line(tables,"31")
    before,target,after=[coords[k] for k in ids[i-1:i+2]]
    qa["old_stop_distance_m"]=round(line.distance(target),2)
    if line.distance(target)<=50:
        return None,{**qa,"status":"already_within_50m"}
    if max(before.distance(line),after.distance(line))>50:
        return None,{**qa,"reason":"neighboring stops do not provide safe source anchors"}
    a,b=line.project(before),line.project(after)
    if not 100<=b-a<=1800:
        return None,{**qa,"reason":"no unique ordered local source segment"}
    valid=[];rejections=[]
    for margin in (30,60,100):
        lo=max(0,a-margin);hi=min(line.length,b+margin)
        if lo<=0 or hi>=line.length:
            continue
        start,end=line.interpolate(lo),line.interpolate(hi)
        try:
            mid=route_in_chunks(gh,[start,before,target,after,end])
            if max(start.distance(Point(mid.coords[0])),end.distance(Point(mid.coords[-1])))>25:
                raise ValueError("splice snap gap exceeds 25m")
            if mid.length>2.2*(hi-lo) or mid.length<0.5*(hi-lo):
                raise ValueError("implausible local detour length")
            ordered_progress(mid,[start,before,target,after,end],limit=25)
            if mid.distance(target)>25:
                raise ValueError("target boarding point more than 25m from candidate")
            patch,result=reviewed_splice(tables,pattern,line,lo,hi,mid,
                "Pinned source route 22 stop 64 validator warning; GraphHopper via existing ordered stops 72,64,63; no new stop or time")
            patch["source_url"]=SOURCE_URL
            if result["removed_stop_ids"] or [r["stop_id"] for r in patch["stop_times"]]!=ids:
                raise ValueError("candidate would remove or reorder an existing stop")
            apply_reviewed_patterns(tables,{"source_sha256":SOURCE_SHA,"new_stops":[],"patterns":[patch]},SOURCE_SHA)
            valid.append((mid.length,patch,{**qa,**result,"status":"provisional_preview_candidate_passed",
                "new_stop_distance_m":round(mid.distance(target),2)}))
        except (ValueError,RuntimeError) as exc:
            rejections.append(str(exc))
    if not valid:
        return None,{**qa,"reason":"no safe stop-preserving candidate","rejections":rejections}
    _,patch,qa=min(valid,key=lambda x:x[0])
    return patch,qa


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=Path("build/october-corridors"))
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    spec=json.loads(SPEC.read_text())
    review_path=args.out/"provisional_pattern_review.json"
    review=json.loads(review_path.read_text())
    req=urllib.request.Request(SOURCE_URL,headers=HEADERS)
    with urllib.request.urlopen(req,timeout=90) as res:
        tables=source_tables(res.read())
    patterns=manifest(tables,{x["route"] for x in spec["cases"]})["patterns"]
    lines={p["source_trip_id"]:source_line(tables,p["source_shape_id"]) for p in patterns}
    data=fetch_osm(query_named())
    features=road_features(data)
    if not features:
        raise RuntimeError("No named road geometry returned")
    roads=indexed_roads(features,{r for c in spec["cases"] for r in c["chain"]})
    gh=GraphHopper(os.environ["GRAPHHOPPER_URL"],profile=os.getenv("GRAPHHOPPER_PROFILE","bus"))
    profile=gh.check_bus_profile()
    already={x["trip_id"] for x in review["patterns"]}
    results=[]
    for case in spec["cases"]:
        ps=[p for p in patterns if p["route"]==case["route"]]
        if not ps:
            results.append({"case":case["id"],"route":case["route"],"status":"no_source_pattern"})
        for p in ps:
            tid=p["source_trip_id"]
            if tid in already and case["policy"]=="preview":
                results.append({"case":case["id"],"route":case["route"],"trip_id":tid,
                                "status":"existing_provisional_patch_preserved"})
                continue
            patch,qa=choose_route(tables,p,lines[tid],roads,case,gh)
            qa["route"]=case["route"]
            if patch:
                trial={**review,"patterns":review["patterns"]+[patch]}
                try:
                    apply_reviewed_patterns(tables,trial,SOURCE_SHA)
                except ValueError as exc:
                    qa.update(status="blocked",reason=str(exc))
                else:
                    review=trial
                    already.add(tid)
            results.append(qa)
            # Concise log for remote review; not a redistribution of shapes.
            print(json.dumps(qa,ensure_ascii=False),flush=True)
    try:
        patch,warning_qa=route22_stop64_candidate(tables,gh)
        if patch:
            trial={**review,"patterns":review["patterns"]+[patch]}
            apply_reviewed_patterns(tables,trial,SOURCE_SHA)
            review=trial
            already.add(patch["trip_id"])
    except (ValueError,RuntimeError,KeyError,StopIteration) as exc:
        warning_qa={"route":"22","trip_id":"TRIP_R31","status":"blocked","reason":str(exc)}
    print("SOURCE_SHAPE_WARNING_QA",json.dumps(warning_qa,ensure_ascii=False),flush=True)
    try:
        osm=fetch_osm(query_stops())
        labels,unresolved=geographic_stop_labels(tables,features,osm)
        osm_stop_count=len(osm["elements"])
        stop_status="queried"
    except RuntimeError as exc:
        labels=[];unresolved=[s["stop_id"] for s in tables["stops.txt"] if "marcador de local" in s["stop_name"].lower()]
        osm_stop_count=None
        stop_status=str(exc)
    try:
        rel=fetch_osm(query_relations())
        bus_relations=[{"id":r["id"],"ref":r.get("tags",{}).get("ref"),"name":r.get("tags",{}).get("name")}
                       for r in rel["elements"]]
        relation_status="queried"
    except RuntimeError as exc:
        bus_relations=[];relation_status=str(exc)
    with (args.out/"geographic_stop_labels.csv").open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=["stop_id","stop_name","approved","source_url","basis","distance_m"])
        writer.writeheader();writer.writerows(labels)
    # Retain exact source stop IDs and geometry in local CI only; names are
    # descriptive and not physical paradero sign identity.
    review_path.write_text(json.dumps(review,indent=2)+"\n")
    report={"legal_source":spec["source"],"legal_evidence":spec["evidence"],"profile":profile,
        "legal_routes":sorted({c["route"] for c in spec["cases"] if c["page"]},key=int),
        "audit_cases":len(spec["cases"]),"case_results":results,
        "source_shape_warning_qa":warning_qa,
        "applied_provisional_patterns":sorted(already),"named_road_features":len(features),
        "osm_stop_query":stop_status,"osm_public_transport_objects":osm_stop_count,
        "geographic_placeholder_labels":len(labels),"unresolved_placeholder_names":len(unresolved),
        "osm_bus_relation_query":relation_status,"osm_bus_relations":bus_relations,
        "missing_services":spec["missing_services"],
        "publication_ready":False,
        "remaining_external_evidence":["upstream redistribution permission","official route/stop cross-reference and physical boarding positions",
            "visual confirmation of legal OCR and changed route alignments","conditional branch operating status and departure alignment",
            "exact feeder schedules and route 4/39 service evidence","unavailable 2024/2026 clock amendments","2027 fares not yet established"]}
    (args.out/"completion_report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print("COMPLETION_COUNTS",json.dumps({k:report[k] for k in ("audit_cases","applied_provisional_patterns","named_road_features","osm_public_transport_objects","geographic_placeholder_labels","unresolved_placeholder_names","osm_bus_relations")},ensure_ascii=False))
if __name__=="__main__":
    main()
