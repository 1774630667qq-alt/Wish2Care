import unittest
from unittest.mock import patch
from pathlib import Path

try:
    import yaml
except ModuleNotFoundError:  # pragma: no cover - exercised in minimal CI images
    yaml = None


ROOT = Path(__file__).resolve().parents[1]


def _scalar(value: str):
    value = value.strip()
    if not value:
        return None
    if value.lower() == "true":
        return True
    if value.lower() == "false":
        return False
    if value in {"null", "None", "~"}:
        return None
    if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
        return value[1:-1]
    try:
        return float(value) if "." in value else int(value)
    except ValueError:
        return value


def _load_acceptance_doc(path: Path):
    """Load the small acceptance ledger without making PyYAML mandatory."""
    text = path.read_text(encoding="utf-8")
    if yaml is not None:
        return yaml.safe_load(text)
    # Deterministic recursive parser for the small YAML subset used by the
    # acceptance ledger. It supports nested mappings, scalar lists and lists
    # of mappings without importing a second package in minimal CI images.
    entries = [(len(raw) - len(raw.lstrip()), raw.strip()) for raw in text.splitlines() if raw.strip() and not raw.lstrip().startswith("#")]
    def parse_block(index, indent):
        is_list = index < len(entries) and entries[index][0] == indent and entries[index][1].startswith("-")
        value = [] if is_list else {}
        while index < len(entries) and entries[index][0] == indent:
            line = entries[index][1]
            if is_list:
                if not line.startswith("-"): break
                rest = line[1:].strip(); index += 1
                if not rest:
                    if index < len(entries) and entries[index][0] > indent: child, index = parse_block(index, entries[index][0])
                    else: child = None
                    value.append(child); continue
                if ":" in rest and not rest.startswith(("\"", "'")):
                    key, raw_value = rest.split(":", 1); item = {key.strip(): _scalar(raw_value)}
                    if not raw_value.strip() and index < len(entries) and entries[index][0] > indent:
                        item[key.strip()], index = parse_block(index, entries[index][0])
                    if index < len(entries) and entries[index][0] > indent:
                        extra, index = parse_block(index, entries[index][0]); item.update(extra)
                    value.append(item)
                else: value.append(_scalar(rest))
            else:
                if line.startswith("-") or ":" not in line: index += 1; continue
                key, raw_value = line.split(":", 1); key = key.strip(); raw_value = raw_value.strip(); index += 1
                if raw_value: value[key] = _scalar(raw_value)
                elif index < len(entries) and entries[index][0] > indent: value[key], index = parse_block(index, entries[index][0])
                else: value[key] = None
        return value, index
    result, _ = parse_block(0, entries[0][0] if entries else 0)
    return result


class AcceptanceTests(unittest.TestCase):
    def test_fallback_parser_matches_pyyaml(self):
        if yaml is None:
            self.skipTest("PyYAML unavailable in this environment")
        path = ROOT / "acceptance.yaml"
        expected = yaml.safe_load(path.read_text(encoding="utf-8"))
        with patch.dict("sys.modules", {"yaml": None}):
            # The module-level reference is deliberately replaced to exercise
            # the same fallback path used by a minimal CI image.
            with patch(__name__ + ".yaml", None):
                self.assertEqual(_load_acceptance_doc(path), expected)

    def test_explicit_weights_sum_to_100_and_completion_clears_gate(self):
        document = _load_acceptance_doc(ROOT / "acceptance.yaml")
        checks = document["checks"]
        self.assertTrue(checks)
        self.assertEqual(sum(item["weight"] for item in checks), 100)
        for item in checks:
            self.assertGreaterEqual(item["completion"], 0)
            self.assertLessEqual(item["completion"], 100)
        weighted = sum(item["weight"] * item["completion"] for item in checks) / 100
        self.assertEqual(document["summary"]["weighted_completion_percent"], weighted)
        self.assertGreaterEqual(weighted, 80)


if __name__ == "__main__":
    unittest.main()
