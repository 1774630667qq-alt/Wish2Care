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
#include "esp_timer.h"
#include "rom/ets_sys.h"
#include "nvs.h"
#include "nvs_flash.h"
#if __has_include("board_pins.h")
#include "board_pins.h"
#endif

static bool hal_i2c_ready;
static bool hal_mesh_ready;
static bool hal_pwm_timer_ready;
static uint32_t hal_pwm_channels_ready;
static uint64_t hal_input_ready;
static uint64_t hal_output_ready;
static uint32_t hal_adc_channels_ready;

uint32_t hal_time_us(void) { return (uint32_t)esp_timer_get_time(); }
uint32_t hal_time_ms(void) { return (uint32_t)(esp_timer_get_time() / 1000); }
void hal_wait_until_us(uint32_t deadline) {
    const int32_t remaining = (int32_t)(deadline - hal_time_us());
    if (remaining > 0) ets_delay_us((uint32_t)remaining);
}
static int hal_sda_pin(void) {
#ifdef PIN_I2C_SDA
    return PIN_I2C_SDA;
#else
    return 17;
#endif
}
static int hal_scl_pin(void) {
#ifdef PIN_I2C_SCL
    return PIN_I2C_SCL;
#else
    return 16;
#endif
}
static int hal_rs485_de_pin(void) {
#ifdef PIN_RS485_DE
    return PIN_RS485_DE;
#else
    return 4;
#endif
}
static int hal_rs485_tx_pin(void) {
#ifdef PIN_RS485_TX
    return PIN_RS485_TX;
#else
    return 19;
#endif
}
static int hal_rs485_rx_pin(void) {
#ifdef PIN_RS485_RX
    return PIN_RS485_RX;
#else
    return 18;
#endif
}
static int hal_wakeup_pin(void) {
#ifdef PIN_DOOR_CONTACT
    return PIN_DOOR_CONTACT;
#else
    return 32;
#endif
}
static int hal_pwm_gpio(uint8_t channel) {
    if (channel == 0U) {
#ifdef PIN_BUZZER_PWM
        return PIN_BUZZER_PWM;
#endif
    }
    if (channel == 1U) {
#ifdef PIN_NIGHT_LIGHT_PWM
        return PIN_NIGHT_LIGHT_PWM;
#endif
    }
    if (channel == 2U) {
#ifdef PIN_VIB_DRIVE
        return PIN_VIB_DRIVE;
#endif
    }
    return 18 + (int)channel;
}

static bool hal_gpio_valid(uint8_t pin) { return pin < 40U && pin != 20U && pin != 24U && pin != 28U && pin != 29U && pin != 30U && pin != 31U && pin != 37U && pin != 38U; }
static void hal_gpio_input_init(uint8_t pin) {
    if (!hal_gpio_valid(pin) || (hal_input_ready & (1ULL << pin))) return;
    gpio_set_direction((gpio_num_t)pin, GPIO_MODE_INPUT);
    hal_input_ready |= (1ULL << pin);
}
static void hal_gpio_output_init(uint8_t pin) {
    if (!hal_gpio_valid(pin) || (hal_output_ready & (1ULL << pin))) return;
    gpio_set_direction((gpio_num_t)pin, GPIO_MODE_OUTPUT);
    hal_output_ready |= (1ULL << pin);
}

static bool hal_gpio_to_adc1(uint8_t gpio, adc1_channel_t *channel) {
    if (!channel) return false;
    switch (gpio) {
        case 36U: *channel = ADC1_CHANNEL_0; return true;
        case 39U: *channel = ADC1_CHANNEL_3; return true;
        case 32U: *channel = ADC1_CHANNEL_4; return true;
        case 33U: *channel = ADC1_CHANNEL_5; return true;
        case 34U: *channel = ADC1_CHANNEL_6; return true;
        case 35U: *channel = ADC1_CHANNEL_7; return true;
        default: return false;
    }
}

static void hal_i2c_init_bus(void) {
    if (hal_i2c_ready) return;
    const i2c_config_t config = {
        .mode = I2C_MODE_MASTER, .sda_io_num = hal_sda_pin(), .scl_io_num = hal_scl_pin(),
        .sda_pullup_en = GPIO_PULLUP_ENABLE, .scl_pullup_en = GPIO_PULLUP_ENABLE,
        .master.clk_speed = 100000, .clk_flags = 0,
    };
    if (i2c_param_config(I2C_NUM_0, &config) == ESP_OK && i2c_driver_install(I2C_NUM_0, config.mode, 0, 0, 0) == ESP_OK) hal_i2c_ready = true;
}

uint16_t hal_adc1_read_mv(uint8_t gpio) {
    static esp_adc_cal_characteristics_t calibration;
    static bool calibrated;
    adc1_channel_t channel;
    if (!hal_gpio_to_adc1(gpio, &channel)) return 0U;
    if (!calibrated) {
        adc1_config_width(ADC_WIDTH_BIT_12);
        esp_adc_cal_characterize(ADC_UNIT_1, ADC_ATTEN_DB_11, ADC_WIDTH_BIT_12, 1100, &calibration);
        calibrated = true;
    }
    const uint32_t bit = 1UL << (uint32_t)channel;
    if ((hal_adc_channels_ready & bit) == 0U) {
        adc1_config_channel_atten(channel, ADC_ATTEN_DB_11);
        hal_adc_channels_ready |= bit;
    }
    return (uint16_t)esp_adc_cal_raw_to_voltage((uint32_t)adc1_get_raw(channel), &calibration);
}

static void hal_pwm_init(uint8_t channel, uint16_t hz) {
    if (!hal_pwm_timer_ready) {
        const ledc_timer_config_t timer = {.speed_mode = LEDC_LOW_SPEED_MODE, .duty_resolution = LEDC_TIMER_10_BIT,
            .timer_num = LEDC_TIMER_0, .freq_hz = hz ? hz : 2000U, .clk_cfg = LEDC_AUTO_CLK};
        ledc_timer_config(&timer);
        hal_pwm_timer_ready = true;
    }
    if ((hal_pwm_channels_ready & (1UL << channel)) == 0U) {
        const ledc_channel_config_t config = {.gpio_num = hal_pwm_gpio(channel), .speed_mode = LEDC_LOW_SPEED_MODE,
            .channel = (ledc_channel_t)channel, .intr_type = LEDC_INTR_DISABLE, .timer_sel = LEDC_TIMER_0,
            .duty = 0, .hpoint = 0};
        ledc_channel_config(&config);
        hal_pwm_channels_ready |= (1UL << channel);
    }
}
void hal_pwm_set_tone_hz(uint8_t channel, uint16_t hz) {
    if (channel >= 8U) return;
    hal_pwm_init(channel, hz);
    /* Frequency must not pulse an otherwise muted buzzer. */
    ledc_set_freq(LEDC_LOW_SPEED_MODE, LEDC_TIMER_0, hz ? hz : 1U);
}
void hal_pwm_set_duty_permille(uint8_t channel, uint16_t duty) {
    if (channel >= 8U) return;
    hal_pwm_init(channel, 2000U);
    duty = duty > 1000U ? 1000U : duty;
    ledc_set_duty(LEDC_LOW_SPEED_MODE, (ledc_channel_t)channel, ((uint32_t)duty * 1023U) / 1000U);
    ledc_update_duty(LEDC_LOW_SPEED_MODE, (ledc_channel_t)channel);
}
bool hal_gpio_read(uint8_t pin) { hal_gpio_input_init(pin); return hal_gpio_valid(pin) && gpio_get_level((gpio_num_t)pin) != 0; }
void hal_gpio_write(uint8_t pin, bool level) { hal_gpio_output_init(pin); if (hal_gpio_valid(pin)) gpio_set_level((gpio_num_t)pin, level ? 1 : 0); }

bool hal_i2c_xfer(uint8_t address, const uint8_t *tx, uint8_t tx_len, uint8_t *rx, uint8_t rx_len) {
    hal_i2c_init_bus(); if (!hal_i2c_ready) return false;
    i2c_cmd_handle_t command = i2c_cmd_link_create(); if (!command) return false;
    i2c_master_start(command); i2c_master_write_byte(command, (uint8_t)((address << 1U) | I2C_MASTER_WRITE), true);
    if (tx && tx_len) i2c_master_write(command, tx, tx_len, true);
    if (rx && rx_len) { i2c_master_start(command); i2c_master_write_byte(command, (uint8_t)((address << 1U) | I2C_MASTER_READ), true); i2c_master_read(command, rx, rx_len, I2C_MASTER_LAST_NACK); }
    i2c_master_stop(command); const esp_err_t status = i2c_master_cmd_begin(I2C_NUM_0, command, pdMS_TO_TICKS(100)); i2c_cmd_link_delete(command); return status == ESP_OK;
}
bool hal_i2c_bus_recover_9clk(void) {
    const gpio_num_t sda = (gpio_num_t)hal_sda_pin(), scl = (gpio_num_t)hal_scl_pin(); gpio_set_direction(sda, GPIO_MODE_OUTPUT_OD); gpio_set_direction(scl, GPIO_MODE_OUTPUT_OD); gpio_set_level(sda, 1);
    for (unsigned clock = 0U; clock < 9U; ++clock) { gpio_set_level(scl, 0); ets_delay_us(5); gpio_set_level(scl, 1); ets_delay_us(5); }
    gpio_set_level(sda, 0); ets_delay_us(5); gpio_set_level(scl, 1); ets_delay_us(5); gpio_set_level(sda, 1);
    if (hal_i2c_ready) { i2c_driver_delete(I2C_NUM_0); hal_i2c_ready = false; } hal_i2c_init_bus(); return hal_i2c_ready;
}
static void hal_mesh_init(void) { if (hal_mesh_ready) return; esp_wifi_set_mode(WIFI_MODE_STA); hal_mesh_ready = esp_now_init() == ESP_OK; }
bool hal_mesh_broadcast(const uint8_t *frame, uint8_t length) { hal_mesh_init(); return hal_mesh_ready && esp_now_send(NULL, frame, length) == ESP_OK; }
bool hal_rs485_send(const uint8_t *frame, uint8_t length) { hal_gpio_write((uint8_t)hal_rs485_de_pin(), true); uart_driver_install(UART_NUM_1, 1024, 0, 0, NULL, 0); uart_set_pin(UART_NUM_1, hal_rs485_tx_pin(), hal_rs485_rx_pin(), hal_rs485_de_pin(), UART_PIN_NO_CHANGE); const int written = uart_write_bytes(UART_NUM_1, (const char *)frame, length); uart_wait_tx_done(UART_NUM_1, pdMS_TO_TICKS(100)); hal_gpio_write((uint8_t)hal_rs485_de_pin(), false); return written == (int)length; }
void hal_nvs_append_event(const char *event) { nvs_flash_init(); nvs_handle_t handle; if (nvs_open("care", NVS_READWRITE, &handle) == ESP_OK) { nvs_set_str(handle, "last_event", event ? event : ""); nvs_commit(handle); nvs_close(handle); } }
void hal_enter_deep_sleep(uint32_t seconds) { esp_sleep_enable_ext0_wakeup((gpio_num_t)hal_wakeup_pin(), 0); esp_sleep_enable_timer_wakeup((uint64_t)seconds * 1000000ULL); esp_deep_sleep_start(); }
#else
#define WISH2CARE_HAL_STUB 1
#endif
#endif

#ifdef WISH2CARE_HAL_STUB
uint32_t hal_time_us(void) { return 0U; }
uint32_t hal_time_ms(void) { return 0U; }
void hal_wait_until_us(uint32_t deadline) { (void)deadline; }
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
