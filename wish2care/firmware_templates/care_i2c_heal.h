#pragma once
#include <stdbool.h>
bool care_i2c_recover(unsigned sda_stuck_clock);
unsigned care_sensirion_crc8(const unsigned char *data, unsigned length);
