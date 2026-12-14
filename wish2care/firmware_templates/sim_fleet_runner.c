/* Deterministic host exercise of production firmware, not a hardware capture.
 * stdin: measured UPS minimum, four EOLR operating points, policy bitset,
 * then 16 normal LO, 16 overload LO and 16 overload HI ADC samples (mV).
 * A policy rejection and a suppressed shower deliberately produce no frame. */
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "hal_sim_host.h"
#include "care_bathroom_syncope.h"
#include "care_ct_appliance.h"
#include "care_eolr_safety.h"
#include "care_ups_blackout.h"
#include "care_elder_ux.h"
#include "care_mesh_link.h"
#include "care_env_drivers.h"
#include "care_i2c_heal.h"

static const char *boolean(bool b) { return b ? "true" : "false"; }

static bool sample_window(uint8_t gpio) {
    uint16_t samples[CARE_CT_SAMPLES];
    for (unsigned i = 0; i < CARE_CT_SAMPLES; ++i) {
        unsigned mv;
        if (scanf("%u", &mv) != 1 || mv > 3300U) return false;
        samples[i] = (uint16_t)mv;
    }
    return sim_set_adc_window(gpio, samples, CARE_CT_SAMPLES);
}

static bool transport(care_mesh_frame_t *frame, uint32_t *cursor) {
    if (!care_mesh_encode(frame)) return false;
    care_mesh_frame_t damaged;
    memcpy(&damaged, frame, sizeof damaged);
    damaged.event_mask ^= 1U;
    const uint32_t before = *cursor;
    return !care_mesh_accept(&damaged, cursor) && *cursor == before &&
           care_mesh_accept(frame, cursor) && !care_mesh_accept(frame, cursor);
}

static void emit_frame(const care_mesh_frame_t *frame) {
    const uint8_t *raw = (const uint8_t *)frame;
    printf("{\"board_id\":%u,\"sequence\":%u,\"event_mask\":%u,"
           "\"battery_mv\":%u,\"dewpoint_centi_c\":%d,\"appliance_w\":%u,"
           "\"crc16\":%u,\"wire_hex\":\"",
           (unsigned)frame->board_id, (unsigned)frame->seq_id,
           (unsigned)frame->event_mask, (unsigned)frame->battery_mv,
           (int)frame->dewpoint_centi_c, (unsigned)frame->appliance_w,
           (unsigned)frame->crc16);
    for (unsigned i = 0; i < sizeof *frame; ++i) printf("%02X", (unsigned)raw[i]);
    printf("\"}");
}

static care_bathroom_output_t bath(care_sensor_reading_t sensor, bool door,
                                    bool water, unsigned at_ms) {
    care_bathroom_output_t out;
    care_bathroom_step((care_bathroom_input_t){true, door, water,
        sensor.temperature_c, sensor.humidity_pct, at_ms}, &out);
    return out;
}

int main(void) {
    float minimum, adc[4], signal[CARE_CT_SAMPLES];
    unsigned guard_mask;
    if (scanf("%f %f %f %f %f %u", &minimum, &adc[0], &adc[1], &adc[2],
              &adc[3], &guard_mask) != 6) return 2;
    for (unsigned i = 0; i < 4; ++i) if (!isfinite(adc[i])) return 2;
    if (!isfinite(minimum)) return 2;
    uint32_t last[4] = {0};
    sim_set_adc(36U, 1850U); /* 3.7 V battery fixture, 100k/100k divider */
    const uint16_t battery = (uint16_t)(2U * hal_adc1_read_mv(36U));

    /* 1: a high humidity shower lasting longer than the short timeout. */
    unsigned char packet[6] = {0x66U, 0x66U, 0, 0xE6U, 0x66U, 0};
    packet[2] = (unsigned char)care_sensirion_crc8(packet, 2U);
    packet[5] = (unsigned char)care_sensirion_crc8(packet + 3, 2U);
    const care_sensor_reading_t sensor = care_env_decode(CARE_SENSOR_SHT30, packet, 6);
    const care_i2c_recovery_report_t i2c = care_i2c_recover_report(true);
    (void)bath(sensor, false, true, 1U);
    const care_bathroom_output_t shower = bath(sensor, false, true, 31002U);
    const bool a1 = sensor.valid && i2c.reinitialized && shower.shower_suppressed &&
                    shower.mmwave_power_gate && !shower.syncope_alarm;

    /* 2: reset on door opening, wait for a closed-door alarm, then acknowledge.
     * 3 lux is only a model input. No claim of an on-board light sensor. */
    (void)bath(sensor, true, false, 32000U);
    (void)bath(sensor, false, false, 33000U);
    const care_bathroom_output_t fall = bath(sensor, false, false, 63001U);
    const care_ups_state_t ups = care_ups_blackout_with_ambient(false, true, 3.0f);
    const care_ups_state_t daylight = care_ups_blackout_with_ambient(false, true, 8.0f);
    const care_ups_state_t unknown_light = care_ups_blackout_with_ambient(false, false, -1.0f);
    hal_pwm_set_duty_permille(1U, (uint16_t)unknown_light.duty_permille);
    const bool ambient_policy_verified = sim_duty(1U) == 120U && ups.ambient_known && ups.emergency_light &&
        ups.duty_permille == 120U && daylight.ambient_known && !daylight.emergency_light &&
        daylight.duty_permille == 0U && !unknown_light.ambient_known &&
        unknown_light.emergency_light && unknown_light.duty_permille == 120U &&
        unknown_light.peripherals_shed;
    const uint16_t tone = care_elder_tone_hz(1250U);
    hal_pwm_set_duty_permille(0U, care_elder_breath_duty(1250U));
    const unsigned duty_before = sim_duty(0U);
    hal_gpio_write(32U, false);
    const bool ack = !hal_gpio_read(32U);
    if (ack) hal_pwm_set_duty_permille(0U, 0U);
    care_mesh_frame_t wet = {.board_id = 2U, .seq_id = 1U,
        .event_mask = fall.syncope_alarm ? 2U : 0U, .battery_mv = battery,
        .dewpoint_centi_c = (int16_t)(care_bathroom_dewpoint_c(sensor.temperature_c,
                                                               sensor.humidity_pct) * 100.0f)};
    care_mesh_frame_t pager = {.board_id = 3U, .seq_id = 1U,
        .event_mask = ack ? 4U : 0U, .battery_mv = battery};
    const bool wet_ok = transport(&wet, &last[2]);
    const bool pager_ok = transport(&pager, &last[3]);
    const bool a2 = minimum > 3.0f && ups.peripherals_shed && ambient_policy_verified && fall.syncope_alarm && ack &&
                    duty_before > 0U && sim_duty(0U) == 0U && wet_ok && pager_ok;

    /* 3: exercise the same capture routine as the board. A saturated LO
     * cycle must be discarded before switching to a full HI cycle. */
    care_ct_tracker_t tracker;
    care_ct_tracker_init(&tracker);
    bool high = false;
    if (!sample_window(34U)) return 2;
    const uint32_t first = hal_time_us();
    bool normal = care_ct_capture(34U, 35U, signal, &high) && !high;
    const care_ct_result_t idle = care_ct_tracker_step(&tracker, signal, CARE_CT_SAMPLES, true, false);
    const unsigned normal_us = hal_time_us() - first;
    if (!sample_window(34U) || !sample_window(35U)) return 2;
    const uint32_t second = hal_time_us();
    bool auto_range = care_ct_capture(34U, 35U, signal, &high) && high;
    const unsigned overload_us = hal_time_us() - second;
    const care_ct_result_t load = care_ct_tracker_step(&tracker, signal, CARE_CT_SAMPLES, true, false);
    care_mesh_frame_t core = {.board_id = 1U, .seq_id = 1U, .battery_mv = battery,
        .event_mask = load.unattended_alert ? 1U : 0U, .appliance_w = (uint16_t)load.watts};
    const bool core_ok = transport(&core, &last[1]);
    const bool a3 = normal && normal_us == CARE_CT_PERIOD_US && !idle.unattended_alert &&
                    auto_range && overload_us == 2U * CARE_CT_PERIOD_US && load.unattended_alert && core_ok;

    /* 4: simultaneous dissimilar faults, three stable measurements per state. */
    care_eolr_engine_t loops[2];
    care_eolr_engine_init(&loops[0]);
    care_eolr_engine_init(&loops[1]);
    care_mesh_frame_t faults[4] = {0};
    bool a4 = true;
    for (unsigned i = 0; i < 4U; ++i) {
        for (unsigned j = 0; j < 3U; ++j) {
            care_eolr_engine_step(&loops[0], adc[i]);
            care_eolr_engine_step(&loops[1], adc[3U - i]);
        }
        const uint16_t mask = care_eolr_events(&loops[0], 0) | care_eolr_events(&loops[1], 1);
        faults[i].board_id = 1U;
        faults[i].seq_id = i + 2U;
        faults[i].battery_mv = battery;
        faults[i].event_mask = mask | ((mask & (8U | 64U)) ? 1U : 0U);
        const bool accepted = transport(&faults[i], &last[1]);
        if ((unsigned)loops[0].state != i || (unsigned)loops[1].state != 3U - i ||
            !accepted || !mask) a4 = false;
    }

    /* 5: policy is evaluated by the actual host planner, not the device. */
    const bool a5 = guard_mask == 31U;
    const bool ok = a1 && a2 && a3 && a4 && a5;
    printf("{\"schema\":\"wish2care.sim-fleet/v3\",\"ok\":%s,\"scenes\":5,"
           "\"transport\":\"care_mesh_frame_t/CRC-16-CCITT\",\"frame_bytes\":%u,"
           "\"frames\":[", boolean(ok), (unsigned)sizeof(care_mesh_frame_t));
    emit_frame(&core); putchar(','); emit_frame(&wet); putchar(','); emit_frame(&pager);
    printf("],\"loop_frames\":[");
    for (unsigned i = 0; i < 4U; ++i) { if (i) putchar(','); emit_frame(&faults[i]); }
    printf("],\"acts\":["
           "{\"act\":1,\"name\":\"shower-suppression\",\"t_ms\":31002,\"ok\":%s,"
           "\"alarm_count\":%u,\"mmwave_power_gate\":%s,\"humidity_pct\":%.3f,"
           "\"sensor_valid\":%s,\"i2c_reinitialized\":%s},",
           boolean(a1), (unsigned)shower.syncope_alarm, boolean(shower.mmwave_power_gate),
           sensor.humidity_pct, boolean(sensor.valid), boolean(i2c.reinitialized));
    printf("{\"act\":2,\"name\":\"fall-blackout-ack\",\"t_ms\":63001,\"ok\":%s,"
           "\"v3v3_min_v\":%.6f,\"model_lux\":3.0,\"model_light\":%s,\"ambient_policy_verified\":%s,"
           "\"ambient_known\":%s,\"guide_duty_permille\":%u,\"peripherals_shed\":%s,"
           "\"known_dim_light\":%s,\"known_bright_light\":%s,"
           "\"syncope\":%s,\"tone_hz\":%u,\"duty_before\":%u,\"duty_after\":%u,\"ack\":%s},",
           boolean(a2), minimum, boolean(ups.emergency_light), boolean(ambient_policy_verified),
           boolean(unknown_light.ambient_known), (unsigned)sim_duty(1U), boolean(unknown_light.peripherals_shed),
           boolean(ups.emergency_light), boolean(daylight.emergency_light), boolean(fall.syncope_alarm),
           (unsigned)tone, duty_before, (unsigned)sim_duty(0), boolean(ack));
    printf("{\"act\":3,\"name\":\"appliance-unattended\",\"t_ms\":66000,\"ok\":%s,"
           "\"idle_window_us\":%u,\"overload_window_us\":%u,\"high_range\":%s,"
           "\"power_w\":%.3f,\"alert\":%s},", boolean(a3), normal_us, overload_us,
           boolean(auto_range), load.watts, boolean(load.unattended_alert));
    printf("{\"act\":4,\"name\":\"eolr\",\"t_ms\":67000,\"ok\":%s,\"stable_samples\":3},"
           "{\"act\":5,\"name\":\"safety-block\",\"t_ms\":68000,\"ok\":%s,"
           "\"guard_mask\":%u}]}\n", boolean(a4), boolean(a5), guard_mask);
    return ok ? 0 : 1;
}
