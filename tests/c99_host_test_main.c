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
    care_mesh_frame_t frame = {0}; uint32_t last = 0U;
    frame.seq_id = 1U; CHECK(care_mesh_encode(&frame)); CHECK(care_mesh_accept(&frame, &last)); CHECK(!care_mesh_accept(&frame, &last));
    CHECK(care_spatial_transit_alert(180000U, false));
    CHECK(!care_spatial_transit_alert(1000U, false));
    CHECK(care_elder_tone_hz(0U) == 2000U);
    CHECK(care_elder_tone_hz(2500U) == 2000U);
    CHECK(care_elder_breath_duty(0U) == 0U);
    CHECK(care_elder_breath_duty(1250U) > 0U);
    printf("c99_host_assertions=%u failures=%u\n", checks, failures);
    return failures ? 1 : 0;
}
