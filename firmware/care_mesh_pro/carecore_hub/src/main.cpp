#include <stdint.h>
#include <stdbool.h>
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
static care_eolr_engine_t g_eolr1;
static care_eolr_engine_t g_eolr2;
static care_mesh_frame_t g_frame;
static volatile uint32_t g_carecore_hub_ticks;
void setup(void) { g_carecore_hub_ticks = 0U; care_ct_tracker_init(&g_ct); care_eolr_engine_init(&g_eolr1); care_eolr_engine_init(&g_eolr2); }
void loop(void) { g_carecore_hub_ticks++; float lo_samples[16]; bool lo_clipped = false;
    for (unsigned i = 0U; i < 16U; ++i) { const uint32_t mv = hal_adc1_read_mv(PIN_CT_LO_ADC); lo_clipped |= mv < 150U || mv > 3100U; lo_samples[i] = (float)mv / 1000.0f; }
    float active_samples[16];
    if (lo_clipped) { for (unsigned i = 0U; i < 16U; ++i) active_samples[i] = (float)hal_adc1_read_mv(PIN_CT_HI_ADC) / 1000.0f; }
    else { for (unsigned i = 0U; i < 16U; ++i) active_samples[i] = 1.32f + (lo_samples[i] - 1.32f) / 7.67f; }
    care_ct_result_t ct = care_ct_tracker_step(&g_ct, active_samples, 16U, !hal_gpio_read(PIN_LOCAL_ACK_BTN), true);
    care_eolr_state_t eolr1 = care_eolr_engine_step(&g_eolr1, (float)hal_adc1_read_mv(PIN_EOLR1_ADC) / 1000.0f);
    care_eolr_state_t eolr2 = care_eolr_engine_step(&g_eolr2, (float)hal_adc1_read_mv(PIN_EOLR2_ADC) / 1000.0f);
    care_ups_state_t ups = care_ups_blackout(hal_adc1_read_mv(PIN_VBUS_SENSE_ADC) > 1000U, (float)hal_adc1_read_mv(PIN_BAT_ADC) / 1000.0f);
    const bool alarm = ct.unattended_alert || eolr1 == CARE_EOLR_PANIC || eolr2 == CARE_EOLR_PANIC || ups.emergency_light;
    hal_pwm_set_tone_hz(0U, alarm ? 2700U : 2200U);
    hal_pwm_set_duty_permille(0U, (uint16_t)(alarm ? (ups.duty_permille > 800U ? 1000U : ups.duty_permille + 200U) : 0U));
    hal_pwm_set_duty_permille(1U, alarm ? 600U : 0U);
    g_frame.board_id = 1U; g_frame.seq_id = g_carecore_hub_ticks; g_frame.event_mask = alarm ? 1U : 0U;
    g_frame.battery_mv = (uint16_t)hal_adc1_read_mv(PIN_BAT_ADC); g_frame.appliance_w = (uint16_t)ct.watts;
    if (alarm && care_mesh_encode(&g_frame)) { hal_nvs_append_event("core-alarm"); hal_mesh_broadcast((const uint8_t *)&g_frame, (uint8_t)sizeof(g_frame)); hal_rs485_send((const uint8_t *)&g_frame, (uint8_t)sizeof(g_frame)); } /* gateway */ }
