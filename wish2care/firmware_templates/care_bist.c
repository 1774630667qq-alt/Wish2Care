#include "care_bist.h"
care_bist_report_t care_bist_run(unsigned rail_mv,unsigned vref_mv,bool eolr_armed,bool i2c_ack){care_bist_report_t r={rail_mv>=3135U&&rail_mv<=3465U,vref_mv>=1250U&&vref_mv<=1390U,eolr_armed,i2c_ack};return r;}
