#!/usr/bin/env python3
"""Check page lookup, projection bounds and forward reply decisions from PDFTerm."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile
import textwrap


def unique(source, pattern):
    matches = re.findall(pattern, source, re.MULTILINE | re.DOTALL)
    if len(matches) != 1:
        raise SystemExit(f"Expected one match for {pattern!r}, found {len(matches)}")
    return matches[0]


def replace(source, old, new):
    if source.count(old) != 1:
        raise SystemExit(f"Expected one instance of {old!r}")
    return source.replace(old, new, 1)


def extract(root):
    app = (root / "src/app.rs").read_text()
    pdf = (root / "src/pdf.rs").read_text()
    kitty = (root / "src/kitty.rs").read_text()
    proof = (root / "proofs/visible.rs").read_text()
    types = [unique(pdf, r"^pub type DocumentId = [^;]+;")]
    for source, name in [(pdf, "FitMode"), (pdf, "DarkModeStyle"), (pdf, "RenderKey"), (kitty, "Crop"),
                         (pdf, "PageLinkRect")]:
        decl = unique(source, rf"^pub (?:enum|struct) {name} \{{.*?^\}}")
        types.append("#[derive(Structural, PartialEq, Eq, Copy, Clone)]\n" + decl.replace("#[default]", ""))
    proof = replace(proof, "/* TYPES */", "\n".join(types))
    lookup = unique(app, r"^fn matching_page\(.*?^\}")
    lookup = replace(lookup, "-> Option<usize> {", "-> (out: Option<usize>)\n" +
                     unique(proof, r"// LOOKUP SPEC\n(.*?)// END LOOKUP") + "{\n    let ghost start = cursor;")
    lookup = replace(lookup, "< key.page {", "< key.page\n" +
                     unique(proof, r"// INVARIANT\n(.*?)// END INVARIANT") + "    {")
    proof = replace(proof, "/* LOOKUP */", lookup)
    crop = unique(app, r"^fn target_intersects_crop\(.*?^\}")
    crop = replace(crop, "kitty::Crop", "Crop")
    crop = replace(crop, "-> bool {", "-> (out: bool)\n" +
                   unique(proof, r"// CROP SPEC\n(.*?)// END CROP") + "{")
    proof = replace(proof, "/* INTERSECTION */", crop)
    pad = unique(pdf, r"^fn padded_pixel_rect\(.*?^\}")
    pad = replace(pad, "-> PixelRect {", "-> (out: PixelRect)\n" +
                  unique(proof, r"// PAD SPEC\n(.*?)// END PAD") + "{")
    proof = replace(proof, "/* PAD */", pad)
    # Keep the control flow, treating the clock, poll, filesystem and local
    # transport results as arbitrary observations. Error strings are erased.
    nav = (root / "src/navigation.rs").read_text()
    live = unique(nav, r"pub fn check_live\(&self\) -> io::Result<\(\)> \{\n(.*?)^    \}")
    for old, new in [
        ("self.reply.disconnected()", "disconnected"),
        ("self.request.revision.check(&self.request.pdf)", "revision"),
        ("std::time::Instant::now()", "now"),
        ("self.deadline", "deadline"),
    ]:
        live = replace(live, old, new)
    live = re.sub(r"io::Error::(?:other|new)\(.*?\)\);", "());", live, flags=re.DOTALL)
    proof = replace(proof, "    /* CHECK LIVE */", textwrap.indent(textwrap.dedent(live), "    "))

    ipc = (root / "src/ipc.rs").read_text()
    reply = unique(ipc, r"pub fn finish_with_token\(.*? -> bool \{\n(.*?)^    \}")
    reply = replace(reply, "self.0.take()", "slot.take()")
    reply = replace(reply, "Some(mut stream)", "Some(stream)")
    body = unique(reply, r"let error = error.map.*?let result = .*?\}\)\(\);")
    ok = unique(body, r"ok: ([^,]+),")
    write = unique(body, r"let result = \(\|\| -> io::Result<\(\)> \{\n(.*?)^        \}\)\(\);")
    for old, new in [
        ("serde_json::to_vec(&reply)", "stream.encode"),
        ("stream.set_nonblocking(true)", "stream.nonblocking"),
        ("stream.write_all(&bytes)", "stream.write"),
        ("stream.shutdown(Shutdown::Write)", "stream.shutdown"),
    ]:
        write = replace(write, old, new)
    proof = replace(proof, "    /* WRITE */", textwrap.indent(textwrap.dedent(write), "    "))
    reply = replace(reply, body, f"let ok = {ok};\n        let result = send(stream);")
    reply = replace(reply, 'eprintln!("pdfterm: forward reply failed: {error}");', "")
    reply = replace(reply, "reply.ok", "ok")
    proof = replace(proof, "    /* REPLY */", textwrap.indent(textwrap.dedent(reply), "    "))
    # Model the decision to update inverse settings after the frame flush.
    # The event loop supplies the current pending request and any paint error.
    stage = unique(nav, r"^pub\(crate\) enum ForwardStage \{.*?^\}")
    proof = replace(proof, "/* STAGE */", replace(stage, "pub(crate)", "pub"))
    owner = unique(app, r"&& (pending.stage == ForwardStage::AwaitingFrame\(flash.document_id\))")
    owner = replace(owner, "pending.stage", "stage")
    owner = replace(owner, "flash.document_id", "document_id")
    proof = replace(proof, "/* OWNER */", owner)
    commit = unique(app, r"fn finish_forward\(.*?(let error = error.or_else.*?)(?=        let path = self.tab)")
    # Desugar lazy Option::or_else, which Verus does not provide.
    commit = replace(commit, "error.or_else(|| pending.check_live().err().map(|e| e.to_string()))",
                     "match error { Some(e) => Some(e), None => check_live(disconnected, revision, now, deadline).err() }")
    commit = replace(commit, "pending\n            .reply\n            .finish_with_token(error, self.focus_token.as_deref())",
                     "finish_with_token(slot, error)")
    commit = replace(commit, "return;", "return false;")
    proof = replace(proof, "/* COMMIT */", commit)
    return re.sub(r"// (LOOKUP SPEC|INVARIANT|CROP SPEC|PAD SPEC)\n.*?// END [^\n]+\n", "", proof, flags=re.DOTALL)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verus", default="verus")
    args = parser.parse_args()
    source = extract(Path(__file__).resolve().parents[1])
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "visible.rs"
        command = [args.verus, "--edition=2024", "--crate-type=lib", "--no-cheating",
                   "--num-threads", "2", "--triggers-mode=silent", str(path)]
        path.write_text(source)
        subprocess.run(command, check=True)
        for name, old, new in [
            ("skip equal page", "pages[cursor].frame.key.page < key.page", "pages[cursor].frame.key.page <= key.page"),
            ("ignore render key", "frame.key == key {", "frame.key.page == key.page {"),
            ("lose paint padding", "right as i64 + 2", "right as i64 + 1"),
            ("accept deadline", "now >= deadline", "now > deadline"),
            ("skip revision", "revision?;", ""),
            ("ignore write failure", "stream.write?;", "stream.write;"),
            ("wrong owner", "if stage == ForwardStage", "if stage != ForwardStage"),
            ("ignore reply", "if !finish_with_token(slot", "if finish_with_token(slot"),
            ("reuse socket", "slot.take()", "*slot"),
            ("exclude left edge", "right as i64 >=", "right as i64 >"),
            ("include bottom edge", "(top as i64) <", "(top as i64) <="),
        ]:
            path.write_text(replace(source, old, new))
            run = subprocess.run(command, text=True, capture_output=True)
            if run.returncode != 1 or not any(s in run.stderr for s in [
                "postcondition not satisfied", "invariant not satisfied", "assertion failed"
            ]):
                raise SystemExit(f"Missing proof failure for {name}: {run.stdout}{run.stderr}")
            print(f"Rejected mutation: {name}")


if __name__ == "__main__":
    main()
