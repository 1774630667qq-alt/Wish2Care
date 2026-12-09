#include "care_bathroom_syncope.h"
#include <math.h>

float care_bathroom_dewpoint_c(float temperature_c, float humidity_pct) {
    const float rh = humidity_pct < 1.0f ? 1.0f : humidity_pct > 100.0f ? 100.0f : humidity_pct;
    const float gamma = logf(rh / 100.0f) + (17.62f * temperature_c) / (243.12f + temperature_c);
    return (243.12f * gamma) / (17.62f - gamma);
}

void care_bathroom_step(care_bathroom_input_t input, care_bathroom_output_t *output) {
    static float previous_dewpoint = 0.0f;
    static unsigned still_since = 0U;
    if (!output) return;
    const float dewpoint = care_bathroom_dewpoint_c(input.temperature_c, input.humidity_pct);
    const float rise = dewpoint - previous_dewpoint;
    previous_dewpoint = dewpoint;
    output->mmwave_power_gate = input.occupied || input.door_open;
    output->shower_suppressed = input.water && input.occupied && (input.humidity_pct > 75.0f || rise > 0.4f);
    if (input.occupied) still_since = 0U;
    if (!input.occupied && still_since == 0U) still_since = input.now_ms;
    const bool dry_floor_fall = !input.water && !input.door_open && still_since != 0U && input.now_ms - still_since > 30000U;
    output->syncope_alarm = dry_floor_fall && !output->shower_suppressed;
}
