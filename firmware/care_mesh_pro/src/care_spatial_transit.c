#include "care_spatial_transit.h"
bool care_spatial_transit_alert(uint32_t elapsed_ms,bool entered_bathroom){return !entered_bathroom && elapsed_ms>=180000U;}
