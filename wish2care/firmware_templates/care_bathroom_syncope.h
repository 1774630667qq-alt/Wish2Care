#pragma once
#include <stdbool.h>
typedef struct { bool occupied; bool door_open; bool water; float temperature_c; float humidity_pct; unsigned now_ms; } care_bathroom_input_t;
typedef struct { bool shower_suppressed; bool mmwave_power_gate; bool syncope_alarm; } care_bathroom_output_t;
void care_bathroom_step(care_bathroom_input_t input, care_bathroom_output_t *output);
float care_bathroom_dewpoint_c(float temperature_c, float humidity_pct);
