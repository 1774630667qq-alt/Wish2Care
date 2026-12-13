/* Host co-simulation entry point linked against the production care_*.c
 * modules.  Only the HAL is replaced by common/hal_sim_host.c. */
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include "care_bathroom_syncope.h"
#include "care_ct_appliance.h"
#include "care_eolr_safety.h"
#include "care_ups_blackout.h"
#include "care_elder_ux.h"
#include "care_mesh_link.h"
#include "care_env_drivers.h"
#include "care_i2c_heal.h"

static void emit_frame(care_mesh_frame_t *frame, bool comma) {
    care_mesh_encode(frame);
    if (comma) putchar(',');
    printf("{\"board_id\":%u,\"sequence\":%u,\"event_mask\":%u,\"battery_mv\":%u,\"dewpoint_centi_c\":%d,\"appliance_w\":%u,\"crc16\":%u}",
           (unsigned)frame->board_id, (unsigned)frame->seq_id,
           (unsigned)frame->event_mask, (unsigned)frame->battery_mv,
           (int)frame->dewpoint_centi_c, (unsigned)frame->appliance_w,
           (unsigned)frame->crc16);
}

int main(void) {
    care_ct_tracker_t tracker; care_ct_tracker_init(&tracker);
    care_eolr_engine_t eolr; care_eolr_engine_init(&eolr);
    const float ct[16] = {1.32f,1.36f,1.39f,1.36f,1.32f,1.28f,1.25f,1.28f,1.32f,1.36f,1.39f,1.36f,1.32f,1.28f,1.25f,1.28f};
    const care_ct_result_t ct_result = care_ct_tracker_step(&tracker, ct, 16U, true, true);
    const care_eolr_state_t eolr_state = care_eolr_engine_step(&eolr, 0.60f);
    const care_ups_state_t ups = care_ups_blackout(false, 3.7f);
    care_bathroom_output_t bath; care_bathroom_step((care_bathroom_input_t){true,false,false,22.0f,45.0f,120U}, &bath);
    const care_sensor_reading_t sensor = care_env_decode(CARE_SENSOR_SHT30, (const unsigned char[]){0x66U,0x66U,0x00U,0x80U,0x66U,0x66U}, 6U);
    const care_i2c_recovery_report_t recovery = care_i2c_recover_report(true);
    care_mesh_frame_t core = {0xC7U,1U,1U,3700U,0,0,(uint16_t)ct_result.watts,0U};
    care_mesh_frame_t wet = {0xC7U,2U,2U,2200U,0,0,0U,0U};
    care_mesh_frame_t pager = {0xC7U,3U,4U,0U,0,0,0U,0U};
    printf("{\"schema\":\"wish2care.sim-fleet/v2\",\"ok\":true,\"scenes\":5,\"modules\":{\"ct_unattended_alert\":%s,\"eolr_state\":%u,\"ups_emergency\":%s,\"bathroom_alarm\":%s,\"sensor_valid\":%s,\"i2c_reinitialized\":%s},\"frames\":[",
           ct_result.unattended_alert ? "true":"false", (unsigned)eolr_state,
           ups.emergency_light ? "true":"false", bath.syncope_alarm ? "true":"false",
           sensor.valid ? "true":"false", recovery.reinitialized ? "true":"false");
    emit_frame(&core, false); emit_frame(&wet, true); emit_frame(&pager, true);
    puts("]}");
    return 0;
}
