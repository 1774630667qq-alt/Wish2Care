"""Read the R6 CAD and reject common layout and LED wiring regressions in memory."""

import pytest

from tools.eda_boundary import verify_schematic_geometry as geometry
from tools.eda_boundary.schematic_certificate import certificate
from tools.eda_boundary.schematic_roles import direction_report
from tools.verify_release_closure import FW, STAGING


HUB = "P4_RS485_I2C_Actuators"
WET = "P1_Battery_LDO_ESP32"
PAGER = "P3_Warble_Vib_QuadLED_ACK"
BRANCHES = {
    (HUB, "STATUS_LED_G_ANODE"): {"LED1.1", "R29.2"},
    (HUB, "STATUS_LED_R_ANODE"): {"LED2.1", "R30.2"},
    (WET, "STATUS_LED_G_ANODE"): {"LED1.1", "R13.2"},
    (PAGER, "LED_R_ANODE"): {"LED1.1", "R15.2"},
    (PAGER, "LED_G_ANODE"): {"LED2.1", "R16.2"},
    (PAGER, "LED_A_ANODE"): {"LED3.1", "R17.2"},
    (PAGER, "LED_W_ANODE"): {"LED4.1", "R18.2"},
}


def test_nine_sheets_have_legible_independent_functional_zones():
    report = geometry.audit_schematics(STAGING, require_r6=True)
    expected = {
        "CareCore-Hub": (188, [4, 3, 3, 4]),
        "CareSentinel-Wet": (87, [3, 3]),
        "CarePager-Mate": (128, [3, 2, 3]),
    }
    assert report["ok"] and report["boards"].keys() == expected.keys()
    live = {}
    for name, board in report["boards"].items():
        count, zones = expected[name]
        assert board["logical_endpoints"] == count and not board["errors"]
        assert [p["layout"]["partitions"] for p in board["pages"]] == zones
        for page in board["pages"]:
            layout = page["layout"]
            assert layout["horizontal_nets"] > 0 and 10 <= layout["title_size"] <= 12
            assert layout["component_labels"] == 2 * len(page["refs"])
            for net in page["direct_anodes"]:
                pins = {k for k, v in page["endpoints"].items() if v == net}
                assert sorted(pins) in page["local_links"]
                live[page["page"], net] = pins
    assert live == BRANCHES


def test_unmarked_conductors_are_exactly_seven_point_to_point_led_paths():
    graph = certificate(STAGING)
    assert graph["totals"]["nets"] == 403 and graph["totals"]["devices"] == 138
    live = {}
    for board in graph["boards"].values():
        for name, page in board["pages"].items():
            for group in page["regions"]:
                assert len(group["wire_ids"]) == 1
                if group["markers"]:
                    assert not group["net"].endswith("_ANODE")
                    continue
                key = name, group["net"]
                assert key not in live and len(group["contacts"]) == 2
                live[key] = {page["pins"][k]["role"] for k in group["contacts"]}
    assert live == BRANCHES
    # Several nets fan out across functional zones. Validate every marker
    # against its connected contacts instead of equating marker count to GPIOs.
    directions = direction_report(graph, FW)
    assert sum(len(v["gpio"]) for v in directions.values()) == 40
    assert all(v["unresolved_directional_symbols"] == 0 for v in directions.values())


def test_portless_path_requires_both_correct_devices_at_the_wire_ends():
    a, b, c, stub = (0, 0), (5, 0), (10, 0), (5, 5)
    graph = {a: {b}, b: {a, c}, c: {b}}
    pins = [(a, "R29.2", "C23138"), (c, "LED1.1", "C72043")]

    def valid(contacts):
        return geometry.direct_anode(HUB, "STATUS_LED_G_ANODE", contacts, graph, graph.keys())

    assert valid(pins)
    assert not valid(pins[:1])
    assert not valid([pins[0], (b, "LED1.1", "C72043")])
    assert not valid([pins[0], (c, "LED1.2", "C72043")])
    assert not valid([(a, "R29.2", "C23186"), pins[1]])
    graph[b].add(stub)
    graph[stub] = {b}
    assert not valid(pins)


@pytest.mark.parametrize("fault,reason", [
    ("rotation", "rotated or implicit label"),
    ("automatic", "implicit automatic NET label"),
    ("collision", "text collision"),
    ("partition", "partition spacing"),
    ("title", "page title clipped"),
])
def test_layout_does_not_accept_visual_regressions(monkeypatch, fault, reason):
    path = STAGING / "sch/Schematic1" / (HUB + ".esch2")
    rows = geometry.effective_records(path, "SCH_PAGE")
    label, = [v for h, v in rows if h["type"] == "ATTR" and v["key"] == "NET"
              and v["value"] == "STATUS_LED_G_ANODE"]
    if fault == "rotation":
        label["rotation"] = 90
    elif fault == "automatic":
        label["valueVisible"] = False
    elif fault == "collision":
        wire = next(v for h, v in rows if h["type"] == "LINE" and v["lineGroup"] == label["parentId"])
        label.update(x=wire["startX"], y=wire["startY"])
    elif fault == "partition":
        left, right = sorted([v for h, v in rows if h["type"] == "RECT" and v["dotY2"] == 770],
                             key=lambda v: v["dotX1"])
        right["dotX1"] = left["dotX2"] + 9
    elif fault == "title":
        records = list(geometry.stream(path))
        table, = [v for h, v in records if h["type"] == "TABLE" and v]
        cell, = [v for v in table["tableCell"] if v["value"] == "={@Page Name}"]
        table["colSizes"][cell["columnIndex"]] = 30
        monkeypatch.setattr(geometry, "stream", lambda _: iter(records))
    monkeypatch.setattr(geometry, "effective_records", lambda *_: rows)
    result = geometry.scan_page(path, require_r6=True)
    assert any(reason in error for error in result["errors"])
