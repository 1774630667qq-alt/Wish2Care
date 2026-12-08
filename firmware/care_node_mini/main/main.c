#include <stdbool.h>
#include <stdint.h>

#include "driver/gpio.h"
#include "esp_err.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "board_pins.h"
#include "care_rule_engine.h"

static void configure_pins(void) {
    {
        const gpio_config_t config = { .pin_bit_mask = (1ULL << PIN_I2C_SDA),
            .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_DISABLE,
            .pull_down_en = GPIO_PULLDOWN_DISABLE, .intr_type = GPIO_INTR_DISABLE };
        ESP_ERROR_CHECK(gpio_config(&config));
    }
    ESP_ERROR_CHECK(gpio_set_level(PIN_I2C_SCL, 0));
    {
        const gpio_config_t config = { .pin_bit_mask = (1ULL << PIN_I2C_SCL),
            .mode = GPIO_MODE_OUTPUT, .pull_up_en = GPIO_PULLUP_DISABLE,
            .pull_down_en = GPIO_PULLDOWN_DISABLE, .intr_type = GPIO_INTR_DISABLE };
        ESP_ERROR_CHECK(gpio_config(&config));
    }
    {
        const gpio_config_t config = { .pin_bit_mask = (1ULL << PIN_MMWAVE_RX),
            .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_DISABLE,
            .pull_down_en = GPIO_PULLDOWN_DISABLE, .intr_type = GPIO_INTR_DISABLE };
        ESP_ERROR_CHECK(gpio_config(&config));
    }
    ESP_ERROR_CHECK(gpio_set_level(PIN_MMWAVE_TX, 0));
    {
        const gpio_config_t config = { .pin_bit_mask = (1ULL << PIN_MMWAVE_TX),
            .mode = GPIO_MODE_OUTPUT, .pull_up_en = GPIO_PULLUP_DISABLE,
            .pull_down_en = GPIO_PULLDOWN_DISABLE, .intr_type = GPIO_INTR_DISABLE };
        ESP_ERROR_CHECK(gpio_config(&config));
    }
    ESP_ERROR_CHECK(gpio_set_level(PIN_BUZZER_DRV, 0));
    {
        const gpio_config_t config = { .pin_bit_mask = (1ULL << PIN_BUZZER_DRV),
            .mode = GPIO_MODE_OUTPUT, .pull_up_en = GPIO_PULLUP_DISABLE,
            .pull_down_en = GPIO_PULLDOWN_DISABLE, .intr_type = GPIO_INTR_DISABLE };
        ESP_ERROR_CHECK(gpio_config(&config));
    }
    ESP_ERROR_CHECK(gpio_set_level(PIN_NIGHT_LIGHT_DRV, 0));
    {
        const gpio_config_t config = { .pin_bit_mask = (1ULL << PIN_NIGHT_LIGHT_DRV),
            .mode = GPIO_MODE_OUTPUT, .pull_up_en = GPIO_PULLUP_DISABLE,
            .pull_down_en = GPIO_PULLDOWN_DISABLE, .intr_type = GPIO_INTR_DISABLE };
        ESP_ERROR_CHECK(gpio_config(&config));
    }
    ESP_ERROR_CHECK(gpio_set_level(PIN_STATUS_LED_DRV, 0));
    {
        const gpio_config_t config = { .pin_bit_mask = (1ULL << PIN_STATUS_LED_DRV),
            .mode = GPIO_MODE_OUTPUT, .pull_up_en = GPIO_PULLUP_DISABLE,
            .pull_down_en = GPIO_PULLDOWN_DISABLE, .intr_type = GPIO_INTR_DISABLE };
        ESP_ERROR_CHECK(gpio_config(&config));
    }
    {
        const gpio_config_t config = { .pin_bit_mask = (1ULL << PIN_WATER_LEAK_IN),
            .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_DISABLE,
            .pull_down_en = GPIO_PULLDOWN_DISABLE, .intr_type = GPIO_INTR_DISABLE };
        ESP_ERROR_CHECK(gpio_config(&config));
    }
}

static void apply_outputs(const care_outputs_t *outputs) {
    gpio_set_level(PIN_BUZZER_DRV, outputs->buzzer ? 1 : 0);
    gpio_set_level(PIN_NIGHT_LIGHT_DRV, outputs->night_light ? 1 : 0);
    gpio_set_level(PIN_STATUS_LED_DRV, outputs->status_led ? 1 : 0);
}

static void care_task(void *context) {
    care_rule_engine_t engine;
    care_rule_engine_init(&engine);
    for (;;) {
        const uint32_t now_ms = (uint32_t)(xTaskGetTickCount() * portTICK_PERIOD_MS);
        care_inputs_t inputs = {
        .water_leak = gpio_get_level(PIN_WATER_LEAK_IN) == 0,
            .presence = false,
            .quiet_hours = false,
            .last_activity_ms = now_ms,
            .now_ms = now_ms,
        };
        care_outputs_t outputs;
        care_rule_engine_step(&engine, &inputs, &outputs);
        apply_outputs(&outputs);
        vTaskDelay(pdMS_TO_TICKS(100));
    }
}

void app_main(void) {
    configure_pins();
    xTaskCreate(care_task, "care_task", 4096, NULL, 5, NULL);
}
