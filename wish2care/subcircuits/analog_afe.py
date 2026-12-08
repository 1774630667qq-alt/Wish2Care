from __future__ import annotations
from typing import Any


def analog_afe() -> dict[str, Any]:
    return {
        "name": "dual-range-ct-and-eolr-afe",
        "components": [
            {"ref": "J_CT", "catalog_id": "jack_ct_3p5mm"}, {"ref": "U_AFE", "catalog_id": "opamp_mcp6002"},
            {"ref": "R_BURDEN", "catalog_id": "res_100_basic", "value_ohm": 100},
            {"ref": "R_GAIN", "catalog_id": "res_100k_basic", "value_ohm": 100000},
            {"ref": "R_REF_UP", "catalog_id": "res_15k_basic", "value_ohm": 15000},
            {"ref": "R_REF_DN", "catalog_id": "res_10k_basic", "value_ohm": 10000},
            {"ref": "R_FILTER", "catalog_id": "res_4k7_basic", "value_ohm": 4700},
            {"ref": "C_FILTER", "catalog_id": "cap_100nf_basic", "value_nf": 100},
            {"ref": "D_ESD", "catalog_id": "esd_srv05_4"},
            {"ref": "R_EOLR_UP", "catalog_id": "res_10k_basic", "value_ohm": 10000},
            {"ref": "R_EOLR_DN", "catalog_id": "res_22k_basic", "value_ohm": 22000},
            {"ref": "R_EOLR_TRIG", "catalog_id": "res_3k3_basic", "value_ohm": 3300},
        ],
        "equations": {"vref_v": 3.3 * 10000 / (15000 + 10000), "gain_low": 1 + 100000 / 15000, "anti_alias_hz": 1 / (2 * 3.141592653589793 * 4700 * 100e-9)},
        "eolr": {"short_mv": 0, "trigger_mv": 600, "normal_mv": 1345, "open_mv": 2269, "adc": "ADC1"},
        "nets": {"CT_HI_ADC": {"window_mv": [150, 2450], "gain": 1.0}, "CT_LO_ADC": {"window_mv": [150, 2450], "gain": 7.67}, "EOLR_ADC": {"window_mv": [0, 2450]}},
    }
