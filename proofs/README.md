# Visible pages and forward replies

Run `python3 proofs/verify-visible.py --verus /path/to/verus` from the checkout.
The script extracts the current Rust fragments into a temporary crate and runs
Verus with `--no-cheating`. It also requires every mutation to fail a proof
obligation. A compiler error or missing extraction point fails the run.
The script and its substitutions are part of the trusted translation.

## Ordered pages

`matching_page` uses the actual `RenderKey` fields and structural equality.
The harness projects an immutable page through its shared frame to the key.
For strictly increasing page numbers and a cursor that has passed only smaller
pages, the result is the unique exact match or absence from the entire slice.
`ordered_batch` models iterating over nondecreasing match keys. It proves the
cursor invariant and acceptance exactly when every key exists. A successful
lookup advances by its index difference. Those differences telescope to at
most V, and a final failure can scan only the remaining suffix. Each of the
two joins takes O(M + V) comparisons for M matches and V visible pages.
Glyph projection, label layout, image transfer and page rendering have their
own costs. No timing improvement is asserted.

The ordering premise comes from the callers. `draw_continuous` pushes at most
one placement per increasing page. Single-page mode supplies a singleton.
`refresh_visible_matches` passes those keys in order to `find_visible_matches`,
which appends each page's hits before advancing. Retaining visible glyphs
preserves that order for overlay painting. The UI checks request, document,
submitted view and revision before publishing. An unmatched key rejects the
whole local batch. The worker keeps its generation checks. These caller and
invalidation properties are covered by source review and native tests.

## Pixels and acknowledgements

* `target_intersects_crop` compares inclusive ordered i32 endpoints with a
  nonempty half-open Kitty crop. A common integer pixel exists exactly when
  both intervals overlap. `page_rect_pixel_bounds` orders the four PDFium
  projections, and viewport placement supplies the crop or full frame.
* `padded_pixel_rect` adds paint margins using i64 before clipping. The proof
  checks all i32 coordinates and u32 sizes. For sizes through i32::MAX it also
  proves equivalence to saturating each endpoint in i32 before clipping.
  Reusing one projection assumes a stable PDFium page and render configuration
  would return the same four results. Native synthetic tests compare the paint
  bytes at 0, 90, 180 and 270 degrees. Device rounding, PDFium and the PDF
  content itself remain external.
* The reply model extracts the current owner comparison, liveness branches,
  socket consumption and success gate. The harness erases error text and
  replaces each I/O call by an arbitrary result. It models the clock by its
  ordering with the deadline and expands lazy error fallback. Given the pending
  request and a submitted highlight, publishing requires the matching document,
  no paint error, a live peer, a matching revision, time strictly before the
  deadline and local success through write and shutdown. The owner consumes
  the reply once. A different owner leaves it untouched.

The single UI loop pairs the flash and request, waits for positioning and a
successful terminal flush, checks the submitted crop, then sends the reply.
The current Neovim page-one plain-open payload carries no source target.
An identical external payload is indistinguishable on this wire. A source-map
endpoint still identifies a real target even at the origin. Rust tests exercise
both payloads, including the production parser, and inject a revision change
during flush. The model takes the paint decision as an input. It does not
verify the event loop, metadata freshness beyond the last sample, compositor
visibility, peer delivery, Lua focus or editor ownership. A peer may already
have read bytes if local shutdown subsequently fails.
