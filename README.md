# GenerateSTL Engine

The geometry engine behind [generatestl.com](https://www.generatestl.com), the free
parametric STL generator suite for mechanical parts. This repository contains the
complete backend: a FastAPI service that turns JSON parameters into print-ready,
watertight binary STL files, with no external generation service and no accounts.

The web frontend at generatestl.com is not part of this repository. Everything the
site exports, however, is produced by exactly this code, so a file downloaded there
can be reproduced, inspected and verified here.

## What it generates

| Generator | Capabilities |
| --- | --- |
| Gears | Spur, helical and double-helical (herringbone), their internal versions, racks (by tooth count or length) and 90 degree straight bevel pairs. True involute flanks, module 0.3 to 75 mm, pressure angle, profile shift, helix angle. Hex, square, round and keyway bores generated in place. Bevel pairs export as wheel plus pinion in one ZIP. |
| Screws | Threaded rods, screws, nuts and washers with five thread profiles: metric 60 degree per ISO 68-1, trapezoidal per ISO 2904, Acme per ANSI B1.5, buttress and square. Multi-start and left-handed threads, blunt-start lead-ins, plain shank segments, end bevels, print undersize compensation. Six head shapes with hex-socket or Torx recesses, dimensions prefilled from ISO tables M2 to M20. Nut bores get a clearance of four times the configured slop, measured against printed reference parts. |
| Bearings | Print-in-place sliding bearings with two or three rings, a faithful pure-Python port of Ada Cohen's MIT-licensed [bearing-generator](https://github.com/osuushi/bearing-generator). The meshes reproduce its reference exports triangle for triangle. |
| Boxes | Parametric storage boxes with optional lipped lids. Wall, bottom and lid thickness are independent, lid clearance adjusts in 0.05 mm steps. |
| Grilles | Ventilation grilles and covers, rectangular or round, with slat, hex, circle or solid fill patterns and optional countersunk mounting holes. |
| Pegboard | Boards and matching hooks on a 24 mm grid, with threaded or flat mounting screw styles. |

Every export is a watertight binary STL sized in millimeters. Bevel pairs and screw
sets ship as ZIP archives.

## The GSTL header tag

Each exported STL carries its own recipe in the 80-byte STL header: a compact `GSTL`
tag that encodes the part type and every parameter used to generate it. `POST
/api/inspect` reads that tag back into parameters, which is how the website's
drag-and-drop reimport works. The format is append-only by design: files exported
today will keep opening in future versions.

## Run it

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app --port 8000
```

## API

- `GET /api/health` — liveness probe.
- `GET /api/schema` — JSON schema and choice lists for every part type.
- `POST /api/generate` — returns a binary STL, or a ZIP for bevel pairs and screw
  sets. Validation errors come back as HTTP 422 with a plain-text reason.
- `POST /api/inspect` — reads the `GSTL` header tag of a binary STL back into
  parameters.

Example:

```bash
curl -s -X POST http://localhost:8000/api/generate \
  -H "content-type: application/json" \
  -d '{"type":"spur","module":2,"teeth":24,"pressureAngle":20,"height":10,"hole":{"type":"none"}}' \
  -o spur_m2_z24.stl
```

## Configuration

- `GENERATESTL_CORS_ORIGINS` — comma-separated allowed origins (default
  `http://localhost:3000`).

## Tests

```bash
.venv/bin/python -m pytest -q
```

The suite covers every part type and compares generated meshes against golden STL
snapshots under `tests/goldens/`. The goldens are canonical output of this engine
itself, with one exception: `tests/goldens/osuushi-bearing/` holds reference meshes
exported from Ada Cohen's bearing-generator, and the bearing tests compare against
them vertex for vertex. Point `OSUUSHI_REF_DIR` somewhere else to use your own copy
of those exports.

## Project layout

```
app/
  main.py       FastAPI app: generate, inspect, schema, health
  schemas.py    request validation and limits for every part type
  stl.py        binary STL writer, watertightness helpers, GSTL header
  tag.py        GSTL tag encoding and decoding
  gears/        involute profiles, spur/helical/internal/rack/bevel builders
  screws/       thread profiles, heads, nuts, washers, set bundling
  bearings/     print-in-place bearing rings (osuushi port)
  boxes/        boxes and lipped lids
  grilles/      grille outlines and fill patterns
  pegboard/     boards and hooks
tests/          pytest suite plus golden STL snapshots
```

## License

MIT, see [LICENSE](LICENSE). The bearing geometry is derived from Ada Cohen's
MIT-licensed bearing-generator; the reference meshes under
`tests/goldens/osuushi-bearing/` retain that attribution.
