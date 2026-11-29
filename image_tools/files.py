"""Input discovery and byte-identical duplicate detection."""

import hashlib
import os
from pathlib import Path

SUFFIXES = {".jpg", ".jpeg", ".jfif", ".png", ".webp", ".avif", ".bmp", ".gif", ".tif", ".tiff"}
FILE_PATTERN = " ".join(f"*{suffix}" for suffix in sorted(SUFFIXES))


def path_key(path):
    return os.path.normcase(str(Path(path).resolve()))


def discover(paths, recursive=False):
    seen = set()
    for raw in paths:
        path = Path(raw).expanduser().resolve()
        if path.is_dir():
            candidates = sorted(path.rglob("*") if recursive else path.iterdir(), key=lambda p: str(p).casefold())
        else:
            candidates = [path]
        for candidate in candidates:
            if candidate.is_file() and candidate.suffix.lower() in SUFFIXES:
                key = path_key(candidate)
                if key not in seen:
                    seen.add(key)
                    yield candidate


def duplicate_paths(paths, cancel=None):
    """Keep the first path for each SHA-256; only hash equal-sized candidates."""
    groups = {}
    for path in paths:
        path = Path(path)
        groups.setdefault(path.stat().st_size, []).append(path)
    duplicates = []
    for candidates in groups.values():
        if len(candidates) < 2:
            continue
        hashes = set()
        for path in candidates:
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                while chunk := stream.read(1024 * 1024):
                    if cancel and cancel.is_set():
                        return []
                    digest.update(chunk)
            key = digest.digest()
            if key in hashes:
                duplicates.append(path)
            else:
                hashes.add(key)
    return duplicates
