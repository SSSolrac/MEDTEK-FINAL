from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT_DIR = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))
from research_evidence_integrity import _CACHE, _digest, sha256_file


class ResearchEvidenceIntegrityTests(unittest.TestCase):
    def setUp(self):
        _CACHE.clear()

    def test_unchanged_file_reuses_verified_digest(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evidence.bin"
            path.write_bytes(b"original research evidence")
            expected = hashlib.sha256(path.read_bytes()).hexdigest()
            with patch("research_evidence_integrity._digest", wraps=_digest) as digest:
                self.assertEqual(sha256_file(path), expected)
                self.assertEqual(sha256_file(path), expected)
                self.assertEqual(digest.call_count, 1)

    def test_file_change_invalidates_cached_digest(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evidence.bin"
            path.write_bytes(b"version one")
            first = sha256_file(path)
            path.write_bytes(b"version two")
            os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 2_000_000_000))
            second = sha256_file(path)
            self.assertNotEqual(first, second)
            self.assertEqual(second, hashlib.sha256(b"version two").hexdigest())

    def test_same_size_change_with_restored_mtime_invalidates_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evidence.bin"
            path.write_bytes(b"approved evidence")
            first = sha256_file(path)
            original_mtime = path.stat().st_mtime_ns

            path.write_bytes(b"altered evidence!")
            os.utime(path, ns=(path.stat().st_atime_ns, original_mtime))

            second = sha256_file(path)
            self.assertNotEqual(first, second)
            self.assertEqual(second, hashlib.sha256(b"altered evidence!").hexdigest())

    def test_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target.bin"
            link = root / "link.bin"
            target.write_bytes(b"evidence")
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable on this filesystem")
            with self.assertRaises((OSError, ValueError)):
                sha256_file(link)


if __name__ == "__main__":
    unittest.main()
