from __future__ import annotations
from ..ir import BoardIR, ComponentInstanceIR, FamilyDesignIR, HarnessLinkSpec, PanelIR, TestPointSpec, MechanicalHoleSpec, KeepoutSpec, NetIR


def build_care_mesh_pro() -> FamilyDesignIR:
    holes = lambda w, h: [MechanicalHoleSpec(f"H{i}", x, y) for i, (x, y) in enumerate(((3, 3), (w - 3, 3), (w - 3, h - 3), (3, h - 3)), 1)]
    keepout = lambda w, h: [KeepoutSpec("RF_ANTENNA_KEEP_OUT", [(w - 18, h - 4), (w - 1, h - 4), (w - 1, h - 1), (w - 18, h - 1)], reason="ESP32 2.4GHz antenna")]
    tp = lambda names: [TestPointSpec(name, net, 4 + i * 5, 5, voltage) for i, (name, net, voltage) in enumerate(names)]
    board1 = BoardIR("CareCore-Hub", 85, 60, components=[ComponentInstanceIR("U1", "mcu_esp32_wroom_32", 42, 30, locked=True), ComponentInstanceIR("U_AFE", "opamp_mcp6002", 25, 30)], test_points=tp([("TP_VBUS", "VBUS", "5V"), ("TP_VBAT", "VBAT", "3.7V"), ("TP_3V3", "3V3", "3.3V"), ("TP_VREF_1V32", "VREF_1V32", "1.32V"), ("TP_EOLR", "EOLR_ADC", "1.345V"), ("TP_GND", "GND", "0V")]), holes=holes(85, 60), keepouts=keepout(85, 60), nets=[NetIR("GND"), NetIR("3V3")])
    board2 = BoardIR("CareSentinel-Wet", 55, 42, components=[ComponentInstanceIR("U_ENV", "temp_hum_hdc1080", 28, 20, locked=True), ComponentInstanceIR("U2", "mcu_esp32_wroom_32", 42, 28, locked=True)], test_points=tp([("TP_3V3", "3V3", "3.3V"), ("TP_GND", "GND", "0V"), ("TP_SDA", "I2C_SDA", "3.3V"), ("TP_SCL", "I2C_SCL", "3.3V"), ("TP_RS485_A", "RS485_A", "1.65V")]), holes=holes(55, 42), keepouts=keepout(55, 42), nets=[NetIR("GND"), NetIR("3V3")])
    board3 = BoardIR("CarePager-Mate", 60, 45, components=[ComponentInstanceIR("U3", "mcu_esp32_wroom_32", 30, 22, locked=True), ComponentInstanceIR("J_RS485", "conn_xh_3p", 55, 22)], test_points=tp([("TP_3V3", "3V3", "3.3V"), ("TP_GND", "GND", "0V"), ("TP_A", "RS485_A", "1.65V"), ("TP_B", "RS485_B", "1.65V"), ("TP_ACK", "ACK", "3.3V")]), holes=holes(60, 45), keepouts=keepout(60, 45), nets=[NetIR("GND"), NetIR("3V3")])
    return FamilyDesignIR("CareMesh Pro", [board1, board2, board3], PanelIR("CarePager-Panel", 60, 45, ["ACK", "SOS", "STATUS"]), [HarnessLinkSpec("RS485_1_3", board1.name, board3.name, ["A", "B", "GND"])])
