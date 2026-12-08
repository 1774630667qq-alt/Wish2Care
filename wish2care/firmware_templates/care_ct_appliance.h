#pragma once
#include <stdbool.h>
typedef struct { float rms; float peak_factor; float watts; bool low_range; bool unattended_alert; } care_ct_result_t;
care_ct_result_t care_ct_analyze(const float *samples, unsigned count, bool away, bool occupied);
