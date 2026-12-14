from pathlib import Path
from io import BytesIO
from zipfile import ZipFile

import pytest

from tools.eda_boundary.verify_isolated_staging import select_owned, unpack_sheets


def test_session_selection_requires_all_provenance_fields():
    project = Path("disposable") / "only.eprj3"
    row = {"status": "alive", "origin": "cli", "headless": True,
           "sessionId": "local-only", "path": str(project)}
    assert select_owned([row], project) == "local-only"
    assert select_owned([row], project, "not-ours") is None
    assert select_owned([row, row], project) is None
    for name, bad in (("origin", "user"), ("status", "closed"), ("headless", False),
                      ("sessionId", ""), ("path", str(project.parent / "other.eprj3"))):
        assert select_owned([{**row, name: bad}], project) is None


def test_sheet_images_require_exact_native_export_not_one_page_per_board():
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        archive.writestr("Hub.png", b"not a page")
    with pytest.raises(RuntimeError, match="sheet count"):
        unpack_sheets(stream.getvalue(), {"one": "P1_Input", "two": "P2_Regulator"})
