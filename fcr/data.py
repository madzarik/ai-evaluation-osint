"""Download the pinned AVerImaTeC snapshot, verify hashes, load claims, normalise source domains."""
from __future__ import annotations

import hashlib
import json
import re
import zipfile
from pathlib import Path
from urllib.parse import urlparse

import httpx

from .config import Settings

HF_URL = "https://huggingface.co/datasets/{repo}/resolve/{rev}/{file}"
_ARCHIVE = re.compile(r"^https?://(?:web\.)?archive\.org/web/[^/]+/(.+)$", re.I)
_ARCHIVE_PH = re.compile(r"^https?://archive\.(?:ph|today|is|li|md)/[^/]+/(.+)$", re.I)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def domain(url: str | None) -> str:
    """Registrable-ish host of a URL; unwraps web.archive.org / archive.ph wrappers."""
    if not url:
        return ""
    u = url.strip()
    for rx in (_ARCHIVE, _ARCHIVE_PH):
        m = rx.match(u)
        if m:
            u = m.group(1)
    if not re.match(r"^[a-z]+://", u, re.I):
        u = "http://" + u
    host = (urlparse(u).hostname or "").lower()
    for prefix in ("www.", "m.", "mobile.", "amp."):
        if host.startswith(prefix):
            host = host[len(prefix):]
    return host


def download(s: Settings, force: bool = False) -> dict[str, str]:
    """Fetch the pinned files, extract images, write SHA256SUMS. Returns {file: sha256}."""
    raw = s.raw_dir
    raw.mkdir(parents=True, exist_ok=True)
    sums: dict[str, str] = {}
    with httpx.Client(follow_redirects=True, timeout=600) as client:
        for f in s.data.files:
            dest = raw / f
            if force or not dest.exists():
                url = HF_URL.format(repo=s.data.hf_repo, rev=s.data.revision, file=f)
                tmp = dest.with_suffix(dest.suffix + ".part")
                with client.stream("GET", url) as r:
                    r.raise_for_status()
                    with open(tmp, "wb") as out:
                        for chunk in r.iter_bytes(1 << 20):
                            out.write(chunk)
                tmp.rename(dest)
            sums[f] = sha256_file(dest)
    (raw / "SHA256SUMS").write_text("".join(f"{h}  {f}\n" for f, h in sums.items()))
    zips = [f for f in s.data.files if f.endswith(".zip")]
    for z in zips:
        if not (raw / "images").exists():
            with zipfile.ZipFile(raw / z) as zf:
                zf.extractall(raw)
    return sums


def verify(s: Settings) -> dict[str, str]:
    """Recompute hashes and compare with SHA256SUMS; raise on mismatch."""
    recorded = {}
    sums_file = s.raw_dir / "SHA256SUMS"
    if not sums_file.exists():
        raise SystemExit("data not downloaded: run `python -m fcr download`")
    for line in sums_file.read_text().splitlines():
        h, f = line.split("  ", 1)
        recorded[f] = h
    for f, h in recorded.items():
        if sha256_file(s.raw_dir / f) != h:
            raise SystemExit(f"hash mismatch for {f}; re-run `python -m fcr download --force`")
    return recorded


def load_claims(s: Settings) -> list[dict]:
    """All claims from the configured splits, each tagged with a stable `claim_id`."""
    out = []
    for split in s.data.splits:
        data = json.loads((s.raw_dir / f"{split}.json").read_text())
        for i, c in enumerate(data):
            c = dict(c)
            c["claim_id"] = f"{split}-{i:04d}"
            out.append(c)
    return out


def image_path(s: Settings, name: str) -> Path:
    return s.raw_dir / "images" / name
