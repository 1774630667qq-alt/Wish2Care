import unittest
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
    # A deliberately small YAML subset parser covering this repository's
    # mappings, list-of-mappings, scalars, and inline lists.
    lines = text.splitlines()
    root = {}
    stack = [(-1, root)]
    for index, raw in enumerate(lines):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip())
        line = raw.strip()
        while stack and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if line.startswith("- "):
            if not isinstance(parent, list):
                continue
            item = {}
            parent.append(item)
            key, sep, value = line[2:].partition(":")
            if sep:
                item[key.strip()] = _scalar(value)
            stack.append((indent, item))
            continue
        key, sep, value = line.partition(":")
        if not sep:
            continue
        key = key.strip()
        value = value.strip()
        if value:
            parent[key] = _scalar(value)
        else:
            next_line = next((n.strip() for n in lines[index + 1:] if n.strip()), "")
            parent[key] = [] if next_line.startswith("-") else {}
            stack.append((indent, parent[key]))
    return root


class AcceptanceTests(unittest.TestCase):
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
