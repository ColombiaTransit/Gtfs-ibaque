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

## Executed batch result

[Run 48592538210](https://github.com/ColombiaTransit/Gtfs-ibaque/actions/runs/48592538210) passed five corridor tests, the actual organization Overpass/GraphHopper steps, the preview build and MobilityData validation (zero ERROR notices; 30 routes, 926 frequency rows).

Route 37: `TRIP_R48` alone matched the old Calle 16 crossing. Adding the Avenida Quinta alias resolved missing intersection nodes. The new road section follows Calle 15 for 100% of the measured inter-junction interval. Old splice 740.9 m; replacement 1,448.3 m. The 707.4 m increase requires visual review of approach/exit, one-way constraints and provisional running times before public use; a technically valid shape is not proof of optimal alignment. 71 old visits retained; visits 384, 381 and 380 removed only from this pattern, not from shared stops.txt. No new boarding points added. The other direction R47 is unchanged. The private corridor preview applies one provisional pattern; the normal build-preview workflow still uses the empty checked-in review register. No publication or permanent source-derived geometry committed.

The remaining five routes are not changed. Route 2: R3 follows portions of Calle 64 substantially more than R4; proximity alone cannot identify exact Jordán 9 alignment. Route 19: both patterns already touch Pedro Tafur; exact new link still needed. Route 21: the named-road query did not locate Versalles as a road name. Route 40: old R49 touches Ferrocarril, R50 does not come within 50m; separately verify Calle 17. Route 50: old R55 follows much of Guabinal and R56 only a short portion; La Tobogán was not found as a named road. Resolve by neighborhood/landmark geography, not a city-wide reroute.

Status: **one provisional changed pattern in private preview; all other changed corridors still open**.
