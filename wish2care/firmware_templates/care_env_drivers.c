#include "care_env_drivers.h"
care_sensor_reading_t care_env_decode(care_sensor_kind_t kind,const unsigned char *data,unsigned length){care_sensor_reading_t r={kind,0,0,false};if(!data||length<4)return r;r.temperature_c=-40.0f+165.0f*((float)((data[0]<<8)|data[1])/65535.0f);r.humidity_pct=100.0f*((float)((data[2]<<8)|data[3])/65535.0f);r.valid=true;return r;}
