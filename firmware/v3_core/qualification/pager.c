#include "care_v3.h"
#include "carepager_mate/src/board_pins.h"

care_v3_config_t pager_config(uint8_t id) {
    care_v3_config_t c = care_v3_config_default(id, 1);
    c.ack = PIN_ACK_BTN;
    c.vbus = PIN_VBUS_SENSE_ADC;
    c.battery = PIN_BAT_ADC;
    c.battery_gate = PIN_BAT_ADC_EN;
    c.buzzer = PIN_BUZZER_PWM;
    c.vibration = PIN_VIB_DRIVE;
    c.led_red = PIN_LED_R;
    c.led_green = PIN_LED_G;
    return c;
}
