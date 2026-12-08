#pragma once
#include <stdbool.h>
typedef enum { CARE_SENSOR_SHT30, CARE_SENSOR_HDC1080, CARE_SENSOR_BME280 } care_sensor_kind_t;
typedef struct { care_sensor_kind_t kind; float temperature_c; float humidity_pct; bool valid; } care_sensor_reading_t;
care_sensor_reading_t care_env_decode(care_sensor_kind_t kind, const unsigned char *data, unsigned length);
