#include "care_i2c_heal.h"
#include "care_hal.h"

bool care_i2c_recover(unsigned sda_stuck_clock) { return sda_stuck_clock <= 9U && hal_i2c_bus_recover_9clk(); }

care_i2c_recovery_report_t care_i2c_recover_report(bool stuck) {
    care_i2c_recovery_report_t report = {0U, false, false};
    if (!stuck) return report;
    report.reinitialized = hal_i2c_bus_recover_9clk();
    if (report.reinitialized) { report.clocks = 9U; report.stop_generated = true; }
    return report;
}

unsigned care_sensirion_crc8(const unsigned char *data, unsigned length) {
    unsigned crc = 0xFFU;
    if (!data) return crc;
    for (unsigned i = 0U; i < length; ++i) {
        crc ^= data[i];
        for (unsigned bit = 0U; bit < 8U; ++bit) crc = (crc & 0x80U) ? ((crc << 1U) ^ 0x31U) & 0xFFU : (crc << 1U) & 0xFFU;
    }
    return crc;
}
