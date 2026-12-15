/* One resident C99 node per process. The parent supplies only numeric lab
 * inputs. Every reported frame, pin transition and window request comes from
 * care_v3_node_tick or care_v3_ct_sample. */
#include "care_v3.h"
#include <stdio.h>
#include <string.h>

enum { CT_OFF, CT_SYNC, CT_ASYNC };

typedef struct {
    const care_v3_config_t *pins;
    uint16_t eolr, vbus, battery, water, lo[CARE_V3_CT_SAMPLES], hi[CARE_V3_CT_SAMPLES];
    uint16_t duty;
    bool battery_gate, battery_pulse, radar_gate, buzzer;
    unsigned blocked_us;
    uint8_t wire[CARE_V3_WIRE_SIZE];
    care_v3_frame_t frame;
} lab_t;

static bool gpio_read(void *ctx, int pin) {
    /* The only digital input is the radar in an empty room. */
    (void)ctx;
    (void)pin;
    return false;
}

static uint16_t adc_mv(void *ctx, int pin) {
    const lab_t *lab = ctx;
    if (pin == lab->pins->eolr[0]) return lab->eolr;
    if (pin == lab->pins->vbus) return lab->vbus;
    if (pin == lab->pins->water) return lab->water;
    return lab->battery;
}

static void gpio_write(void *ctx, int pin, bool level) {
    lab_t *lab = ctx;
    if (pin == lab->pins->battery_gate) {
        if (lab->battery_gate && !level) lab->battery_pulse = true;
        lab->battery_gate = level;
    } else if (pin == lab->pins->radar_gate) lab->radar_gate = level;
    else if (pin == lab->pins->buzzer) lab->buzzer = level;
}

static void pwm_write(void *ctx, int pin, uint16_t duty) {
    lab_t *lab = ctx;
    if (pin == lab->pins->light) lab->duty = duty;
}

static bool window(void *ctx, int pin, uint16_t *mv) {
    lab_t *lab = ctx;
    memcpy(mv, pin == lab->pins->ct_lo[0] ? lab->lo : lab->hi, sizeof lab->lo);
    lab->blocked_us += CARE_V3_CT_SAMPLES * CARE_V3_CT_STEP_US;
    return true;
}

static void broadcast(void *ctx, const uint8_t *bytes, size_t length) {
    lab_t *lab = ctx;
    if (care_v3_decode(&lab->frame, bytes, length)) memcpy(lab->wire, bytes, length);
    else lab->frame.frame_kind = 0xFF;
}

static bool reset(care_v3_node_t *node, care_v3_hal_t *hal) {
    unsigned ct, calibrated;
    care_v3_config_t c = care_v3_config_default(1, 1);
    c.peer_mask = CARE_V3_BIT(2); /* Passive listener for the emitted wire bytes. */
    if (scanf("%u%u%d%d%d%d%d%d%d%d%d%d%d", &ct, &calibrated, &c.eolr[0], &c.vbus,
              &c.battery, &c.battery_gate, &c.radar, &c.radar_gate, &c.light, &c.buzzer,
              &c.ct_lo[0], &c.ct_hi[0], &c.water) != 13) return false;
    c.ct_unbuffered_vref = calibrated;
    lab_t *lab = hal->ctx;
    lab->pins = &node->config;
    hal->ct_window = ct == CT_SYNC ? window : NULL;
    return care_v3_node_init(node, &c);
}

static const char *boolean(bool value) {
    return value ? "true" : "false";
}

static void report(const care_v3_node_t *node, const lab_t *lab) {
    static const char *const states[] = {
        [CARE_V3_ARMED] = "CARE_V3_ARMED", [CARE_V3_PANIC] = "CARE_V3_PANIC",
        [CARE_V3_SHORT] = "CARE_V3_SHORT", [CARE_V3_OPEN] = "CARE_V3_OPEN"
    };
    static const char *const occupancy[] = {
        [CARE_V3_LINK_STALE_FAILSAFE] = "CARE_V3_LINK_STALE_FAILSAFE",
        [CARE_V3_OCCUPIED] = "CARE_V3_OCCUPIED", [CARE_V3_AWAY_CONFIRMED] = "CARE_V3_AWAY_CONFIRMED"
    };
    const care_eolr_safety_t *loop = &node->loops[0];
    const care_ct_appliance_t *ct = &node->ct[0];
    printf("{\"state\":\"%s\",\"confirmed\":%s,\"stable_frames\":%u,"
           "\"active_events\":%u,\"pending_events\":%u,\"alarm\":%s,\"occupancy\":\"%s\",",
           states[loop->state], boolean(loop->confirmed), (unsigned)loop->stable_frames,
           (unsigned)node->active_events, (unsigned)node->pending_events, boolean(node->alarm),
           occupancy[node->governor.state]);
    printf("\"battery_mv\":%u,", (unsigned)node->battery_mv);
    printf("\"duty_permille\":%u,\"buzzer\":%s,\"radar_gate\":%s,\"battery_gate\":%s,"
           "\"battery_pulse\":%s,\"peripherals_shed\":%s,",
           (unsigned)lab->duty, boolean(lab->buzzer), boolean(lab->radar_gate),
           boolean(lab->battery_gate), boolean(lab->battery_pulse), boolean(node->ups.peripherals_shed));
    printf("\"ct_valid\":%s,\"ct_high\":%s,\"ct_pending_high\":%s,\"sample_count\":%u,"
           "\"watts\":%.8e,\"peak_factor\":%.8e,\"rms_mv\":%.8e,\"risk_windows\":%u,"
           "\"persistent_load_risk\":%s,\"blocked_us\":%u,",
           boolean(ct->valid), boolean(ct->high_range), boolean(ct->pending_high),
           (unsigned)ct->sample_count, ct->watts, ct->peak_factor, ct->rms_mv,
           (unsigned)ct->risk_windows, boolean(ct->persistent_load_risk), lab->blocked_us);
    printf("\"frame_kind\":%u,\"frame_events\":%u,\"frame_hex\":\"",
           (unsigned)lab->frame.frame_kind, (unsigned)lab->frame.event_mask);
    if (lab->frame.frame_kind)
        for (unsigned i = 0; i < sizeof lab->wire; ++i) printf("%02x", (unsigned)lab->wire[i]);
    puts("\"}");
}

static bool read_window(uint16_t *mv) {
    for (unsigned i = 0; i < CARE_V3_CT_SAMPLES; ++i) {
        unsigned value;
        if (scanf("%u", &value) != 1 || value > UINT16_MAX) return false;
        mv[i] = (uint16_t)value;
    }
    return true;
}

static bool tick(care_v3_node_t *node, const care_v3_hal_t *hal, lab_t *lab) {
    unsigned now_ms, eolr, vbus, battery, water;
    if (scanf("%u%u%u%u%u", &now_ms, &eolr, &vbus, &battery, &water) != 5) return false;
    lab->water = (uint16_t)water;
    lab->eolr = (uint16_t)eolr;
    lab->vbus = (uint16_t)vbus;
    lab->battery = (uint16_t)battery;
    if (hal->ct_window && (!read_window(lab->lo) || !read_window(lab->hi))) return false;
    lab->blocked_us = 0;
    lab->battery_pulse = false;
    lab->frame = (care_v3_frame_t){0};
    care_v3_node_tick(node, hal, now_ms);
    if (lab->frame.frame_kind == 0xFF) return false;
    report(node, lab);
    return true;
}

int main(void) {
    care_v3_node_t node;
    lab_t lab = {0};
    care_v3_hal_t hal = {.ctx = &lab, .gpio_read = gpio_read, .adc_mv = adc_mv,
                         .gpio_write = gpio_write, .pwm_write = pwm_write, .broadcast = broadcast};
    printf("{\"thresholds_mv\":{\"SHORT\":%u,\"PANIC\":%u,\"ARMED\":%u,\"VBUS\":%u},"
           "\"hysteresis_mv\":{\"SHORT\":%u,\"PANIC\":%u,\"ARMED\":%u},"
           "\"loop_events\":{\"ARMED\":0,\"PANIC\":%lu,\"SHORT\":%lu,\"OPEN\":%lu},"
           "\"water_event\":%lu,\"ct_samples\":%u,\"ct_step_us\":%u}\n",
           CARE_V3_SHORT_MV, CARE_V3_PANIC_MV, CARE_V3_ARMED_MV, CARE_V3_VBUS_MV,
           CARE_V3_SHORT_HOLD_MV, CARE_V3_PANIC_HOLD_MV, CARE_V3_ARMED_HOLD_MV,
           CARE_V3_LOOP_EVENT(0, CARE_V3_PANIC), CARE_V3_LOOP_EVENT(0, CARE_V3_SHORT),
           CARE_V3_LOOP_EVENT(0, CARE_V3_OPEN), CARE_V3_WATER,
           (unsigned)CARE_V3_CT_SAMPLES, CARE_V3_CT_STEP_US);
    char command;
    bool ready = false;
    while (fflush(stdout) == 0 && scanf(" %c", &command) == 1) {
        if (command == 'R') {
            lab = (lab_t){0};
            if (!reset(&node, &hal)) return 1;
            ready = true;
        } else if (!ready) return 1;
        else if (command == 'S') {
            unsigned now_us, lo, hi;
            if (scanf("%u%u%u", &now_us, &lo, &hi) != 3) return 1;
            care_v3_ct_sample(&node, 0, now_us, (uint16_t)lo, (uint16_t)hi);
        } else if (command == 'T') {
            if (!tick(&node, &hal, &lab)) return 1;
            continue;
        } else return 1;
        puts("{}");
    }
    return ferror(stdin) || ferror(stdout);
}
