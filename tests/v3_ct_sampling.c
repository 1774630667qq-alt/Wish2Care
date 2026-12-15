#include "care_v3.h"

#include <assert.h>
#include <math.h>
#include <string.h>

static uint16_t read_loop(void *ctx, int pin) {
    assert(pin == 36);
    return *(uint16_t *)ctx;
}

static care_v3_config_t meter(void) {
    care_v3_config_t c = care_v3_config_default(1, 1);
    c.ct_lo[0] = 34;
    c.ct_hi[0] = 35;
    return c;
}

static void overload_and_panic(void) {
    care_v3_node_t node;
    care_v3_config_t c = meter();
    c.eolr[0] = 36;
    c.ct_lo[1] = 32;
    c.ct_hi[1] = 33;
    uint16_t loop = 1320;
    care_v3_hal_t h = {.ctx = &loop, .adc_mv = read_loop};
    assert(care_v3_node_init(&node, &c));
    for (unsigned i = 0; i <= 64; ++i) {
        const uint32_t us = i * CARE_V3_CT_STEP_US;
        /* The simultaneous HI channel in LO slots is intentionally unusable.
         * Reusing it instead of resampling would fail the raw-range check. */
        const int x = i % 16 < 8 ? 1 : -1;
        care_v3_ct_sample(&node, 0, us, 2600, i % 32 < 16 ? 0 : 1320 + x * 500);
        care_v3_ct_sample(&node, 1, us, 1320 + x * 80, 0);
        if (i % 8) continue;
        if (us >= 2000) loop = 700;
        care_v3_node_tick(&node, &h, us / 1000);
        assert(!(node.pending_events & (CARE_V3_CT_FAULT(0) | CARE_V3_CT_FAULT(1))));
        if (us < 30000) assert(!node.alarm);
        if (us == 30000) {
            assert(node.alarm && node.loops[0].confirmed && node.loops[0].state == CARE_V3_PANIC);
            assert(node.active_events == CARE_V3_LOOP_EVENT(0, CARE_V3_PANIC));
            assert(!node.ct[0].valid && node.ct[0].pending_high);
        }
        if (us >= 40000 && us < 80000) {
            assert(node.ct[0].valid && node.ct[0].risk_windows == 1 && !node.ct[0].alert);
            assert(node.ct[1].alert && !node.ct[1].high_range);
        }
    }
    assert(node.ct[0].alert && node.ct[0].high_range);
    assert(node.appliance_w == 2246 && node.ct[0].rms_mv == 500);
}

static void deadlines_and_recovery(void) {
    care_v3_node_t n;
    care_v3_config_t c = meter();
    care_v3_hal_t h = {0};
    assert(care_v3_node_init(&n, &c));
    care_v3_node_tick(&n, &h, 0);
    assert(!n.alarm);
    care_v3_node_tick(&n, &h, 10);
    assert(n.active_events == CARE_V3_CT_FAULT(0));

    /* Both clocks come from one epoch. The microsecond counter wraps first. */
    assert(care_v3_node_init(&n, &c));
    uint64_t us = (uint64_t)UINT32_MAX - 10000;
    for (unsigned i = 0; i < 32; ++i, us += CARE_V3_CT_STEP_US)
        care_v3_ct_sample(&n, 0, (uint32_t)us, i % 2 ? 1400 : 1240, 0);
    care_v3_node_tick(&n, &h, (uint32_t)(us / 1000));
    assert(n.ct[0].valid && n.active_events == CARE_V3_CT_ALERT(0));

    /* Interrupt a pending HI re-read, then deliver only 15 clean LO slots. */
    for (unsigned i = 0; i < 20; ++i, us += CARE_V3_CT_STEP_US)
        care_v3_ct_sample(&n, 0, (uint32_t)us, 0, 1320);
    us += CARE_V3_CT_STEP_US;
    for (unsigned i = 0; i < 15; ++i, us += CARE_V3_CT_STEP_US)
        care_v3_ct_sample(&n, 0, (uint32_t)us, 1320, 1320);
    care_v3_node_tick(&n, &h, (uint32_t)(us / 1000));
    assert(!n.ct[0].valid && !n.ct[0].risk_windows && !n.appliance_w);
    assert(n.active_events == (CARE_V3_CT_FAULT(0) | CARE_V3_CT_ALERT(0)));
    care_v3_ct_sample(&n, 0, (uint32_t)us, 1320, 1320);
    care_v3_node_tick(&n, &h, (uint32_t)(us / 1000));
    assert(n.ct[0].valid && !n.active_events && n.alarm);
    care_v3_node_tick(&n, &h, (uint32_t)(us / 1000) + 10);
    assert(!n.ct[0].valid && n.active_events == CARE_V3_CT_FAULT(0));
}

typedef struct {
    uint16_t lo[CARE_V3_CT_SAMPLES], hi[CARE_V3_CT_SAMPLES];
} cycles_t;

static bool window(void *ctx, int pin, uint16_t *out) {
    const cycles_t *cycles = ctx;
    memcpy(out, pin == 34 ? cycles->lo : cycles->hi, sizeof cycles->lo);
    return true;
}

static void calibrated_ranges(bool high) {
    care_v3_config_t c = meter();
    c.ct_unbuffered_vref = true;
    care_v3_node_t sync, async_node;
    assert(care_v3_node_init(&sync, &c));
    assert(care_v3_node_init(&async_node, &c));
    cycles_t cycles;
    care_v3_hal_t h = {.ctx = &cycles, .ct_window = window};
    /* Construct a known 50 Hz component using continuous-time impedances,
     * independently of the firmware's time-domain reference estimator. */
    const double omega = 314.159265359;
    const double ref_phase = omega * 485e-6;
    const double output = hypot(1, omega * 470e-6);
    const double amplitude = high ? 1300 : 400;
    const double coupling = 6000.0 / 31300.0;
    for (unsigned i = 0; i < CARE_V3_CT_SAMPLES; ++i) {
        const double phase = omega * i * 0.00125;
        const double ref = amplitude * coupling * sin(phase - atan(ref_phase)) / hypot(1, ref_phase);
        cycles.lo[i] = (uint16_t)lround(1320 + amplitude * sin(phase));
        cycles.hi[i] = (uint16_t)lround(1320 + ref + sqrt(2) * 500 * sin(phase) / output);
    }
    const double expected = high ? 2200 : amplitude * output * hypot(1 - coupling, ref_phase)
        / hypot(1, ref_phase) / sqrt(2) * 4.4 / (1 + 22000.0 / 3300);
    care_v3_node_tick(&sync, &h, 0);
    for (unsigned i = 0; i < (high ? 32U : 16U); ++i)
        care_v3_ct_sample(&async_node, 0, i * CARE_V3_CT_STEP_US, cycles.lo[i % 16], cycles.hi[i % 16]);
    assert(sync.ct[0].valid && async_node.ct[0].valid);
    assert(sync.ct[0].high_range == high && async_node.ct[0].high_range == high);
    assert(fabs(sync.ct[0].watts - expected) < 0.01 * expected);
    assert(sync.ct[0].watts == async_node.ct[0].watts);
    if (high) {
        /* Reference correction could bring this back in range. Raw clipping
         * must invalidate the entire HI measurement before compensation. */
        cycles.hi[4] = 2451;
        care_v3_node_tick(&sync, &h, 40);
        assert(!sync.ct[0].valid && sync.active_events == CARE_V3_CT_FAULT(0));
    }
}

int main(void) {
    overload_and_panic();
    deadlines_and_recovery();
    calibrated_ranges(false);
    calibrated_ranges(true);
    return 0;
}
