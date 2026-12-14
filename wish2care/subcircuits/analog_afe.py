"""Shared 1x / 7.67x CT and independent dual EOLR topology."""
from ..ir import FunctionalZoneIR
from ._circuit import Circuit, SubcircuitIR


def add_analog(c: Circuit) -> None:
    c.add("J", "jack_ct_3p5mm", pins={"1": "VREF_DIV", "4": "CT_SENSE"})
    c.resistor("15k", "3V3", "VREF_DIV")
    c.resistor("10k", "VREF_DIV", "GND")
    c.cap("100nf", "VREF_DIV")
    c.resistor("100", "CT_SENSE", "VREF_DIV")
    c.add("U", "opamp_mcp6002", "CT_HI", "CT_HI", "CT_SENSE", "GND",
          "CT_SENSE", "CT_FB", "CT_LO", "3V3")
    c.cap("100nf", "3V3")
    c.resistor("22k", "CT_LO", "CT_FB")
    c.resistor("3k3", "CT_FB", "VREF_DIV")
    for channel in ("CT_HI", "CT_LO"):
        c.resistor("4k7", channel, channel + "_ADC")
        c.cap("100nf", channel + "_ADC")
    c.add("J", "conn_xh_3p", "EOLR1_ADC", "EOLR2_ADC", "GND")
    for adc in ("EOLR1_ADC", "EOLR2_ADC"):
        c.resistor("10k", "3V3", adc)
        c.resistor("22k", adc, "GND")


def analog_afe(*, page_id: str = "P3", block_id: str = "ANALOG_AFE") -> SubcircuitIR:
    from .family import compose
    return compose("CareCore-Hub").view(
        "analog", "dual-range-ct-and-eolr-afe", FunctionalZoneIR("ANALOG", 0, 0, 30, 10, "3V3"),
        page_id=page_id, block_id=block_id, block_title="SCT-013 dual-range CT / EOLR",
        vref_v=1.32, gain_low=1.0, gain_high=1.0 + 22000 / 3300,
        anti_alias_hz=338.6, eolr_adc="ADC1")
