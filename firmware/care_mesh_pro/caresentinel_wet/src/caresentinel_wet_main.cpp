#include <stdint.h>
extern "C" {
#include "care_hal.h"
#include "care_bist.h"
#include "care_env_drivers.h"
#include "care_bathroom_syncope.h"
#include "care_env_drivers.h"
#include "care_i2c_heal.h"
}
#include "board_pins.h"
static bool g_i2c_recovered;
static volatile uint32_t g_caresentinel_wet_ticks;
void setup(void) { g_caresentinel_wet_ticks = 0U; g_i2c_recovered = false; }
void loop(void) { g_caresentinel_wet_ticks++; hal_pwm_set_duty_permille(0U, (uint16_t)(g_caresentinel_wet_ticks % 1000U)); care_bathroom_output_t bathroom; care_bathroom_step((care_bathroom_input_t){hal_gpio_read(PIN_DOOR_CONTACT), false, hal_adc1_read_mv(PIN_WATER_ADC) > 1000U, 25.0f, 70.0f, g_caresentinel_wet_ticks}, &bathroom); if (!g_i2c_recovered) g_i2c_recovered = care_i2c_recover_report(true).reinitialized; /* wet sentinel */ }
