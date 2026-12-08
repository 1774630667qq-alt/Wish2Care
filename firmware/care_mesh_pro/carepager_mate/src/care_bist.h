#pragma once
#include <stdbool.h>
typedef struct { bool rail_3v3; bool vref; bool eolr; bool i2c; } care_bist_report_t;
care_bist_report_t care_bist_run(unsigned rail_mv, unsigned vref_mv, bool eolr_armed, bool i2c_ack);
