#include "care_ups_blackout.h"
care_ups_state_t care_ups_blackout_with_ambient(bool vbus_present, bool ambient_known, float ambient_lux) {
    care_ups_state_t s = {0};
    s.ambient_known = ambient_known;
    if (!vbus_present) {
        s.emergency_light = !ambient_known || ambient_lux < 8.0f;
        s.duty_permille = s.emergency_light ? 120U : 0U;
        s.peripherals_shed = true;
    }
    return s;
}

care_ups_state_t care_ups_blackout(bool vbus_present, float lux) {
    return care_ups_blackout_with_ambient(vbus_present, true, lux);
}
