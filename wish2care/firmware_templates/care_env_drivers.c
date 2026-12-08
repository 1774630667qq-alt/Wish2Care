#include "care_env_drivers.h"
#include <stddef.h>

static unsigned char crc8_sht30(const unsigned char *data) {
    unsigned char crc = 0xFFU;
    for (unsigned i = 0U; i < 2U; ++i) {
        crc ^= data[i];
        for (unsigned bit = 0U; bit < 8U; ++bit) {
            unsigned value = (unsigned)crc << 1U;
            if ((crc & 0x80U) != 0U) value ^= 0x31U;
            crc = (unsigned char)value;
        }
    }
    return crc;
}

care_sensor_reading_t care_env_decode(care_sensor_kind_t kind, const unsigned char *data, unsigned length) {
    care_sensor_reading_t r = {kind, 0.0f, 0.0f, false};
    if (data == NULL || length < 4U) return r;
    if (kind == CARE_SENSOR_SHT30) {
        if (length < 6U || crc8_sht30(data) != data[2] || crc8_sht30(data + 3U) != data[5]) return r;
    }
    const unsigned raw_t = ((unsigned)data[0] << 8U) | data[1];
    const unsigned raw_h = ((unsigned)data[length >= 6U ? 3U : 2U] << 8U) | data[length >= 6U ? 4U : 3U];
    r.temperature_c = -45.0f + 175.0f * ((float)raw_t / 65535.0f);
    r.humidity_pct = 100.0f * ((float)raw_h / 65535.0f);
    r.valid = true;
    return r;
}
