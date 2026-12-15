"""Emit a solved multi-board firmware project and qualify its native and ESP32 targets."""
from __future__ import annotations

from collections.abc import Mapping
from configparser import ConfigParser
from hashlib import sha256
import importlib.util
import json
import mmap
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from wish2care.toolchain import toolchain_root

_CORE = Path(__file__).resolve().parents[2] / "firmware/v3_core"
_GPIO = {
    "ACK_BTN": "ack", "DOOR_CONTACT": "door", "MMWAVE_OUT": "radar",
    "MMWAVE_PWR_GATE": "radar_gate", "WATER_ADC": "water", "I2C_SDA": "sda",
    "I2C_SCL": "scl", "VBUS_SENSE_ADC": "vbus", "BAT_ADC": "battery",
    "BUZZER_PWM": "buzzer", "NIGHT_LIGHT_PWM": "light", "VIB_DRIVE": "vibration",
    "STATUS_LED_R": "led_red", "STATUS_LED_G": "led_green",
}
_CHANNELS = {"EOLR_ADC": "eolr", "CT_HI_ADC": "ct_hi", "CT_LO_ADC": "ct_lo"}
_PROTOCOL = {"ESP-NOW": "radio", "RS-485": "serial"}


def _identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", value):
        raise ValueError(f"invalid firmware identifier: {value!r}")
    return value


def _field(role: str) -> str:
    if role in _GPIO:
        return _GPIO[role]
    match = re.fullmatch(r"(EOLR_ADC|CT_HI_ADC|CT_LO_ADC)(?:_([1-9][0-9]*))?", role)
    if not match:
        raise ValueError(f"unknown board GPIO role: {role}")
    index = int(match[2] or 1) - 1
    if index >= (6 if match[1] == "EOLR_ADC" else 3):
        raise ValueError(f"channel exceeds care_v3 capacity: {role}")
    return f"{_CHANNELS[match[1]]}[{index}]"


def _config(board, masks):
    name, gpio = board["board_id"], board["gpio"]
    defines = ["#pragma once", f'#define NODE_ID {board["node_id"]}']
    assignments = []
    for role, pin in sorted(gpio.items()):
        if type(pin) is not int or not 0 <= pin < 40:
            raise ValueError(f"invalid GPIO: {role}={pin}")
        defines.append(f"#define PIN_{_identifier(role)} {pin}")
        if role not in {"RS485_RX", "RS485_TX", "RS485_DE"}:
            assignments.append(f"    cfg.{_field(role)} = PIN_{role};")
    if len(set(gpio.values())) != len(gpio):
        raise ValueError(f"duplicate GPIO on {name}")
    if board.get("entryway_confirmation"):
        if board["zone"] != "entryway" or not {"DOOR_CONTACT", "MMWAVE_OUT"} <= gpio.keys():
            raise ValueError("entryway confirmation requires a door contact and radar at the entrance")
        assignments.append("    cfg.entryway = true;")
    for bus, mask in masks.items():
        defines.append(f"#define {bus.upper()}_PEERS {mask}U")
    modules, pwm, mapped = [], {}, {}
    for module in board["modules"]:
        pins, timer = module["gpio"], module["ledc_timer"]
        mapped.update(pins)
        if module["module"] == "RadarPresence":
            warmup = module["warmup_ms"]
            if type(warmup) is not int or warmup <= 0:
                raise ValueError("missing radar warm-up interval")
            assignments.append(f"    cfg.warmup_ms = {warmup}U;")
        fields = [json.dumps(module[k]) for k in ("instance_id", "module", "candidate")]
        timer_id = "-1"
        if timer is not None:
            role, = (role for role in pins if role.endswith("_PWM"))
            hz = module["frequency_hz"]
            if type(timer) is not int or not 0 <= timer < 4 or type(hz) is not int or hz <= 0:
                raise ValueError(f"invalid LEDC assignment for {role}")
            if timer in pwm.values():
                raise ValueError(f"LEDC timer conflict on {name}")
            pwm[role] = timer
            timer_id = f"TIMER_{role}"
            defines += [f"#define {timer_id} {timer}", f"#define HZ_{role} {hz}U"]
            if role == "BUZZER_PWM":
                assignments.append("    cfg.passive_buzzer = true;")
        modules.append("    {" + ", ".join([*fields, timer_id]) + "},")
    if mapped != gpio:
        raise ValueError(f"module and board GPIO solutions disagree for {name}")
    header = f'''#pragma once
#include "care_v3.h"
#ifdef __cplusplus
extern "C" {{
#endif
#ifndef CARE_MODULE_INSTANCE_DEFINED
#define CARE_MODULE_INSTANCE_DEFINED
typedef struct {{ const char *id, *kind, *part; int timer; }} module_instance_t;
#endif
extern const module_instance_t {name}_modules[{len(modules)}];
care_v3_config_t {name}_config(uint32_t generation);
#ifdef __cplusplus
}}
#endif
'''
    source = f'''#include "board_pins.h"
#include "module_config.h"

const module_instance_t {name}_modules[] = {{
{chr(10).join(modules)}
}};

care_v3_config_t {name}_config(uint32_t generation) {{
    care_v3_config_t cfg = care_v3_config_default(NODE_ID, generation);
    cfg.peer_mask = {" | ".join(bus.upper() + "_PEERS" for bus in masks) or "0"};
    cfg.required_mask = cfg.peer_mask;
{chr(10).join(assignments)}
    return cfg;
}}
'''
    return {"board_pins.h": "\n".join(defines) + "\n", "module_config.h": header,
            "module_config.c": source, "main.cpp": _device(board, masks, pwm)}


# Peripherals are linked only for the boards that own them. Use IDF timer IDs
# directly: Arduino's automatic LEDC allocator can silently pick a different one.
_PWM = '''#include <driver/ledc.h>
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
'''

_CT = '''#include <esp_timer.h>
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
'''

_SHT = '''static bool crc_ok(const uint8_t *p) {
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
'''

_HDC = '''static bool environment(void *, int, int, float *t, float *rh) {
    Wire.beginTransmission(sensor);
    Wire.write(0x00);
    if (Wire.endTransmission()) return false;
    delay(16);
    uint8_t data[4];
    if (Wire.requestFrom(sensor, sizeof data) != sizeof data) return false;
    for (auto &byte : data) byte = Wire.read();
    *t = (data[0] * 256 + data[1]) * 165.f / 65536 - 40;
    *rh = (data[2] * 256 + data[3]) * 100.f / 65536;
    return true;
}
'''

_RADIO = '''#include <WiFi.h>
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
'''

_SERIAL = '''static void drain_serial(uint32_t now) {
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
'''


def _device(board, masks, pwm):
    gpio = board["gpio"]
    pieces = ['''#include <Arduino.h>
#include <Preferences.h>
#include <esp_rom_sys.h>
#include "build_id.h"
#include "board_pins.h"
#include "module_config.h"

static care_v3_node_t node;
static care_v3_hal_t hal;
''']
    setup, loop, tx = [], [], []
    for role in sorted(gpio):
        if role in pwm:
            setup.append(f"attach_pwm(PIN_{role}, TIMER_{role}, HZ_{role});")
        elif role in {"ACK_BTN", "DOOR_CONTACT", "MMWAVE_OUT"}:
            # Door and ACK have external pull-ups. Radar OT2 must stay high-Z.
            setup.append(f"pinMode(PIN_{role}, INPUT);")
        elif role in {"BUZZER_PWM", "VIB_DRIVE", "MMWAVE_PWR_GATE", "STATUS_LED_R", "STATUS_LED_G", "RS485_DE"}:
            setup.extend([f"pinMode(PIN_{role}, OUTPUT);", f"digitalWrite(PIN_{role}, LOW);"])
    if pwm:
        pieces += [_PWM, "static void drive(void *, int pin, uint16_t duty) {"]
        for role in pwm:
            pieces.append(f'''    if (pin == PIN_{role}) {{
        auto channel = static_cast<ledc_channel_t>(TIMER_{role});
        ESP_ERROR_CHECK(ledc_set_duty(LEDC_LOW_SPEED_MODE, channel, duty * 1023U / 1000U));
        ESP_ERROR_CHECK(ledc_update_duty(LEDC_LOW_SPEED_MODE, channel));
    }}''')
        pieces.append("}\n")
        setup.append("hal.pwm_write = drive;")
    has_ct = any(role.startswith("CT_LO_ADC") for role in gpio)
    if has_ct:
        pieces.append(_CT)
    for module in board["modules"]:
        if module["module"] != "EnvironmentalI2C":
            continue
        addr = int(module["i2c_addr"], 0)
        pieces.extend(["#include <Wire.h>", f"static constexpr uint8_t sensor = {addr:#04x};"])
        setup += ["if (!Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL)) abort();", "hal.environment = environment;"]
        if addr == 0x40:
            pieces.append(_HDC)
            setup += ["Wire.beginTransmission(sensor);", "Wire.write(0x02);", "Wire.write(0x10);",
                      "Wire.write(0x00);", "if (Wire.endTransmission()) abort();"]
        elif addr in (0x44, 0x45):
            pieces.append(_SHT)
        else:
            raise ValueError(f"unsupported environmental sensor: {module['candidate']}")
    if masks:
        pieces.append('''static bool deliver(const uint8_t *data, uint8_t mask, uint32_t now) {
    care_v3_frame_t frame;
    if (!care_v3_decode(&frame, data, CARE_V3_WIRE_SIZE)) return false;
    if (frame.node_id && frame.node_id <= CARE_V3_NODES && (mask & CARE_V3_BIT(frame.node_id)))
        care_v3_node_receive(&node, data, CARE_V3_WIRE_SIZE, now);
    return true;
}
''')
        if "radio" in masks:
            pieces.append(_RADIO)
            setup.append("start_radio();")
            tx.append("esp_now_send(everyone, data, len);")
            loop.append("drain_radio(now_ms);")
        if "serial" in masks:
            pieces.append(_SERIAL)
            setup.append("Serial2.begin(115200, SERIAL_8N1, PIN_RS485_RX, PIN_RS485_TX);")
            tx.extend(["digitalWrite(PIN_RS485_DE, HIGH);", "Serial2.write(data, len);",
                       "Serial2.flush();", "digitalWrite(PIN_RS485_DE, LOW);"])
            loop.append("drain_serial(now_ms);")
        pieces += ["static void broadcast(void *, const uint8_t *data, size_t len) {",
                   *("    " + line for line in tx), "}\n"]
        setup.append("hal.broadcast = broadcast;")
    if has_ct:
        setup.append("start_ct();")
        loop.append("drain_ct();")
    else:
        setup.append("hal.adc_mv = [](void *, int pin) -> uint16_t { return analogReadMilliVolts(pin); };")
    pieces += [f'''void setup() {{
    esp_rom_printf("%s\\n", CARE_BUILD_ID);
    Preferences storage;
    if (!storage.begin("care-v3")) abort();
    uint32_t boot = storage.getUInt("boot", 0) + 1;
    if (!boot || storage.putUInt("boot", boot) != sizeof boot) abort();
    storage.end();
    auto config = {board["board_id"]}_config(boot);''',
               *(["    config.ct_unbuffered_vref = true;"] if has_ct else []),
               '''    if (!care_v3_node_init(&node, &config)) abort();
    hal.gpio_read = [](void *, int pin) -> bool { return digitalRead(pin); };
    hal.gpio_write = [](void *, int pin, bool high) { digitalWrite(pin, high); };''',
               *("    " + line for line in setup), "}\n", "void loop() {", "    uint32_t now_ms = millis();",
               *("    " + line for line in loop), "    care_v3_node_tick(&node, &hal, now_ms);", "    delay(5);", "}"]
    return "\n".join(pieces) + "\n"


_HOST = r'''#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned checks;
#define CHECK(expr) do { ++checks; if (!(expr)) { \
    fprintf(stderr, "line %d: %s\n", __LINE__, #expr); exit(1); } } while (0)

typedef struct {
    care_v3_node_t node;
    care_v3_hal_t hal;
    uint16_t input[40], output[40];
} target_t;

static target_t boards[COUNT];
static uint32_t now;
static bool connected = true;
static unsigned events, acknowledgements, heartbeats;

static bool gpio(void *ctx, int pin) { return ((target_t *)ctx)->input[pin] != 0; }
static uint16_t adc(void *ctx, int pin) { return ((target_t *)ctx)->input[pin]; }
static void drive(void *ctx, int pin, bool on) { ((target_t *)ctx)->output[pin] = on; }
static void pwm(void *ctx, int pin, uint16_t duty) { ((target_t *)ctx)->output[pin] = duty; }
static bool environment(void *ctx, int sda, int scl, float *t, float *rh) {
    target_t *b = ctx;
    CHECK(sda == b->node.config.sda && scl == b->node.config.scl);
    *t = 23.f; *rh = 50.f;
    return true;
}

static void broadcast(void *ctx, const uint8_t *wire, size_t len) {
    target_t *sender = ctx;
    care_v3_frame_t frame;
    CHECK(care_v3_decode(&frame, wire, len));
    CHECK(frame.node_id == sender->node.config.node_id);
    if (!connected) return;
    for (size_t i = 0; i < COUNT; ++i) {
        care_v3_node_t *to = &boards[i].node;
        if (!(sender->node.config.peer_mask & CARE_V3_BIT(to->config.node_id))) continue;
        if (!care_v3_node_receive(to, wire, len, now)) continue;
        events += frame.frame_kind == CARE_V3_EVENT;
        acknowledgements += frame.frame_kind == CARE_V3_ACK;
        heartbeats += frame.frame_kind == CARE_V3_HEARTBEAT;
    }
}

static void step(uint32_t dt) {
    now += dt;
    for (size_t i = 0; i < COUNT; ++i) {
        target_t *b = &boards[i];
        care_v3_node_tick(&b->node, &b->hal, now);
    }
}

'''

_EXERCISE = '''static void exercise(target_t *sensor, target_t *pager, int pin, uint16_t mv) {
    int ack = pager->node.config.ack;
    unsigned before = acknowledgements;
    uint16_t idle = sensor->input[pin];
    sensor->input[pin] = mv;
    for (int i = 0; i < 4; ++i) step(10);
    CHECK(sensor->node.pending_events);
    CHECK(pager->node.alarm);
    sensor->input[pin] = idle;
    for (int i = 0; i < 4; ++i) step(10);
    CHECK(!sensor->node.active_events && sensor->node.pending_events);
    pager->input[ack] = 0;
    step(10);
    pager->input[ack] = 1;
    step(10);
    step(10);
    if (sensor != pager) CHECK(events && acknowledgements > before);
    CHECK(!sensor->node.pending_events && !pager->node.alarm);
}
'''

_LOAD = '''static bool loaded;
static bool window(void *ctx, int pin, uint16_t *mv) {
    target_t *b = ctx;
    for (int i = 0; i < CARE_V3_CT_SAMPLES; ++i)
        mv[i] = b->input[pin] + (loaded ? (i < CARE_V3_CT_SAMPLES / 2 ? 80 : -80) : 0);
    return true;
}
'''


def _host(boards, masks):
    names = [b["board_id"] for b in boards]
    has_load = any("CT_LO_ADC" in b["gpio"] for b in boards)
    parts = [*(f'#include "{name}/module_config.h"' for name in names),
             f"#define COUNT {len(boards)}", _HOST]
    if has_load:
        parts.append(_LOAD)
    pagers = [i for i, b in enumerate(boards) if "ACK_BTN" in b["gpio"]]

    def linked(i, j):
        return i == j or any(mask & (1 << (boards[j]["node_id"] - 1)) for mask in masks[names[i]].values())

    cases = []
    for i, b in enumerate(boards):
        for role in b["gpio"]:
            if role != "WATER_ADC" and not role.startswith("EOLR_ADC"):
                continue
            for j in pagers:
                if linked(i, j):
                    value = 1800 if role == "WATER_ADC" else 600
                    cases.append(f"    exercise(&boards[{i}], &boards[{j}], boards[{i}].node.config.{_field(role)}, {value});")
                    break
    if cases:
        parts.append(_EXERCISE)
    parts += ["static care_v3_config_t (*const config[COUNT])(uint32_t) = {",
              "    " + ", ".join(f"{name}_config" for name in names), "};",
              '''int main(void) {
    for (size_t i = 0; i < COUNT; ++i) {
        target_t *b = &boards[i];
        care_v3_config_t c = config[i](1);
        CHECK(care_v3_node_init(&b->node, &c));
        b->hal = (care_v3_hal_t){b, gpio, adc, drive, pwm, environment,''',
              f'            {"window" if has_load else "NULL"}, broadcast}};',
              '''        if (c.ack >= 0) b->input[c.ack] = 1;
        if (c.vbus >= 0) b->input[c.vbus] = 2000;
        if (c.battery >= 0) b->input[c.battery] = 1900;
        for (int k = 0; k < CARE_V3_LOOPS; ++k)
            if (c.eolr[k] >= 0) b->input[c.eolr[k]] = 1400;''']
    if has_load:
        parts.append('''        for (int k = 0; k < CARE_V3_CT; ++k) {
            if (c.ct_lo[k] >= 0) b->input[c.ct_lo[k]] = 1320;
            if (c.ct_hi[k] >= 0) b->input[c.ct_hi[k]] = 1320;
        }''')
    parts.append('''    }
    step(0);
    for (size_t i = 0; i < COUNT; ++i) {
        care_v3_node_t *n = &boards[i].node;
        CHECK(n->governor.state == CARE_V3_LINK_STALE_FAILSAFE);
        if (n->config.radar >= 0) CHECK((n->presence_flags & (CARE_V3_VALID | CARE_V3_WARMING)) == CARE_V3_WARMING);
    }
    for (int i = 0; i < 60; ++i) step(1000);
    for (size_t i = 0; i < COUNT; ++i) {
        care_v3_node_t *n = &boards[i].node;
        for (int k = 0; k < CARE_V3_NODES; ++k)
            if (n->config.required_mask & (1U << k)) CHECK(n->link.peers[k].fresh_heartbeats >= 2);
    }''')
    if has_load:
        for i, board in enumerate(boards):
            if "MMWAVE_OUT" not in board["gpio"]:
                continue
            targets = [j for j, consumer in enumerate(boards) if "CT_LO_ADC" in consumer["gpio"] and linked(i, j)]
            if not targets:
                continue
            parts.append(f'''    boards[{i}].input[boards[{i}].node.config.radar] = 1;
    step(10);
    loaded = true;
    step(10);
    step(10);''')
            for j in targets:
                parts.append(f'''    CHECK(boards[{j}].node.governor.state == CARE_V3_OCCUPIED);
    CHECK(boards[{j}].node.ct[0].persistent_load_risk && !boards[{j}].node.ct[0].alert);''')
            parts.append(f'''    loaded = false;
    step(10);
    boards[{i}].input[boards[{i}].node.config.radar] = 0;
    step(10);
    step(10);''')
    parts.extend(cases)
    if pagers:
        parts.append(f"    target_t *pager = &boards[{pagers[0]}];")
        parts.append('''    int key = pager->node.config.ack;
    pager->input[key] = 0;
    step(10);
    CHECK(pager->node.governor.state == CARE_V3_OCCUPIED);
    if (!pager->node.config.required_mask) {
        pager->input[key] = 1;
        step(10);
        step(CARE_V3_ACTIVITY_MS + 1);
        CHECK(pager->node.governor.state == CARE_V3_LINK_STALE_FAILSAFE);
        pager->input[key] = 0;
        step(10);
    }
    step(3100);
    pager->input[key] = 1;
    step(10);
    pager->input[key] = 0;
    step(500);
    CHECK(pager->node.governor.state == CARE_V3_AWAY_CONFIRMED);
    pager->input[key] = 1;
    step(10);''')
    if has_load:
        parts.append("    loaded = true;")
        if pagers:
            parts.append("    step(10);\n    step(10);")
            for i, board in enumerate(boards):
                if "CT_LO_ADC" in board["gpio"] and linked(pagers[0], i):
                    parts.append(f'''    CHECK(boards[{i}].node.governor.state == CARE_V3_AWAY_CONFIRMED);
    CHECK(boards[{i}].node.ct[0].persistent_load_risk && boards[{i}].node.ct[0].alert);''')
    parts.append('''    connected = false;
    step(CARE_V3_LEASE_MS + 1);
    step(10);
    for (size_t i = 0; i < COUNT; ++i) {
        care_v3_node_t *n = &boards[i].node;
        if (n->config.required_mask) CHECK(n->governor.state == CARE_V3_LINK_STALE_FAILSAFE);''')
    if has_load:
        parts.append('''        for (int k = 0; k < CARE_V3_CT; ++k)
            if (n->config.ct_lo[k] >= 0 && n->config.required_mask)
                CHECK(n->ct[k].persistent_load_risk && n->ct[k].alert);''')
    parts += ["    }", f'    printf("nodes=%u cases={len(cases)} checks=%u heartbeats=%u events=%u acks=%u\\n",',
              "           (unsigned)COUNT, checks, heartbeats, events, acknowledgements);", "    return 0;", "}"]
    return "\n".join(parts) + "\n"


def _core_hashes():
    return {name: sha256((_CORE / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for name in ("care_v3.h", "care_v3.c")}


def _build_id(name: str, inputs: dict) -> str:
    payload = {"board_id": name, "sources_sha256_lf": inputs}
    return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def generate_family_firmware(solved_ir: Mapping, output_dir: str | Path) -> dict:
    """Materialize one solved family. No intent parsing, solver, or catalogue lookup."""
    if solved_ir.get("status") != "sat":
        raise ValueError("firmware requires a sat family")
    boards = solved_ir["boards"]
    ids = {_identifier(b["board_id"]): b["node_id"] for b in boards}
    if (not ids or len(ids) != len(boards) or len(set(ids.values())) != len(ids)
            or any(type(v) is not int or not 1 <= v <= 6 for v in ids.values())):
        raise ValueError("invalid or duplicate board/node id")
    if "protocol_version" in solved_ir and solved_ir["protocol_version"] != 3:
        raise ValueError("incompatible wire protocol")
    if "heartbeat_leases" in solved_ir:
        leases = solved_ir["heartbeat_leases"]
        if (len(leases) != len(ids) or {l["board_id"]: l["node_id"] for l in leases} != ids
                or any((l["heartbeat_ms"], l["lease_ms"], l["recovery_frames"]) != (10000, 30000, 2) for l in leases)):
            raise ValueError("incompatible heartbeat leases for care_v3")
    masks = {key: {} for key in ids}
    for link in solved_ir["links"]:
        a, b, bus = link["source"], link["target"], _PROTOCOL[link["protocol"]]
        for src, dst in ((a, b), (b, a)):
            masks[src][bus] = masks[src].get(bus, 0) | (1 << (ids[dst] - 1))
    root = Path(output_dir)
    files = {"shared_core.c": '#include "care_v3.c"\n'}
    ini = ["[platformio]", "src_dir = .", "", "[env]", "platform = espressif32",
           "board = esp32dev", "framework = arduino", 'build_flags = -I"${sysenv.CARE_V3_CORE}"']
    for board in boards:
        name = board["board_id"]
        for relative, text in _config(board, masks[name]).items():
            files[f"{name}/{relative}"] = text
        ini += ["", f"[env:{name}]", f"build_src_filter = +<shared_core.c> +<{name}/module_config.c> +<{name}/main.cpp>"]
    files["platformio.ini"] = "\n".join(ini) + "\n"
    files["host.c"] = _host(boards, masks)
    # Bind the complete topology even when one board's own wiring is unchanged.
    # Exclude all build_id headers to avoid circular hashes.
    hashes = {key: sha256(text.encode()).hexdigest() for key, text in files.items()}
    inputs = hashes | {f"firmware/v3_core/{key}": digest for key, digest in _core_hashes().items()}
    build_ids = {name: _build_id(name, inputs) for name in ids}
    for name, digest in build_ids.items():
        key = f"{name}/build_id.h"
        files[key] = f'#pragma once\n#define CARE_BUILD_ID "W2C_V3_BUILD_ID={digest}"\n'
        hashes[key] = sha256(files[key].encode()).hexdigest()
    for relative, text in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    return {"boards": list(ids), "sources_sha256_lf": hashes, "build_ids": build_ids}


def _base() -> Path:
    if os.name == "nt":
        base = Path("D:/Wish2Care_Toolchains")
    elif "WISH2CARE_TOOLCHAIN_ROOT" in os.environ or "WISH2CARE_CI_TOOLCHAIN_ROOT" in os.environ:
        base = toolchain_root().resolve()
    else:
        base = Path(tempfile.gettempdir()) / "wish2care-toolchains"
    (base / "tmp").mkdir(parents=True, exist_ok=True)
    return base


def _run(command, work: Path, timeout: int, **extra):
    temporary = str(work)
    env = dict(os.environ, TEMP=temporary, TMP=temporary, TMPDIR=temporary, PYTHONDONTWRITEBYTECODE="1")
    env.update(extra)
    return subprocess.run(command, cwd=work, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=timeout)


def _report(status: str, **values) -> dict:
    return {"status": status, "ok": status == "pass", **values}


def _result(proc, log_path: Path | None):
    result = {"returncode": proc.returncode, "warnings": len(re.findall(rb"(?i)\bwarning\b", proc.stdout)),
              "log_sha256": sha256(proc.stdout).hexdigest()}
    if log_path is not None:
        log_path.write_bytes(proc.stdout)
        result["log_path"] = str(log_path)
    return result


def _error(proc):
    lines = proc.stdout.decode("utf-8", "replace").splitlines()
    diagnostics = [line for line in lines if re.search(r"(?i)\b(?:error|warning)\b", line)]
    return "\n".join(diagnostics or lines[-12:])[:2000]


def run_host(output_dir: str | Path, *, log_path: Path | None = None) -> dict:
    """Build and run a generated joint host simulation against the production C99 core."""
    gcc = shutil.which("gcc")
    if not gcc:
        return _report("blocked", reason="gcc_missing")
    root = Path(output_dir).resolve()
    ini = ConfigParser(interpolation=None)
    ini.read(root / "platformio.ini")
    configs = [root / _identifier(s[4:]) / "module_config.c" for s in ini if s.startswith("env:")]
    flags = ["-std=c99", "-Wall", "-Wextra", "-Werror"]
    with tempfile.TemporaryDirectory(dir=_base() / "tmp", prefix="v3-gcc-") as temp:
        work = Path(temp)
        binary = work / ("host.exe" if os.name == "nt" else "host")
        try:
            version = _run([gcc, "-dumpfullversion"], work, 10).stdout.decode().strip()
            compile_run = _run([gcc, *flags, "-I", _CORE, _CORE / "care_v3.c", *configs,
                                root / "host.c", "-lm", "-o", binary], work, 60)
            result = dict(_result(compile_run, log_path), gcc=version, flags=flags)
            if compile_run.returncode or result["warnings"]:
                return _report("fail", **result, reason=_error(compile_run))
            run = _run([binary], work, 15)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return _report("blocked", reason=str(exc))
    text = run.stdout.decode("utf-8", "replace").strip()
    counts = {key: int(value) for key, value in re.findall(r"([a-z]+)=(\d+)", text)}
    ok = run.returncode == 0 and counts.get("nodes") == len(configs) and counts.get("checks", 0) > 0
    return _report("pass" if ok else "fail", **result, run_returncode=run.returncode, stdout=text, counts=counts)


def _image(path: Path, magic: bytes, build_id: str):
    with path.open("rb") as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as image:
        header = image[:16]
        if len(header) < 16 or not header.startswith(magic):
            raise ValueError(f"invalid ESP32 image header: {path.name}")
        if image.find(f"W2C_V3_BUILD_ID={build_id}".encode()) < 0:
            raise ValueError(f"missing family build ID: {path.name}")
        digest = sha256(image).hexdigest()
        size = len(image)
    return {f"{path.suffix[1:]}_{key}": value for key, value in
            (("sha256", digest), ("header", header.hex()), ("bytes", size), ("path", str(path)))}


def _platformio(root: Path, build_ids: Mapping[str, str], work: Path):
    base = _base()
    core = base / "platformio"
    python = base / ("venv/Scripts/python.exe" if os.name == "nt" else "venv/bin/python")
    if not python.is_file():
        if not importlib.util.find_spec("platformio"):
            return _report("blocked", reason="platformio_missing", images=[])
        python = Path(sys.executable)
    if not (core / "platforms/espressif32/platform.json").is_file():
        return _report("blocked", reason="espressif32_missing", images=[])
    for package in ("framework-arduinoespressif32", "framework-arduinoespressif32-esp32-libs",
                    "tool-scons", "toolchain-xtensa-esp-elf", "tool-esptool"):
        if not (core / "packages" / package / "package.json").is_file():
            return _report("blocked", reason=f"{package}_missing", images=[])
    build = work / "build"
    try:
        jobs = str(min(8, os.cpu_count() or 1))
        proc = _run([python, "-B", "-m", "platformio", "run", "-d", root, "-j", jobs], work, 1200,
                    PLATFORMIO_CORE_DIR=str(core), PLATFORMIO_WORKSPACE_DIR=str(work / "workspace"),
                    PLATFORMIO_BUILD_DIR=str(build), PLATFORMIO_BUILD_CACHE_DIR=str(base / "tmp/v3-pio-cache"),
                    PLATFORMIO_SETTING_ENABLE_TELEMETRY="no", PLATFORMIO_SETTING_CHECK_PLATFORMIO_INTERVAL="0",
                    PIP_CACHE_DIR=str(base / "pip-cache"), CARE_V3_CORE=_CORE.as_posix())
    except (OSError, subprocess.TimeoutExpired) as exc:
        return _report("blocked", reason=str(exc), images=[])
    result = dict(_result(proc, work / "platformio.log"), images=[], core_dir=str(core), build_dir=str(build))
    if proc.returncode or result["warnings"]:
        missing = re.search(rb"No module named platformio|UnknownPlatform|UnknownPackage", proc.stdout)
        return _report("blocked" if missing else "fail", **result, reason=_error(proc))
    for name, build_id in build_ids.items():
        try:
            image = {"board_id": name, **_image(build / name / "firmware.elf", b"\x7fELF", build_id),
                     **_image(build / name / "firmware.bin", b"\xe9", build_id)}
        except (ValueError, FileNotFoundError) as exc:
            return _report("fail", **result, reason=str(exc))
        result["images"].append(image)
    return _report("pass", **result)


def _status(items):
    states = {item["status"] for item in items}
    return "fail" if "fail" in states else "blocked" if "blocked" in states else "pass"


def firmware_qualification(solved_families: Mapping[str, Mapping], *, output_dir: str | Path | None = None) -> dict:
    """Qualify supplied solutions only. Optional output_dir retains generated sources, never binaries."""
    if not solved_families:
        return _report("blocked", reason="missing_solved_families", topologies={})
    core = _core_hashes()
    topologies = {}
    for label, solution in solved_families.items():
        _identifier(label)
        if solution.get("status") != "sat":
            topologies[label] = _report("blocked", reason="family_not_solved")
            continue
        # A fresh directory prevents stale binaries passing the evidence gate.
        # Keep it available for independent verification after this call returns.
        work = Path(tempfile.mkdtemp(dir=_base() / "tmp", prefix=f"v3-{label}-"))
        root = (Path(output_dir).resolve() / label) if output_dir else work / "src"
        generated = generate_family_firmware(solution, root)
        host = run_host(root, log_path=work / "host.log")
        pio = _platformio(root, generated["build_ids"], work)
        warnings = sum(r["warnings"] for r in (host, pio)) if all("warnings" in r for r in (host, pio)) else None
        topologies[label] = _report(_status((host, pio)), **generated, source_dir=str(root),
                                    warnings=warnings, host=host, platformio=pio)
        for relative, digest in generated["sources_sha256_lf"].items():
            if sha256((root / relative).read_bytes()).hexdigest() != digest:
                topologies[label].update(status="fail", ok=False, reason=f"source changed during build: {relative}")
                break
    if _core_hashes() != core:
        return _report("fail", reason="core changed during build", topologies=topologies)
    return _report(_status(topologies.values()), schema="wish2care.v3-firmware-builds/v1",
                   core_sha256_lf=core, topologies=topologies)
