#pragma once
#include <stdbool.h>
typedef struct { bool emergency_light; unsigned duty_permille; bool peripherals_shed; bool ambient_known; } care_ups_state_t;
care_ups_state_t care_ups_blackout_with_ambient(bool vbus_present, bool ambient_known, float ambient_lux);
care_ups_state_t care_ups_blackout(bool vbus_present, float lux);
