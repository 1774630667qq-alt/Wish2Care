#include "care_eolr_safety.h"
care_eolr_state_t care_eolr_classify(float volts){if(volts<0.3f)return CARE_EOLR_SHORT;if(volts<0.965f)return CARE_EOLR_PANIC;if(volts<1.8f)return CARE_EOLR_ARMED;return CARE_EOLR_OPEN;}
