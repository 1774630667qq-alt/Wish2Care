#include "care_v3.h"
#include "caresentinel_wet/src/board_pins.h"

care_v3_config_t wet_config(uint8_t id) {
    care_v3_config_t c = care_v3_config_default(id, 1);
    c.ack = PIN_TEST_BTN;
    c.water = PIN_WATER_ADC;
    c.door = PIN_DOOR_CONTACT;
    c.radar = PIN_MMWAVE_OUT;
    c.radar_gate = PIN_MMWAVE_PWR_GATE;
    c.sda = PIN_I2C_SDA;
    c.scl = PIN_I2C_SCL;
    c.battery = PIN_BAT_ADC;
    c.battery_gate = PIN_BAT_ADC_EN;
    c.led_green = PIN_STATUS_LED_G;
    return c;
}
