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
    auto config = bedside_config(boot);
    if (!care_v3_node_init(&node, &config)) abort();
    hal.gpio_read = [](void *, int pin) -> bool { return digitalRead(pin); };
    hal.gpio_write = [](void *, int pin, bool high) { digitalWrite(pin, high); };
    pinMode(PIN_ACK_BTN, INPUT);
    pinMode(PIN_BUZZER_PWM, OUTPUT);
    digitalWrite(PIN_BUZZER_PWM, LOW);
    attach_pwm(PIN_NIGHT_LIGHT_PWM, TIMER_NIGHT_LIGHT_PWM, HZ_NIGHT_LIGHT_PWM);
    pinMode(PIN_RS485_DE, OUTPUT);
    digitalWrite(PIN_RS485_DE, LOW);
    pinMode(PIN_STATUS_LED_R, OUTPUT);
    digitalWrite(PIN_STATUS_LED_R, LOW);
    pinMode(PIN_VIB_DRIVE, OUTPUT);
    digitalWrite(PIN_VIB_DRIVE, LOW);
    hal.pwm_write = drive;
    start_radio();
    Serial2.begin(115200, SERIAL_8N1, PIN_RS485_RX, PIN_RS485_TX);
    hal.broadcast = broadcast;
    hal.adc_mv = [](void *, int pin) -> uint16_t { return analogReadMilliVolts(pin); };
}

void loop() {
    uint32_t now_ms = millis();
    drain_radio(now_ms);
    drain_serial(now_ms);
    care_v3_node_tick(&node, &hal, now_ms);
    delay(5);
}
