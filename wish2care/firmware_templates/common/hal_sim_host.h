#pragma once
#include "care_hal.h"

void sim_set_adc(uint8_t gpio, uint16_t mv);
unsigned sim_adc_reads(uint8_t gpio);
uint16_t sim_duty(uint8_t channel);
bool sim_set_adc_window(uint8_t gpio, const uint16_t *mv, unsigned count);
