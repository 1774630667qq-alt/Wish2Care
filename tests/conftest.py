"""Hash-pinned offline observations; neither test fixture is a release archive."""
from hashlib import sha256
import json
from pathlib import Path

import pytest

_TEST = Path(__file__).resolve().parent
_ROOT = _TEST.parent
_INDEX = {
    "r2": "949aefc1d78538ca5d10c1b4fc31e8ab0d3037c89e99ec196e14c03d21248073",
    "r5": "0ff273e1cf355e5a9bc069ffc5179142122590f672e076fab0bced461b1e58de",
}


def _verified(version):
    directory = _TEST / "fixtures" / version
    assert directory.resolve() == directory
    assert not directory.is_relative_to(_ROOT / "artifacts")
    assert not directory.is_relative_to(_ROOT / "designs")
    files = {}
    for path in directory.rglob("*"):
        assert path.resolve() == path and not path.is_symlink()
        if path.is_file():
            files[path.relative_to(directory).as_posix()] = sha256(path.read_bytes()).hexdigest()
    assert files.pop("index.json") == _INDEX[version]
    assert json.loads((directory / "index.json").read_bytes()) == files
    return directory


@pytest.fixture(scope="session")
def r2_capture():
    """Known bad 3.54/4 mil CAD + negative native replies. Never read by the production CLI."""
    directory = _verified("r2")
    return directory / "staging", directory / "native"


@pytest.fixture(scope="session")
def r5_receipts():
    """Native observations, including non-conformities. CAD comes from current STAGING."""
    return _verified("r5")
