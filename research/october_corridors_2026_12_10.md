# October road changes — targeted batch, December 10, 2026

Primary source: [municipal notice, 18 October](https://www.ibague.gov.co/portal/noticias/23334-este-lunes-cambiaran-los-recorridos-de-14-rutas-de-busetas-en-ibague-conozca-sus). Prior November artifacts could not be retrieved; the original GTFS and current organization OSM endpoint are used instead.

The new workflow measures named-road proximity for 2, 19, 21, 37, 40 and 50 and tries an actual surgical route 37 replacement. Route 37 only: require a unique old Calle 16 crossing between Carreras 1 and 5, use shared OSM nodes to locate the parallel Calle 15 intersections and reroute only the changed block with GraphHopper bus. Preserve all unaffected geometry, reject missing/ambiguous crossings, enforce road coverage, monotonic stop order and 50 m stop distance. Existing visits on the replaced section can be dropped if they are no longer near the candidate; no new physical stop locations are invented. Existing running times are retained as provisional offsets. The generated candidate is used only in the unpublished build, with the original archive unchanged; no coordinates/ZIP are published. A technical pass is not confirmation of current physical boarding stops. The five other routes remain pending reconstruction: named-road proximity is not proof of correct routing. Results appear in CI reports; if blocked, inspect the precise road/stop reason before changing thresholds.

| Route | Named change | Current action |
|---|---|---|
| 2 | Ambalá–Calle 69–Jordán 9–Calle 64–Carrera 5 | Audit road proximity; need direction-specific Jordán 9 anchors |
| 19 | Arboleda–Pedro Tafur direct link | Audit road proximity; exact connector pending |
| 21 | Carrera 5–Piscinas Olímpicas–Versalles | Audit road proximity; exact corridor pending |
| 37 | Calle 16 to Calle 15, return only | Targeted candidate generation and private preview |
| 40 | Calle 17 removed; Carrera 5 instead of Ferrocarril near Calle 42 | Audit road proximity; two segments pending |
| 50 | Return via La Tobogán–Calle 42–Guabinal | Audit road proximity; exact connector pending |

Publication remains blocked by upstream reuse permission and remaining route/stop/variant issues.
