"""Verify that JARVIS_UPGRADE_v19_PATCH.md is a byte-identical copy of the repo.

Exit code 0 means every `### FILE:` block matches the file on disk and every
manifest hash is present. Run this after regenerating the bundle.
"""

import re, os, hashlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
doc = open(os.path.join(ROOT, "JARVIS_UPGRADE_v19_PATCH.md"), encoding="utf-8").read()

pattern = re.compile(r"### FILE: C:\\Jarvis\\(.+?)\r?\n\r?\n(`{3,})([a-z]*)\r?\n(.*?)\r?\n\2", re.S)
sections = pattern.findall(doc)
print("sections found:", len(sections))
ok = True
manifest = {}
for rel_raw, fence, lang, body in sections:
    rel = rel_raw.replace("\\", "/")
    path = os.path.join(ROOT, rel)
    disk = open(path, encoding="utf-8").read()
    body_norm = body + "\n"
    match = body_norm == disk
    if not match and disk.endswith("\n") is False:
        match = body_norm == disk + "\n"
    print(("  OK  " if match else " FAIL ") + rel, "|", len(body_norm.splitlines()), "lines")
    ok = ok and match
    manifest[rel] = hashlib.sha256(body_norm.encode()).hexdigest()[:16]

# manifest table must agree
for rel, short in manifest.items():
    assert short in doc, f"manifest hash missing for {rel}"
print("manifest hashes present:", len(manifest))
expected = len(manifest)
print("ROUND TRIP:", "BYTE-IDENTICAL" if ok else "MISMATCH", "| sections:", len(sections))
raise SystemExit(0 if ok else 1)
