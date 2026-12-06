#include <stdbool.h>
#include <stdint.h>

#include "driver/gpio.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "board_pins.h"
#include "care_rule_engine.h"

static void configure_pins(void) {
    /* The generated pin macros are the single source of truth for this node. */
}

static void apply_outputs(const care_outputs_t *outputs) {
    gpio_set_level(PIN_BUZZER_DRV, outputs.buzzer ? 1 : 0);
    gpio_set_level(PIN_NIGHT_LIGHT_DRV, outputs.night_light ? 1 : 0);
    gpio_set_level(PIN_STATUS_LED_DRV, outputs.status_led ? 1 : 0);
}

static void care_task(void *context) {
    care_rule_engine_t engine;
    care_rule_engine_init(&engine);
    for (;;) {
        const uint32_t now_ms = (uint32_t)(xTaskGetTickCount() * portTICK_PERIOD_MS);
        care_inputs_t inputs = {
        .water_leak = gpio_get_level(PIN_WATER_LEAK_IN) != 0,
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
