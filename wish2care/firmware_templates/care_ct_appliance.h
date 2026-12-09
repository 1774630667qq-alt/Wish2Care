#pragma once
#include <stdbool.h>
typedef struct { float rms; float peak_factor; float watts; bool low_range; bool unattended_alert; } care_ct_result_t;
care_ct_result_t care_ct_analyze(const float *samples, unsigned count, bool away, bool occupied);
typedef struct { float dc_estimate; bool high_range; } care_ct_tracker_t;
void care_ct_tracker_init(care_ct_tracker_t *tracker);
care_ct_result_t care_ct_tracker_step(care_ct_tracker_t *tracker, const float *samples, unsigned count, bool away, bool occupied);
