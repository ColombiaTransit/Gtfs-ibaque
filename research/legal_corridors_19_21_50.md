# Article 1 and route 19/21/50 work

Official source: Resolución 005549 (9 Oct 2026), same SHA256 as the verified frequency table. Article 1 contains street sequences; it is stronger evidence than the press notice and map summaries. Page 5 includes the Arboleda–Calle 145–airport road–Pedro Tafur sequence and the local return details. Extract pages 2–8 from the exact pinned PDF; if scanned, label OCR unreviewed and retain PDF for verification. The legal list also mentions route 53, which remains a separate scope discrepancy to reconcile.

Route 19: try only airport-road segment between legally named junctions, require actual OSM topology, direction-specific source splice, road coverage and stop checks. If original already follows the named corridor, leave it unchanged. No new stops or running times invented. Routes 21 and 50: locate pools, Versalles and Tobogán and their relationship to source stop visits; obtain exact legal street sequence before routing. Route 50 return only. Routes 2 and 40 deliberately parked; previous failed attempts no longer consume GraphHopper calls in every preview. Route 37 still required. No public release or license change.


## Successful initial CI and legal-text follow-up

Runs [48597462931](https://github.com/ColombiaTransit/Gtfs-ibaque/actions/runs/48597462931) and [48597463188](https://github.com/ColombiaTransit/Gtfs-ibaque/actions/runs/48597463188) succeeded. 51 tests, 0 validator errors, 2 warnings, one changed pattern (route 37). Route 19 remains blocked because no named airport-road junctions were returned. The Arboleda neighborhood itself was located. Route 21 Versalles witnesses are 159–184m from original lines. Route 50 R55 is 10m from Calle 42/Guabinal, R56 is 855m away; Tobogán absent as named POI. Do not infer the affected pattern solely from that intersection.

### Legal OCR (unreviewed, pinned PDF pages 3–8)

The scanned original was downloadable by CI and SHA matched. Web viewer could not retrieve the PDF for visual confirmation. These are provisional normalized excerpts, not a fully verified transcription.

- Route 2 (p3), outward: Avenida Ambalá → Calle 69 roundabout → Avenida 69 → Carrera 10 → Calle 67 → Calle 65 → Carrera 11C → Calle 64 → Carrera 5. Return from Carrera 8 to Calle 64, then reversed local chain. Earlier splice requires larger replacement.
- Route 19 (p5): Calle 145 variante, airport roundabout, airport road, Pedro Tafur; return via airport roundabout and El Rodeo. La Pradera remains terminal until Arboleda land is established. Do not extend terminal automatically.
- Route 21 (p5): Carrera 5 → Carrera 2A Versalles → Calle 46 → Carrera 5 → Avenida Jordán. Implement this exact directed chain in QA.
- Route 40 (p7): same Versalles chain as 21. The legal OCR still includes Calle 17 on the opposite leg; the press description is ambiguous, so do not simply remove every Calle 17 visit.
- Route 50 (p8), return: stadium/Santa Helena → Calle 42 → Carrera 6 → Calle 44 → Avenida Guabinal. This supersedes an assumption of a direct Calle 42/Guabinal turn. Implement the whole legal junction chain, not a POI centroid.
- Route 29 (p6): market detour Tue/Thu/Fri/Sat/Sun 05:00–12:00 via Calle 19 → Carrera 5 → Calle 22 → Carrera 4; extra variant, not yet implemented.
- Route 53 (p8): explicitly listed in legal act, even though absent from press notice. Rodadero is conditional on road condition; service remains Alminar Samoa until suitable road. Add to outstanding legal audit, no unsupported extension.

The code tries route 21 and 50 only where the ordered legal junctions match one source direction. Requires actual named OSM roads, at least 85% coverage of each internal street, stop order, and no unrelated stop loss. If blocked, retains source pattern. Running times and physical stop placement remain provisional. No public release.
