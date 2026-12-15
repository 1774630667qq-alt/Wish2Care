#include <Arduino.h>
#include <Preferences.h>
#include <esp_rom_sys.h>
#include "build_id.h"
#include "board_pins.h"
#include "module_config.h"

static care_v3_node_t node;
static care_v3_hal_t hal;

#include <Wire.h>
static constexpr uint8_t sensor = 0x44;
static bool crc_ok(const uint8_t *p) {
    uint8_t crc = 0xff;
    for (int i = 0; i < 2; ++i) {
        crc ^= p[i];
        for (int j = 0; j < 8; ++j)
            crc = (crc & 128) ? (crc << 1) ^ 0x31 : crc << 1;
    }
    return crc == p[2];
}
static bool environment(void *, int, int, float *t, float *rh) {
    Wire.beginTransmission(sensor);
    Wire.write(0x24);
    Wire.write(0x00);
    if (Wire.endTransmission()) return false;
    delay(16);
    uint8_t data[6];
    if (Wire.requestFrom(sensor, sizeof data) != sizeof data) return false;
    for (auto &byte : data) byte = Wire.read();
    if (!crc_ok(data) || !crc_ok(data + 3)) return false;
    *t = (data[0] * 256 + data[1]) * 175.f / 65535 - 45;
    *rh = (data[3] * 256 + data[4]) * 100.f / 65535;
    return true;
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

static void broadcast(void *, const uint8_t *data, size_t len) {
    esp_now_send(everyone, data, len);
}

void setup() {
    esp_rom_printf("%s\n", CARE_BUILD_ID);
    Preferences storage;
    if (!storage.begin("care-v3")) abort();
    uint32_t boot = storage.getUInt("boot", 0) + 1;
    if (!boot || storage.putUInt("boot", boot) != sizeof boot) abort();
    storage.end();
    auto config = bathroom_config(boot);
    if (!care_v3_node_init(&node, &config)) abort();
    hal.gpio_read = [](void *, int pin) -> bool { return digitalRead(pin); };
    hal.gpio_write = [](void *, int pin, bool high) { digitalWrite(pin, high); };
    pinMode(PIN_DOOR_CONTACT, INPUT);
    pinMode(PIN_MMWAVE_OUT, INPUT);
    pinMode(PIN_MMWAVE_PWR_GATE, OUTPUT);
    digitalWrite(PIN_MMWAVE_PWR_GATE, LOW);
    if (!Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL)) abort();
    hal.environment = environment;
    start_radio();
    hal.broadcast = broadcast;
    hal.adc_mv = [](void *, int pin) -> uint16_t { return analogReadMilliVolts(pin); };
}

void loop() {
    uint32_t now_ms = millis();
    drain_radio(now_ms);
    care_v3_node_tick(&node, &hal, now_ms);
    delay(5);
}
