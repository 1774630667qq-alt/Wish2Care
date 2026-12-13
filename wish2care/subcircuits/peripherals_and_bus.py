from .power_ups import SubcircuitIR
from ..ir import ComponentInstanceIR, FunctionalZoneIR, NetIR


def peripherals_and_bus(*, page_id: str = "P4", block_id: str = "PERIPHERALS_BUS") -> SubcircuitIR:
    ids = [("ENV1", "temp_hum_sht30"), ("U_BUS", "rs485_sp3485"),
           ("J_BUS", "conn_xh_3p"), ("R_TERM", "res_120_basic"),
           ("R_SDA", "res_4k7_basic"), ("R_SCL", "res_4k7_basic"),
           ("Q_BUZ", "nmos_ao3400a"), ("D_BUZ", "diode_1n4148w"),
           ("Q_VIB", "nmos_ao3400a"), ("D_VIB", "diode_1n4148w"),
           ("SW_EN", "sw_tactile_smd"), ("J_UART", "conn_xh_4p"),
           ("LED_R", "led_red_0603"), ("LED_G", "led_green_0603"),
           ("LED_A", "led_amber_0603"), ("LED_W", "led_white_0603")]
    components = [ComponentInstanceIR(ref, catalog_id, float(index * 1.4), 0.0,
                                      courtyard=[(-0.9, -0.55), (0.9, -0.55),
                                                (0.9, 0.55), (-0.9, 0.55)])
                  for index, (ref, catalog_id) in enumerate(ids, 1)]
    nets = [
        NetIR("I2C_SDA", ["ENV1.1", "R_SDA.1"]),
        NetIR("I2C_SCL", ["ENV1.2", "R_SCL.1"]),
        NetIR("3V3", ["ENV1.3", "R_SDA.2", "R_SCL.2", "U_BUS.8", "J_UART.1"]),
        NetIR("GND", ["ENV1.4", "U_BUS.5", "J_BUS.3", "D_BUZ.2", "D_VIB.2", "J_UART.2"]),
        NetIR("RS485_RO", ["U_BUS.1", "J_UART.4"]),
        NetIR("RS485_DE", ["U_BUS.2", "U_BUS.3"]),
        NetIR("RS485_DI", ["U_BUS.4", "J_UART.3"]),
        NetIR("RS485_A", ["U_BUS.6", "J_BUS.1", "R_TERM.1"]),
        NetIR("RS485_B", ["U_BUS.7", "J_BUS.2", "R_TERM.2"]),
        NetIR("BUZZER_DRV", ["Q_BUZ.1", "D_BUZ.1"]),
        NetIR("VIB_DRIVE", ["Q_VIB.1", "D_VIB.1"]),
    ]
    return SubcircuitIR("sensor-bus-and-low-voltage-outputs", components, nets,
                        [FunctionalZoneIR("BUS", 0, 0, 24, 8, "3V3")],
                        {"page_id": page_id, "block_id": block_id, "block_title": "I2C / RS-485 / low-voltage outputs", "i2c_addresses": ["0x44"], "termination_ohm": 120,
                         "pwm_buzzer_hz": [2000, 2700]})
