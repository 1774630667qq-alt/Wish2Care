#include <stdint.h>
extern "C" {
#include "care_hal.h"
#include "care_bist.h"
#include "care_env_drivers.h"
}

static bool g_bist_ok;

void setup(void) {
    const care_bist_report_t report = care_bist_run(3300U, 1320U, true, true);
    unsigned char sample[4] = {0U, 0U, 0U, 0U};
    const care_sensor_reading_t reading = care_env_decode(CARE_SENSOR_HDC1080, sample, sizeof(sample));
    g_bist_ok = report.rail_3v3 && report.vref && report.eolr && report.i2c && reading.valid;
}

void loop(void) {
    if (!g_bist_ok) {
        hal_gpio_write(2U, false);
    }
}
