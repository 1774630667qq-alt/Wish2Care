#include <stdint.h>
extern "C" {
#include "care_hal.h"
#include "care_bist.h"
#include "care_env_drivers.h"
}
#include "board_pins.h"
static volatile uint32_t g_carepager_mate_ticks;
void setup(void) { g_carepager_mate_ticks = 0U; }
void loop(void) { g_carepager_mate_ticks++; hal_pwm_set_duty_permille(0U, (uint16_t)(g_carepager_mate_ticks % 1000U)); hal_pwm_set_tone_hz(0U, 2350U); /* pager */ }
