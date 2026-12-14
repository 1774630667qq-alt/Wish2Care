#include "care_v3.h"
#include <math.h>
#include <stdio.h>
#include <string.h>

/* Each binding is compiled separately to preserve board-local macro names. */
care_v3_config_t hub_config(uint8_t id);
care_v3_config_t wet_config(uint8_t id);
care_v3_config_t pager_config(uint8_t id);

#define CHECK(expr) do { if (!(expr)) { fprintf(stderr, "%s:%d: %s\n", __func__, __LINE__, #expr); return false; } } while (0)

typedef struct {
    care_v3_node_t node;
    bool gpio[40];
    uint16_t adc[40], pwm[40], samples[40][CARE_V3_CT_SAMPLES];
    float humidity;
    unsigned count;
    uint8_t last[5][CARE_V3_WIRE_SIZE];
} board_t;

static bool read_pin(void *p, int pin) { return ((board_t *)p)->gpio[pin]; }
static uint16_t adc(void *p, int pin) { return ((board_t *)p)->adc[pin]; }
static void write_pin(void *p, int pin, bool on) { ((board_t *)p)->gpio[pin] = on; }
static void pwm(void *p, int pin, uint16_t duty) { ((board_t *)p)->pwm[pin] = duty; }
static bool environment(void *p, int sda, int scl, float *temp, float *rh) {
    board_t *b = p;
    *temp = 25;
    *rh = b->humidity;
    return sda == b->node.config.sda && scl == b->node.config.scl;
}
static bool capture(void *p, int pin, uint16_t *out) {
    board_t *b = p;
    memcpy(out, b->samples[pin], sizeof b->samples[pin]);
    return true;
}
static void broadcast(void *p, const uint8_t *bytes, size_t len) {
    board_t *b = p;
    care_v3_frame_t f;
    if (care_v3_decode(&f, bytes, len)) {
        memcpy(b->last[f.frame_kind], bytes, len);
        ++b->count;
    }
}
static void wave(board_t *b, int pin, float peak_mv) {
    for (unsigned i = 0; i < CARE_V3_CT_SAMPLES; ++i)
        b->samples[pin][i] = (uint16_t)lroundf(1320 + peak_mv * sinf(i * 6.2831853f / CARE_V3_CT_SAMPLES));
}
static bool start(board_t *b, care_v3_config_t c) {
    memset(b, 0, sizeof *b);
    CHECK(care_v3_node_init(&b->node, &c));
    b->humidity = 55;
    b->gpio[c.ack] = true;
    b->adc[c.battery] = 1900;
    if (c.vbus >= 0) b->adc[c.vbus] = 2000;
    for (unsigned i = 0; i < CARE_V3_LOOPS; ++i)
        if (c.eolr[i] >= 0) b->adc[c.eolr[i]] = 1400;
    for (unsigned i = 0; i < CARE_V3_CT; ++i)
        if (c.ct_lo[i] >= 0) wave(b, c.ct_lo[i], 0);
    return true;
}
static void tick(board_t *b, uint32_t now) {
    care_v3_hal_t hal = {b, read_pin, adc, write_pin, pwm, environment, capture, broadcast};
    care_v3_node_tick(&b->node, &hal, now);
}
static void press(board_t *b, uint32_t now, bool down) {
    b->gpio[b->node.config.ack] = !down;
    tick(b, now);
}
static bool deliver(board_t *to, const board_t *from, unsigned kind, uint32_t now) {
    return care_v3_node_receive(&to->node, from->last[kind], CARE_V3_WIRE_SIZE, now);
}
static bool inject(board_t *to, const care_v3_frame_t *f, uint32_t now) {
    uint8_t bytes[CARE_V3_WIRE_SIZE];
    care_v3_encode(f, bytes);
    return care_v3_node_receive(&to->node, bytes, sizeof bytes, now);
}
static bool standalone_minimal_hal(void) {
    care_v3_config_t c = care_v3_config_default(1, 1);
    c.ack = pager_config(1).ack;
    board_t b = {0};
    CHECK(care_v3_node_init(&b.node, &c));
    care_v3_hal_t h = {.ctx = &b, .gpio_read = read_pin};
    care_v3_node_tick(&b.node, &h, UINT32_MAX - 500U);
    CHECK(b.node.governor.state == CARE_V3_OCCUPIED);
    b.gpio[c.ack] = true;
    care_v3_node_tick(&b.node, &h, 59499U);
    CHECK(b.node.governor.state == CARE_V3_LINK_STALE_FAILSAFE);
    return true;
}
static bool frame_crc_and_wire_roundtrip(void) {
    care_v3_frame_t f = {.node_id = 2, .frame_kind = CARE_V3_HEARTBEAT, .boot_generation = 7,
        .seq_id = 0x12345678, .presence_flags = CARE_V3_VALID, .dewpoint_centi_c = -110,
        .battery_mv = 3800, .appliance_w = 1800};
    uint8_t wire[CARE_V3_WIRE_SIZE];
    care_v3_encode(&f, wire);
    care_v3_frame_t decoded;
    CHECK(care_v3_decode(&decoded, wire, sizeof wire));
    CHECK(decoded.protocol_version == 3 && decoded.seq_id == f.seq_id && wire[8] == 0x78);
    CHECK(decoded.dewpoint_centi_c == -110 && decoded.battery_mv == 3800 && decoded.appliance_w == 1800);
    CHECK(!care_v3_decode(&decoded, wire, sizeof wire - 1));
    for (unsigned i = 0; i < sizeof wire; ++i) {
        wire[i] ^= 1;
        CHECK(!care_v3_decode(&decoded, wire, sizeof wire));
        wire[i] ^= 1;
    }
    return true;
}
static bool bathroom_vacancy_never_means_away(void) {
    board_t b;
    care_v3_config_t c = wet_config(1);
    CHECK(start(&b, c));
    tick(&b, 0);
    CHECK(b.node.governor.state == CARE_V3_LINK_STALE_FAILSAFE);
    b.gpio[c.radar] = true;
    tick(&b, 1);
    CHECK(b.node.governor.state == CARE_V3_OCCUPIED);
    b.gpio[c.radar] = false;
    tick(&b, 90000);
    CHECK(!b.node.governor.away && !b.node.alarm);
    press(&b, 91000, true);
    press(&b, 91050, false);
    tick(&b, 150999);
    CHECK(b.node.governor.state == CARE_V3_OCCUPIED);
    tick(&b, 151000);
    CHECK(b.node.governor.state == CARE_V3_LINK_STALE_FAILSAFE);
    return true;
}
static bool explicit_two_step_away(void) {
    board_t b;
    care_v3_config_t c = wet_config(1);
    CHECK(start(&b, c));
    press(&b, 0, true);
    press(&b, 2999, false);
    press(&b, 3100, true);
    CHECK(!b.node.governor.away);
    press(&b, 6100, false);
    press(&b, 16101, true);
    CHECK(!b.node.governor.away);
    press(&b, 19101, false);
    press(&b, 29101, true);
    CHECK(b.node.governor.state == CARE_V3_AWAY_CONFIRMED);
    b.gpio[c.radar] = true;
    press(&b, 29102, false);
    CHECK(b.node.governor.state == CARE_V3_OCCUPIED);
    return true;
}
static bool alarm_blocks_away(void) {
    board_t b;
    care_v3_config_t c = wet_config(1);
    CHECK(start(&b, c));
    press(&b, 0, true);
    press(&b, 3000, false);
    b.adc[c.water] = 1800;
    tick(&b, 3100);
    CHECK(b.node.alarm && (b.node.pending_events & CARE_V3_WATER));
    press(&b, 3300, true);
    CHECK(!b.node.governor.away && !b.node.alarm);
    return true;
}
static bool entryway_sequence(void) {
    board_t b;
    care_v3_config_t c = wet_config(1);
    c.entryway = true;
    CHECK(start(&b, c));
    b.gpio[c.door] = b.gpio[c.radar] = true;
    tick(&b, 0);
    b.gpio[c.door] = b.gpio[c.radar] = false;
    tick(&b, 100);
    tick(&b, 10099);
    CHECK(!b.node.governor.away);
    tick(&b, 10100);
    CHECK(b.node.governor.state == CARE_V3_AWAY_CONFIRMED);
    return true;
}
static bool sensor_warmup_and_power_loss(void) {
    board_t b;
    care_v3_config_t c = wet_config(1);
    c.warmup_ms = 5000;
    c.vbus = hub_config(1).vbus;
    c.battery_gate = -1; /* Reassign that ADC-capable pad to the VBUS divider. */
    CHECK(start(&b, c));
    b.gpio[c.radar] = true;
    tick(&b, 0);
    CHECK(b.gpio[c.radar_gate] && (b.node.presence_flags & CARE_V3_WARMING));
    CHECK(b.node.governor.state == CARE_V3_LINK_STALE_FAILSAFE);
    tick(&b, 5000);
    CHECK(b.node.governor.state == CARE_V3_OCCUPIED);
    b.adc[c.vbus] = 0;
    tick(&b, 5001);
    CHECK(!b.gpio[c.radar_gate] && !(b.node.presence_flags & CARE_V3_VALID));
    CHECK(b.node.governor.state == CARE_V3_LINK_STALE_FAILSAFE);
    b.adc[c.vbus] = 2000;
    tick(&b, 5002);
    CHECK(b.node.presence_flags & CARE_V3_WARMING);
    return true;
}
static bool lease_stale_and_two_heartbeat_recovery(void) {
    board_t hub, wet;
    care_v3_config_t a = hub_config(1), b = wet_config(2);
    a.peer_mask = a.required_mask = CARE_V3_BIT(2);
    b.peer_mask = CARE_V3_BIT(1);
    CHECK(start(&hub, a) && start(&wet, b));
    wet.gpio[b.radar] = true;
    wet.gpio[b.door] = true;
    tick(&wet, 0);
    CHECK(deliver(&hub, &wet, CARE_V3_HEARTBEAT, 0));
    tick(&hub, 0);
    CHECK(hub.node.governor.state == CARE_V3_LINK_STALE_FAILSAFE);
    tick(&wet, 9999);
    CHECK(wet.count == 1);
    tick(&wet, 10000);
    CHECK(deliver(&hub, &wet, CARE_V3_HEARTBEAT, 10000));
    wave(&hub, a.ct_lo[0], 111.2f);
    tick(&hub, 10000);
    tick(&hub, 10020);
    CHECK(hub.node.ct[0].persistent_load_risk && !hub.node.ct[0].alert);
    CHECK(hub.node.governor.state == CARE_V3_OCCUPIED && !hub.node.alarm);
    CHECK(!deliver(&hub, &wet, CARE_V3_HEARTBEAT, 30000));
    tick(&wet, 30000);
    wet.last[CARE_V3_HEARTBEAT][12] ^= 1;
    CHECK(!deliver(&hub, &wet, CARE_V3_HEARTBEAT, 39999));
    tick(&hub, 39999);
    CHECK(hub.node.governor.state == CARE_V3_OCCUPIED);
    tick(&hub, 40000);
    CHECK(hub.node.governor.state == CARE_V3_LINK_STALE_FAILSAFE);
    CHECK(hub.node.ct[0].alert && hub.node.alarm && hub.gpio[a.buzzer]);
    tick(&wet, 40001);
    CHECK(deliver(&hub, &wet, CARE_V3_HEARTBEAT, 40001));
    tick(&hub, 40001);
    CHECK(hub.node.governor.state == CARE_V3_LINK_STALE_FAILSAFE);
    tick(&wet, 50001);
    CHECK(deliver(&hub, &wet, CARE_V3_HEARTBEAT, 50001));
    tick(&hub, 50001);
    CHECK(hub.node.governor.state == CARE_V3_OCCUPIED && !hub.node.ct[0].alert);
    return true;
}
static bool boot_generation_blocks_replay(void) {
    board_t b;
    care_v3_config_t c = pager_config(1);
    c.peer_mask = c.required_mask = CARE_V3_BIT(2);
    CHECK(start(&b, c));
    care_v3_frame_t f = {.node_id = 2, .frame_kind = CARE_V3_HEARTBEAT, .boot_generation = 2,
        .seq_id = 9, .presence_flags = CARE_V3_VALID | CARE_V3_PRESENT};
    CHECK(inject(&b, &f, 0));
    ++f.seq_id;
    CHECK(inject(&b, &f, 10000));
    tick(&b, 10000);
    CHECK(b.node.governor.state == CARE_V3_OCCUPIED);
    f.boot_generation = 3;
    f.seq_id = 1;
    CHECK(inject(&b, &f, 10001));
    tick(&b, 10001);
    CHECK(b.node.governor.state == CARE_V3_LINK_STALE_FAILSAFE);
    f.boot_generation = 2;
    f.seq_id = 99;
    CHECK(!inject(&b, &f, 10002));
    f.boot_generation = 3;
    f.seq_id = 2;
    CHECK(inject(&b, &f, 20001));
    tick(&b, 20001);
    CHECK(b.node.governor.state == CARE_V3_OCCUPIED);
    ++f.seq_id;
    f.presence_flags |= CARE_V3_WARMING;
    CHECK(inject(&b, &f, 30001));
    tick(&b, 30001);
    CHECK(b.node.governor.state == CARE_V3_LINK_STALE_FAILSAFE);
    return true;
}
static bool queued_recovery_requires_new_departure(void) {
    for (int reboot = 0; reboot <= 1; ++reboot) {
        board_t b;
        care_v3_config_t c = hub_config(1);
        c.peer_mask = c.required_mask = CARE_V3_BIT(2);
        CHECK(start(&b, c));
        care_v3_frame_t f = {.node_id = 2, .frame_kind = CARE_V3_HEARTBEAT, .boot_generation = 1,
            .seq_id = 1, .presence_flags = CARE_V3_VALID};
        CHECK(inject(&b, &f, 0));
        ++f.seq_id;
        CHECK(inject(&b, &f, 10000));
        f.frame_kind = CARE_V3_AWAY_CMD;
        ++f.seq_id;
        CHECK(inject(&b, &f, 11000));
        tick(&b, 11000);
        CHECK(b.node.governor.state == CARE_V3_AWAY_CONFIRMED);
        /* Reacquire without an intervening tick to clear stale state. */
        f.frame_kind = CARE_V3_HEARTBEAT;
        f.boot_generation += reboot;
        const uint32_t now = reboot ? 12000 : 40000;
        ++f.seq_id;
        CHECK(inject(&b, &f, now));
        ++f.seq_id;
        CHECK(inject(&b, &f, now + 10000));
        tick(&b, now + 10000);
        CHECK(b.node.link.peers[1].fresh_heartbeats == 2);
        CHECK(b.node.governor.state == CARE_V3_LINK_STALE_FAILSAFE);
        f.frame_kind = CARE_V3_AWAY_CMD;
        ++f.seq_id;
        CHECK(inject(&b, &f, now + 10001));
        tick(&b, now + 10001);
        CHECK(b.node.governor.state == CARE_V3_AWAY_CONFIRMED);
    }
    return true;
}
static bool multiple_pull_loops_and_cadence(void) {
    board_t b;
    care_v3_config_t c = hub_config(1);
    CHECK(start(&b, c));
    b.adc[c.eolr[0]] = 600;
    b.adc[c.eolr[1]] = 2269;
    tick(&b, 0);
    tick(&b, 20);
    CHECK(!b.node.alarm);
    tick(&b, 40);
    CHECK(b.node.active_events == (CARE_V3_LOOP_EVENT(0, CARE_V3_PANIC) | CARE_V3_LOOP_EVENT(1, CARE_V3_OPEN)));
    CHECK(b.gpio[c.buzzer] && b.pwm[c.light] == 600);
    tick(&b, 159);
    CHECK(b.gpio[c.buzzer]);
    tick(&b, 160);
    CHECK(!b.gpio[c.buzzer] && b.pwm[c.light] == 600);
    b.adc[c.vbus] = 0;
    tick(&b, 240);
    CHECK(b.gpio[c.buzzer] && b.pwm[c.light] == 120);
    press(&b, 250, true);
    CHECK(!b.node.alarm && !b.gpio[c.buzzer] && b.pwm[c.light] == 120);
    press(&b, 260, false);
    CHECK(!b.node.alarm);
    return true;
}
static bool multiple_ct_ranges_and_crest_factor(void) {
    board_t b;
    care_v3_config_t c = hub_config(1);
    c.ct_lo[1] = c.eolr[0];
    c.ct_hi[1] = c.eolr[1];
    c.eolr[0] = c.eolr[1] = -1;
    CHECK(start(&b, c));
    wave(&b, c.ct_lo[0], 111.2f);
    wave(&b, c.ct_lo[1], 1250);
    wave(&b, c.ct_hi[1], 707.1f);
    tick(&b, 0);
    CHECK(!b.node.alarm);
    tick(&b, 40);
    CHECK(b.node.ct[0].alert && !b.node.ct[0].high_range && fabsf(b.node.ct[0].watts - 45) < 1);
    CHECK(b.node.ct[1].alert && b.node.ct[1].high_range && fabsf(b.node.ct[1].watts - 2200) < 3);
    CHECK(b.node.active_events == (CARE_V3_CT_ALERT(0) | CARE_V3_CT_ALERT(1)));
    wave(&b, c.ct_lo[0], 0);
    b.samples[c.ct_lo[0]][0] = 2210;
    b.samples[c.ct_lo[0]][8] = 430;
    tick(&b, 80);
    CHECK(b.node.ct[0].watts > 170 && b.node.ct[0].peak_factor > 2.1f && !b.node.ct[0].alert);
    CHECK(b.node.ct[1].alert);
    return true;
}
static bool broadcast_ack_targets_current_event(void) {
    board_t hub, pager;
    care_v3_config_t a = hub_config(1), b = pager_config(2);
    a.peer_mask = CARE_V3_BIT(2);
    b.peer_mask = CARE_V3_BIT(1);
    b.passive_buzzer = true;
    CHECK(start(&hub, a) && start(&pager, b));
    hub.adc[a.eolr[0]] = 600;
    for (unsigned i = 0; i < 3; ++i) tick(&hub, 20 * i);
    CHECK(deliver(&pager, &hub, CARE_V3_EVENT, 40));
    tick(&pager, 40);
    CHECK(pager.node.alarm && pager.gpio[b.vibration] && pager.pwm[b.buzzer] == 500);
    press(&pager, 50, true);
    CHECK(!pager.node.alarm && !pager.gpio[b.vibration]);
    CHECK(deliver(&hub, &pager, CARE_V3_ACK, 50));
    tick(&hub, 50);
    CHECK(!hub.node.alarm && !hub.node.pending_events);
    hub.adc[a.eolr[1]] = 100;
    for (unsigned i = 0; i < 3; ++i) tick(&hub, 60 + 20 * i);
    CHECK(hub.node.pending_events == CARE_V3_LOOP_EVENT(1, CARE_V3_SHORT));
    care_v3_frame_t old;
    CHECK(care_v3_decode(&old, pager.last[CARE_V3_ACK], CARE_V3_WIRE_SIZE));
    ++old.seq_id;
    CHECK(inject(&hub, &old, 110));
    tick(&hub, 110);
    CHECK(hub.node.alarm && hub.node.pending_events == CARE_V3_LOOP_EVENT(1, CARE_V3_SHORT));
    return true;
}
static bool away_broadcast_and_presence_exit(void) {
    board_t hub, wet;
    care_v3_config_t a = hub_config(1), b = wet_config(2);
    a.peer_mask = a.required_mask = CARE_V3_BIT(2);
    b.peer_mask = CARE_V3_BIT(1);
    CHECK(start(&hub, a) && start(&wet, b));
    for (unsigned i = 0; i <= 10000; i += 10000) {
        tick(&wet, i);
        CHECK(deliver(&hub, &wet, CARE_V3_HEARTBEAT, i));
    }
    press(&wet, 11000, true);
    press(&wet, 14000, false);
    press(&wet, 14100, true);
    CHECK(deliver(&hub, &wet, CARE_V3_AWAY_CMD, 14100));
    wave(&hub, a.ct_lo[0], 111.2f);
    tick(&hub, 14100);
    tick(&hub, 14120);
    CHECK(hub.node.governor.state == CARE_V3_AWAY_CONFIRMED && hub.node.ct[0].alert);
    wet.gpio[b.radar] = true;
    press(&wet, 14200, false);
    CHECK(deliver(&hub, &wet, CARE_V3_EVENT, 14200));
    tick(&hub, 14200);
    CHECK(hub.node.governor.state == CARE_V3_OCCUPIED && !hub.node.ct[0].alert);
    return true;
}
static bool six_instances_and_real_board_pin_contracts(void) {
    board_t boards[CARE_V3_NODES];
    for (unsigned i = 0; i < CARE_V3_NODES; ++i) {
        care_v3_config_t c = wet_config((uint8_t)(i + 1));
        c.peer_mask = (uint8_t)(63U ^ CARE_V3_BIT(c.node_id));
        CHECK(start(&boards[i], c));
        boards[i].gpio[c.radar] = i != 0;
        boards[i].adc[c.water] = i == 2 ? 1800 : 0;
        boards[i].humidity = i == 2 ? 88 : 55;
        tick(&boards[i], i * 1000);
    }
    for (unsigned i = 0; i < CARE_V3_NODES; ++i) {
        board_t *b = &boards[i];
        tick(b, 31000);
        CHECK(b->node.alarm == (i == 1));
        CHECK(b->node.bathroom.shower_suppressed == (i == 2));
        CHECK(b->node.battery_mv == 3800 && b->node.dewpoint_centi_c > 1400);
        CHECK(b->node.link.seq_id == 2);
    }
    tick(&boards[2], 1502000);
    CHECK(boards[2].node.active_events & CARE_V3_SYNCOPE);
    return true;
}

#define RUN(test) do { bool ok = test(); printf("%s %d\n", #test, ok); if (!ok) ++failures; } while (0)
int main(void) {
    unsigned failures = 0;
    RUN(standalone_minimal_hal);
    RUN(frame_crc_and_wire_roundtrip);
    RUN(bathroom_vacancy_never_means_away);
    RUN(explicit_two_step_away);
    RUN(alarm_blocks_away);
    RUN(entryway_sequence);
    RUN(sensor_warmup_and_power_loss);
    RUN(lease_stale_and_two_heartbeat_recovery);
    RUN(boot_generation_blocks_replay);
    RUN(queued_recovery_requires_new_departure);
    RUN(multiple_pull_loops_and_cadence);
    RUN(multiple_ct_ranges_and_crest_factor);
    RUN(broadcast_ack_targets_current_event);
    RUN(away_broadcast_and_presence_exit);
    RUN(six_instances_and_real_board_pin_contracts);
    return failures ? 1 : 0;
}
