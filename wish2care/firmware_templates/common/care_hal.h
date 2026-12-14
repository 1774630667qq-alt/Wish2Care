#pragma once
#include <stdint.h>
#include <stdbool.h>
uint32_t hal_time_us(void);
uint32_t hal_time_ms(void);
void hal_wait_until_us(uint32_t deadline);
uint16_t hal_adc1_read_mv(uint8_t channel);
void hal_pwm_set_tone_hz(uint8_t channel, uint16_t hz);
void hal_pwm_set_duty_permille(uint8_t channel, uint16_t duty);
bool hal_gpio_read(uint8_t pin);
void hal_gpio_write(uint8_t pin, bool level);
bool hal_i2c_xfer(uint8_t address, const uint8_t *tx, uint8_t tx_len, uint8_t *rx, uint8_t rx_len);
bool hal_i2c_bus_recover_9clk(void);
bool hal_mesh_broadcast(const uint8_t *frame, uint8_t length);
bool hal_rs485_send(const uint8_t *frame, uint8_t length);
void hal_nvs_append_event(const char *event);
void hal_enter_deep_sleep(uint32_t seconds);
