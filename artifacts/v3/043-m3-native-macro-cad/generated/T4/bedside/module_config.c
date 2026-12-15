#include "board_pins.h"
#include "module_config.h"

const module_instance_t bedside_modules[] = {
    {"bedside_AlertOutput_1", "AlertOutput", "buzzer_2k7_smd", -1},
    {"bedside_AlertOutput_indicator_1", "AlertOutput", "led_red_0603", -1},
    {"bedside_HumanAck_1", "HumanAck", "sw_tactile_smd", -1},
    {"bedside_AlertOutput_vibration_1", "AlertOutput", "conn_xh_2p_250", -1},
    {"bedside_NightLight_1", "NightLight", "conn_xh_2p_250", TIMER_NIGHT_LIGHT_PWM},
    {"bedside_WirelessEndpoint_1", "WirelessEndpoint", "mcu_esp32_wroom_32u", -1},
    {"bedside_RS485Endpoint_1", "RS485Endpoint", "rs485_sp3485", -1},
    {"bedside_BatterySupply_1", "BatterySupply", "conn_xh_2p_250", -1},
    {"bedside_LowDropoutRail_1", "LowDropoutRail", "ldo_tlv75733_1a", -1},
    {"bedside_ESP32Controller_1", "ESP32Controller", "mcu_esp32_wroom_32u", -1},
    {"bedside_PowerInputUSB_1", "PowerInputUSB", "usb_c_16p", -1},
    {"bedside_PowerORing_1", "PowerORing", "pmos_ao3401a", -1},
};

care_v3_config_t bedside_config(uint32_t generation) {
    care_v3_config_t cfg = care_v3_config_default(NODE_ID, generation);
    cfg.peer_mask = RADIO_PEERS | SERIAL_PEERS;
    cfg.required_mask = cfg.peer_mask;
    cfg.ack = PIN_ACK_BTN;
    cfg.battery = PIN_BAT_ADC;
    cfg.buzzer = PIN_BUZZER_PWM;
    cfg.light = PIN_NIGHT_LIGHT_PWM;
    cfg.led_red = PIN_STATUS_LED_R;
    cfg.vbus = PIN_VBUS_SENSE_ADC;
    cfg.vibration = PIN_VIB_DRIVE;
    return cfg;
}
