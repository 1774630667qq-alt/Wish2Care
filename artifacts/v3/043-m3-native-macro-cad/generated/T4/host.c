#include "bathroom/module_config.h"
#include "bedside/module_config.h"
#include "kitchen/module_config.h"
#include "whole_home/module_config.h"
#define COUNT 4
#include <stdio.h>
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


static bool loaded;
static bool window(void *ctx, int pin, uint16_t *mv) {
    target_t *b = ctx;
    for (int i = 0; i < CARE_V3_CT_SAMPLES; ++i)
        mv[i] = b->input[pin] + (loaded ? (i < CARE_V3_CT_SAMPLES / 2 ? 80 : -80) : 0);
    return true;
}

static void exercise(target_t *sensor, target_t *pager, int pin, uint16_t mv) {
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

static care_v3_config_t (*const config[COUNT])(uint32_t) = {
    bathroom_config, bedside_config, kitchen_config, whole_home_config
};
int main(void) {
    for (size_t i = 0; i < COUNT; ++i) {
        target_t *b = &boards[i];
        care_v3_config_t c = config[i](1);
        CHECK(care_v3_node_init(&b->node, &c));
        b->hal = (care_v3_hal_t){b, gpio, adc, drive, pwm, environment,
            window, broadcast};
        if (c.ack >= 0) b->input[c.ack] = 1;
        if (c.vbus >= 0) b->input[c.vbus] = 2000;
        if (c.battery >= 0) b->input[c.battery] = 1900;
        for (int k = 0; k < CARE_V3_LOOPS; ++k)
            if (c.eolr[k] >= 0) b->input[c.eolr[k]] = 1400;
        for (int k = 0; k < CARE_V3_CT; ++k) {
            if (c.ct_lo[k] >= 0) b->input[c.ct_lo[k]] = 1320;
            if (c.ct_hi[k] >= 0) b->input[c.ct_hi[k]] = 1320;
        }
    }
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
    }
    boards[0].input[boards[0].node.config.radar] = 1;
    step(10);
    loaded = true;
    step(10);
    step(10);
    CHECK(boards[2].node.governor.state == CARE_V3_OCCUPIED);
    CHECK(boards[2].node.ct[0].persistent_load_risk && !boards[2].node.ct[0].alert);
    CHECK(boards[3].node.governor.state == CARE_V3_OCCUPIED);
    CHECK(boards[3].node.ct[0].persistent_load_risk && !boards[3].node.ct[0].alert);
    loaded = false;
    step(10);
    boards[0].input[boards[0].node.config.radar] = 0;
    step(10);
    step(10);
    exercise(&boards[0], &boards[1], boards[0].node.config.water, 1800);
    exercise(&boards[2], &boards[1], boards[2].node.config.water, 1800);
    exercise(&boards[3], &boards[1], boards[3].node.config.eolr[0], 600);
    exercise(&boards[3], &boards[1], boards[3].node.config.eolr[1], 600);
    target_t *pager = &boards[1];
    int key = pager->node.config.ack;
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
    step(10);
    loaded = true;
    step(10);
    step(10);
    CHECK(boards[2].node.governor.state == CARE_V3_AWAY_CONFIRMED);
    CHECK(boards[2].node.ct[0].persistent_load_risk && boards[2].node.ct[0].alert);
    CHECK(boards[3].node.governor.state == CARE_V3_AWAY_CONFIRMED);
    CHECK(boards[3].node.ct[0].persistent_load_risk && boards[3].node.ct[0].alert);
    connected = false;
    step(CARE_V3_LEASE_MS + 1);
    step(10);
    for (size_t i = 0; i < COUNT; ++i) {
        care_v3_node_t *n = &boards[i].node;
        if (n->config.required_mask) CHECK(n->governor.state == CARE_V3_LINK_STALE_FAILSAFE);
        for (int k = 0; k < CARE_V3_CT; ++k)
            if (n->config.ct_lo[k] >= 0 && n->config.required_mask)
                CHECK(n->ct[k].persistent_load_risk && n->ct[k].alert);
    }
    printf("nodes=%u cases=4 checks=%u heartbeats=%u events=%u acks=%u\n",
           (unsigned)COUNT, checks, heartbeats, events, acknowledgements);
    return 0;
}
