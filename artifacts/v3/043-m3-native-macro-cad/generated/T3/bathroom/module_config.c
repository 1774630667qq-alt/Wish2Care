#include "board_pins.h"
#include "module_config.h"

const module_instance_t bathroom_modules[] = {
    {"bathroom_DoorContact_1", "DoorContact", "conn_xh_2p_250", -1},
    {"bathroom_EnvironmentalI2C_1", "EnvironmentalI2C", "temp_hum_sht30", -1},
    {"bathroom_RadarPresence_1", "RadarPresence", "conn_xh_5p", -1},
    {"bathroom_WaterSense_1", "WaterSense", "conn_xh_2p_250", -1},
    {"bathroom_WirelessEndpoint_1", "WirelessEndpoint", "mcu_esp32_wroom_32u", -1},
    {"bathroom_BatterySupply_1", "BatterySupply", "conn_xh_2p_250", -1},
    {"bathroom_LowDropoutRail_1", "LowDropoutRail", "ldo_tlv75733_1a", -1},
    {"bathroom_ESP32Controller_1", "ESP32Controller", "mcu_esp32_wroom_32u", -1},
};

care_v3_config_t bathroom_config(uint32_t generation) {
    care_v3_config_t cfg = care_v3_config_default(NODE_ID, generation);
    cfg.peer_mask = RADIO_PEERS;
    cfg.required_mask = cfg.peer_mask;
    cfg.battery = PIN_BAT_ADC;
    cfg.door = PIN_DOOR_CONTACT;
    cfg.scl = PIN_I2C_SCL;
    cfg.sda = PIN_I2C_SDA;
    cfg.radar = PIN_MMWAVE_OUT;
    cfg.radar_gate = PIN_MMWAVE_PWR_GATE;
    cfg.water = PIN_WATER_ADC;
    cfg.warmup_ms = 5000U;
    return cfg;
}
