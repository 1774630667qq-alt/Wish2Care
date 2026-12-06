#include "care_rule_engine.h"

#include <stddef.h>

static const uint32_t k_water_debounce_ms = 250U;
static const uint32_t k_inactivity_notice_ms = 2U * 60U * 60U * 1000U;

void care_rule_engine_init(care_rule_engine_t *engine) {
    if (engine == NULL) {
        return;
    }
    engine->water_latched = false;
    engine->water_since_ms = 0U;
}

void care_rule_engine_step(care_rule_engine_t *engine, const care_inputs_t *inputs, care_outputs_t *outputs) {
    if (engine == NULL || inputs == NULL || outputs == NULL) {
        return;
    }
    outputs->night_light = false;
    outputs->buzzer = false;
    outputs->status_led = false;
    outputs->alert = CARE_ALERT_NONE;

    if (inputs->panic_pressed) {
        outputs->buzzer = true;
        outputs->status_led = true;
        outputs->alert = CARE_ALERT_EMERGENCY;
        return;
    }

    if (inputs->water_leak) {
        if (engine->water_since_ms == 0U) {
            engine->water_since_ms = inputs->now_ms;
        }
        if ((inputs->now_ms - engine->water_since_ms) >= k_water_debounce_ms) {
            engine->water_latched = true;
        }
    } else {
        engine->water_since_ms = 0U;
    }
    if (engine->water_latched) {
        outputs->buzzer = true;
        outputs->status_led = true;
        outputs->alert = CARE_ALERT_WARNING;
    }

    if (inputs->quiet_hours && !inputs->presence) {
        outputs->night_light = true;
        if (outputs->alert < CARE_ALERT_NOTICE) {
            outputs->alert = CARE_ALERT_NOTICE;
        }
    }
    if (inputs->now_ms - inputs->last_activity_ms >= k_inactivity_notice_ms && outputs->alert < CARE_ALERT_NOTICE) {
        outputs->status_led = true;
        outputs->alert = CARE_ALERT_NOTICE;
    }
}
