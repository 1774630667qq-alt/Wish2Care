#include <Arduino.h>
#include <Preferences.h>
#include <esp_rom_sys.h>
#include "build_id.h"
#include "board_pins.h"
#include "module_config.h"

static care_v3_node_t node;
static care_v3_hal_t hal;

#include <driver/ledc.h>
static void attach_pwm(int pin, int timer_id, uint32_t hz) {
    ledc_timer_config_t timer = {};
    timer.speed_mode = LEDC_LOW_SPEED_MODE;
    timer.timer_num = static_cast<ledc_timer_t>(timer_id);
    timer.duty_resolution = LEDC_TIMER_10_BIT;
    timer.freq_hz = hz;
    timer.clk_cfg = LEDC_AUTO_CLK;
    ESP_ERROR_CHECK(ledc_timer_config(&timer));
    ledc_channel_config_t out = {};
    out.gpio_num = pin;
    out.speed_mode = timer.speed_mode;
    out.timer_sel = timer.timer_num;
    out.channel = static_cast<ledc_channel_t>(timer_id);
    ESP_ERROR_CHECK(ledc_channel_config(&out));
}

static void drive(void *, int pin, uint16_t duty) {
    if (pin == PIN_NIGHT_LIGHT_PWM) {
        auto channel = static_cast<ledc_channel_t>(TIMER_NIGHT_LIGHT_PWM);
        ESP_ERROR_CHECK(ledc_set_duty(LEDC_LOW_SPEED_MODE, channel, duty * 1023U / 1000U));
        ESP_ERROR_CHECK(ledc_update_duty(LEDC_LOW_SPEED_MODE, channel));
    }
}

void setup() {
    esp_rom_printf("%s\n", CARE_BUILD_ID);
    Preferences storage;
    if (!storage.begin("care-v3")) abort();
    uint32_t boot = storage.getUInt("boot", 0) + 1;
    if (!boot || storage.putUInt("boot", boot) != sizeof boot) abort();
    storage.end();
    auto config = bedside_config(boot);
    if (!care_v3_node_init(&node, &config)) abort();
    hal.gpio_read = [](void *, int pin) -> bool { return digitalRead(pin); };
    hal.gpio_write = [](void *, int pin, bool high) { digitalWrite(pin, high); };
    pinMode(PIN_ACK_BTN, INPUT);
    pinMode(PIN_BUZZER_PWM, OUTPUT);
    digitalWrite(PIN_BUZZER_PWM, LOW);
    attach_pwm(PIN_NIGHT_LIGHT_PWM, TIMER_NIGHT_LIGHT_PWM, HZ_NIGHT_LIGHT_PWM);
    pinMode(PIN_STATUS_LED_R, OUTPUT);
    digitalWrite(PIN_STATUS_LED_R, LOW);
    hal.pwm_write = drive;
    hal.adc_mv = [](void *, int pin) -> uint16_t { return analogReadMilliVolts(pin); };
}

void loop() {
    uint32_t now_ms = millis();
    care_v3_node_tick(&node, &hal, now_ms);
    delay(5);
}
