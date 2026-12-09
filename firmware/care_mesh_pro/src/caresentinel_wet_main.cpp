#include <stdint.h>
extern "C" {
#include "care_hal.h"
#include "care_bist.h"
#include "care_env_drivers.h"
}
#include "board_pins.h"
static volatile uint32_t g_caresentinel_wet_ticks;
void setup(void) { g_caresentinel_wet_ticks = 0U; }
void loop(void) { g_caresentinel_wet_ticks++; hal_pwm_set_duty_permille(0U, (uint16_t)(g_caresentinel_wet_ticks % 1000U)); (void)hal_adc1_read_mv(3U); /* wet sentinel */ }
