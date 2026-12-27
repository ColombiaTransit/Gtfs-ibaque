# Where the data comes from

Made on 22 December 2026 from these sources:

- **Base:** the GTFS feed of the Observatorio de Movilidad y Transporte, Universidad de Ibagué, [version of 22 May 2026](https://github.com/omtu-unibague/gtfs-ibague/tree/55be037eaeaa7031eb095af53929e4ef2caaba9a). That repository states no licence. The maintainer of this project confirmed on 10 December 2026 that the feed may be released.
- **Headways and service hours:** Resolución 005549 of 9 October 2026, see [the transcription](../research/official_resolution_005549_frequencies.csv).
- **Route changes of 19 October 2026:** the [route maps of TransMusical](https://transmusical.gov.co/rutas/), traced on OpenStreetMap streets.
- **Stop names:** the nearest street crossing in OpenStreetMap.

| File | Contents |
|---|---|
| `routes.csv` | Route names, and the headsign for direction 0 and 1 |
| `stops.csv` | Stops. `stop_code` is the number on the sign, taken from the university feed |
| `patterns.csv` | Stop order per route and direction, with the distance along the line in metres |
| `shapes.csv` | Route lines |
| `service.csv` | Headways per route, day type and time band |

## How the lines were updated

The maps of the 14 changed routes were matched to the university lines. Parts that no longer matched were replaced by the streets on the map, respecting one-way streets.

| Route | Change |
|---|---|
| 1 | New line in both directions, Delicias to Arboleda Campestre |
| 2 | Via Calle 69 and Jordán to Avenida Carrera 5 |
| 7 | Return via Calle 19, Carrera 1, Calle 15 and Carrera 2 |
| 8 | Outbound via Calle 100. The two short variants of the old feed are removed |
| 9 | Extended to Santa Cruz |
| 15 | Ends at the Panóptico |
| 21 | Return follows the current line near the Piscinas Olímpicas |
| 28 | Via Parque Caiké in both directions; outbound change in the centre |
| 37 | Return via Calle 15, from the earlier prerelease |
| 40 | Outbound changed in the centre and near the Piscinas Olímpicas |
| 48 | Via Avenida Guabinal in both directions |
| 50 | Return via Calle 42 and Avenida Guabinal |
| 19, 29 | The lines already matched the new maps |

## How stops were added

The university feed misses stops on many routes; route 22 outbound had 11 on 16 km. Known stops lie 2 to 17 m to the right of the line. Where a route had more than 700 m without a stop, known stops from other routes were added if they lie up to 18 m to the right of the line. Stops that are no longer on the line were removed. One stop, `CT-23` (La Florida), was created at the end of route 23.

A loop that passes the same stop again serves that stop once. The second visit was removed on route 2 return (stop 924, after a 589 m loop) and on routes 21 and 50 return (stop 469, after a 290 m loop), 27 December 2026: OTP reported every expanded trip as a zero-distance hop. `test_no_stop_twice_in_a_row` keeps it that way.
