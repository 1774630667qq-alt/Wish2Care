#include <stdint.h>
extern "C" {
#include "care_hal.h"
#include "care_bist.h"
#include "care_env_drivers.h"
#include "care_ct_appliance.h"
#include "care_eolr_safety.h"
#include "care_mesh_link.h"
#include "care_ups_blackout.h"
}
#include "board_pins.h"
static care_ct_tracker_t g_ct;
static care_eolr_engine_t g_eolr;
static const float g_samples[8] = {0.9f, -0.9f, 0.9f, -0.9f, 0.9f, -0.9f, 0.9f, -0.9f};
static volatile uint32_t g_carecore_hub_ticks;
void setup(void) { g_carecore_hub_ticks = 0U; care_ct_tracker_init(&g_ct); care_eolr_engine_init(&g_eolr); }
void loop(void) { g_carecore_hub_ticks++; hal_pwm_set_duty_permille(0U, (uint16_t)(g_carecore_hub_ticks % 1000U)); (void)care_ct_tracker_step(&g_ct, g_samples, 8U, false, true); (void)care_eolr_engine_step(&g_eolr, (float)hal_adc1_read_mv(PIN_EOLR_ADC) / 1000.0f); (void)care_ups_blackout(hal_gpio_read(PIN_VBUS_SENSE), (float)hal_adc1_read_mv(PIN_VBUS_SENSE) / 1000.0f); /* gateway */ }
