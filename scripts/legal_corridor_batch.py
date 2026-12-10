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
