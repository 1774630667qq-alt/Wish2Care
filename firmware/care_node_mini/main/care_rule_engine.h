#pragma once

#include <stdbool.h>
#include <stdint.h>

typedef enum {
    CARE_ALERT_NONE = 0,
    CARE_ALERT_NOTICE = 1,
    CARE_ALERT_WARNING = 2,
    CARE_ALERT_EMERGENCY = 3,
} care_alert_level_t;

typedef struct {
    bool presence;
    bool water_leak;
    bool door_open;
    bool panic_pressed;
    bool quiet_hours;
    uint32_t last_activity_ms;
    uint32_t now_ms;
} care_inputs_t;

typedef struct {
    bool night_light;
    bool buzzer;
    bool status_led;
    care_alert_level_t alert;
} care_outputs_t;

typedef struct {
    bool water_latched;
    uint32_t water_since_ms;
} care_rule_engine_t;

void care_rule_engine_init(care_rule_engine_t *engine);
void care_rule_engine_step(care_rule_engine_t *engine, const care_inputs_t *inputs, care_outputs_t *outputs);
