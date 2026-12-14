#pragma once
#include <stdbool.h>
#include <stdint.h>

typedef enum { CARE_EOLR_SHORT, CARE_EOLR_PANIC, CARE_EOLR_ARMED, CARE_EOLR_OPEN } care_eolr_state_t;
typedef struct {
    care_eolr_state_t state, pending;
    unsigned stable_frames;
    bool confirmed;
} care_eolr_engine_t;

care_eolr_state_t care_eolr_classify(float volts);
void care_eolr_engine_init(care_eolr_engine_t *engine);
care_eolr_state_t care_eolr_engine_step(care_eolr_engine_t *engine, float volts);
/* Bits 0..2 retain aggregate Hub / Wet / Pager events. Bits 3..5 and
 * 6..8 distinguish panic, short, and open separately for each loop. */
uint16_t care_eolr_events(const care_eolr_engine_t *engine, unsigned channel);
