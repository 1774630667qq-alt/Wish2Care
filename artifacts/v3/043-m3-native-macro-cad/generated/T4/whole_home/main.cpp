#include <Arduino.h>
#include <Preferences.h>
#include <esp_rom_sys.h>
#include "build_id.h"
#include "board_pins.h"
#include "module_config.h"

static care_v3_node_t node;
static care_v3_hal_t hal;

#include <esp_timer.h>
#include <freertos/semphr.h>

struct CtSample {
    uint32_t us;
    unsigned channel;
    uint16_t lo, hi;
};
static SemaphoreHandle_t adc_mutex;
static QueueHandle_t ct_samples;
static TaskHandle_t ct_reader;

// Share Arduino's ADC calibration handle for one conversion at a time.
static uint16_t read_mv(void *, int pin) {
    xSemaphoreTake(adc_mutex, portMAX_DELAY);
    uint16_t mv = analogReadMilliVolts(pin);
    xSemaphoreGive(adc_mutex);
    return mv;
}
static void sample_ct(void *) {
    for (;;) {
        // Coalesce delayed notifications. Never synthesize missed samples.
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        for (unsigned i = 0; i < CARE_V3_CT; ++i) {
            if (node.config.ct_lo[i] < 0) continue;
            const uint16_t lo = read_mv(nullptr, node.config.ct_lo[i]);
            const uint16_t hi = read_mv(nullptr, node.config.ct_hi[i]);
            CtSample sample = {uint32_t(micros()), i, lo, hi};
            // Queue loss is visible to the C deadline check as a timestamp gap.
            xQueueSend(ct_samples, &sample, 0);
        }
    }
}
static void start_ct() {
    adc_mutex = xSemaphoreCreateMutex();
    ct_samples = xQueueCreate(CARE_V3_CT * CARE_V3_CT_SAMPLES, sizeof(CtSample));
    if (!adc_mutex || !ct_samples) abort();
    hal.adc_mv = read_mv;
    // Initialize ADC channels and calibration before arming the sample clock.
    for (unsigned i = 0; i < CARE_V3_CT; ++i) {
        if (node.config.ct_lo[i] < 0) continue;
        read_mv(nullptr, node.config.ct_lo[i]);
        read_mv(nullptr, node.config.ct_hi[i]);
    }
    if (xTaskCreate(sample_ct, "ct", 4096, nullptr, 3, &ct_reader) != pdPASS) abort();
    esp_timer_create_args_t args = {};
    args.callback = [](void *) { xTaskNotifyGive(ct_reader); };
    args.name = "ct";
    args.skip_unhandled_events = true;
    esp_timer_handle_t timer;
    ESP_ERROR_CHECK(esp_timer_create(&args, &timer));
    ESP_ERROR_CHECK(esp_timer_start_periodic(timer, CARE_V3_CT_STEP_US));
}
static void drain_ct() {
    // Only the loop task updates node state. Bound work even under overload.
    CtSample sample;
    for (auto left = uxQueueMessagesWaiting(ct_samples); left; --left) {
        xQueueReceive(ct_samples, &sample, 0);
        care_v3_ct_sample(&node, sample.channel, sample.us, sample.lo, sample.hi);
    }
}

static bool deliver(const uint8_t *data, uint8_t mask, uint32_t now) {
    care_v3_frame_t frame;
    if (!care_v3_decode(&frame, data, CARE_V3_WIRE_SIZE)) return false;
    if (frame.node_id && frame.node_id <= CARE_V3_NODES && (mask & CARE_V3_BIT(frame.node_id)))
        care_v3_node_receive(&node, data, CARE_V3_WIRE_SIZE, now);
    return true;
}

#include <WiFi.h>
#include <esp_now.h>
static QueueHandle_t incoming;
static const uint8_t everyone[] = {255, 255, 255, 255, 255, 255};
static void receive_radio(const esp_now_recv_info_t *, const uint8_t *data, int len) {
    if (len == CARE_V3_WIRE_SIZE) xQueueSend(incoming, data, 0);
}
static void start_radio() {
    incoming = xQueueCreate(16, CARE_V3_WIRE_SIZE);
    if (!incoming || !WiFi.mode(WIFI_STA)) abort();
    ESP_ERROR_CHECK(esp_now_init());
    esp_now_peer_info_t peer = {};
    memcpy(peer.peer_addr, everyone, sizeof everyone);
    ESP_ERROR_CHECK(esp_now_add_peer(&peer));
    ESP_ERROR_CHECK(esp_now_register_recv_cb(receive_radio));
}
static void drain_radio(uint32_t now) {
    uint8_t data[CARE_V3_WIRE_SIZE];
    while (xQueueReceive(incoming, data, 0)) deliver(data, RADIO_PEERS, now);
}

static void drain_serial(uint32_t now) {
    static uint8_t data[CARE_V3_WIRE_SIZE];
    static size_t used;
    while (Serial2.available()) {
        data[used++] = Serial2.read();
        if (used != sizeof data) continue;
        if (deliver(data, SERIAL_PEERS, now)) used = 0;
        else {
            // Recover framing after noise, a partial packet or a bus collision.
            --used;
            memmove(data, data + 1, used);
        }
    }
}

static void broadcast(void *, const uint8_t *data, size_t len) {
    esp_now_send(everyone, data, len);
    digitalWrite(PIN_RS485_DE, HIGH);
    Serial2.write(data, len);
    Serial2.flush();
    digitalWrite(PIN_RS485_DE, LOW);
}

void setup() {
    esp_rom_printf("%s\n", CARE_BUILD_ID);
    Preferences storage;
    if (!storage.begin("care-v3")) abort();
    uint32_t boot = storage.getUInt("boot", 0) + 1;
    if (!boot || storage.putUInt("boot", boot) != sizeof boot) abort();
    storage.end();
    auto config = whole_home_config(boot);
    config.ct_unbuffered_vref = true;
    if (!care_v3_node_init(&node, &config)) abort();
    hal.gpio_read = [](void *, int pin) -> bool { return digitalRead(pin); };
    hal.gpio_write = [](void *, int pin, bool high) { digitalWrite(pin, high); };
    pinMode(PIN_RS485_DE, OUTPUT);
    digitalWrite(PIN_RS485_DE, LOW);
    start_radio();
    Serial2.begin(115200, SERIAL_8N1, PIN_RS485_RX, PIN_RS485_TX);
    hal.broadcast = broadcast;
    start_ct();
}

void loop() {
    uint32_t now_ms = millis();
    drain_radio(now_ms);
    drain_serial(now_ms);
    drain_ct();
    care_v3_node_tick(&node, &hal, now_ms);
    delay(5);
}
