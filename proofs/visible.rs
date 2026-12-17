use vstd::prelude::*;

verus! {
/* TYPES */

// Project the borrowed page to the immutable fields read by matching_page.
struct VisiblePage { frame: Frame }
struct Frame { key: RenderKey }

spec fn increasing(pages: Seq<VisiblePage>) -> bool {
    forall|i: int, j: int| 0 <= i < j < pages.len()
        ==> (#[trigger] pages[i]).frame.key.page < (#[trigger] pages[j]).frame.key.page
}

// LOOKUP SPEC
    requires
        cursor <= pages.len(),
        increasing(pages@),
        forall|i: int| 0 <= i < cursor ==> pages@[i].frame.key.page < key.page,
    ensures
        match out {
            Some(j) => cursor <= j < pages.len() && pages@[j as int].frame.key == key
                && forall|i: int| 0 <= i < j ==> pages@[i].frame.key.page < key.page,
            None => forall|i: int| 0 <= i < pages.len() ==> pages@[i].frame.key != key,
        },
// END LOOKUP
// INVARIANT
        invariant
            start <= cursor <= pages.len(),
            increasing(pages@),
            forall|i: int| 0 <= i < cursor ==> pages@[i].frame.key.page < key.page,
        decreases pages.len() - cursor,
// END INVARIANT
/* LOOKUP */

spec fn contains(pages: Seq<VisiblePage>, key: RenderKey) -> bool {
    exists|v: int| 0 <= v < pages.len() && pages[v].frame.key == key
}

spec fn covers(pages: Seq<VisiblePage>, keys: Seq<RenderKey>, end: int) -> bool {
    forall|m: int| 0 <= m < end ==> contains(pages, #[trigger] keys[m])
}

// Abstract the two callers' payloads to a sequence of render keys. The lookup
// is the actual Rust function. A stale key aborts before the caller publishes.
fn ordered_batch(pages: &[VisiblePage], keys: &[RenderKey]) -> (ok: bool)
    requires
        increasing(pages@),
        forall|i: int, j: int| 0 <= i < j < keys.len()
            ==> (#[trigger] keys@[i]).page <= (#[trigger] keys@[j]).page,
    ensures ok == covers(pages@, keys@, keys.len() as int),
{
    let mut cursor = 0;
    let mut m = 0;
    let ghost mut advances: int = 0;
    while m < keys.len()
        invariant
            increasing(pages@),
            forall|i: int, j: int| 0 <= i < j < keys.len()
                ==> (#[trigger] keys@[i]).page <= (#[trigger] keys@[j]).page,
            m <= keys.len(),
            advances == cursor <= pages.len(),
            covers(pages@, keys@, m as int),
            forall|v: int, i: int| 0 <= v < cursor && m <= i < keys.len()
                ==> (#[trigger] pages@[v]).frame.key.page < (#[trigger] keys@[i]).page,
        decreases keys.len() - m,
    {
        let Some(index) = matching_page(pages, cursor, keys[m]) else {
            assert(!covers(pages@, keys@, keys.len() as int));
            return false;
        };
        proof {
            advances = advances + index - cursor;
            assert(advances <= pages.len());
            assert(exists|v: int| 0 <= v < pages.len() && pages@[v].frame.key == keys@[m as int]);
        }
        cursor = index;
        m += 1;
    }
    true
}

spec fn overlap(lo: int, hi: int, start: int, size: int) -> bool {
    let x = if lo > start { lo } else { start };
    lo <= x <= hi && start <= x < start + size
}

spec fn shared_pixel(lo: int, hi: int, start: int, size: int, x: int) -> bool {
    lo <= x <= hi && start <= x < start + size
}

proof fn overlap_is_nonempty(lo: int, hi: int, start: int, size: int)
    ensures overlap(lo, hi, start, size)
        == exists|x: int| shared_pixel(lo, hi, start, size, x),
{
    let x = if lo > start { lo } else { start };
    assert(overlap(lo, hi, start, size) == shared_pixel(lo, hi, start, size, x));
}

// CROP SPEC
    requires left <= right, top <= bottom, crop.width > 0, crop.height > 0,
    ensures out == (overlap(left as int, right as int, crop.x as int, crop.width as int)
        && overlap(top as int, bottom as int, crop.y as int, crop.height as int)),
// END CROP
/* INTERSECTION */

type PixelRect = PageLinkRect;

spec fn clip(x: int, end: int) -> int {
    if x < 0 { 0 } else if x > end { end } else { x }
}

// The old padding saturated the i32 operation before clipping. PDFium
// dimensions fit a positive i32, so clipping also removes that saturation.
spec fn saturated_i32(x: int) -> int {
    if x < i32::MIN { i32::MIN as int } else if x > i32::MAX { i32::MAX as int } else { x }
}

proof fn clip_equivalence(x: int, end: int)
    requires 0 <= end <= i32::MAX,
    ensures clip(saturated_i32(x), end) == clip(x, end),
{}

// PAD SPEC
    ensures
        out.left == clip(left - 1, width as int),
        out.right == clip(right + 2, width as int),
        out.top == clip(top - 1, height as int),
        out.bottom == clip(bottom + 2, height as int),
// END PAD
/* PAD */

// Observation model for PendingForward::check_live. Only relative order of
// the final clock reading and the deadline matters.
fn check_live(disconnected: Result<bool, ()>, revision: Result<(), ()>, now: u64, deadline: u64)
    -> (out: Result<(), ()>)
    ensures out.is_ok() == (disconnected == Ok(false) && revision.is_ok() && now < deadline),
{
    /* CHECK LIVE */
}

// Each transport operation can fail independently. The native tests also
// exercise the socket pair and the app's decision to publish its settings.
#[derive(Copy, Clone)]
struct Transport {
    encode: Result<(), ()>,
    nonblocking: Result<(), ()>,
    write: Result<(), ()>,
    shutdown: Result<(), ()>,
}

spec fn sent(t: Transport) -> bool {
    t.encode.is_ok() && t.nonblocking.is_ok() && t.write.is_ok() && t.shutdown.is_ok()
}

fn send(stream: Transport) -> (result: Result<(), ()>)
    ensures result.is_ok() == sent(stream),
{
    /* WRITE */
}

fn finish_with_token(slot: &mut Option<Transport>, error: Option<()>) -> (published: bool)
    ensures
        final(slot).is_none(),
        published == (old(slot).is_some() && sent(old(slot).unwrap()) && error.is_none()),
{
    /* REPLY */
}

#[derive(Structural, PartialEq, Eq, Copy, Clone)]
/* STAGE */

// Model the decision on a submitted flash while the event loop owns the
// pending request. The terminal and earlier crop/paint checks supply error.
fn publish_settings(stage: ForwardStage, document_id: DocumentId, slot: &mut Option<Transport>,
    error: Option<()>, disconnected: Result<bool, ()>, revision: Result<(), ()>, now: u64, deadline: u64)
    -> (publish: bool)
    ensures
        publish == (stage == ForwardStage::AwaitingFrame(document_id)
            && error.is_none() && disconnected == Ok(false) && revision.is_ok() && now < deadline
            && old(slot).is_some() && sent(old(slot).unwrap())),
        stage == ForwardStage::AwaitingFrame(document_id) ==> final(slot).is_none(),
        stage != ForwardStage::AwaitingFrame(document_id) ==> *final(slot) == *old(slot),
{
    if /* OWNER */ {
        /* COMMIT */
        true
    } else {
        false
    }
}
}
