from .power_ups import SubcircuitIR
from ..ir import ComponentInstanceIR, FunctionalZoneIR, NetIR


def analog_afe(*, page_id: str = "P3", block_id: str = "ANALOG_AFE") -> SubcircuitIR:
    ids = [("J_CT", "jack_ct_3p5mm"), ("U_AFE", "opamp_mcp6002"),
           ("R_BURDEN", "res_100_basic"), ("R_GAIN", "res_100k_basic"),
           ("R_GAIN_REF", "res_3k3_basic"), ("R_REF_UP", "res_15k_basic"),
           ("R_REF_DN", "res_10k_basic"), ("R_FILTER_HI", "res_4k7_basic"),
           ("R_FILTER_LO", "res_4k7_basic"), ("C_REF", "cap_100nf_basic"),
           ("C_FILTER_HI", "cap_100nf_basic"), ("C_FILTER_LO", "cap_100nf_basic"),
           ("D_ESD", "esd_srv05_4"), ("R_EOLR1_UP", "res_10k_basic"),
           ("R_EOLR1_DN", "res_22k_basic"), ("R_EOLR2_UP", "res_10k_basic"),
           ("R_EOLR2_DN", "res_22k_basic")]
    components = [ComponentInstanceIR(ref, catalog_id, float(index * 1.5), 0.0,
                                      courtyard=[(-0.9, -0.55), (0.9, -0.55),
                                                (0.9, 0.55), (-0.9, 0.55)])
                  for index, (ref, catalog_id) in enumerate(ids, 1)]
    nets = [
        NetIR("3V3", ["U_AFE.8", "R_REF_UP.1", "R_EOLR1_UP.1", "R_EOLR2_UP.1"]),
        NetIR("GND", ["U_AFE.4", "R_REF_DN.2", "C_REF.2", "C_FILTER_HI.2", "C_FILTER_LO.2", "D_ESD.2", "J_CT.1"]),
        NetIR("VREF_DIV", ["R_REF_UP.2", "R_REF_DN.1", "C_REF.1"]),
        NetIR("VREF_1V32", ["U_AFE.1", "U_AFE.3", "R_BURDEN.2", "R_GAIN_REF.1"]),
        NetIR("CT_SENSE", ["J_CT.4", "R_BURDEN.1", "U_AFE.5"]),
        NetIR("CT_HI_FILTER", ["U_AFE.2", "R_FILTER_HI.1"]),
        NetIR("CT_HI_ADC", ["R_FILTER_HI.2", "C_FILTER_HI.1"]),
        NetIR("CT_LO_FEEDBACK", ["U_AFE.6", "R_GAIN.1"]),
        NetIR("CT_LO_ADC", ["U_AFE.7", "R_GAIN.2", "R_FILTER_LO.1"]),
        NetIR("CT_LO_FILTERED", ["R_FILTER_LO.2", "C_FILTER_LO.1"]),
        NetIR("EOLR1_ADC", ["R_EOLR1_UP.2", "R_EOLR1_DN.1", "D_ESD.1"]),
        NetIR("EOLR2_ADC", ["R_EOLR2_UP.2", "R_EOLR2_DN.1", "D_ESD.3"]),
    ]
    return SubcircuitIR("dual-range-ct-and-eolr-afe", components, nets,
                        [FunctionalZoneIR("ANALOG", 0, 0, 30, 10, "3V3")],
                        {"page_id": page_id, "block_id": block_id, "block_title": "SCT-013 dual-range CT / EOLR", "vref_v": 1.32, "gain_low": 1.0, "gain_high": 7.67,
                         "anti_alias_hz": 338.6, "eolr_adc": "ADC1"})
