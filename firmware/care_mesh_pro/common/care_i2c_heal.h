#pragma once
#include <stdbool.h>
bool care_i2c_recover(unsigned sda_stuck_clock);
unsigned care_sensirion_crc8(const unsigned char *data, unsigned length);
typedef struct { unsigned clocks; bool stop_generated; bool reinitialized; } care_i2c_recovery_report_t;
care_i2c_recovery_report_t care_i2c_recover_report(bool stuck);
