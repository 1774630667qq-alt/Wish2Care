"""Offline evidence helpers. This module does not launch or attach to a client.

A registry match alone does not establish document readiness. Compare the
specific open response (ID + path + headless), require an exclusive live CLI
record, then check tab readiness, focus, and project identity separately.
"""
from __future__ import annotations

import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import struct
from zipfile import ZipFile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def assert_match(condition, message):
    if not condition:
        raise RuntimeError(message)


def select_owned(sessions, project: Path, sid=None):
    """No partial path, title-only, or ambiguous matches."""
    if len(sessions) != 1:
        return None
    expected = os.path.normcase(os.path.normpath(str(project)))
    matches = [s for s in sessions if s.get("origin") == "cli" and s.get("status") == "alive"
               and s.get("headless") is True and s.get("sessionId")
               and (not sid or s["sessionId"] == sid)
               and os.path.normcase(os.path.normpath(str(s.get("path") or ""))) == expected]
    return matches[0]["sessionId"] if len(matches) == 1 else None


def unpack_sheets(data, pages):
    """Bind pages by original filename, never by ZIP enumeration order."""
    result = {}
    with ZipFile(BytesIO(data)) as archive:
        names = [i for i in archive.infolist() if not i.is_dir() and i.filename.lower().endswith(".png")]
        assert_match(len(names) == len(pages), "native sheet count mismatch")
        for info in names:
            uid, = [k for k, title in pages.items() if title in Path(info.filename).stem]
            assert_match(uid not in result and 0 < info.file_size <= 64_000_000, "ambiguous/oversized sheet")
            png = archive.read(info)
            assert_match(png[:8] == b"\x89PNG\r\n\x1a\n" and png[12:16] == b"IHDR", "not a native PNG")
            assert_match(min(struct.unpack(">II", png[16:24])) > 900, "unexpected sheet resolution")
            result[uid] = png
    assert_match(len({digest(blob) for blob in result.values()}) == len(pages), "duplicate native sheet images")
    return result


def check_drc(bundle: Path, native: Path, kind: str) -> dict:
    """A previous headless failure is historical; only complete raw calls can qualify."""
    from tools.eda_boundary.native_review import read_drc
    return read_drc(bundle, native, kind)
