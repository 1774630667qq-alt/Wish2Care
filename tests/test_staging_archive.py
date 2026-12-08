import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from eda_adapter.run_e2e_suite import _document_counts


def document(kind, uuid, components):
    header = json.dumps({"docType": kind, "uuid": uuid})
    return '{"type":"DOCHEAD"}||' + header + '|\n' + '{"type":"COMPONENT"}||{}|\n' * components


class StagingArchiveTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.pcb = self.root / "pcb/PCB2.epcb2"
        self.pcb.parent.mkdir()
        self.sheet = self.root / "sch/Schematic2/P1.esch2"
        self.sheet.parent.mkdir(parents=True)
        self.sheet.write_text(document("SCH_PAGE", "page", 1), encoding="utf-8")
        self.saved = {"boards": [{"board": "Board2", "pcbUuid": "pcb", "schematicUuid": "page"}]}

    def test_components_in_library_docs_cannot_mask_truncated_board(self):
        library = document("FOOTPRINT", "library", 24)
        self.pcb.write_text(library + document("PCB", "pcb", 0), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "0 main-document components"):
            _document_counts(self.root, self.saved)
        self.pcb.write_text(library + document("PCB", "pcb", 24), encoding="utf-8")
        self.assertEqual(_document_counts(self.root, self.saved)["pcb/PCB2.epcb2"], 24)

    def test_complete_board_from_other_run_is_rejected(self):
        self.pcb.write_text(document("PCB", "other-run", 24), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "mismatched main document"):
            _document_counts(self.root, self.saved)
