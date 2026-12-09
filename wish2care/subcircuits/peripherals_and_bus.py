from .power_ups import SubcircuitIR
from ..ir import ComponentInstanceIR, FunctionalZoneIR, NetIR


def peripherals_and_bus() -> SubcircuitIR:
    ids = [("ENV1", "temp_hum_sht30"), ("ENV2", "temp_hum_hdc1080"), ("ENV3", "env_bme280"), ("U_BUS", "rs485_sp3485"), ("J_BUS", "conn_xh_3p"), ("R_TERM", "res_120_basic"), ("Q_BUZ", "nmos_ao3400a"), ("D_BUZ", "diode_1n4148w"), ("Q_VIB", "nmos_ao3400a"), ("D_VIB", "diode_1n4148w"), ("SW_EN", "sw_tactile_smd"), ("J_UART", "conn_xh_4p"), ("LED_R", "led_red_0603"), ("LED_G", "led_green_0603"), ("LED_A", "led_amber_0603"), ("LED_W", "led_white_0603")]
    components = [ComponentInstanceIR(ref, catalog_id, float(index * 1.4), 0.0, courtyard=[(-0.6, -0.6), (0.6, -0.6), (0.6, 0.6), (-0.6, 0.6)]) for index, (ref, catalog_id) in enumerate(ids, 1)]
    nets = [NetIR("I2C_SDA", ["ENV1.1", "ENV2.1", "ENV3.3", "U_BUS.4"]), NetIR("I2C_SCL", ["ENV1.2", "ENV2.6", "ENV3.4", "U_BUS.3"]), NetIR("RS485_A", ["U_BUS.6", "J_BUS.1", "R_TERM.1"]), NetIR("RS485_B", ["U_BUS.7", "J_BUS.2", "R_TERM.2"]), NetIR("BUZZER_DRV", ["Q_BUZ.1", "D_BUZ.1"]), NetIR("VIB_DRIVE", ["Q_VIB.1", "D_VIB.1"]), NetIR("GND", ["U_BUS.5", "J_BUS.3", "D_BUZ.2", "D_VIB.2"])]
    return SubcircuitIR("sensor-bus-and-low-voltage-outputs", components, nets, [FunctionalZoneIR("BUS", 0, 0, 24, 8, "3V3")], {"i2c_addresses": ["0x44", "0x40", "0x76"], "termination_ohm": 120, "pwm_buzzer_hz": [2000, 2700]})
