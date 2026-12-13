from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any
from ..ir import ComponentInstanceIR, FunctionalZoneIR, NetIR


@dataclass
class SubcircuitIR:
    name: str
    components: list[ComponentInstanceIR] = field(default_factory=list)
    nets: list[NetIR] = field(default_factory=list)
    zones: list[FunctionalZoneIR] = field(default_factory=list)
    constraints: dict[str, Any] = field(default_factory=dict)

    def __getitem__(self, key: str):
        return getattr(self, key)

    def to_dict(self):
        return {"name": self.name, "components": [item.__dict__ for item in self.components], "nets": [item.__dict__ for item in self.nets], "zones": [item.__dict__ for item in self.zones], "constraints": self.constraints}


def power_ups(*, board: str = "Board1", ldo: str = "ldo_tlv75733_1a", page_id: str = "P1", block_id: str = "POWER_UPS") -> SubcircuitIR:
    ids = [("J_USB", "usb_c_16p"), ("F1", "pptc_500ma_0805"), ("D_TVS", "tvs_5v_smaj"), ("U_CHG", "charger_tp4056"), ("Q_BAT", "pmos_ao3401a"), ("D_OR", "diode_ss14"), ("U_LDO", ldo), ("C_VSYS1", "cap_22uf_basic"), ("C_VSYS2", "cap_22uf_basic")]
    components = [ComponentInstanceIR(ref, catalog_id, float(index * 2), 0.0, courtyard=[(-0.8, -0.8), (0.8, -0.8), (0.8, 0.8), (-0.8, 0.8)]) for index, (ref, catalog_id) in enumerate(ids, 1)]
    nets = [NetIR("VBUS_PROT", ["J_USB.A4", "F1.1", "D_TVS.2", "U_CHG.4", "D_OR.2"]), NetIR("VBAT", ["U_CHG.5", "Q_BAT.2"]), NetIR("VSYS", ["D_OR.1", "Q_BAT.3", "C_VSYS1.1", "C_VSYS2.1", "U_LDO.1"]), NetIR("GND", ["U_CHG.3", "U_LDO.2", "C_VSYS1.2", "C_VSYS2.2"])]
    return SubcircuitIR("usb-lipo-zero-reset-ups", components, nets, [FunctionalZoneIR("POWER", 0, 0, 20, 8, "VBUS")], {"board": board, "page_id": page_id, "block_id": block_id, "block_title": "USB UPS / zero-reset power", "r_prog_ohm": 2200, "charge_current_ma": 500, "zero_reset_us": 1, "vbus_sense_max_v": 1.76, "bat_adc_leakage_ua": 18.5})
