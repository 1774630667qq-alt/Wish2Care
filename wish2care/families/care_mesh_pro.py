"""CareMesh Pro family metadata bound to the shared pin-level subcircuits."""
from __future__ import annotations

from ..ir import FamilyDesignIR, FunctionalZoneIR, HarnessLinkSpec, PanelIR, TestPointSpec
from ..bringup import PROBES
from ..subcircuits.family import compose


def _core():
    c = compose("CareCore-Hub")
    return c.finish([FunctionalZoneIR("POWER", 2, 2, 22, 30, "VBUS"),
                     FunctionalZoneIR("ANALOG", 30, 2, 24, 30, "3V3"),
                     FunctionalZoneIR("RF", 60, 40, 22, 18, "3V3")],
                    # Measured shared-pad centres; no assertion of physical probe access.
                    [TestPointSpec("TP_CORE_3V3", "3V3", *PROBES["TP_CORE_3V3"].center, "3.30 V"),
                     TestPointSpec("TP_CORE_VSYS", "VSYS", *PROBES["TP_CORE_VSYS"].center, "取决于 USB / 电池状态", ""),
                     TestPointSpec("TP_CORE_VREF", "VREF_DIV", *PROBES["TP_CORE_VREF"].center, "1.32 V")])


def _wet():
    c = compose("CareSentinel-Wet")
    return c.finish([FunctionalZoneIR("SENSE", 2, 2, 30, 28, "3V3"),
                     FunctionalZoneIR("RF", 37, 26, 16, 14, "3V3")],
                    [TestPointSpec("TP_WET_3V3", "3V3", *PROBES["TP_WET_3V3"].center, "3.30 V")])


def _pager():
    c = compose("CarePager-Mate")
    return c.finish([FunctionalZoneIR("ALARM", 2, 2, 28, 32, "VSYS"),
                     FunctionalZoneIR("RF", 42, 29, 16, 14, "3V3")],
                    [TestPointSpec("TP_PAGER_3V3", "3V3", *PROBES["TP_PAGER_3V3"].center, "3.30 V")])


def build_care_mesh_pro() -> FamilyDesignIR:
    core, wet, pager = _core(), _wet(), _pager()
    panel = PanelIR("CareCore-Overlay", 85.0, 60.0, ["ACK", "SOS", "STATUS", "POWER", "WATER"])
    links = [
        HarnessLinkSpec("RS485_CORE_PAGER", core.name, pager.name, ["RS485_A", "RS485_B", "GND"], True,
                        {"domain": "wired_rs485", "source_order": ["RS485_A", "RS485_B", "GND"], "target_order": ["RS485_A", "RS485_B", "GND"]}),
        HarnessLinkSpec("WET_ESP_NOW_ISOLATION", wet.name, core.name, ["VBAT", "GND", "ESP_NOW"], True,
                        {"domain": "wireless_isolation", "physical_cable": False, "local_connectors": ["J1", "J3", "J4", "J5"]}),
        HarnessLinkSpec("CORE_EXTERNAL_EOLR_SCT013", core.name, core.name,
                        ["EOLR1_ADC", "EOLR2_ADC", "GND", "VREF_DIV", "CT_SENSE"], True,
                        {"domain": "external_safety_loop", "eolr": ["10kΩ", "3.3kΩ"], "sct013": ["VREF_DIV", "CT_SENSE"]}),
    ]
    return FamilyDesignIR("CareMesh Pro", [core, wet, pager], panel, links)
