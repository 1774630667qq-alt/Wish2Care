#include "care_v3.h"

#include <math.h>

care_v3_config_t care_v3_config_default(uint8_t node_id, uint32_t boot_generation) {
    care_v3_config_t c = {0};
    c.node_id = node_id;
    c.boot_generation = boot_generation;
    c.ack = c.door = c.radar = c.radar_gate = c.water = c.sda = c.scl = -1;
    c.vbus = c.battery = c.battery_gate = c.buzzer = c.light = c.vibration = -1;
    c.led_red = c.led_green = -1;
    for (unsigned i = 0; i < CARE_V3_LOOPS; ++i) c.eolr[i] = -1;
    for (unsigned i = 0; i < CARE_V3_CT; ++i) c.ct_lo[i] = c.ct_hi[i] = -1;
    return c;
}

bool care_v3_node_init(care_v3_node_t *n, const care_v3_config_t *c) {
    if (!n || !c || c->node_id < 1 || c->node_id > CARE_V3_NODES || !c->boot_generation ||
        (c->peer_mask & CARE_V3_BIT(c->node_id)) || c->peer_mask >= (1U << CARE_V3_NODES) ||
        (c->required_mask & ~c->peer_mask) || (c->sda >= 0) != (c->scl >= 0) ||
        (c->entryway && (c->door < 0 || c->radar < 0))) return false;
    for (unsigned i = 0; i < CARE_V3_CT; ++i)
        if ((c->ct_lo[i] >= 0) != (c->ct_hi[i] >= 0)) return false;
    *n = (care_v3_node_t){.config = *c};
    return true;
}

static uint16_t crc16(const uint8_t *data, size_t length) {
    uint16_t crc = 0xFFFFU;
    for (size_t i = 0; i < length; ++i) {
        crc ^= (uint16_t)data[i] << 8;
        for (unsigned bit = 0; bit < 8; ++bit)
            crc = (uint16_t)((crc << 1) ^ ((crc & 0x8000U) ? 0x1021U : 0U));
    }
    return crc;
}

static void put16(uint8_t *b, uint16_t x) {
    b[0] = (uint8_t)x;
    b[1] = (uint8_t)(x >> 8);
}

static void put32(uint8_t *b, uint32_t x) {
    put16(b, (uint16_t)x);
    put16(b + 2, (uint16_t)(x >> 16));
}

static uint16_t get16(const uint8_t *b) {
    return (uint16_t)(b[0] | ((uint16_t)b[1] << 8));
}

static uint32_t get32(const uint8_t *b) {
    return get16(b) | ((uint32_t)get16(b + 2) << 16);
}

void care_v3_encode(const care_v3_frame_t *f, uint8_t b[CARE_V3_WIRE_SIZE]) {
    b[0] = CARE_V3_MAGIC;
    b[1] = CARE_V3_PROTOCOL_VERSION;
    b[2] = f->node_id;
    b[3] = f->frame_kind;
    put32(b + 4, f->boot_generation);
    put32(b + 8, f->seq_id);
    b[12] = f->presence_flags;
    b[13] = f->ack_target;
    put16(b + 14, f->battery_mv);
    put16(b + 16, (uint16_t)f->dewpoint_centi_c);
    put16(b + 18, f->appliance_w);
    put32(b + 20, f->event_mask);
    put32(b + 24, f->event_id);
    put32(b + 28, f->ack_generation);
    put32(b + 32, f->ack_event_id);
    put16(b + 36, crc16(b, 36));
}

bool care_v3_decode(care_v3_frame_t *f, const uint8_t *b, size_t length) {
    if (!f || !b || length != CARE_V3_WIRE_SIZE || b[0] != CARE_V3_MAGIC ||
        b[1] != CARE_V3_PROTOCOL_VERSION || !b[2] || b[2] > CARE_V3_NODES ||
        b[3] < CARE_V3_HEARTBEAT || b[3] > CARE_V3_AWAY_CMD || !get32(b + 4) ||
        !get32(b + 8) || get16(b + 36) != crc16(b, 36)) return false;
    if (b[3] == CARE_V3_ACK && (!b[13] || b[13] > CARE_V3_NODES ||
                               !get32(b + 28) || !get32(b + 32))) return false;
    if (get32(b + 20) && !get32(b + 24)) return false;
    *f = (care_v3_frame_t){
        .magic = b[0], .protocol_version = b[1], .node_id = b[2], .frame_kind = b[3],
        .boot_generation = get32(b + 4), .seq_id = get32(b + 8), .presence_flags = b[12],
        .ack_target = b[13], .battery_mv = get16(b + 14), .dewpoint_centi_c = (int16_t)get16(b + 16),
        .appliance_w = get16(b + 18), .event_mask = get32(b + 20), .event_id = get32(b + 24),
        .ack_generation = get32(b + 28), .ack_event_id = get32(b + 32), .crc16 = get16(b + 36)
    };
    return true;
}

static bool valid(uint8_t flags) {
    return (flags & (CARE_V3_VALID | CARE_V3_WARMING)) == CARE_V3_VALID;
}

static bool expired(const care_v3_peer_t *p, uint32_t now) {
    return now - p->heartbeat_ms >= CARE_V3_LEASE_MS;
}

/* Radio queues can deliver multiple frames between ticks. A new lease must
 * never inherit a departure gesture from a previous observation interval. */
static void revoke_departure(care_v3_node_t *n) {
    care_occupancy_governor_t *g = &n->governor;
    n->away_received = g->away = g->eligible = g->armed = false;
    g->exit_open = g->exit_closed = false;
}

bool care_v3_node_receive(care_v3_node_t *n, const uint8_t *bytes, size_t length, uint32_t now) {
    care_v3_frame_t f;
    if (!n) return false;
    if (!care_v3_decode(&f, bytes, length) || !(n->config.peer_mask & CARE_V3_BIT(f.node_id)))
        return false;
    care_v3_peer_t *p = &n->link.peers[f.node_id - 1];
    if (f.boot_generation < p->boot_generation) return false;
    const bool rebooted = f.boot_generation != p->boot_generation;
    if (rebooted) {
        *p = (care_v3_peer_t){.boot_generation = f.boot_generation};
    } else if (f.seq_id <= p->seq_id) return false;
    p->seq_id = f.seq_id;
    p->event_mask = f.event_mask;
    p->event_id = f.event_id;
    p->presence_flags = f.presence_flags;
    if (rebooted || !valid(f.presence_flags) || expired(p, now)) {
        p->fresh_heartbeats = 0;
        if (n->config.required_mask & CARE_V3_BIT(f.node_id)) revoke_departure(n);
    }
    if (f.frame_kind == CARE_V3_HEARTBEAT && valid(f.presence_flags)) {
        p->heartbeat_ms = now;
        if (p->fresh_heartbeats < 2) ++p->fresh_heartbeats;
    }
    if (valid(f.presence_flags) && (f.presence_flags & (CARE_V3_PRESENT | CARE_V3_ACTIVITY))) {
        n->governor.away = false;
        n->away_received = false;
    }
    if (f.frame_kind == CARE_V3_AWAY_CMD && valid(f.presence_flags) &&
        !(f.presence_flags & CARE_V3_PRESENT) && p->fresh_heartbeats == 2)
        n->away_received = true;
    if (f.frame_kind == CARE_V3_ACK) {
        if (f.ack_target == n->config.node_id) {
            if (f.ack_generation == n->config.boot_generation && f.ack_event_id == n->event_id &&
                n->pending_events) {
                n->pending_events = 0;
                n->dirty = true;
            }
        } else {
            care_v3_peer_t *target = &n->link.peers[f.ack_target - 1];
            if (target->boot_generation == f.ack_generation && target->event_id == f.ack_event_id)
                target->event_mask = 0;
        }
    }
    return true;
}

static void send_frame(care_v3_node_t *n, const care_v3_hal_t *h, care_v3_frame_kind_t kind,
                       uint8_t target, uint32_t generation, uint32_t event_id) {
    if (!n->config.peer_mask) return;
    care_v3_frame_t f = {
        .node_id = n->config.node_id, .boot_generation = n->config.boot_generation,
        .seq_id = ++n->link.seq_id, .frame_kind = kind, .presence_flags = n->presence_flags,
        .battery_mv = n->battery_mv, .dewpoint_centi_c = n->dewpoint_centi_c,
        .appliance_w = n->appliance_w, .event_mask = n->pending_events, .event_id = n->event_id,
        .ack_target = target, .ack_generation = generation, .ack_event_id = event_id
    };
    uint8_t bytes[CARE_V3_WIRE_SIZE];
    care_v3_encode(&f, bytes);
    h->broadcast(h->ctx, bytes, sizeof bytes);
}

static bool unacknowledged(const care_v3_node_t *n) {
    if (n->pending_events) return true;
    for (unsigned i = 0; i < CARE_V3_NODES; ++i)
        if (n->link.peers[i].event_mask) return true;
    return false;
}

static void acknowledge(care_v3_node_t *n, const care_v3_hal_t *h) {
    if (n->pending_events) {
        n->pending_events = 0;
        send_frame(n, h, CARE_V3_ACK, n->config.node_id, n->config.boot_generation, n->event_id);
    }
    for (unsigned i = 0; i < CARE_V3_NODES; ++i) {
        care_v3_peer_t *p = &n->link.peers[i];
        if (!p->event_mask) continue;
        send_frame(n, h, CARE_V3_ACK, (uint8_t)(i + 1), p->boot_generation, p->event_id);
        p->event_mask = 0;
    }
}

static uint32_t loop_step(care_eolr_safety_t *loop, unsigned index, uint16_t mv) {
    const unsigned short_max = loop->confirmed && loop->state == CARE_V3_SHORT ? CARE_V3_SHORT_HOLD_MV : CARE_V3_SHORT_MV;
    const unsigned panic_max = loop->confirmed && loop->state == CARE_V3_PANIC ? CARE_V3_PANIC_HOLD_MV : CARE_V3_PANIC_MV;
    const unsigned armed_max = loop->confirmed && loop->state == CARE_V3_ARMED ? CARE_V3_ARMED_HOLD_MV : CARE_V3_ARMED_MV;
    const care_v3_loop_state_t candidate = mv < short_max ? CARE_V3_SHORT :
        mv < panic_max ? CARE_V3_PANIC : mv < armed_max ? CARE_V3_ARMED : CARE_V3_OPEN;
    if (candidate != loop->pending) {
        loop->pending = candidate;
        loop->stable_frames = 0;
    }
    if (loop->stable_frames < 3) ++loop->stable_frames;
    if (loop->stable_frames == 3) {
        loop->state = candidate;
        loop->confirmed = true;
    }
    return loop->state == CARE_V3_ARMED ? 0 : CARE_V3_LOOP_EVENT(index, loop->state);
}

static bool in_range(const uint16_t *mv) {
    for (unsigned i = 0; i < CARE_V3_CT_SAMPLES; ++i)
        if (mv[i] < 150 || mv[i] > 2450) return false;
    return true;
}

static void ct_fault(care_ct_appliance_t *ct) {
    /* Missing measurements cannot clear an established hazard. */
    ct->risk_windows = ct->sample_count = 0;
    ct->valid = ct->sampling = ct->waiting = ct->pending_high = false;
    ct->fault = true;
}

/* Both ADCs have the same output RC. The filtered reference therefore
 * follows filtered LO through k/(1+s*tau), with k = 6k/(6k+25.3k),
 * tau = (6k || 25.3k) * 100 nF. Use the trapezoidal RC recurrence and
 * prime it with one periodic cycle (residual < 1e-14). */
#define VREF_COUPLING (6.0f / (6.0f + 25.3f))
static float vref_step(float ref, const uint16_t *lo, unsigned i) {
    const float a = 2.0f * (VREF_COUPLING * 25.3f * 100.0f) / CARE_V3_CT_STEP_US;
    const unsigned prev = i ? i - 1 : CARE_V3_CT_SAMPLES - 1;
    return (VREF_COUPLING * (lo[i] + lo[prev]) + (a - 1.0f) * ref) / (1.0f + a);
}

static void ct_measure(care_ct_appliance_t *ct, bool high, bool calibrate) {
    const uint16_t *mv = high ? ct->hi : ct->lo;
    ct->high_range = high;
    ct->valid = true;
    ct->fault = false;
    float mean = 0, squares = 0, peak = 0, ref = 0;
    for (unsigned i = 0; i < CARE_V3_CT_SAMPLES; ++i) {
        mean += mv[i];
        if (calibrate) {
            ref = vref_step(ref, ct->lo, i);
            mean -= ct->lo[i] * VREF_COUPLING;
        }
    }
    mean /= CARE_V3_CT_SAMPLES;
    for (unsigned i = 0; i < CARE_V3_CT_SAMPLES; ++i) {
        if (calibrate) ref = vref_step(ref, ct->lo, i);
        const float x = mv[i] - ref - mean;
        squares += x * x;
        if (fabsf(x) > peak) peak = fabsf(x);
    }
    const float rms = sqrtf(squares / CARE_V3_CT_SAMPLES);
    ct->peak_factor = rms > 0 ? peak / rms : 0;
    /* Undo the ADC 4.7k/100 nF attenuation at 50 Hz, retaining the full
     * sampled waveform (including harmonics) for crest-factor decisions. */
    const float wt = 6.2831853f * 50.0f * 470.0e-6f;
    ct->rms_mv = calibrate ? rms * sqrtf(1.0f + wt * wt) : rms;
    /* SCT-013 + 100 ohms: 500 mV RMS at 2200 W. LO gain = 1 + 22k/3k3. */
    ct->watts = ct->rms_mv * 4.4f / (high ? 1.0f : (1.0f + 22000.0f / 3300.0f));
    if (ct->watts > 30.0f && ct->peak_factor < 2.1f) {
        if (ct->risk_windows < 2) ++ct->risk_windows;
        if (ct->risk_windows == 2) ct->persistent_load_risk = true;
    } else {
        ct->risk_windows = 0;
        ct->persistent_load_risk = false;
    }
}

static void ct_step(care_ct_appliance_t *ct, const care_v3_hal_t *h, int lo, int hi, bool calibrate) {
    const bool captured = h->ct_window(h->ctx, lo, ct->lo);
    const bool high = !captured || !in_range(ct->lo);
    if (high && ((!captured && calibrate) || !h->ct_window(h->ctx, hi, ct->hi) || !in_range(ct->hi))) {
        ct->high_range = true;
        ct_fault(ct);
        return;
    }
    ct_measure(ct, high, calibrate);
}

void care_v3_ct_sample(care_v3_node_t *n, unsigned channel, uint32_t now_us,
                       uint16_t lo_mv, uint16_t hi_mv) {
    if (!n || channel >= CARE_V3_CT || n->config.ct_lo[channel] < 0) return;
    care_ct_appliance_t *ct = &n->ct[channel];
    if (ct->sampling) {
        /* Anchor deadlines to the first sample, not drifting callback times. */
        const int32_t error = (int32_t)(now_us - ct->next_us);
        const int32_t half_step = CARE_V3_CT_STEP_US / 2;
        if (error <= -half_step || error >= half_step) ct_fault(ct);
    } else if (ct->waiting && (int32_t)(now_us - ct->next_us) >= 0) {
        ct_fault(ct);
    }
    if (!ct->sampling) {
        ct->sampling = true;
        ct->waiting = false;
        ct->next_us = now_us;
    }
    ct->next_us += CARE_V3_CT_STEP_US;
    const bool high = ct->pending_high;
    uint16_t *window = high ? ct->hi : ct->lo;
    window[ct->sample_count++] = high ? hi_mv : lo_mv;
    if (ct->sample_count < CARE_V3_CT_SAMPLES) return;
    ct->sample_count = 0;
    if (!in_range(window)) {
        if (!high) ct->pending_high = true;
        else {
            ct->high_range = true;
            ct_fault(ct);
        }
        return;
    }
    ct->pending_high = false;
    ct_measure(ct, high, n->config.ct_unbuffered_vref);
}

static void ct_watchdog(care_ct_appliance_t *ct, uint32_t now_us) {
    if (!ct->sampling && !ct->waiting) {
        ct->waiting = true;
        /* First tick has only millisecond precision. Allow one extra slot
         * for the sampling timer to establish its microsecond phase. */
        ct->next_us = now_us + 2U * CARE_V3_CT_STEP_US;
    } else if ((int32_t)(now_us - ct->next_us) >= (ct->sampling ? (int32_t)(CARE_V3_CT_STEP_US / 2) : 0)) {
        ct_fault(ct);
    }
}

static uint32_t bathroom_step(care_v3_node_t *n, const care_v3_hal_t *h, uint32_t now) {
    care_bathroom_syncope_t *b = &n->bathroom;
    const care_v3_config_t *c = &n->config;
    const bool water = c->water >= 0 && h->adc_mv(h->ctx, c->water) > 1000;
    const bool door = c->door >= 0 && h->gpio_read(h->ctx, c->door);
    const bool powered = c->radar >= 0 && (c->radar_gate < 0 || !n->ups.peripherals_shed);
    if (c->radar_gate >= 0) h->gpio_write(h->ctx, c->radar_gate, powered);
    if (powered && !b->powered) b->powered_ms = now;
    b->powered = powered;
    const bool warming = powered && now - b->powered_ms < c->warmup_ms;
    const bool observed = c->radar < 0 || (powered && !warming);
    const bool present = powered && !warming && h->gpio_read(h->ctx, c->radar);
    n->presence_flags = (door ? CARE_V3_DOOR_OPEN : 0) | (observed ? CARE_V3_VALID : 0) |
                        (warming ? CARE_V3_WARMING : 0) | (present ? CARE_V3_PRESENT : 0);
    float temp, rh;
    b->shower_suppressed = false;
    n->dewpoint_centi_c = 0;
    if (c->sda >= 0 && h->environment(h->ctx, c->sda, c->scl, &temp, &rh) &&
        temp >= -40 && temp <= 125 && rh > 0 && rh <= 100) {
        const float gamma = logf(rh / 100.0f) + 17.62f * temp / (243.12f + temp);
        const float dew = 243.12f * gamma / (17.62f - gamma);
        b->shower_suppressed = water && present &&
            (rh > 75 || (b->has_dewpoint && dew - b->dewpoint_c > 0.4f));
        b->dewpoint_c = dew;
        b->has_dewpoint = true;
        n->dewpoint_centi_c = (int16_t)lroundf(100.0f * dew);
    } else b->has_dewpoint = false;
    const bool tracking = !c->entryway && present && !door && c->door >= 0;
    if (tracking && !b->tracking) b->still_ms = now;
    b->tracking = tracking;
    b->syncope_alarm = tracking && now - b->still_ms >= (b->shower_suppressed ? 1500000U : 30000U);
    return (b->syncope_alarm ? CARE_V3_SYNCOPE : 0) |
           (water && !b->shower_suppressed ? CARE_V3_WATER : 0);
}

static uint32_t sense(care_v3_node_t *n, const care_v3_hal_t *h, uint32_t now) {
    const care_v3_config_t *c = &n->config;
    /* 15k/10k VBUS divider, 4350 mV minimum. No ambient sensor: guide on. */
    n->ups.peripherals_shed = c->vbus >= 0 && h->adc_mv(h->ctx, c->vbus) < CARE_V3_VBUS_MV;
    n->ups.duty_permille = n->ups.peripherals_shed ? 120 : 0;
    if (c->battery >= 0) {
        if (c->battery_gate >= 0) h->gpio_write(h->ctx, c->battery_gate, true);
        n->battery_mv = (uint16_t)(2U * h->adc_mv(h->ctx, c->battery));
        if (c->battery_gate >= 0) h->gpio_write(h->ctx, c->battery_gate, false);
    }
    uint32_t events = bathroom_step(n, h, now);
    for (unsigned i = 0; i < CARE_V3_LOOPS; ++i)
        if (c->eolr[i] >= 0) events |= loop_step(&n->loops[i], i, h->adc_mv(h->ctx, c->eolr[i]));
    n->appliance_w = 0;
    for (unsigned i = 0; i < CARE_V3_CT; ++i) {
        if (c->ct_lo[i] < 0) continue;
        care_ct_appliance_t *ct = &n->ct[i];
        if (h->ct_window) ct_step(ct, h, c->ct_lo[i], c->ct_hi[i], c->ct_unbuffered_vref);
        else ct_watchdog(ct, now * 1000U);
        if (ct->fault) events |= CARE_V3_CT_FAULT(i);
        if (ct->valid) n->appliance_w += (uint16_t)lroundf(ct->watts);
    }
    return events;
}

/* An entryway must see a person at the open door, then a closed door and
 * continuous vacancy for 10 s. A bedroom/bathroom door never authorizes this. */
static bool exit_sequence(care_occupancy_governor_t *g, uint8_t flags, uint32_t now) {
    if (flags & CARE_V3_DOOR_OPEN) {
        g->exit_open = (flags & CARE_V3_PRESENT) != 0 || g->exit_open;
        g->exit_closed = false;
    } else if (flags & CARE_V3_PRESENT) {
        g->exit_open = g->exit_closed = false;
    } else if (g->exit_open) {
        g->exit_open = false;
        g->exit_closed = true;
        g->exit_ms = now;
    } else if (g->exit_closed && now - g->exit_ms >= 10000U) {
        g->exit_closed = false;
        return true;
    }
    return false;
}

static bool govern(care_v3_node_t *n, const care_v3_hal_t *h, uint32_t now, bool new_alarm) {
    care_occupancy_governor_t *g = &n->governor;
    const care_v3_config_t *c = &n->config;
    bool ready = valid(n->presence_flags);
    bool present = (n->presence_flags & CARE_V3_PRESENT) != 0;
    bool peer_activity = false;
    for (unsigned i = 0; i < CARE_V3_NODES; ++i) {
        care_v3_peer_t *p = &n->link.peers[i];
        if (expired(p, now)) p->fresh_heartbeats = 0;
        if ((c->required_mask & (1U << i)) && p->fresh_heartbeats < 2) ready = false;
        if (p->fresh_heartbeats && valid(p->presence_flags)) {
            present |= (p->presence_flags & CARE_V3_PRESENT) != 0;
            peer_activity |= (p->presence_flags & CARE_V3_ACTIVITY) != 0;
        }
    }
    const bool blocked = new_alarm || unacknowledged(n);
    const bool pressed = c->ack >= 0 && !h->gpio_read(h->ctx, c->ack);
    bool confirm = false;
    if (g->activity && now - g->activity_ms >= CARE_V3_ACTIVITY_MS) g->activity = false;
    if (g->armed && now - g->release_ms > 10000U) g->armed = false;
    if (!ready) {
        revoke_departure(n);
    } else if (blocked) {
        g->eligible = g->armed = g->exit_open = g->exit_closed = false;
    } else if (c->entryway) confirm = exit_sequence(g, n->presence_flags, now);
    if (pressed && !g->pressed) {
        g->activity = true;
        g->activity_ms = g->press_ms = now;
        g->away = false;
        confirm = g->armed;
        g->eligible = !blocked && ready && !g->armed;
        g->armed = false;
        n->away_received = false;
        n->presence_flags |= CARE_V3_ACTIVITY;
        acknowledge(n, h);
    } else if (!pressed && g->pressed && g->eligible && now - g->press_ms >= 3000U) {
        g->armed = true;
        g->release_ms = now;
    }
    g->pressed = pressed;
    if (!ready || present || peer_activity) g->away = false;
    const bool accept = ready && !present && !peer_activity && !blocked && (confirm || n->away_received);
    if (accept) {
        g->away = true;
        g->activity = false;
    }
    n->away_received = false;
    n->presence_flags &= (uint8_t)~CARE_V3_ACTIVITY;
    if (g->activity) n->presence_flags |= CARE_V3_ACTIVITY;
    /* Vacancy alone supplies no evidence of a whole-home departure. */
    g->state = !ready ? CARE_V3_LINK_STALE_FAILSAFE : g->away ? CARE_V3_AWAY_CONFIRMED :
        (present || peer_activity || g->activity) ? CARE_V3_OCCUPIED : CARE_V3_LINK_STALE_FAILSAFE;
    return accept && confirm;
}

static void drive(care_v3_node_t *n, const care_v3_hal_t *h, uint32_t now) {
    const care_v3_config_t *c = &n->config;
    const bool alarm = unacknowledged(n);
    if (alarm && !n->alarm) n->alarm_ms = now;
    n->alarm = alarm;
    if (c->buzzer >= 0) {
        const bool on = alarm && (now - n->alarm_ms) % 200U < 120U;
        if (c->passive_buzzer) h->pwm_write(h->ctx, c->buzzer, on ? 500 : 0);
        else h->gpio_write(h->ctx, c->buzzer, on);
    }
    if (c->light >= 0) h->pwm_write(h->ctx, c->light,
        n->ups.peripherals_shed ? n->ups.duty_permille : (alarm ? 600 : 0));
    if (c->vibration >= 0) h->gpio_write(h->ctx, c->vibration, alarm);
    if (c->led_red >= 0) h->gpio_write(h->ctx, c->led_red, alarm);
    if (c->led_green >= 0) h->gpio_write(h->ctx, c->led_green, !alarm);
}

void care_v3_node_tick(care_v3_node_t *n, const care_v3_hal_t *h, uint32_t now) {
    if (!n || !h) return;
    const uint8_t previous_flags = n->presence_flags;
    uint32_t events = sense(n, h, now);
    const bool away = govern(n, h, now, (events & ~n->active_events) != 0);
    for (unsigned i = 0; i < CARE_V3_CT; ++i) {
        care_ct_appliance_t *ct = &n->ct[i];
        ct->alert = ct->persistent_load_risk && (n->governor.state == CARE_V3_AWAY_CONFIRMED ||
                                                n->governor.state == CARE_V3_LINK_STALE_FAILSAFE);
        if (ct->alert) events |= CARE_V3_CT_ALERT(i);
    }
    const uint32_t raised = events & ~n->active_events;
    n->active_events = events;
    if (raised) {
        n->pending_events |= raised;
        ++n->event_id;
        n->dirty = true;
    }
    drive(n, h, now);
    if (!n->link.started || now - n->link.heartbeat_ms >= CARE_V3_HEARTBEAT_MS) {
        n->link.started = true;
        n->link.heartbeat_ms = now;
        send_frame(n, h, CARE_V3_HEARTBEAT, 0, 0, 0);
    } else if (n->dirty || previous_flags != n->presence_flags) {
        send_frame(n, h, CARE_V3_EVENT, 0, 0, 0);
    }
    if (away) send_frame(n, h, CARE_V3_AWAY_CMD, 0, 0, 0);
    n->dirty = false;
}
