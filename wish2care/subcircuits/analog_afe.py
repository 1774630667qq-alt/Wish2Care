from .power_ups import SubcircuitIR
from ..ir import ComponentInstanceIR, FunctionalZoneIR, NetIR


def analog_afe() -> SubcircuitIR:
    ids = [("J_CT", "jack_ct_3p5mm"), ("U_AFE", "opamp_mcp6002"), ("R_BURDEN", "res_100_basic"), ("R_GAIN", "res_100k_basic"), ("R_REF_UP", "res_15k_basic"), ("R_REF_DN", "res_10k_basic"), ("R_FILTER", "res_4k7_basic"), ("C_FILTER", "cap_100nf_basic"), ("D_ESD", "esd_srv05_4"), ("R_EOLR_UP", "res_10k_basic"), ("R_EOLR_DN", "res_22k_basic"), ("R_EOLR_TRIG", "res_3k3_basic")]
    components = [ComponentInstanceIR(ref, catalog_id, float(index * 1.5), 0.0, courtyard=[(-0.6, -0.6), (0.6, -0.6), (0.6, 0.6), (-0.6, 0.6)]) for index, (ref, catalog_id) in enumerate(ids, 1)]
    nets = [NetIR("CT_HI_ADC", ["J_CT.4", "R_BURDEN.1", "U_AFE.3"]), NetIR("CT_LO_ADC", ["U_AFE.1", "R_GAIN.1", "R_FILTER.1"]), NetIR("VREF_1V32", ["R_REF_UP.1", "R_REF_DN.1", "U_AFE.5"]), NetIR("EOLR_ADC", ["R_EOLR_UP.2", "R_EOLR_DN.1", "R_EOLR_TRIG.1", "D_ESD.1"]), NetIR("3V3", ["U_AFE.8", "R_EOLR_UP.1", "R_REF_UP.1"]), NetIR("GND", ["U_AFE.4", "R_REF_DN.2", "C_FILTER.2", "D_ESD.2"])]
    return SubcircuitIR("dual-range-ct-and-eolr-afe", components, nets, [FunctionalZoneIR("ANALOG", 0, 0, 24, 8, "3V3")], {"vref_v": 1.32, "gain_low": 1.0, "gain_high": 7.67, "anti_alias_hz": 338.6, "eolr_adc": "ADC1"})
