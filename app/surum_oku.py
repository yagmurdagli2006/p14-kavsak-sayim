"""Derleme sırasında commit SHA'sını .git klasöründen okur (git kurulu olmadan)."""
import os
import pathlib
import sys

sha = os.environ.get("GIT_SHA", "").strip()
git = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".git")
if not sha and (git / "HEAD").exists():
    head = (git / "HEAD").read_text().strip()
    if head.startswith("ref: "):
        ref = head[5:]
        if (git / ref).exists():
            sha = (git / ref).read_text().strip()
        elif (git / "packed-refs").exists():
            for satir in (git / "packed-refs").read_text().splitlines():
                if satir.endswith(" " + ref):
                    sha = satir.split()[0]
    else:
        sha = head
pathlib.Path("/SURUM").write_text(sha or "bilinmiyor")
print("surum:", sha or "bilinmiyor")
