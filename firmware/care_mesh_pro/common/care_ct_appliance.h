#pragma once
#include <stdbool.h>
#include <stdint.h>
typedef struct { float rms; float peak_factor; float watts; bool low_range; bool unattended_alert; } care_ct_result_t;
care_ct_result_t care_ct_analyze(const float *samples, unsigned count, bool away, bool occupied);
typedef struct { float dc_estimate; bool high_range; } care_ct_tracker_t;
void care_ct_tracker_init(care_ct_tracker_t *tracker);
care_ct_result_t care_ct_tracker_step(care_ct_tracker_t *tracker, const float *samples, unsigned count, bool away, bool occupied);

#define CARE_CT_SAMPLES 16U
#define CARE_CT_PERIOD_US 20000U
/* Capture one whole 50 Hz cycle. A clipped high-gain channel is discarded,
 * never interleaved: its replacement is another full unity-gain cycle. */
bool care_ct_capture(uint8_t lo_pin, uint8_t hi_pin, float out[CARE_CT_SAMPLES], bool *high_range);
