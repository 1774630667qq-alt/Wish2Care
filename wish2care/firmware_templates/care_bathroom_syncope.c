#include "care_bathroom_syncope.h"
#include <stddef.h>
void care_bathroom_step(care_bathroom_input_t input, care_bathroom_output_t *output){if(!output)return;output->mmwave_power_gate=input.occupied;output->shower_suppressed=input.water && input.occupied && input.humidity_pct>75.0f;output->syncope_alarm=input.door_open==false && input.water && !output->shower_suppressed;}
