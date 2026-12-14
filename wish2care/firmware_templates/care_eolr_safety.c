#include "care_eolr_safety.h"

static care_eolr_state_t classify_hysteretic(float volts, care_eolr_state_t previous) {
    const float short_hi = previous == CARE_EOLR_SHORT ? 0.38f : 0.30f;
    const float panic_hi = previous == CARE_EOLR_PANIC ? 1.02f : 0.965f;
    const float armed_hi = previous == CARE_EOLR_ARMED ? 1.86f : 1.80f;
    if (volts < short_hi) return CARE_EOLR_SHORT;
    if (volts < panic_hi) return CARE_EOLR_PANIC;
    if (volts < armed_hi) return CARE_EOLR_ARMED;
    return CARE_EOLR_OPEN;
}

care_eolr_state_t care_eolr_classify(float volts) { return classify_hysteretic(volts, CARE_EOLR_OPEN); }

void care_eolr_engine_init(care_eolr_engine_t *engine) {
    if (engine) *engine = (care_eolr_engine_t){CARE_EOLR_OPEN, CARE_EOLR_OPEN, 0U, false};
}

care_eolr_state_t care_eolr_engine_step(care_eolr_engine_t *engine, float volts) {
    if (!engine) return care_eolr_classify(volts);
    const care_eolr_state_t candidate = classify_hysteretic(volts, engine->state);
    if (candidate != engine->pending) {
        engine->pending = candidate;
        engine->stable_frames = 0U;
    }
    if (engine->stable_frames < 3U) ++engine->stable_frames;
    if (engine->stable_frames == 3U) {
        engine->state = candidate;
        engine->confirmed = true;
    }
    return engine->state;
}

uint16_t care_eolr_events(const care_eolr_engine_t *engine, unsigned channel) {
    if (!engine || !engine->confirmed || channel > 1U) return 0U;
    unsigned bits = 0U;
    switch (engine->state) {
        case CARE_EOLR_PANIC: bits = 1U; break;
        case CARE_EOLR_SHORT: bits = 2U; break;
        case CARE_EOLR_OPEN: bits = 4U; break;
        case CARE_EOLR_ARMED: break;
    }
    return (uint16_t)(bits << (3U + channel * 3U));
}
