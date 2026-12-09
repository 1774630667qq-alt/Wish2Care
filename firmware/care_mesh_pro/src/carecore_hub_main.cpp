#include <stdint.h>
extern "C" {
#include "care_hal.h"
#include "care_bist.h"
#include "care_env_drivers.h"
}
#include "board_pins.h"
static volatile uint32_t g_carecore_hub_ticks;
void setup(void) { g_carecore_hub_ticks = 0U; }
void loop(void) { g_carecore_hub_ticks++; hal_pwm_set_duty_permille(0U, (uint16_t)(g_carecore_hub_ticks % 1000U)); hal_gpio_write(2U, (g_carecore_hub_ticks % 20U) < 10U); /* gateway */ }
