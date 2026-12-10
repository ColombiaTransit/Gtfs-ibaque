# December 10, 2026 — completion work

This is an unpublished research preview. Two explicit provisional timetable decisions: route 8 TRIP_R11 moves from direction 1 to 0 based on the geographic stop families and October map review (49 ordered shared stops with R9); equal split among the two patterns per direction remains an assumption. Route 28 18:00–19:30 uses the legal valley headway provisionally rather than leaving a 90-minute service hole, on weekdays and Saturdays; the historical 16:00–18:00 peak is retained. Neither decision is a certified legal timetable.

## Pattern integration

`research/reviewed_patterns.json` is the input register; it is deliberately empty until a specific route has been checked. Use the existing GraphHopper results and official map, not a second blanket rerouting. Every replacement has `trip_id`, `expected_shape_id`, `expected_stop_ids` in original order, `approved: true`, `source_url`, `review_note`, `shape_lon_lat` (ordered longitude/latitude pairs), `stop_times` (ordered rows with stop_id and HH:MM:SS arrival/departure), optional direction_id. New stops require separately approved provenance and a CT_IBG_ ID. The source checksum, original stop sequence, monotonic times, boarding-point distance and along-shape order are validated. Shared original stops and unaffected patterns remain unchanged. Review source-derived coordinates privately until reuse rights are confirmed. The report lists applied patterns and changed routes still awaiting full pattern review.

## Remaining work

First verify 2, 19, 21, 37, 40, 50 using official October road segments, then 1, 7, 8, 9, 15, 28, 29, 48; route 35 Cay additionally. No stop-first geometry is automatically promoted. Feeder schedules, route 4/39, and Cay/Juntas branch patterns remain incomplete. Official stop coordinates are missing, including Juntas (zero tagged OSM results); Flex may be considered after checking actual hail-and-ride policy. No branch schedules duplicated. Upstream license is a release blocker independent of validator results. No public ZIP or release.

## Confirmed route 7 display correction

The municipality's 18 October 2026 notice explicitly renames the combined 4/7 service to route 7 effective 19 October. The output uses short name `7` while preserving the original route_id and matching the legal `4/7` headway register. No new standalone route 4 is synthesized; route 7's changed streets still require reconstruction. Source: https://www.ibague.gov.co/portal/noticias/23334-este-lunes-cambiaran-los-recorridos-de-14-rutas-de-busetas-en-ibague-conozca-sus
