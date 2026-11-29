"""Hash local evidence safely and reuse digests for unchanged regular files."""
from __future__ import annotations

import hashlib
import os
import stat
from pathlib import Path
from threading import RLock


_CACHE: dict[str, tuple[tuple[int, int, int, int, int], str]] = {}
_LOCK = RLock()


def _identity(info: os.stat_result) -> tuple[int, int, int, int, int]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _digest(stream) -> str:
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
        digest.update(block)
    return digest.hexdigest()


def sha256_file(path: Path) -> str:
    """Return a verified digest, reusing it only while file identity is stable.

    O_NOFOLLOW prevents following a symlink where the platform supports it.
    The opened file and path are checked before/after hashing so a concurrent
    replacement or mutation cannot be cached as verified.
    """
    path = Path(path)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags)
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or path.is_symlink():
            raise ValueError("Required research evidence is unavailable")
        identity = _identity(before)
        cache_key = str(path.resolve(strict=True))

        with _LOCK:
            cached = _CACHE.get(cache_key)
            if cached and cached[0] == identity:
                current = os.stat(path, follow_symlinks=False)
                if _identity(current) == identity and stat.S_ISREG(current.st_mode):
                    return cached[1]

            result = _digest(stream)
            after = os.fstat(stream.fileno())
            current = os.stat(path, follow_symlinks=False)
            if (
                _identity(after) != identity
                or _identity(current) != identity
                or not stat.S_ISREG(current.st_mode)
                or path.is_symlink()
            ):
                raise ValueError("Research evidence changed during integrity verification")
            _CACHE[cache_key] = (identity, result)
            return result
