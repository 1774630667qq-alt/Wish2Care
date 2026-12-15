#include "board_pins.h"
#include "module_config.h"

const module_instance_t whole_home_modules[] = {
    {"whole_home_DualRangeCT_1", "DualRangeCT", "opamp_mcp6002", -1},
    {"whole_home_SupervisedLoop_1", "SupervisedLoop", "conn_xh_2p_250", -1},
    {"whole_home_SupervisedLoop_2", "SupervisedLoop", "conn_xh_2p_250", -1},
    {"whole_home_WirelessEndpoint_1", "WirelessEndpoint", "mcu_esp32_wroom_32u", -1},
    {"whole_home_RS485Endpoint_1", "RS485Endpoint", "rs485_sp3485", -1},
    {"whole_home_BatterySupply_1", "BatterySupply", "conn_xh_2p_250", -1},
    {"whole_home_LowDropoutRail_1", "LowDropoutRail", "ldo_tlv75733_1a", -1},
    {"whole_home_ESP32Controller_1", "ESP32Controller", "mcu_esp32_wroom_32u", -1},
    {"whole_home_PowerInputUSB_1", "PowerInputUSB", "usb_c_16p", -1},
    {"whole_home_PowerORing_1", "PowerORing", "pmos_ao3401a", -1},
};

care_v3_config_t whole_home_config(uint32_t generation) {
    care_v3_config_t cfg = care_v3_config_default(NODE_ID, generation);
    cfg.peer_mask = RADIO_PEERS | SERIAL_PEERS;
    cfg.required_mask = cfg.peer_mask;
    cfg.battery = PIN_BAT_ADC;
    cfg.ct_hi[0] = PIN_CT_HI_ADC;
    cfg.ct_lo[0] = PIN_CT_LO_ADC;
    cfg.eolr[0] = PIN_EOLR_ADC;
    cfg.eolr[1] = PIN_EOLR_ADC_2;
    cfg.vbus = PIN_VBUS_SENSE_ADC;
    return cfg;
}
