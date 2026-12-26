<!-- DO NOT EDIT HERE. Collected by wyred-docs/tools/collect.py. -->
<!-- source: wyred-kicad/docs/scene.md — edit THERE -->
!!! info "Collected page"
    source: `wyred-kicad/docs/scene.md` — **edit THERE**, not here. This page is
    aggregated read-only into the site at build time.

# `wyred_kicad.scene` — board geometry as a plain file

Reads a finished `.kicad_pcb` and writes everything needed to draw it, in millimetres and
without KiCad terms. `wyred-3d` turns the result into an AnchorSCAD model. `roundtrip`
writes one for every board it generates.

```text
python3 -m wyred_kicad.scene BOARD.kicad_pcb --out DIR [--no-models]
```

| flag | required | meaning |
|---|---|---|
| `BOARD.kicad_pcb` | yes | the board to read |
| `--out DIR` | yes | output directory |
| `--no-models` | no | skip KiCad's 3D export; component heights stay unknown |

## Outputs

- **`<stem>.scene.json`** — outline, holes, components, pads, measured heights, copper on
  every layer, lettering, solder mask, and their colours.
- **`<stem>.glb`** — KiCad's detailed 3D model. Not written with `--no-models`.

Tests: `tests/run_scene_tests.py`.
