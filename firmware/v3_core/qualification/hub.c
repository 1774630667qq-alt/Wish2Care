#include "care_v3.h"
#include "carecore_hub/src/board_pins.h"

care_v3_config_t hub_config(uint8_t id) {
    care_v3_config_t c = care_v3_config_default(id, 1);
    c.ack = PIN_LOCAL_ACK_BTN;
    c.vbus = PIN_VBUS_SENSE_ADC;
    c.battery = PIN_BAT_ADC;
    c.battery_gate = PIN_BAT_ADC_EN;
    c.buzzer = PIN_BUZZER_PWM;
    c.light = PIN_NIGHT_LIGHT_PWM;
    c.sda = PIN_I2C_SDA;
    c.scl = PIN_I2C_SCL;
    c.eolr[0] = PIN_EOLR1_ADC;
    c.eolr[1] = PIN_EOLR2_ADC;
    c.ct_lo[0] = PIN_CT_LO_ADC;
    c.ct_hi[0] = PIN_CT_HI_ADC;
    c.led_red = PIN_STATUS_LED_R;
    c.led_green = PIN_STATUS_LED_G;
    return c;
}
