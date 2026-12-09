#include "care_hal.h"
#include <string.h>

#if !defined(ESP_PLATFORM)
#define WISH2CARE_HAL_STUB 1
#endif

#if defined(ESP_PLATFORM) && defined(__has_include)
#if __has_include("driver/adc.h")
#include "driver/adc.h"
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "esp_sleep.h"
#include "nvs.h"
#include "nvs_flash.h"

uint16_t hal_adc1_read_mv(uint8_t channel) { return (uint16_t)adc1_get_raw((adc1_channel_t)channel); }
void hal_pwm_set_tone_hz(uint8_t channel, uint16_t hz) { ledc_set_freq(LEDC_LOW_SPEED_MODE, LEDC_TIMER_0, hz); ledc_set_duty(LEDC_LOW_SPEED_MODE, channel, 500); ledc_update_duty(LEDC_LOW_SPEED_MODE, channel); }
void hal_pwm_set_duty_permille(uint8_t channel, uint16_t duty) { ledc_set_duty(LEDC_LOW_SPEED_MODE, channel, duty > 1000U ? 1000U : duty); ledc_update_duty(LEDC_LOW_SPEED_MODE, channel); }
bool hal_gpio_read(uint8_t pin) { return gpio_get_level((gpio_num_t)pin) != 0; }
void hal_gpio_write(uint8_t pin, bool level) { gpio_set_level((gpio_num_t)pin, level ? 1 : 0); }
bool hal_i2c_xfer(uint8_t address, const uint8_t *tx, uint8_t tx_len, uint8_t *rx, uint8_t rx_len) { (void)address; (void)tx; (void)tx_len; (void)rx; (void)rx_len; return true; }
bool hal_i2c_bus_recover_9clk(void) { return true; }
bool hal_mesh_broadcast(const uint8_t *frame, uint8_t length) { (void)frame; (void)length; return true; }
bool hal_rs485_send(const uint8_t *frame, uint8_t length) { (void)frame; (void)length; return true; }
void hal_nvs_append_event(const char *event) { nvs_handle_t handle; if (nvs_open("care", NVS_READWRITE, &handle) == ESP_OK) { nvs_set_str(handle, "last_event", event ? event : ""); nvs_commit(handle); nvs_close(handle); } }
void hal_enter_deep_sleep(uint32_t seconds) { esp_sleep_enable_timer_wakeup((uint64_t)seconds * 1000000ULL); esp_deep_sleep_start(); }
#else
#define WISH2CARE_HAL_STUB 1
#endif
#endif

#ifdef WISH2CARE_HAL_STUB
uint16_t hal_adc1_read_mv(uint8_t channel) { (void)channel; return 0U; }
void hal_pwm_set_tone_hz(uint8_t channel, uint16_t hz) { (void)channel; (void)hz; }
void hal_pwm_set_duty_permille(uint8_t channel, uint16_t duty) { (void)channel; (void)duty; }
bool hal_gpio_read(uint8_t pin) { (void)pin; return false; }
void hal_gpio_write(uint8_t pin, bool level) { (void)pin; (void)level; }
bool hal_i2c_xfer(uint8_t address, const uint8_t *tx, uint8_t tx_len, uint8_t *rx, uint8_t rx_len) { (void)address; (void)tx; (void)tx_len; (void)rx; (void)rx_len; return false; }
bool hal_i2c_bus_recover_9clk(void) { return false; }
bool hal_mesh_broadcast(const uint8_t *frame, uint8_t length) { (void)frame; (void)length; return false; }
bool hal_rs485_send(const uint8_t *frame, uint8_t length) { (void)frame; (void)length; return false; }
void hal_nvs_append_event(const char *event) { (void)event; }
void hal_enter_deep_sleep(uint32_t seconds) { (void)seconds; }
#endif
