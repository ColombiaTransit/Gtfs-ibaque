# Ibagué GTFS — ColombiaTransit

Reproducible research and GTFS preparation for public transport in **Ibagué, Tolima, Colombia**.

## Project status

**Research / source-audit stage — not yet a published updated GTFS feed.**

The upstream feed published by the Observatorio de Movilidad y Transporte at Universidad de Ibagué is the starting point. Its original archive remains unchanged. A pinned upstream revision and SHA-256 checksum are recorded in [`sources/upstream.json`](sources/upstream.json).

**Source:** [omtu-unibague/gtfs-ibague](https://github.com/omtu-unibague/gtfs-ibague)  
**Official route posters:** [SETP TransMusical](https://transmusical.gov.co/rutas/)

## Upstream feed inventory (22 May 2026 snapshot)

| Metric | Observed |
| --- | ---: |
| Routes | 30 |
| Trips / patterns | 62 |
| Stops | 1,153 |
| Stop times | 3,925 |
| Shape points | 16,115 |
| Shapes | 62 |
| Frequency rows | 30 |
| Trips without frequencies | 32 across 16 routes |
| Default service calendar | Monday–Friday only |

Declared service dates are 2024-01-01 through 2030-12-31. They do **not** demonstrate that the source remains operationally current.

## Official 2026 legal headway table

The primary frequency source is **Resolución 005549 (9 October 2026), article 3, pages 9–13**. All 30 routes are manually transcribed into [`research/official_resolution_005549_frequencies.csv`](research/official_resolution_005549_frequencies.csv): weekdays and Saturdays each have peak/valley/night headways, while Sundays/holidays have one headway.

- [Full legal-source frequency analysis](research/official_frequency_2026.md)
- [2026 source discovery, legal supersession and outstanding period boundaries](research/official_frequency_investigation.md)

**16/16 originally missing frequency routes now have official legal headways.** The GTFS source ZIP has **not** yet been modified; exact hours for HP/HV/NOC, service-day and trip-direction mapping, updated shapes and validator remain pending. Third-party Moovit frequency estimates are excluded.

## Official operating-hours audit (19 November 2026)

All **36** route posters from [TransMusical's official list](https://transmusical.gov.co/rutas/) were inspected: **32 regular route posters**, plus **4 feeder services** with different direction-specific or individual departure patterns.

- [Official regular route service hours, with direct links to every image](research/official_service_hours.csv).
- [Special feeder service posters](research/official_feeders.csv).
- [Analysis, limitations and currently identified discrepancies](research/official_hours_audit.md).
- [Route coverage and modifications](research/routes.csv).
- [Frequency candidates — secondary, NOT official](research/frequency_candidates.csv).
- [Other research findings](research/findings.md).

The GTFS currently lacks all Saturday, Sunday and holiday calendars, and 16 routes have no `frequencies.txt` entries. Route 39 and separately advertised route 4 are not standalone entries in the source; source route 4/7 corresponds at least in part to the later posted route 7. The official route posters contain **service spans, not complete headways**; the exact headways are instead transcribed from the legally published October 2026 tables.

## Clock periods (HP / HV / NOC)

The provisional 2022 clock profile is recorded with citations, day-type scope, conflicts and route-28 / pre-06:00 exceptions:

- [Clock-block research and legal continuity](research/clock_blocks_audit.md)
- [Final PDF review — which amendments were and were not directly verified](research/clock_amendment_final_review.md)
- [Machine-readable provisional clock blocks](research/clock_blocks_2022.csv)

The original 2022 regulation was reproduced by a news source and its unmodified provisions are expressly carried forward by article 4 of the original 004951/2026 scanned municipality PDF. However, the intervening 2024 and March 2026 changes have not been fully inspected. **No assumption is silently promoted to a final GTFS service rule.**

## Stop inventory (1,153 existing GTFS stops)

We found **974 numbered stop records (973 distinct candidate paradero IDs)**, **101 synthetic terminal stops**, and **78 unnamed placeholders** in the original source. Number `287` appears at two physically distant points.

- [Official stop signs, ArcGIS catalog audit and GTFS stop-quality findings](research/stop_sources_audit.md)
- [Reproducible source stop-ID audit](scripts/audit_stop_identifiers.py)

Keep existing `stop_id` and `stop_times.txt` references intact; verify before introducing human-readable names or mapping official sign codes.

## Reproduce audits

Python 3.11+ using standard library only:

```sh
python scripts/audit_source.py --zip gtfs_ibague.zip --output build/audit.json
python scripts/compare_official_hours.py --zip gtfs_ibague.zip --output build/official_hours_comparison.json
# Or fetch the SHA-256-verified pinned upstream copy directly:
python scripts/audit_source.py --download
python scripts/compare_official_hours.py --download
```

The **Audit pinned upstream GTFS** GitHub Actions workflow runs both checks and uploads JSON reports.

## Data integrity policy

1. Preserve the upstream archive unchanged and attribute Universidad de Ibagué / SETP; do not silently rewrite it.
2. Record modifications with source URLs, effective dates and verification status.
3. Do not convert third-party headway ranges into exact GTFS headways without a documented assumption and status flag.
4. An official route-wide service window is not necessarily the first/last departure in every direction. Differences are research flags, not direct instructions to rewrite the GTFS.
5. Verify route shapes affected by the **19 October 2026** change before release.
6. Confirm timetable and branch conditions for four advertised feeder services, routes 4, 7 and 39.
7. Add Colombian public holiday calendars and run the MobilityData GTFS Validator before feed publication.
8. Confirm redistribution permission first: the source repository has no explicit license.

A private revised GTFS preview is generated in CI; no public revised feed has been published.


## Research-only preview generator

The first reproducible local GTFS preview generator is in [`scripts/build_gtfs.py`](scripts/build_gtfs.py), with offline tests and [GitHub Actions QA workflow](.github/workflows/build-preview.yml). It uses the pinned May 2026 source, official October 2026 headways, provisional historical HP/HV/NOC intervals, and Colombian holiday service. It has **not** been published as a new feed: stop names, revised route geometries, ambiguous route variants, and redistribution rights still require review. Read the [generator v1 documentation](research/generator_v1.md) and its `ibague_generator_report.json` before interpreting output as a schedule.

## Preliminary fares v2 (2026 urban prices only)

`scripts/fare_v2.py` uses the official Ibagué 2026 urban ticket prices from
[`research/official_fares_2026.csv`](research/official_fares_2026.csv):
**COP 3,300 Mon–Sat** and **COP 3,400 Sunday/Colombian holidays**.
The fare-only services expire on **31 December 2026**, even if the GTFS preview continues into 2027. Rural/mixed services have an explicit conservative unpriced network and cannot accidentally inherit the urban fare. See [fare modeling and excluded routes](research/generator_v1.md).

## October 2026 modified route geometry audit

All **14** changed routes (30 source trip patterns) are indexed with their October 2026 [official new-route maps and specific street changes](research/route_changes_2026_10_19.md) and [machine-readable status register](research/route_changes_2026_10_19.csv). The November supplementary GTFS is not necessarily current for these geometry changes. Route 37 has one provisional return pattern replacement in the standard preview. The legal act also includes route 53, making 15 legally modified routes. Other verified replacements, if any, are reported in the completion run; do not infer a fully verified route from a local splice.

## OSM GraphHopper shape reconstruction (October 2026 changed routes)

[Research plan, safety rules and workflow](research/graphhopper_shape_strategy.md) are implemented for the **14 altered routes and 30 original trip patterns**. The first stage builds a pinned-source ordered-stop waypoint manifest. A private GraphHopper `bus` profile (using OSM) can produce provisional road candidates for routes 8/37/50 first, then all 14. Official poster waypoints must be reviewed and inserted per direction to avoid shortest-route detours. **No candidate shape is automatically inserted into the public feed or its generator.**

The [20 November full GraphHopper road-candidate audit](research/graphhopper_full_2026_11_20.md) produced **30 of 30** research-only shapes across all 14 changed routes. Every source stop was within 50 m of a candidate road line. This does **not** certify post-October route changes or authorize GTFS shape replacement; official new-waypoint review is still necessary.

## Source trip pattern and branch-variant QA

[Verified research audit](research/variant_review_details.md) checks route 8's overlapping stop families (49 and 61 common ordered stop IDs), source direction metadata, and the incompletely represented Cay, Juntas, Caiké, 4/7 and route 29 services. [Evidence register](research/variant_rules_2026.csv). Reproducible [offline-first GitHub Action](.github/workflows/audit-variant-patterns.yml) inspects the pinned original, with no automatic GTFS changes.

## October 2026 route 8 and rural branch investigation

The [route 8 / Cay / Juntas research review](research/route8_cay_juntas_routing_review.md) combines the official October map's IDA/VUELTA direction with the pinned 2026 source stop pattern geography. `TRIP_R11` is directionally inconsistent in the original. Research-only GraphHopper bus-road candidates connect existing route 35 and route 48 source endpoints toward OSM Cay and Juntas reference locations. **No schedule, stop, production shape or headway changes are authorized by this research.**

## Route 48 Juntas branch validation

The [Juntas branch evidence and stop QA](research/route48_juntas_qa_2026_11_20.md) audits the incomplete 17/85-stop source patterns, previously generated rural GraphHopper candidates, and an optional narrow organization Overpass boarding-stop query. The [GitHub Action](.github/workflows/audit-route48-juntas.yml) **reuses research artifacts without rerouting all fourteen routes**. No generated GTFS, stop IDs, or branch frequencies are changed by this research.

## December 2026 completion work

The preview now supports [explicit reviewed pattern replacements](research/completion_2026_12_10.md), provisionally corrects the route 8 direction anomaly, and provisionally fills the route 28 evening gap. The checked-in reviewed-pattern register remains empty; CI regenerates the provisional route 37 replacement and tests further legal candidates. No October geometry is claimed fully verified. Publication remains blocked by upstream licensing and incomplete operational evidence.

The December preview also applies the officially announced 4/7 → 7 display-name change without changing route IDs or the legal headway mapping. Separate route 4 is still missing.

## Consolidated completion pass

[Completion pass documentation](research/completion_pass_2026_12_10.md) and [legal cases](research/legal_completion_cases.json) cover every legally changed route, route 35, missing services, conditional branches and the placeholder stop inventory. `completion_report.json` in the preview QA artifact distinguishes local provisional corrections from blockers. The [updated official data request](requests/solicitud_inventario_paraderos_2026-11-19.md) is prepared, not submitted. Mobility Database [mdb-3188](https://mobilitydatabase.org/feeds/gtfs/mdb-3188) still points to the same university archive (last listed dataset 28 May 2026); no new feed or explicit source reuse license was located on 10 December.
