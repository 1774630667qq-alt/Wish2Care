from __future__ import annotations
from ..ir import BoardIR, ComponentInstanceIR, FamilyDesignIR, HarnessLinkSpec, PanelIR, TestPointSpec


def build_care_mesh_pro() -> FamilyDesignIR:
    board1 = BoardIR("CareCore-Hub", 85, 60, components=[ComponentInstanceIR("U1", "mcu_esp32_wroom_32", 42, 30, locked=True), ComponentInstanceIR("U_AFE", "opamp_mcp6002", 25, 30)], test_points=[TestPointSpec("TP_VBUS", "VBUS", 5, 5, "5V"), TestPointSpec("TP_VBAT", "VBAT", 10, 5, "3.7V"), TestPointSpec("TP_3V3", "3V3", 15, 5), TestPointSpec("TP_VREF_1V32", "VREF_1V32", 20, 5, "1.32V"), TestPointSpec("TP_EOLR", "EOLR_ADC", 25, 5, "1.345V")])
    board2 = BoardIR("CareSentinel-Wet", 55, 42, components=[ComponentInstanceIR("U_ENV", "temp_hum_sht30", 28, 20, locked=True), ComponentInstanceIR("U2", "mcu_esp32_wroom_32", 42, 28, locked=True)], test_points=[TestPointSpec("TP_3V3", "3V3", 8, 5)])
    board3 = BoardIR("CarePager-Mate", 60, 45, components=[ComponentInstanceIR("U3", "mcu_esp32_wroom_32", 30, 22, locked=True), ComponentInstanceIR("J_RS485", "conn_xh_3p", 55, 22)])
    return FamilyDesignIR("CareMesh Pro", [board1, board2, board3], PanelIR("CarePager-Panel", 60, 45, ["ACK", "SOS", "STATUS"]), [HarnessLinkSpec("RS485_1_3", board1.name, board3.name, ["A", "B", "GND"])])
