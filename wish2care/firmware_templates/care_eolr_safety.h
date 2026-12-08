#pragma once
typedef enum { CARE_EOLR_SHORT, CARE_EOLR_PANIC, CARE_EOLR_ARMED, CARE_EOLR_OPEN } care_eolr_state_t;
care_eolr_state_t care_eolr_classify(float volts);
