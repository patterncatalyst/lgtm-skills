---
name: lgtm-diagram-generator
description: Generate clean, consistent technical diagrams as paired files (a themed SVG to embed or commit, plus an editable .excalidraw source) from a short Python spec of boxes, arrows, labels, Enterprise Integration Patterns (Hohpe & Woolf) icons, and C4 model elements (person, software system, container, data store, queue, component, boundaries, deployment nodes, labelled relationships, auto key). Use this whenever you need a repeatable architecture diagram, flowchart, pipeline, sequence/lifecycle figure, layered/system diagram, EIP / messaging / integration-pattern figure (message, channel, router, translator, filter, splitter, aggregator, enricher, endpoint), C4 System Context / Container / Component / Dynamic / Deployment diagram, or "Figure N" for documentation, a tutorial, a README, or a slide, especially when diagrams must look uniform across a set, follow a house style (warm amber accent on Red Hat fonts), and ship as real files with an editable source rather than a one-off inline picture. Reach for it on "make a diagram of…", "draw the architecture/flow", "a figure showing…", "use the integration symbols", "make it C4", "container diagram", "deployment diagram", or any request to produce diagram assets on disk.
---

# LGTM diagram generator

`scripts/generate_diagram.py` turns one declarative spec into two files:

- `<name>.svg`: a clean, themed vector diagram (what you embed/commit), and
- `<name>.excalidraw`: the same diagram as editable Excalidraw v2 JSON
  (so anyone can open it on excalidraw.com and adjust).

`emit()` writes both and **self-validates** them (parses the SVG, loads the
JSON) before returning. Diagrams come out visually uniform because every
box, arrow, and label is drawn from the same small palette and rules, ideal
for a documentation set where figures must match.

## How to use it

```python
import sys; sys.path.insert(0, "scripts")   # path to this skill's scripts/
import generate_diagram as g

g.OUT = "assets/diagrams"        # output directory (default ".")
g.emit("request-flow", 880, 300,
       bands=[{"x":20, "y":40, "w":820, "h":120, "label":"service", "fill":"#fafafa"}],
       nodes=[
         {"x":40,  "y":70, "w":170, "h":60, "style":"user",   "lines":["Client", "browser"]},
         {"x":340, "y":70, "w":170, "h":60, "style":"accent", "lines":["API", "handler"]},
         {"x":640, "y":70, "w":170, "h":60, "style":"box",    "lines":["Database"]},
       ],
       edges=[
         {"x1":210, "y1":100, "x2":340, "y2":100, "label":"request"},
         {"x1":510, "y1":100, "x2":640, "y2":100, "label":"query", "amber":True},
       ],
       notes=[{"x":440, "y":30, "text":"one request, three hops", "anchor":"middle", "bold":True}])
# → writes assets/diagrams/request-flow.svg + .excalidraw
```

## The spec: five element kinds

**`nodes`**: labeled boxes. Required `x, y, w, h, lines`. `lines[0]` is the
bold title; any further strings are smaller grey detail lines, all centered.
`style` (default `"box"`) picks the palette:

| style    | look                                  | use for |
|----------|---------------------------------------|---------|
| `box`    | white, black border                   | the default thing |
| `accent` | warm wash, amber border               | the subject / the highlighted box |
| `user`   | light blue, blue border               | user-space / client side |
| `kernel` | grey wash, grey border                | kernel / system side |
| `sub`    | white, light-grey border              | secondary/aside boxes |
| `ghost`  | white, dashed grey border             | optional/absent/future things |
| `ink`    | light slate fill (#f1f5f9), slate border, dark text | emphasis / result box |

**`edges`**: arrows. Required `x1, y1, x2, y2`. Optional: `label`,
`amber: True` (accent-colored line + head), `dashed: True`, `bidir: True`
(arrowheads both ends), and `lx`/`ly` to nudge the label off the midpoint.
Labels get a white halo so they stay legible over a line or box.

**`bands`**: background framing rectangles drawn *behind* everything.
Required `x, y, w, h`. Optional `label` (sits **top-left**) and `fill`.

**`notes`**: free text. Required `x, y, text`. Optional `anchor`
(`start`/`middle`/`end`), `bold`, `size`, `color`.

**`icons`**: Enterprise Integration Patterns pictograms (Hohpe & Woolf
notation), for messaging and integration figures. Required `x, y, w, h, kind`.
Optional `label` (grey caption centred under the pictogram, which reserves ~18px
at the bottom of the cell). The pictogram is drawn in the house palette (amber
accent, slate strokes). `kind` is one of:

| kind | reads as |
|------|----------|
| `message` | a card with an amber header (a message/document) |
| `channel` / `pipe` | a channel (a pipe capsule) |
| `endpoint` | a channel ending in a plug (an endpoint) |
| `router` | a channel branching to two outputs (content-based router) |
| `translator` | a box turning one shape into another (circle to triangle) |
| `filter` | a funnel on a channel (message filter) |
| `splitter` | one message fanning to several |
| `aggregator` | several messages merging to one |
| `enricher` | a channel with a `+` (content enricher) |

Place an icon like a node (lay out `x/y/w/h`, then connect with `edges` to the
icon's cell edge). The SVG carries the true pictogram; the editable `.excalidraw`
companion renders each icon as a labelled accent box (an adjustable placeholder),
so open the `.svg` to see the real symbol. A cell about `160x100` reads well.

## C4 architecture diagrams

For software architecture, use the C4 model (Simon Brown, c4model.com) instead of
free-form boxes. `emit()` takes five more arguments for it; mix them with the plain
kinds above when a figure needs a note or a band. `c4_example.py` in `scripts/`
renders a complete container diagram.

```python
g.emit("c4-container-shop", 1000, 700,
       title="Container diagram: online bookstore",          # "<Type> diagram: <scope>"
       subtitle="the containers inside the bookstore and how they talk",
       boundaries=[{"x":220, "y":230, "w":760, "h":300, "kind":"system", "name":"Online bookstore"}],
       c4=[
         {"id":"buyer", "kind":"person", "x":250, "y":70, "w":200, "h":115,
          "name":"Buyer", "desc":"Browses and orders books"},
         {"id":"web", "kind":"container", "x":250, "y":280, "w":200, "h":100,
          "name":"Storefront API", "tech":"FastAPI", "desc":"Catalog search and checkout"},
         {"id":"db", "kind":"container_db", "x":250, "y":420, "w":200, "h":95,
          "name":"Orders DB", "tech":"PostgreSQL"},
       ],
       rels=[
         {"src":"buyer", "dst":"web", "label":"Places orders", "tech":"HTTPS/JSON", "lx":50},
         {"src":"web", "dst":"db", "label":"Reads and writes", "tech":"SQL", "lx":55},
       ],
       key={"x":30, "y":560, "cols":2})
```

**`c4`**: elements. Required `id, kind, x, y, w, h, name`. Optional `tech`
(rendered into the type line, `[Container: FastAPI]`), `desc` (one sentence),
`dashed` (planned or optional element). Name, type line and description wrap to the
box width automatically.

| kind | shape | type line |
|------|-------|-----------|
| `person` / `person_ext` | head + rounded body | `[Person]` / `[External Person]` |
| `system` / `system_ext` | box (blue / grey) | `[Software System]` / `[External System]` |
| `container` | amber box | `[Container: tech]` |
| `container_db` | cylinder | `[Container: tech]` |
| `container_queue` | horizontal pipe (topic, queue) | `[Container: tech]` |
| `container_ext` | grey box | `[External Container: tech]` |
| `component` | white box, amber border | `[Component: tech]` |

**`boundaries`**: framing rectangles with the name top-left and a type line under
it. Required `x, y, w, h, name`. `kind` is `system` (default), `container`,
`enterprise`, `group` (all dashed) or `deployment` (solid, light fill, for C4
deployment nodes; add `tech`, e.g. `"tech":"OpenShift 4.22"`). Nest deployment nodes
by listing the outer one first. Give a boundary an `id` and rels can start or end on
its edge ("istiod configures every sidecar in this namespace", "pods pull from the
registry"), which saves fanning one arrow out to every box inside.

**`rels`**: one-way relationships. Required `src, dst` (element ids) and `label`
(a verb phrase); `tech` adds a `[protocol]` line. Endpoints are clipped to the element
edges, so arrows never stop short or run into a box. Optional: `dashed` (asynchronous),
`step` (number prefix for **dynamic** diagrams: `"step":1` renders `1. Publishes`),
`via` (list of `[x, y]` waypoints for an elbow route), `points` (a full explicit
polyline), `sdx/sdy/ddx/ddy` (shift the source/target anchor off centre, for two
parallel arrows between the same pair), `pos` (0..1 along the longest segment, where
the label sits), `lx/ly` (nudge the label), `color` (`g.AMBER` to highlight a path).

**`key`**: `{"x", "y"}` plus optional `cols`, `colw`, `solid`, `dashed` (legend text
for the two line styles). Lists only the element kinds, boundary kinds and line styles
the diagram uses.

**`title` / `subtitle`**: centred at the top (title baseline y=32, subtitle y=54);
start content at y≈70.

### C4 rules

- Pick the level first: **System Context** (people + your system + external systems),
  **Container** (the deployable/runnable units and data stores inside one system),
  **Component** (inside one container), **Dynamic** (numbered steps of one scenario
  over context/container elements), **Deployment** (containers mapped onto deployment
  nodes: cluster, namespace, pod, VM). One level per diagram.
- Title is `"<Level> diagram: <scope>"`, e.g. `Deployment diagram: data mesh on OpenShift Local`.
- Every element has a `tech` except persons and software systems; every rel has a
  verb `label`, and a `tech` whenever a protocol or format is involved.
- Arrows point the way the dependency or data goes, never both ways. Two directions
  are two rels (offset them with `sdy/ddy` or `sdx/ddx`).
- Always draw a `key`.
- Name things as the code names them (service names, topics, schemas), and draw only
  relationships the code actually has.
- **Read the warnings.** `emit()` prints `warn:` lines for text that overflows its
  box, elements or boundaries past the canvas, and rel labels sitting on a box, on a
  boundary title or on another label. Nudge with `lx/ly`/`pos` or move boxes until
  the figure emits with no warnings. `emit()` also returns the warnings as a list,
  so a build script can fail on them. They are heuristics: text width is estimated
  from character counts, not font metrics, so look at the rendered figure too.
- Specs are validated before drawing: an unknown kind, a duplicate id, or a rel that
  names an id that doesn't exist raises a `ValueError` naming the culprit.

## Rules that keep diagrams clean (learned the hard way)

- **Nodes draw before edges**, so arrowheads land *on top* of boxes instead
  of hiding behind them. The generator already does this; author freely.
- **A container that holds other boxes must be a `band`, not a `node`.** A
  node's label is centered and would be hidden by the inner boxes; a band's
  label sits in the top-left corner, out of the way.
- **Every edge must terminate on a box edge or on another arrow**, never
  into empty space. Compute endpoints from the boxes you're connecting
  (e.g. right edge of A at `x = A.x + A.w` to left edge of B at `x = B.x`).
- **Lay boxes out first, then connect.** Pick `x/y/w/h` for every node, then
  derive edge endpoints from those coordinates.
- Typical canvas: `width` 700–900, `height` 250–450. Leave ~20px margins.
- **Labels name concepts, never internal codes.** A reader sees the picture, not
  your backlog. No chapter or part references in any label, line, edge label, or
  note (`Ch18`, `Chapter 3`, `Part 2`), no release markers (`rNN`), and no
  work-item / tracking codes (`DRQ-005`, `CAP-003`). Write the concept the code
  stood for: `BACKPLANE (Ch18, DRQ-005)` becomes `BACKPLANE`; `stateless, Ch15`
  becomes `stateless`. A figure's own number in its caption (`Figure 18.2`) is
  fine; a cross-reference to another chapter inside the drawing is not.
- **No em dashes or the ASCII ` -- ` substitute in label text.** Both read badly
  in an SVG (the ASCII form renders as a literal double hyphen). Use a comma,
  colon, or parentheses. This matches `lgtm-professional-voice` rule 12.

## Embedding the result

The SVG is standalone: drop it into any HTML/Markdown/site. In a Jekyll
site that uses an Excalidraw include, reference the base name and the
include wires up the `.svg` plus a download link to the `.excalidraw`
source. Otherwise, `<img src="name.svg">` or an inline `<object>` works
anywhere, and the `.excalidraw` file is the editable source of record.

### PNG for decks and documents

Render PNGs with `scripts/svg_to_png.py`, not a bare `cairosvg.svg2png` call:

```bash
uv run --no-project --quiet --with cairosvg python \
  ~/.claude/skills/lgtm-diagram-generator/scripts/svg_to_png.py name.svg png/name.png 1600
```

cairosvg uses only the first font family and never falls back per glyph, and Red Hat
Text has no arrows (`→ ← ↔ ⇒ ✓ ✗`), so a bare render draws them as boxes. The script
sets just the labels that hold one of those glyphs in a fontconfig sans that has it; the
SVG itself is unchanged. Use 1600 px for slides and 1400 px for DOCX figures, and look at
the PNG before shipping it.

In a pptxgenjs deck, place the PNG at its own aspect ratio: read the size from the
PNG header and fit it into the box. `sizing: {type: "contain", w, h}` with the box
passed as the image size stretches every figure to fill the box.

## Recoloring

The accent is amber (`#e8870c` / hover `#b8650a` / wash `#fff8ef`) to match
a specific house style. To rebrand, edit the `accent` entry in the `STYLES`
dict and the `AMBER` constant near the top of
`scripts/generate_diagram.py`; everything else is neutral greys.

## Diagram sets → `lgtm-relay`

A single figure needs no orchestration: write the spec and render it. A *set* that
must stay visually uniform does: use the `lgtm-relay` skill so Opus fixes the shared
visual grammar (layout, palette roles, label conventions) up front, Sonnet renders
each figure to it, and Opus checks the set for drift side by side.
