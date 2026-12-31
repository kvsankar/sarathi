# Navigation, typography and search

The build ships the navigation and offline search described here. These notes
preserve the non-obvious constraints behind them. The zoom view, controls,
picture titles, the figure index and 3D full screen are in `presentation.md`.

## Navigation

Breadcrumbs end in the current page, which is not a link and carries
`aria-current`. Prev and Next use the same depth-first walk as the sidebar, so
the reading order never disagrees with the navigation.

The sticky page-contents rail sits beside the text column rather than at the
window edge. Use `grid-template-columns: minmax(0, var(--doc-w)) 0
var(--toc-w)` with named areas and `justify-content: start`; the zero track
holds the resize handle. When the rail collapses, place it before the prose;
the aside follows the article in the DOM, so the mobile layout uses
`order: -1`. Column sizing, centring and the sticky breadcrumbs are in
`presentation.md` "Reading comfort" and "Page layout".

## Typography traps

Inline code must not change line height. Paint its ring with an inset shadow
instead of a border and do not give it a separate line height. Code blocks do
need their own tighter leading.

Display equations need a scrollable wrapper. `overflow-x` on `<math>` is not
reliable, so the build wraps block equations in `div.mathblock`. Keep
`min-width: 0` on both grid columns so a long equation or table cannot widen
the layout.

A class-level `display` rule overrides the browser's `[hidden]` rule. Any
component that sets `display` must restate `.component[hidden] { display:
none }`; handlers should also refuse duplicate activation.

After a CSS change, verify that it changes the measured result. If it changes
nothing, remove it and find the actual cause rather than shipping dead CSS.

## Maths in data files

Glossary definitions and reference titles live in TSV files rather than page
bodies. The build renders them through one cached pandoc batch so `$...$`
works there too. Keep glossary labels free of `$`, because the A-to-Z listing
sorts on the label; use Unicode in labels and LaTeX in definitions.

Pandoc's MathML output gives a function-application operator no visible
spacing. The stylesheet restores thin spacing only for the exact upright
function-name pattern, leaving ordinary `\mathrm{}` subscripts alone.

## Offline search

`tools/build.py` writes one search record per rendered section to
`assets/search-index.js`. The file assigns `window.__SEARCH__` and is loaded by
inserting a `<script>` element on the first keystroke. This is required for
`file://`: browsers refuse `fetch()` and `XMLHttpRequest` for a neighbouring
local file but allow a local script source.

Index the rendered text, after resolving citations and glossary terms. Strip
MathML annotations, glossary tooltip definitions and citation superscripts so
the index matches what readers see. Replace tags with spaces rather than
deleting them, or adjacent words become joined.

The index uses BM25-style ranking, with page titles and headings weighted more
heavily than body text. Records are sections rather than whole pages, so a
result can link directly to the relevant heading. Sort term keys and round
derived values before writing to preserve deterministic output.

Build the search control in JavaScript. With JavaScript disabled there is no
index to query, and an inert search box is worse than no search box. Keep its
keyboard controls and result-count announcement accessible.

## Review it by looking

Serve the site and inspect pages at several widths and in both themes. These
components are visual and interactive; a successful build does not establish
that they work.
