# GTFS Ibagué

GTFS feed for the city buses of Ibagué, Tolima, Colombia.

**Download:** https://github.com/ColombiaTransit/Gtfs-ibaque/releases/latest/download/gtfs-ibague.zip

This feed is unofficial. It has 30 routes in both directions, including the route changes of 19 October 2026, and about 1,100 stops. Headways come from Resolución 005549 of 2026. **Run times, stop names and part of the stops served by each route are estimates.** The [release notes](https://github.com/ColombiaTransit/Gtfs-ibaque/releases/latest) list all assumptions.

## Building and releasing

```sh
pip install 'holidays>=0.60,<1'
python scripts/build_gtfs.py
```

This writes `build/gtfs-ibague.zip` from the tables in `data/`. The calendar covers three months from the build date; use `--start` for another date. [PROVENANCE.md](data/PROVENANCE.md) describes every table and how the lines and stops were updated.

*Build and validate GTFS* does the same with tests and the MobilityData validator. *Release GTFS* publishes the feed when the data or scripts change on `main`, and every month to extend the calendar. The download address stays the same.

## Research

- [Headways of 2026](research/official_frequency_2026.md) and [their transcription](research/official_resolution_005549_frequencies.csv)
- [Peak hours](research/clock_blocks_audit.md)
- [Service hours on the route maps](research/official_service_hours.csv)
- [Route changes of October 2026](research/route_changes_2026_10_19.md)
- [Fares of 2026](research/official_fares_2026.csv)
- [Stop codes and signs](research/stop_sources_audit.md)

The older research notes describe workflows and scripts that are no longer in the repository. They are in the history, up to commit `fa7316a`.

## Next steps

- Add routes 4 and 39, the four feeder routes, and the extensions to Cay and Juntas.
- Add the 2027 fares.
- Ask TransMusical for the official stop list per route. A [request](requests/solicitud_inventario_paraderos_2026-11-19.md) is drafted but not sent.

## Realtime research

[Realtime discovery and static route-ID crosswalk](research/realtime.md) documents passenger-information sources, the university feed's ID compatibility with our release, and outstanding data-access requirements. No realtime feed is produced.
