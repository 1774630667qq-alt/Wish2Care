#include "care_ct_appliance.h"
#include <math.h>
#include "care_hal.h"

care_ct_result_t care_ct_analyze(const float *samples, unsigned count, bool away, bool occupied) {
    care_ct_result_t result = {0};
    if (!samples || !count) return result;
    float sum = 0.0f, peak = 0.0f;
    for (unsigned i = 0U; i < count; ++i) {
        const float magnitude = fabsf(samples[i]);
        sum += samples[i] * samples[i];
        if (magnitude > peak) peak = magnitude;
    }
    result.rms = sqrtf(sum / (float)count);
    result.peak_factor = result.rms > 0.0001f ? peak / result.rms : 0.0f;
    result.low_range = result.rms < 1.0f;
    result.watts = result.rms * (result.low_range ? 45.0f : 2200.0f);
    result.unattended_alert = away && !occupied && result.watts > 30.0f && result.peak_factor < 2.1f;
    return result;
}

void care_ct_tracker_init(care_ct_tracker_t *tracker) { if (tracker) { tracker->dc_estimate = 1.32f; tracker->high_range = false; } }

care_ct_result_t care_ct_tracker_step(care_ct_tracker_t *tracker, const float *samples, unsigned count, bool away, bool occupied) {
    if (!tracker || !samples || !count) return care_ct_analyze(samples, count, away, occupied);
    float centered[256];
    const unsigned n = count > 256U ? 256U : count;
    for (unsigned i = 0U; i < n; ++i) {
        tracker->dc_estimate = 0.995f * tracker->dc_estimate + 0.005f * samples[i];
        centered[i] = samples[i] - tracker->dc_estimate;
    }
    care_ct_result_t result = care_ct_analyze(centered, n, away, occupied);
    tracker->high_range = !result.low_range;
    return result;
}

static bool capture_cycle(uint8_t gpio, float gain, float *samples) {
    const uint32_t start = hal_time_us();
    const uint32_t step = CARE_CT_PERIOD_US / CARE_CT_SAMPLES;
    bool valid = true;
    for (unsigned i = 0U; i < CARE_CT_SAMPLES; ++i) {
        const uint32_t deadline = start + i * step;
        hal_wait_until_us(deadline);
        const uint16_t mv = hal_adc1_read_mv(gpio);
        if (mv < 150U || mv > 3100U || (uint32_t)(hal_time_us() - deadline) >= step)
            valid = false;
        samples[i] = 1.32f + ((float)mv / 1000.0f - 1.32f) / gain;
    }
    hal_wait_until_us(start + CARE_CT_PERIOD_US);
    return valid;
}

bool care_ct_capture(uint8_t lo_pin, uint8_t hi_pin, float out[CARE_CT_SAMPLES], bool *high_range) {
    if (!out || !high_range) return false;
    *high_range = !capture_cycle(lo_pin, 7.67f, out);
    return !*high_range || capture_cycle(hi_pin, 1.0f, out);
}
