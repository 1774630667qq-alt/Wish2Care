#include "care_elder_ux.h"
#include <math.h>
uint16_t care_elder_tone_hz(uint32_t elapsed_ms){return (uint16_t)(2000U+(elapsed_ms%2500U)*700U/2500U);}
uint16_t care_elder_breath_duty(uint32_t elapsed_ms){float phase=(float)(elapsed_ms%2500U)/2500.0f;float gamma=powf(phase,2.2f);return (uint16_t)(gamma*1000.0f);}
