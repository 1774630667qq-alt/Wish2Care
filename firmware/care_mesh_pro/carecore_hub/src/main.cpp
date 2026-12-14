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
static uint32_t g_carecore_hub_ticks;
void setup(void) { g_carecore_hub_ticks = 0U; care_ct_tracker_init(&g_ct); care_eolr_engine_init(&g_eolr1); care_eolr_engine_init(&g_eolr2); }
void loop(void) { g_carecore_hub_ticks++; float samples[CARE_CT_SAMPLES];
    bool high_range = false;
    const bool valid = care_ct_capture(PIN_CT_LO_ADC, PIN_CT_HI_ADC, samples, &high_range);
    care_ct_result_t ct = {};
    if (valid) {
        ct = care_ct_tracker_step(&g_ct, samples, CARE_CT_SAMPLES, !hal_gpio_read(PIN_LOCAL_ACK_BTN), true);
        g_ct.high_range = high_range;
    }
    care_eolr_state_t eolr1 = care_eolr_engine_step(&g_eolr1, (float)hal_adc1_read_mv(PIN_EOLR1_ADC) / 1000.0f);
    care_eolr_state_t eolr2 = care_eolr_engine_step(&g_eolr2, (float)hal_adc1_read_mv(PIN_EOLR2_ADC) / 1000.0f);
    /* VBUS_SENSE_ADC is the 10k leg of the 15k/10k divider. The Hub has no ALS. */
    const uint32_t vbus_mv = 5U * hal_adc1_read_mv(PIN_VBUS_SENSE_ADC) / 2U;
    const care_ups_state_t ups = care_ups_blackout_with_ambient(vbus_mv >= 4350U, false, -1.0f);
    const bool alarm = ct.unattended_alert || eolr1 == CARE_EOLR_PANIC || eolr2 == CARE_EOLR_PANIC;
    hal_pwm_set_tone_hz(0U, alarm ? 2700U : 2200U);
    hal_pwm_set_duty_permille(0U, alarm ? 200U : 0U);
    hal_pwm_set_duty_permille(1U, ups.peripherals_shed ? ups.duty_permille : (alarm ? 600U : 0U));
    const uint16_t loop_events = care_eolr_events(&g_eolr1, 0U) | care_eolr_events(&g_eolr2, 1U);
    g_frame.board_id = 1U;
    g_frame.seq_id = g_carecore_hub_ticks;
    g_frame.event_mask = (alarm ? 1U : 0U) | loop_events;
    g_frame.battery_mv = (uint16_t)(2U * hal_adc1_read_mv(PIN_BAT_ADC));
    g_frame.appliance_w = (uint16_t)ct.watts;
    if (g_frame.event_mask && care_mesh_encode(&g_frame)) {
        hal_nvs_append_event(alarm ? "core-alarm" : "loop-fault");
        hal_mesh_broadcast((const uint8_t *)&g_frame, (uint8_t)sizeof(g_frame));
        hal_rs485_send((const uint8_t *)&g_frame, (uint8_t)sizeof(g_frame));
    } /* gateway */ }
