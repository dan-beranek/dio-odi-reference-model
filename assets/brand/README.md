# DIO/ODI brand assets

This directory contains a synchronized, distribution-ready copy of the DIO/ODI product-family icon set. The canonical source files and brand rules are maintained in the [DIO/ODI author-concept repository](https://github.com/dan-beranek/dio-odi-autorsky-koncept/tree/main/assets/brand).

## Product-family variants

- `dio-odi` — primary DIO/ODI identity (blue accent).
- `apps` — Apps family variant (amber accent).
- `mcp` — MCP variant (teal accent).
- `planner` — Planner variant used for AERG Planner (amber accent with a distinct central node).

Each variant includes its canonical SVG source and transparent PNG exports at 512 × 512 and 1024 × 1024 pixels under `family/raster/{size}/`.

The PNG exports are generated from the SVG sources, not enlarged from favicon files. The synchronization workflow retrieves the canonical SVG files from the author-concept repository and regenerates the PNG exports.

These are presentation assets only. Their presence does not alter the semantic scope, authority, or machine-readable content of the DIO/ODI Reference Model.
