#include "care_env_drivers.h"
#include <stddef.h>

static unsigned char crc8_sht30(const unsigned char *data) {
    unsigned char crc = 0xFFU;
    for (unsigned i = 0U; i < 2U; ++i) {
        crc ^= data[i];
        for (unsigned bit = 0U; bit < 8U; ++bit) crc = (crc & 0x80U) ? (unsigned char)((crc << 1U) ^ 0x31U) : (unsigned char)(crc << 1U);
    }
    return crc;
}

care_sensor_reading_t care_env_decode(care_sensor_kind_t kind, const unsigned char *data, unsigned length) {
    care_sensor_reading_t reading = {kind, 0.0f, 0.0f, false};
    if (!data || length < 4U) return reading;
    unsigned raw_t = 0U, raw_h = 0U;
    if (kind == CARE_SENSOR_SHT30) {
        if (length < 6U || crc8_sht30(data) != data[2] || crc8_sht30(data + 3U) != data[5]) return reading;
        raw_t = ((unsigned)data[0] << 8U) | data[1]; raw_h = ((unsigned)data[3] << 8U) | data[4];
        reading.temperature_c = -45.0f + 175.0f * (float)raw_t / 65535.0f;
        reading.humidity_pct = 100.0f * (float)raw_h / 65535.0f;
    } else if (kind == CARE_SENSOR_HDC1080) {
        raw_t = ((unsigned)data[0] << 8U) | data[1]; raw_h = ((unsigned)data[2] << 8U) | data[3];
        reading.temperature_c = (165.0f * (float)raw_t / 65536.0f) - 40.0f;
        reading.humidity_pct = 100.0f * (float)raw_h / 65536.0f;
    } else {
        if (length < 6U) return reading;
        raw_t = ((unsigned)data[0] << 8U) | data[1]; raw_h = ((unsigned)data[3] << 8U) | data[4];
        reading.temperature_c = (float)raw_t / 100.0f;
        reading.humidity_pct = (float)raw_h / 1024.0f;
    }
    reading.valid = reading.humidity_pct >= 0.0f && reading.humidity_pct <= 100.0f;
    return reading;
}
