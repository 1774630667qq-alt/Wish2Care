#pragma once
#include <stdbool.h>
typedef struct { bool emergency_light; unsigned duty_permille; bool peripherals_shed; } care_ups_state_t;
care_ups_state_t care_ups_blackout(bool vbus_present, float lux);
