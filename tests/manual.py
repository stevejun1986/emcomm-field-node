#!/usr/bin/env python3
"""The operator's manual: it builds, all of it, and carries no identity.

    python3 tests/manual.py

Needs reportlab (`sudo apt install python3-reportlab`), the same package
scripts/build_manual.py needs. Without it this fails rather than skipping: a
suite that reports success for a build it never attempted is the failure mode
this project keeps producing, with the test as the thing reporting it.

Drives the real builder against the real source, writing to a temporary
directory instead of docs/, then checks what came out:

  * every part, chapter and appendix heading reaches the PDF's story, in the
    source's order, and each after the first starts a new page
  * no Markdown markup survives into a rendered paragraph as literal text
  * the PDF's document metadata is the fixed, impersonal value, never the
    account or the machine that built it

and that the builder, a shipped script, carries its GPL notice.
"""
import getpass
import os
import re
import socket
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
os.chdir(REPO)
sys.path.insert(0, str(REPO / "scripts"))

try:
    import reportlab  # noqa: F401
except ImportError:
    sys.exit("MANUAL: FAILED -- reportlab is not installed "
             "(sudo apt install python3-reportlab)")

import build_manual as bm
from reportlab.platypus import PageBreak, Paragraph

# --- its license notice ------------------------------------------------------
# GPL, like the provisioner. The MIT helpers' notices are checked by maps.py.
head = (REPO / "scripts" / "build_manual.py").read_text(encoding="utf-8")[:1500]
assert ("GNU General Public License as published by" in head
        and "either version 3 of the License, or" in head
        and "Copyright (C) 2026" in head), "the builder needs its GPL notice"
print("  OK: the builder carries its GPL-3.0-or-later notice")

md = bm.SRC.read_text(encoding="utf-8")

# --- the story: headings, page breaks, leaked markup ----------------------
# Only unindented lines: the manual's indented code blocks carry "# comment"
# lines that are not headings and must not be counted as ones.
expected = [re.sub(r"^#{1,2} ", "", ln) for ln in md.splitlines()
            if re.match(r"^#{1,2} ", ln)]
assert len(expected) > 20, "the source has only %d part/chapter headings" % len(expected)

story = bm.render(md, bm.build_styles())
top = [(i, f) for i, f in enumerate(story)
       if isinstance(f, Paragraph) and f.style.name in ("H1", "H2Top")]
got = [f.text for _, f in top]
want = [bm.inline(h) for h in expected]
assert got == want, ("headings differ from the source:\n  missing %s\n  extra %s"
                     % ([h for h in want if h not in got][:5],
                        [h for h in got if h not in want][:5]))
print("  OK: all %d part, chapter and appendix headings rendered, in order" % len(got))

for n, (i, f) in enumerate(top):
    if n == 0:
        continue
    assert i > 0 and isinstance(story[i - 1], PageBreak), \
        "no page break before %r" % f.text
print("  OK: each of them after the first starts a new page")

leaks = []
for f in story:
    if isinstance(f, Paragraph):
        # Code spans are rendered as <font face="Courier">; strip them before
        # looking, since a code span may legitimately quote a backtick or **.
        plain = re.sub(r'<font face="Courier"[^>]*>.*?</font>', "", f.text)
        if "**" in plain or "`" in plain:
            leaks.append(plain[:80])
assert not leaks, "Markdown markup rendered as text: %s" % leaks[:3]
print("  OK: no ** or backtick survives into a rendered paragraph")

# --- the real build, into a temporary directory ---------------------------
in_docs = REPO / "docs" / "EmComm-Operators-Manual.pdf"
before = in_docs.stat().st_mtime_ns if in_docs.is_file() else None
with tempfile.TemporaryDirectory() as tmp:
    bm.OUT = Path(tmp) / "manual.pdf"
    bm.main()
    pdf = bm.OUT.read_bytes()
assert pdf.startswith(b"%PDF-"), "the builder did not write a PDF"
after = in_docs.stat().st_mtime_ns if in_docs.is_file() else None
assert before == after, "the test wrote to docs/ instead of its temporary directory"
print("  OK: builds a PDF (%d KB), written outside docs/" % (len(pdf) // 1024))

info = {k.decode(): v.decode("latin-1") for k, v in
        re.findall(rb"/(Author|Creator|Subject|Title) \((.*?)\)", pdf)}
for key in ("Author", "Creator", "Title"):
    assert key in info, "the PDF carries no %s field" % key
assert info["Author"] == bm.AUTHOR and info["Creator"] == bm.AUTHOR, info
identity = [s for s in {getpass.getuser(), socket.gethostname()} if len(s) >= 3]
for field, value in info.items():
    for s in identity:
        assert s not in value, "the PDF's %s field names %r" % (field, s)
print("  OK: metadata is %r, and names neither this account nor this machine"
      % bm.AUTHOR)

print("\nMANUAL: ALL ASSERTIONS PASSED")
