def route19_candidate(tables,pattern,line,roads,data,gh):
    """Use the legal airport-road corridor, not an arbitrary neighborhood shortcut."""
    from october_corridors import (union_road, intersections, clustered_junctions,
        closest_junction_pairs, source_junction_evidence, coverage, metric, lonlat,
        reviewed_splice, landmark_points, SOURCE_SHA)
    from reviewed_patterns import apply_reviewed_patterns
    from shapely.geometry import LineString, Point
    from shapely.ops import substring
    airport=union_road(roads,"via aeropuerto")
    a=intersections(roads,"calle 145","via aeropuerto")
    b=intersections(roads,"via aeropuerto","avenida pedro tafur")
    qa={"trip_id":pattern["source_trip_id"],
        "calle145_airport":source_junction_evidence(line,a),
        "airport_pedro_tafur":source_junction_evidence(line,b),
        "arboleda_witnesses":[{"name":n,"lon_lat":lonlat(p)} for n,p in landmark_points(data,r"arboleda.*campestre")]}
    if airport.is_empty or not a or not b:
        return None,{**qa,"status":"blocked: named legal airport corridor not fully mapped"}
    pairs=closest_junction_pairs(line,a,b,max_distance=80,min_span=500,max_span=10000)
    # Multiple carriageway pairs are ambiguous only when they represent
    # materially different locations along the source.
    unique=[]
    for p in sorted(pairs,key=lambda p:sum(p["source_distances"])):
        if all(abs(p["lo"]-q["lo"])>100 or abs(p["hi"]-q["hi"])>100 for q in unique):
            unique.append(p)
    qa["source_splice_options"]=len(unique)
    if len(unique)!=1:
        return None,{**qa,"status":"blocked: no unique source junction pair"}
    p=unique[0]
    old=substring(line,p["lo"],p["hi"])
    ratio=coverage(old,airport)
    qa["old_airport_coverage"]=round(ratio,3)
    if ratio>=0.85:
        return None,{**qa,"status":"source already follows legal airport corridor; unchanged"}
    lo=max(0,p["lo"]-80);hi=min(line.length,p["hi"]+80)
    if lo==0 or hi==line.length:
        return None,{**qa,"status":"blocked: splice touches terminal"}
    try:
        # Keep direction-specific route endpoints and local return loop.
        mid=LineString([metric(v) for v in gh.route([lonlat(line.interpolate(lo).coords[0]),
            lonlat(p["start"]),lonlat(p["end"]),lonlat(line.interpolate(hi).coords[0])])["coordinates"]])
        a,b=[Point(p[k]) for k in ("start","end")]
        if max(mid.distance(a),mid.distance(b))>20 or mid.project(a)>=mid.project(b):
            raise ValueError("legal junctions missing or out of order")
        legal=substring(mid,mid.project(a),mid.project(b))
        ratio=coverage(legal,airport)
        if ratio<0.85:
            raise ValueError("candidate does not follow legal airport road")
        if mid.length>1.3*(hi-lo):
            raise ValueError("new direct corridor is unexpectedly longer")
        patch,result=reviewed_splice(tables,pattern,line,lo,hi,mid,
            "Resolution 005549 article 1: Calle 145/airport road/Pedro Tafur corridor; original local return preserved")
        apply_reviewed_patterns(tables,{"source_sha256":SOURCE_SHA,"new_stops":[],"patterns":[patch]},SOURCE_SHA)
        return patch,{**qa,**result,"airport_coverage":round(ratio,3),"status":"provisional_preview_candidate_passed"}
    except (ValueError,RuntimeError) as exc:
        return None,{**qa,"status":"blocked","detail":str(exc)}


def remaining_landmark_evidence(tables,pattern,line,roads,data):
    from october_corridors import landmark_points, source_junction_evidence, intersections, lonlat, metric
    from shapely.geometry import Point
    route=pattern["route"]
    regex=r"piscinas.*olimpic|versalles" if route=="21" else r"tobogan"
    names=landmark_points(data,regex)
    pts={s["stop_id"]:s for s in tables["stops.txt"]}
    tid=pattern["source_trip_id"]
    rows=sorted((r for r in tables["stop_times.txt"] if r["trip_id"]==tid),key=lambda r:int(r["stop_sequence"]))
    evidence=[]
    for n,p in names:
        nearest=sorted((Point(metric((float(pts[r["stop_id"]]["stop_lon"]),float(pts[r["stop_id"]]["stop_lat"])))).distance(Point(p)),i,r["stop_id"]) for i,r in enumerate(rows))[:3]
        evidence.append({"name":n,"lon_lat":lonlat(p),"source_distance_m":round(line.distance(Point(p)),1),
                         "source_progress_m":round(line.project(Point(p)),1),
                         "nearest_source_visits":[{"stop_id":sid,"visit_index":i,"distance_m":round(d,1)} for d,i,sid in nearest]})
    qa={"trip_id":tid,"first_stop_id":rows[0]["stop_id"],"last_stop_id":rows[-1]["stop_id"],
        "landmarks":evidence,"status":"pending exact legal directional street sequence"}
    if route=="50":
        qa["calle42_guabinal"]=source_junction_evidence(line,intersections(roads,"calle 42","avenida guabinal"))
    return qa


# Ordered, direction-specific subsequences from the pinned legal text.
# OCR is provisional; source page numbers retained for visual confirmation.
LEGAL_CHAINS={
    "21": ("carrera 5","carrera 2a","calle 46","carrera 5"),
    "50": ("avenida santa helena","calle 42","carrera 6","calle 44","avenida guabinal"),
}


def legal_chain_candidate(tables,pattern,line,roads,data,gh):
    """Check all legal junctions in order, and splice only a unique candidate.

    The chain is directional, so a reverse-order source projection is not
    eligible. Do not invent a stop, alter the other direction, or silently
    accept a candidate that skips a named street.
    """
    from itertools import product
    from shapely.geometry import LineString, Point
    from shapely.ops import substring
    from october_corridors import (intersections, clustered_junctions,
        source_junction_evidence, union_road, coverage, metric, lonlat,
        reviewed_splice, SOURCE_SHA)
    from reviewed_patterns import apply_reviewed_patterns
    route=pattern["route"]
    chain=LEGAL_CHAINS[route]
    qa=remaining_landmark_evidence(tables,pattern,line,roads,data)
    qa["legal_chain"]=chain
    qa["legal_page"]=5 if route=="21" else 8
    groups=[clustered_junctions(intersections(roads,a,b),line) for a,b in zip(chain,chain[1:])]
    qa["legal_junctions"]={a+" / "+b:source_junction_evidence(line,g)
                          for a,b,g in zip(chain,chain[1:],groups)}
    if any(not g for g in groups):
        return None,{**qa,"status":"blocked: one or more legal street junctions missing"}
    # Keep only endpoints near unchanged source; inner junctions may be far
    # from the old geometry, as the legal diversion is explicitly new.
    groups[0]=[x for x in groups[0] if line.distance(Point(x[1]))<=80]
    groups[-1]=[x for x in groups[-1] if line.distance(Point(x[1]))<=80]
    if not groups[0] or not groups[-1]:
        return None,{**qa,"status":"blocked: no close legal splice endpoint"}
    proposals=[]
    for group in product(*groups):
        pts=[Point(x[1]) for x in group]
        lo,hi=line.project(pts[0]),line.project(pts[-1])
        if not 120<=hi-lo<=3500:
            continue
        direct=sum(a.distance(b) for a,b in zip(pts,pts[1:]))
        if direct>2.2*(hi-lo) or any(a.distance(b)<20 for a,b in zip(pts,pts[1:])):
            continue
        # Both endpoints and all street junctions must form a coherent
        # local corridor, not an unrelated same-numbered street elsewhere.
        if any(p.distance(pts[0])>3500 or p.distance(pts[-1])>3500 for p in pts):
            continue
        proposals.append((lo,hi,pts))
        if len(proposals)>40:
            return None,{**qa,"status":"blocked: too many legal junction combinations"}
    qa["legal_splice_combinations"]=len(proposals)
    if not proposals:
        return None,{**qa,"status":"blocked: legal direction or splice not supported by source"}
    # Prefer the source-nearest endpoints, but require a single local
    # solution before calling the router. Group nearby carriageways.
    proposals.sort(key=lambda t:sum(line.distance(x) for x in (t[2][0],t[2][-1])))
    best=proposals[0]
    if any(abs(x[0]-best[0])>100 or abs(x[1]-best[1])>100 or
           any(a.distance(b)>70 for a,b in zip(x[2],best[2]))
           for x in proposals[1:]):
        return None,{**qa,"status":"blocked: more than one materially different legal splice"}
    lo,hi,pts=best
    # If already on each named internal street in order, do not change it.
    pr=[line.project(p) for p in pts]
    if all(b>a for a,b in zip(pr,pr[1:])) and all(line.distance(p)<=20 for p in pts):
        old_cover=[coverage(substring(line,a,b),union_road(roads,key))
                   for a,b,key in zip(pr,pr[1:],chain[1:-1])]
        qa["old_internal_street_coverage"]=[round(x,3) for x in old_cover]
        if all(x>=0.85 for x in old_cover):
            return None,{**qa,"status":"source already follows legal chain; unchanged"}
    lo=max(0,lo-70);hi=min(line.length,hi+70)
    if lo==0 or hi==line.length:
        return None,{**qa,"status":"blocked: legal splice at terminal"}
    try:
        # Try the bounded carriageway alternatives, only if same local
        # solution. Record rejected candidates, never relax the gates.
        valid=[]
        rejections=[]
        for _,_,via in proposals[:8]:
            try:
                coords=gh.route([lonlat(line.interpolate(lo).coords[0]),
                    *[lonlat(p.coords[0]) for p in via],
                    lonlat(line.interpolate(hi).coords[0])])["coordinates"]
                mid=LineString([metric(v) for v in coords])
                if any(mid.distance(p)>20 for p in via):
                    raise ValueError("legal junction missing")
                progress=[mid.project(p) for p in via]
                if not all(b>a for a,b in zip(progress,progress[1:])):
                    raise ValueError("legal junction order incorrect")
                ratios=[coverage(substring(mid,a,b),union_road(roads,key))
                        for a,b,key in zip(progress,progress[1:],chain[1:-1])]
                if not all(r>=0.85 for r in ratios):
                    raise ValueError("named street coverage below 85%: "+str([round(x,3) for x in ratios]))
                if mid.length>2.2*(hi-lo):
                    raise ValueError("excessive detour")
                patch,result=reviewed_splice(tables,pattern,line,lo,hi,mid,
                    "Resolution 005549 legal street chain, page "+str(qa["legal_page"])+
                    ", provisional OCR-based reconstruction: "+" / ".join(chain))
                apply_reviewed_patterns(tables,{"source_sha256":SOURCE_SHA,"new_stops":[],"patterns":[patch]},SOURCE_SHA)
                valid.append((mid.length,patch,{**result,"street_coverage":[round(r,3) for r in ratios]}))
            except (ValueError,RuntimeError) as exc:
                rejections.append(str(exc))
        qa["rejections"]=rejections
        if not valid:
            return None,{**qa,"status":"blocked: no legal chain candidate passed road and stop gates"}
        _,patch,result=min(valid,key=lambda x:x[0])
        return patch,{**qa,**result,"status":"provisional_preview_candidate_passed"}
    except (ValueError,RuntimeError) as exc:
        return None,{**qa,"status":"blocked","detail":str(exc)}
