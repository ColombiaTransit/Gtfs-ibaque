# Ibagué GTFS-Realtime research — 2026-12-27

This is a realtime discovery/crosswalk audit, not a change to the existing static generator. The university source feed was already known and used in earlier research (see completion_pass_2026_12_10.md); the new work measures ID compatibility with the current release.

## 1. Passenger-information sources

| Source | Evidence | Realtime status |
|---|---|---|
| [TransMusical official route page](https://transmusical.gov.co/rutas/) | HTTP 200 on 27 Dec, public WordPress route posters. HTML links to updated Oct 2026 posters, separate routes 7, 39 and older circular 4/7; static route imagery and office map, no live rider telemetry endpoint evidenced. | Static only on inspected page. |
| [Google Maps announcement, 3 July 2026](https://ondasdeibague.com/noticias/ibague/68501-paraderos-y-rutas-de-buses-de-ibague-ya-estan-disponibles-en-google-maps) | SETP manager describes route/stop trip planning and travel times. | Does not establish live GPS or predictions versus schedules. |
| [Colombian Mapper](https://www.colombianmapper.com/) / [Google Play](https://play.google.com/store/apps/details?id=com.colombianmapper.colombianmapper) | Android package com.colombianmapper.colombianmapper; Ibagué routes, nearby stops, arrival estimates. Website HTTP 200, product and support site rather than live map. [Developer update](https://co.linkedin.com/company/colombian-mapper) describes realtime bus tracking as work in progress. | ETA source unknown; no live GPS, payload or public API verified. Store describes sign-in; not attempted. Terms https://www.colombianmapper.com/terminos reviewed, no authorization assumed. |
| [Cotrautol service](https://www.cotrautol.com/servicios/servicio-urbano) | Operator says affiliated buses have GPS and a fleet management platform for real-time monitoring/route execution. | Institutional data lead, not a public passenger interface. No fleet/admin system accessed. |
| [Municipal 2023 plan](https://ibague.gov.co/portal/admin/archivos/publicaciones/2023/52804-REN-20230823111623.pdf#page=4) | SITREC includes fleet GPS and user information with live arrivals and delays. [Procuraduría 2023 notice](https://www.procuraduria.gov.co/Pages/procuraduria-solicito-terminacion-contrato-recaudo-operacion-sistema-estrategico-transporte-publico-ibague.aspx) requested termination of Infotic agreement; [subsequent reporting](https://ondasdeibague.com/noticias/ibague/55622-vamos-a-empezar-el-proceso-de-cero-lo-realizaremos-de-nuevo-aranda-tras-liquidacion-con-infotic) reports liquidation. | Historical plan not proof of current SITREC deployment. Current operator/provider and authorized SIU access require confirmation. |
| [Moovit TransMusical](https://moovitapp.com/index/es-419/transporte_p%C3%BAblico-lines-Ibagu%C3%A9-4506-957721) | Advertises realtime information generically. | No independent confirmation of source GPS or actual realtime fields for Ibagué; no third-party service scraping or reconstruction. |
| [Rueda por Ibagué](https://play.google.com/store/apps/details?id=com.ruedaxibaguex) | Library title search (Ibagué, Ibague, Colombian Mapper, Transmusical) found Rueda por Ibagué 2.0.1 XAPK but it is bike sharing, not bus transport. [Municipal notice](https://www.ibague.gov.co/portal/noticias/23414-descargue-la-app-rueda-por-ibague-y-use-gratis-el-sistema-publico-de-bicicletas) describes 105 bicycles and ten locations in Oct 2026. | Separate GBFS research candidate; excluded from bus GTFS-RT. No APK opened. |

No relevant bus APK found in Library. Priority: Colombian Mapper, preferably user-provided APK and authorized passenger-only investigation. No public raw bus realtime endpoint or native GTFS-RT confirmed. No claim none exists. No bulk polling, credentials, private fleet system, or account/payment inspection.

## 2. Static interoperability

Source: [OMTU university repository](https://github.com/omtu-unibague/gtfs-ibague), branch main at 55be037eaeaa7031eb095af53929e4ef2caaba9a. Public file https://raw.githubusercontent.com/omtu-unibague/gtfs-ibague/main/gtfs_ibague.zip downloaded HTTP 200, size 354,398 bytes, SHA256 7cf772c89dec4ac1a0f97e709c9db519ad8d146caaf2121fe624c149ed29c050. The repository and feed metadata identify it as the university/SETP feed; [Mobility Database mdb-3188](https://mobilitydatabase.org/feeds/gtfs/mdb-3188) lists it as GTFS Schedule. No license declared in repository metadata/tree. No new redistribution of the source ZIP.

Target: [ColombiaTransit release v2026.12.27-2](https://github.com/ColombiaTransit/Gtfs-ibaque/releases/tag/v2026.12.27-2) published 27 Dec 13:38:30 UTC, gtfs-ibague.zip asset 952441817, size 316,731 bytes, SHA256 verified e9b9a316a81031f69102d18f54be6b85ceba1505d02693602f9e70deca7c611d.

| Metric | University | ColombiaTransit |
|---|---:|---:|
| Routes | 30 | 30 |
| Stops | 1,153 | 1,113 |
| Trip templates | 62 | 180 |
| Frequency rows | 30 | 652 |
| Trip templates with frequency rows | 30 | 180 |
| Calendar service classes | Weekdays only | Weekday, Saturday, Sunday/holiday exceptions |
| Feed version | v1.0_20260522 | 20261227 |

Our feed includes inferred timings and stop assignments; see README and PROVENANCE. The official source has 32 trips lacking frequencies; no inference that these are missing or incomplete without checking their scheduled times. Validity dates do not prove current operations.

**Crosswalk:** removing only the literal RUTA prefix, 29/30 source route labels uniquely match the target. Just **1/29** label-matched routes share the same route_id. For example source ID 2 means route 11, while target ID 2 means route 2. Source ID 20 means combined 4/7, while target ID 20 means route 20. Source combined 4/7 remains unresolved (target-only route 7); no automatic alias. TransMusical currently lists both circular 4/7 and separate updated route 7 posters; existing legal documentation controls static route changes.

1,112 shared stop IDs and all 1,112 have coordinates within 10 m; 1 of 1,113 target stops has no same-ID source counterpart. This is expected because the target derives partly from the source. Stop IDs and route memberships are not verified real-time keys; route-level overlap counts in evidence JSON reveal updates/shape and boarding changes (e.g. route 1 has 30 shared ID+near coordinate stops out of 129 source stops). Do not conclude that static stop IDs, direction or sequence are interchangeable without source-specific validation. No real-time payload to correlate.

## 3. Readiness

- VehiclePositions: operator GPS infrastructure documented; public rider GPS and freshness not established.
- TripUpdates: arrival estimates advertised by Colombian Mapper, but their nature and backend unknown. Need actual source timestamp, stop/direction, vehicle or trip identity, service date and frequency start time. Do not equate journey duration with live ETA.
- ServiceAlerts: no verified structured live alert API.
- Native GTFS-RT: not identified.
- This investigation does not change static feed, publish realtime, nor enable background jobs.

Next: ask SETP/OMTU (feed contact `omtu@unibague.edu.co`) for current source GTFS, ID mapping, documented authorized SIU / GTFS-RT endpoints, coverage, timestamps, publication permission and data sample. Ask Cotrautol and Colombian Mapper (public support `soporte@colombianmapper.com`) about passenger-data interface as appropriate. No messages sent. Existing stop data request in requests/ remains separate.

## 4. Reproducibility

```sh
python3 research/tools/audit_realtime_crosswalk.py --source /path/to/gtfs_ibague.zip --target /path/to/gtfs-ibague.zip
python3 -m unittest discover -s research/tests -p test_audit_realtime_crosswalk.py -v
```

Offline evidence: research/evidence/2026-12-27-static-crosswalk.json. Exact labels only, individual IDs/coordinates used internally for counting; no source archive redistributed. Tests cover ID collisions, combined labels, ambiguous duplicates and coordinate inconsistency.
