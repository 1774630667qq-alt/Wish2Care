#include <math.h>
#include <stdio.h>
#include <string.h>
#include "care_bathroom_syncope.h"
#include "care_bist.h"
#include "care_ct_appliance.h"
#include "care_eolr_safety.h"
#include "care_env_drivers.h"
#include "care_i2c_heal.h"
#include "care_mesh_link.h"
#include "care_spatial_transit.h"
#include "care_ups_blackout.h"
#include "care_elder_ux.h"
#include "hal_sim_host.h"

static unsigned checks;
static unsigned failures;
#define CHECK(expr) do { checks++; if (!(expr)) { failures++; fprintf(stderr, "FAIL:%s\n", #expr); } } while (0)

int main(void) {
    CHECK(care_bist_run(3300, 1320, true, true).rail_3v3);
    CHECK(care_bist_run(3300, 1320, true, true).vref);
    CHECK(!care_bist_run(3000, 1320, true, true).rail_3v3);
    CHECK(care_eolr_classify(0.1f) == CARE_EOLR_SHORT);
    CHECK(care_eolr_classify(0.6f) == CARE_EOLR_PANIC);
    CHECK(care_eolr_classify(1.3f) == CARE_EOLR_ARMED);
    CHECK(care_eolr_classify(2.2f) == CARE_EOLR_OPEN);
    care_eolr_engine_t eolr; care_eolr_engine_init(&eolr);
    CHECK(care_eolr_engine_step(&eolr, 0.1f) == CARE_EOLR_OPEN);
    care_eolr_engine_step(&eolr, 0.1f); care_eolr_engine_step(&eolr, 0.1f);
    CHECK(care_eolr_engine_step(&eolr, 0.1f) == CARE_EOLR_SHORT);
    care_eolr_engine_t second;
    care_eolr_engine_init(&second);
    CHECK(care_eolr_events(&second, 1U) == 0U);
    for (unsigned i = 0; i < 8U; ++i) care_eolr_engine_step(&second, (i % 2U) ? 0.6f : 1.44f);
    CHECK(!second.confirmed); /* different consecutive candidates are not stable */
    for (unsigned i = 0; i < 3U; ++i) care_eolr_engine_step(&second, 0.6f);
    CHECK(care_eolr_events(&eolr, 0U) == 16U && care_eolr_events(&second, 1U) == 64U);
    for (unsigned i = 0; i < 3U; ++i) care_eolr_engine_step(&second, 2.27f);
    CHECK(care_eolr_events(&second, 1U) == 256U && eolr.state == CARE_EOLR_SHORT);
    float window[CARE_CT_SAMPLES];
    bool high_range;
    sim_set_adc(36U, 2087); sim_set_adc(39U, 1400);
    const uint32_t start = hal_time_us();
    CHECK(care_ct_capture(36U, 39U, window, &high_range) && !high_range);
    CHECK(hal_time_us() - start == 20000U && sim_adc_reads(36U) == 16U && !sim_adc_reads(39U));
    CHECK(fabsf(window[0] - 1.42f) < 0.0001f && window[0] == window[15]);
    sim_set_adc(36U, 3101);
    CHECK(care_ct_capture(36U, 39U, window, &high_range) && high_range);
    CHECK(hal_time_us() - start == 60000U && sim_adc_reads(36U) == 16U && sim_adc_reads(39U) == 16U);
    CHECK(fabsf(window[15] - 1.4f) < 0.0001f);
    sim_set_adc(39U, 80U);
    CHECK(!care_ct_capture(36U, 39U, window, &high_range));
    hal_pwm_set_duty_permille(0U, 1200U);
    CHECK(sim_duty(0U) == 1000U);
    hal_pwm_set_duty_permille(0U, 0U);
    hal_pwm_set_tone_hz(0U, 2700U);
    CHECK(sim_duty(0U) == 0U);
    float samples[8] = {0.9f, -0.9f, 0.9f, -0.9f, 0.9f, -0.9f, 0.9f, -0.9f};
    care_ct_result_t ct = care_ct_analyze(samples, 8, true, false);
    CHECK(ct.rms > 0.89f && ct.rms < 0.91f);
    CHECK(ct.low_range);
    CHECK(ct.unattended_alert);
    care_ct_tracker_t tracker; care_ct_tracker_init(&tracker);
    CHECK(care_ct_tracker_step(&tracker, samples, 8, false, true).rms >= 0.0f);
    CHECK(care_bathroom_dewpoint_c(25.0f, 100.0f) > 24.0f);
    care_bathroom_output_t bathroom; care_bathroom_step((care_bathroom_input_t){true, false, true, 25.0f, 90.0f, 1000U}, &bathroom);
    CHECK(bathroom.shower_suppressed);
    CHECK(bathroom.mmwave_power_gate);
    CHECK(!bathroom.syncope_alarm);
    care_bathroom_step((care_bathroom_input_t){true, false, true, 25.0f, 70.0f, 1000U}, &bathroom);
    care_bathroom_step((care_bathroom_input_t){true, false, true, 25.0f, 70.0f, 32001U}, &bathroom);
    CHECK(bathroom.syncope_alarm);
    care_bathroom_step((care_bathroom_input_t){true, false, true, 25.0f, 90.0f, 33000U}, &bathroom);
    CHECK(!bathroom.syncope_alarm);
    CHECK(care_i2c_recover(9U));
    CHECK(!care_i2c_recover(10U));
    CHECK(care_i2c_recover_report(true).clocks == 9U);
    CHECK(care_sensirion_crc8((const unsigned char *)"\xBE\xEF", 2U) != 0U);
    unsigned char hdc[4] = {0x66, 0x66, 0x80, 0x00};
    CHECK(care_env_decode(CARE_SENSOR_HDC1080, hdc, sizeof(hdc)).valid);
    CHECK(care_ups_blackout(false, 2.0f).emergency_light);
    CHECK(care_ups_blackout(true, 2.0f).duty_permille == 0U);
    const care_ups_state_t unknown_ambient = care_ups_blackout_with_ambient(false, false, -1.0f);
    CHECK(!unknown_ambient.ambient_known && unknown_ambient.emergency_light);
    CHECK(unknown_ambient.duty_permille == 120U && unknown_ambient.peripherals_shed);
    const care_ups_state_t dim_ambient = care_ups_blackout_with_ambient(false, true, 7.99f);
    CHECK(dim_ambient.ambient_known && dim_ambient.emergency_light && dim_ambient.duty_permille == 120U);
    const care_ups_state_t bright_ambient = care_ups_blackout_with_ambient(false, true, 8.0f);
    CHECK(bright_ambient.ambient_known && !bright_ambient.emergency_light && bright_ambient.duty_permille == 0U);
    const care_ups_state_t mains = care_ups_blackout_with_ambient(true, false, -1.0f);
    CHECK(!mains.emergency_light && mains.duty_permille == 0U && !mains.peripherals_shed);
    care_mesh_frame_t frame = {0}; uint32_t last = 0U;
    frame.seq_id = 1U; CHECK(care_mesh_encode(&frame)); CHECK(care_mesh_accept(&frame, &last)); CHECK(!care_mesh_accept(&frame, &last));
    CHECK(care_crc16_ccitt((const uint8_t *)"123456789", 9U) == 0x29B1U);
    frame.seq_id = 2U;
    CHECK(care_mesh_encode(&frame));
    frame.event_mask ^= 1U;
    CHECK(!care_mesh_accept(&frame, &last) && last == 1U);
    frame.event_mask ^= 1U;
    CHECK(care_mesh_accept(&frame, &last) && last == 2U);
    CHECK(care_spatial_transit_alert(180000U, false));
    CHECK(!care_spatial_transit_alert(1000U, false));
    CHECK(care_elder_tone_hz(0U) == 2000U);
    CHECK(care_elder_tone_hz(2500U) == 2000U);
    CHECK(care_elder_breath_duty(0U) == 0U);
    CHECK(care_elder_breath_duty(1250U) > 0U);
    printf("c99_host_assertions=%u failures=%u\n", checks, failures);
    return failures ? 1 : 0;
}
