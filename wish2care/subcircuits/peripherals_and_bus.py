"""Board-specific interfaces and low-voltage loads, in native reference order."""
from ..ir import FunctionalZoneIR
from ._circuit import Circuit, SubcircuitIR


def add_rs485(c: Circuit) -> None:
    c.add("U", "rs485_sp3485", "RS485_RX", "RS485_DE", "RS485_DE", "RS485_TX",
             "GND", "RS485_A", "RS485_B", "3V3")
    c.cap("100nf", "3V3")
    c.add("J", "conn_xh_3p", "RS485_A", "RS485_B", "GND")
    c.resistor("120", "RS485_A", "RS485_B")


def add_hub(c: Circuit) -> None:
    c.add("J", "conn_xh_4p", "3V3", "GND", "I2C_SDA", "I2C_SCL")
    for signal in ("I2C_SDA", "I2C_SCL"):
        c.resistor("4k7", "3V3", signal)
    c.low_side_load("buzzer_2k7_smd", "BUZZER_PWM", "BUZZER_LOW")
    c.low_side_load("conn_xh_2p", "NIGHT_LIGHT_PWM", "NIGHT_LIGHT_LOW")
    c.led("green", "STATUS_LED_G")
    c.led("red", "STATUS_LED_R")


def add_wet(c: Circuit) -> None:
    # SHT3x-DIS §§3.4–3.6: ADDR low selects 0x44, matching the firmware.
    # Unused ALERT (3) and nRESET (6) are NC: 89 -> 87 logical endpoints.
    # This is design intent only; compare the saved native board independently.
    c.add("U", "temp_hum_sht30", pins={
        1: "I2C_SDA", 2: "GND", 3: None, 4: "I2C_SCL",
        5: "3V3", 6: None, 7: "GND", 8: "GND",
    })
    c.cap("100nf", "3V3")
    for signal in ("I2C_SDA", "I2C_SCL"):
        c.resistor("4k7", "3V3", signal)
    c.add("J", "door_contact", "DOOR_CONTACT", "GND")
    c.resistor("10k", "3V3", "DOOR_CONTACT")
    c.add("J", "water_leak", "3V3", "WATER_ADC")
    c.resistor("10k", "WATER_ADC", "GND")
    # The external 5 V radar module shares ground and has a switched return.
    c.add("J", "mmwave_presence", "VBAT", "RADAR_RETURN", "RADAR_OUT", "GND")
    c.add("Q", "nmos_ao3400a", "MMWAVE_PWR_GATE", "GND", "RADAR_RETURN")
    c.resistor("100k", "MMWAVE_PWR_GATE", "GND")
    c.resistor("10k", "RADAR_OUT", "MMWAVE_OUT")
    c.resistor("15k", "MMWAVE_OUT", "GND")
    c.led("green", "STATUS_LED_G")


def add_pager(c: Circuit) -> None:
    c.low_side_load("buzzer_2k7_smd", "BUZZER_PWM", "BUZZER_LOW")
    c.low_side_load("conn_xh_2p", "VIB_DRIVE", "VIB_LOW")
    for color, signal in (("red", "LED_R"), ("green", "LED_G"),
                          ("amber", "LED_A"), ("white", "LED_W")):
        c.led(color, signal)


def peripherals_and_bus(*, board: str = "CareCore-Hub", page_id: str | None = None,
                        block_id: str = "PERIPHERALS_BUS") -> SubcircuitIR:
    from .family import compose
    c = compose(board)
    default_page = {"CareCore-Hub": "P4", "CareSentinel-Wet": "P2", "CarePager-Mate": "P3"}
    info = ({"i2c_addresses": ["0x44"], "nc_pins": ["U3.3", "U3.6"]}
            if c.board.name == "CareSentinel-Wet" else {"termination_ohm": 120})
    return c.view("interfaces", "sensor-bus-and-low-voltage-outputs",
                  FunctionalZoneIR("BUS", 0, 0, 24, 8, "3V3"),
                  page_id=page_id or default_page[c.board.name], block_id=block_id,
                  block_title="Sensors, bus and low-voltage outputs", **info)
