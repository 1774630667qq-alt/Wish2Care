#include "care_hal.h"
#include <string.h>

#if !defined(ESP_PLATFORM)
#define WISH2CARE_HAL_STUB 1
#endif

#if defined(ESP_PLATFORM) && defined(__has_include)
#if __has_include("driver/adc.h")
#include "driver/adc.h"
#include "driver/gpio.h"
#include "driver/i2c.h"
#include "driver/ledc.h"
#include "driver/uart.h"
#include "esp_adc_cal.h"
#include "esp_now.h"
#include "esp_wifi.h"
#include "esp_sleep.h"
#include "rom/ets_sys.h"
#include "nvs.h"
#include "nvs_flash.h"

static bool hal_i2c_ready;
static bool hal_mesh_ready;

static void hal_i2c_init_bus(void) {
    if (hal_i2c_ready) return;
    const i2c_config_t config = {
        .mode = I2C_MODE_MASTER,
        .sda_io_num = GPIO_NUM_17,
        .scl_io_num = GPIO_NUM_16,
        .sda_pullup_en = GPIO_PULLUP_ENABLE,
        .scl_pullup_en = GPIO_PULLUP_ENABLE,
        .master.clk_speed = 100000,
        .clk_flags = 0,
    };
    if (i2c_param_config(I2C_NUM_0, &config) == ESP_OK && i2c_driver_install(I2C_NUM_0, config.mode, 0, 0, 0) == ESP_OK) {
        hal_i2c_ready = true;
    }
}

uint16_t hal_adc1_read_mv(uint8_t channel) {
    static esp_adc_cal_characteristics_t calibration;
    static bool calibrated;
    if (!calibrated) {
        adc1_config_width(ADC_WIDTH_BIT_12);
        adc1_config_channel_atten((adc1_channel_t)channel, ADC_ATTEN_DB_11);
        esp_adc_cal_characterize(ADC_UNIT_1, ADC_ATTEN_DB_11, ADC_WIDTH_BIT_12, 1100, &calibration);
        calibrated = true;
    }
    return (uint16_t)esp_adc_cal_raw_to_voltage((uint32_t)adc1_get_raw((adc1_channel_t)channel), &calibration);
}
void hal_pwm_set_tone_hz(uint8_t channel, uint16_t hz) { ledc_set_freq(LEDC_LOW_SPEED_MODE, LEDC_TIMER_0, hz); ledc_set_duty(LEDC_LOW_SPEED_MODE, channel, 500); ledc_update_duty(LEDC_LOW_SPEED_MODE, channel); }
void hal_pwm_set_duty_permille(uint8_t channel, uint16_t duty) { ledc_set_duty(LEDC_LOW_SPEED_MODE, channel, duty > 1000U ? 1000U : duty); ledc_update_duty(LEDC_LOW_SPEED_MODE, channel); }
bool hal_gpio_read(uint8_t pin) { return gpio_get_level((gpio_num_t)pin) != 0; }
void hal_gpio_write(uint8_t pin, bool level) { gpio_set_level((gpio_num_t)pin, level ? 1 : 0); }
bool hal_i2c_xfer(uint8_t address, const uint8_t *tx, uint8_t tx_len, uint8_t *rx, uint8_t rx_len) {
    hal_i2c_init_bus();
    if (!hal_i2c_ready) return false;
    i2c_cmd_handle_t command = i2c_cmd_link_create();
    i2c_master_start(command);
    i2c_master_write_byte(command, (uint8_t)((address << 1U) | I2C_MASTER_WRITE), true);
    if (tx && tx_len) i2c_master_write(command, tx, tx_len, true);
    if (rx && rx_len) {
        i2c_master_start(command);
        i2c_master_write_byte(command, (uint8_t)((address << 1U) | I2C_MASTER_READ), true);
        i2c_master_read(command, rx, rx_len, I2C_MASTER_LAST_NACK);
    }
    i2c_master_stop(command);
    const esp_err_t status = i2c_master_cmd_begin(I2C_NUM_0, command, pdMS_TO_TICKS(100));
    i2c_cmd_link_delete(command);
    return status == ESP_OK;
}

bool hal_i2c_bus_recover_9clk(void) {
    gpio_set_direction(GPIO_NUM_16, GPIO_MODE_OUTPUT_OD);
    gpio_set_direction(GPIO_NUM_17, GPIO_MODE_OUTPUT_OD);
    gpio_set_level(GPIO_NUM_17, 1);
    for (unsigned clock = 0U; clock < 9U; ++clock) {
        gpio_set_level(GPIO_NUM_16, 0); ets_delay_us(5); gpio_set_level(GPIO_NUM_16, 1); ets_delay_us(5);
    }
    gpio_set_level(GPIO_NUM_17, 0); ets_delay_us(5); gpio_set_level(GPIO_NUM_16, 1); ets_delay_us(5); gpio_set_level(GPIO_NUM_17, 1);
    if (hal_i2c_ready) { i2c_driver_delete(I2C_NUM_0); hal_i2c_ready = false; }
    hal_i2c_init_bus();
    return hal_i2c_ready;
}

static void hal_mesh_init(void) {
    if (hal_mesh_ready) return;
    esp_wifi_set_mode(WIFI_MODE_STA);
    hal_mesh_ready = esp_now_init() == ESP_OK;
}

bool hal_mesh_broadcast(const uint8_t *frame, uint8_t length) { hal_mesh_init(); return hal_mesh_ready && esp_now_send(NULL, frame, length) == ESP_OK; }
bool hal_rs485_send(const uint8_t *frame, uint8_t length) { uart_driver_install(UART_NUM_1, 1024, 0, 0, NULL, 0); return uart_write_bytes(UART_NUM_1, (const char *)frame, length) == (int)length; }
void hal_nvs_append_event(const char *event) { nvs_flash_init(); nvs_handle_t handle; if (nvs_open("care", NVS_READWRITE, &handle) == ESP_OK) { nvs_set_str(handle, "last_event", event ? event : ""); nvs_commit(handle); nvs_close(handle); } }
void hal_enter_deep_sleep(uint32_t seconds) { esp_sleep_enable_ext0_wakeup(GPIO_NUM_32, 0); esp_sleep_enable_timer_wakeup((uint64_t)seconds * 1000000ULL); esp_deep_sleep_start(); }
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
