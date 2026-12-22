"""Check the built feed and print the release notes in Markdown."""
import csv
import io
import json
import sys
import zipfile
from collections import defaultdict
from pathlib import Path


def main(directory):
    notices = json.loads((directory / "validation/report.json").read_text())["notices"]
    count = lambda level: sum(n.get("totalNotices", 0) for n in notices if n.get("severity") == level)
    if count("ERROR"):
        raise SystemExit("Validator errors; refusing release")
    with zipfile.ZipFile(directory / "gtfs-ibague.zip") as z:
        rows = lambda name: list(csv.DictReader(io.StringIO(z.read(name + ".txt").decode())))
        routes, stops, info, trips, bands = rows("routes"), rows("stops"), rows("feed_info")[0], rows("trips"), rows("frequencies")
    day = lambda d: f"{d[:4]}-{d[4:6]}-{d[6:]}"
    trip = {t["trip_id"]: t for t in trips}
    minutes = defaultdict(set)
    for f in bands:
        t = trip[f["trip_id"]]
        minutes[t["route_id"], t["service_id"]].add(int(f["headway_secs"]) // 60)
    span = lambda v: str(min(v)) if min(v) == max(v) else f"{min(v)}–{max(v)}"
    print("""GTFS feed for the city buses in Ibagué, Tolima. Unofficial: made by ColombiaTransit, not by TransMusical or the bus companies.

**Download:** https://github.com/ColombiaTransit/Gtfs-ibaque/releases/latest/download/gtfs-ibague.zip

| Route | Course | Weekdays | Saturday | Sunday and public holidays |
|---|---|---|---|---|""")
    for r in routes:
        cells = " | ".join(span(minutes[r["route_id"], s]) + " min" for s in ("weekday", "saturday", "sunday"))
        print(f"| {r['route_short_name']} | {r['route_long_name']} | {cells} |")
    print(f"""
Valid from {day(info['feed_start_date'])} to {day(info['feed_end_date'])}. {len(stops)} stops. MobilityData validator: errors 0, warnings {count('WARNING')}.

## From published sources

- **Headways and service hours:** Resolución 005549 of 9 October 2026.
- **Routes and stops:** the GTFS feed of the Universidad de Ibagué, May 2026.
- **Route changes of 19 October 2026:** traced from TransMusical's route maps, for all 14 changed routes.

## Assumptions

- **Peak hours:** 06:00–08:30, 11:30–14:30 and 17:00–19:30, from the regulation of 2022. Later amendments could not be checked. Route 28 has its own afternoon peak, 16:00–18:00.
- **Service hours:** they follow the resolution. For some routes TransMusical's maps show slightly different hours.
- **Run times:** not measured. All trips use 15 km/h including stops, based on a national planning document of 2020.
- **Stops per route:** the university feed misses stops on many routes. Known stops next to the route line were added, so a bus may skip some of them. In rural areas, such as the road to Gualanday, Bulira and Villa Restrepo, long stretches have no known stops.
- **Stop names:** not official. They follow the nearest street crossing in OpenStreetMap, or the neighbourhood. The stop code is the number on the sign.
- **Route 53:** ends at the terminal in the university feed. It may be a temporary terminal.

**Not included:**
- **Routes 4 and 39,** and the feeder routes Chucuní, Llanos del Combeima, San Bernardo and Los Túneles.
- **Extensions:** one in three buses of route 35 continues to Cay, and one in three of route 48 to Juntas.
- **Route 29:** the morning detour around the Plaza de la 21 market.
- **Fares:** COP 3,300, and COP 3,400 on Sundays and public holidays in 2026. The 2027 fare is not known yet.

Corrections are welcome as an [issue](https://github.com/ColombiaTransit/Gtfs-ibaque/issues), in Spanish or English. [PROVENANCE.md](https://github.com/ColombiaTransit/Gtfs-ibaque/blob/main/data/PROVENANCE.md) describes the sources and all changes.

Base data: [Observatorio de Movilidad y Transporte, Universidad de Ibagué](https://github.com/omtu-unibague/gtfs-ibague). Lines and stop names contain data © OpenStreetMap contributors, available under the [ODbL](https://www.openstreetmap.org/copyright).

> **En español:** feed no oficial. Las frecuencias provienen de la Resolución 005549 de 2026, y los recorridos y paraderos, de la Universidad de Ibagué y los mapas de TransMusical. Los tiempos de recorrido, los nombres de los paraderos y parte de los paraderos de cada ruta son estimados.""")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
