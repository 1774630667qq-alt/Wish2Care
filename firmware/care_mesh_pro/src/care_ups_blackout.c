#include "care_ups_blackout.h"
care_ups_state_t care_ups_blackout(bool vbus_present,float lux){care_ups_state_t s={0};if(!vbus_present){s.emergency_light=lux<8.0f;s.duty_permille=s.emergency_light?120U:0U;s.peripherals_shed=true;}return s;}
