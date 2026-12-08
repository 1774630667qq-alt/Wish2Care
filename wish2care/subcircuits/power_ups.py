from __future__ import annotations
from typing import Any


def power_ups(*, board: str = "Board1", ldo: str = "ldo_tlv75733_1a") -> dict[str, Any]:
    return {
        "name": "usb-lipo-zero-reset-ups", "board": board, "components": [
            {"ref": "J_USB", "catalog_id": "usb_c_16p", "net": "VBUS"},
            {"ref": "F1", "catalog_id": "pptc_500ma_0805", "net": "VBUS_PROT"},
            {"ref": "D_TVS", "catalog_id": "tvs_5v_smaj", "net": "VBUS_PROT"},
            {"ref": "U_CHG", "catalog_id": "charger_tp4056", "net": "VBAT"},
            {"ref": "Q_BAT", "catalog_id": "pmos_ao3401a", "net": "VSYS"},
            {"ref": "D_OR", "catalog_id": "diode_ss14", "net": "VSYS", "pin_map": {"2": "VBUS_PROT", "1": "VSYS"}},
            {"ref": "U_LDO", "catalog_id": ldo, "net": "3V3"},
            {"ref": "C_VSYS1", "catalog_id": "cap_22uf_basic", "net": "VSYS"},
            {"ref": "C_VSYS2", "catalog_id": "cap_22uf_basic", "net": "VSYS"},
        ],
        "constraints": {"r_prog_ohm": 2200, "charge_current_ma": 500, "zero_reset_us": 1, "vbus_sense_max_v": 1.76, "bat_adc_leakage_ua": 0.0},
        "nets": {"VBUS_PROT": ["J_USB", "F1", "D_TVS", "U_CHG", "D_OR"], "VSYS": ["D_OR", "Q_BAT", "C_VSYS1", "C_VSYS2", "U_LDO"]},
    }
