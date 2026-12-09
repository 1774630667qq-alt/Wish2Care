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
static care_mesh_frame_t g_frame;
static volatile uint32_t g_carecore_hub_ticks;
void setup(void) { g_carecore_hub_ticks = 0U; care_ct_tracker_init(&g_ct); care_eolr_engine_init(&g_eolr); }
void loop(void) { g_carecore_hub_ticks++; hal_pwm_set_duty_permille(0U, (uint16_t)(g_carecore_hub_ticks % 1000U)); float samples[8]; samples[0] = (float)hal_adc1_read_mv(PIN_CT_HI_ADC) / 1000.0f; samples[1] = (float)hal_adc1_read_mv(PIN_CT_LO_ADC) / 1000.0f; samples[2] = samples[0]; samples[3] = samples[1]; samples[4] = samples[0]; samples[5] = samples[1]; samples[6] = samples[0]; samples[7] = samples[1]; care_ct_result_t ct = care_ct_tracker_step(&g_ct, samples, 8U, !hal_gpio_read(PIN_LOCAL_ACK_BTN), true); care_eolr_state_t eolr1 = care_eolr_engine_step(&g_eolr, (float)hal_adc1_read_mv(PIN_EOLR1_ADC) / 1000.0f); care_eolr_state_t eolr2 = care_eolr_engine_step(&g_eolr, (float)hal_adc1_read_mv(PIN_EOLR2_ADC) / 1000.0f); care_ups_state_t ups = care_ups_blackout(hal_adc1_read_mv(PIN_VBUS_SENSE_ADC) > 1000U, (float)hal_adc1_read_mv(PIN_BAT_ADC) / 1000.0f); const bool alarm = ct.unattended_alert || eolr1 == CARE_EOLR_PANIC || eolr2 == CARE_EOLR_PANIC || ups.emergency_light; hal_pwm_set_tone_hz(0U, alarm ? 2700U : 2200U); hal_pwm_set_duty_permille(0U, alarm ? ups.duty_permille + 200U : 0U); hal_pwm_set_duty_permille(1U, alarm ? 600U : 0U); g_frame.board_id = 1U; g_frame.seq_id = g_carecore_hub_ticks; g_frame.event_mask = alarm ? 1U : 0U; g_frame.battery_mv = (uint16_t)hal_adc1_read_mv(PIN_BAT_ADC); g_frame.appliance_w = (uint16_t)ct.watts; const bool frame_ready = care_mesh_encode(&g_frame); if (alarm) hal_nvs_append_event("core-alarm"); if (frame_ready && alarm) { hal_mesh_broadcast((const uint8_t *)&g_frame, (uint8_t)sizeof(g_frame)); hal_rs485_send((const uint8_t *)&g_frame, (uint8_t)sizeof(g_frame)); } /* gateway */ }
