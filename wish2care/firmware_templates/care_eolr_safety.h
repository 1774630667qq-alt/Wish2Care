#pragma once
typedef enum { CARE_EOLR_SHORT, CARE_EOLR_PANIC, CARE_EOLR_ARMED, CARE_EOLR_OPEN } care_eolr_state_t;
care_eolr_state_t care_eolr_classify(float volts);
typedef struct { care_eolr_state_t state; unsigned stable_frames; } care_eolr_engine_t;
void care_eolr_engine_init(care_eolr_engine_t *engine);
care_eolr_state_t care_eolr_engine_step(care_eolr_engine_t *engine, float volts);
