#ifndef CARE_V3_H
#define CARE_V3_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define CARE_V3_NODES 6
#define CARE_V3_LOOPS 6
#define CARE_V3_CT 3
#define CARE_V3_BIT(id) (1U << ((id) - 1U))
#define CARE_V3_HEARTBEAT_MS 10000U
#define CARE_V3_LEASE_MS 30000U
#define CARE_V3_ACTIVITY_MS 60000U
#define CARE_V3_CT_SAMPLES 16
#define CARE_V3_CT_STEP_US 1250U
#define CARE_V3_SHORT_MV 300U
#define CARE_V3_PANIC_MV 965U
#define CARE_V3_ARMED_MV 1800U
#define CARE_V3_SHORT_HOLD_MV 380U
#define CARE_V3_PANIC_HOLD_MV 1020U
#define CARE_V3_ARMED_HOLD_MV 1860U
#define CARE_V3_VBUS_MV 1740U
#define CARE_V3_WIRE_SIZE 38U
#define CARE_V3_MAGIC 0xC7U
#define CARE_V3_PROTOCOL_VERSION 3U

/* The HAL sees physical GPIO numbers from board_pins.h. ACK is active low.
 * ct_window samples one complete 50 Hz cycle at CARE_V3_CT_STEP_US intervals,
 * returning false on missed deadlines. Leave it NULL for care_v3_ct_sample.
 * PWM timers are fixed by the board.
 * broadcast copies the packet to all enabled transports before returning.
 * Callbacks for configured modules must be non-NULL, including broadcast
 * whenever peer_mask is nonzero. Unused callbacks may be NULL. */
typedef struct {
    void *ctx;
    bool (*gpio_read)(void *, int);
    uint16_t (*adc_mv)(void *, int);
    void (*gpio_write)(void *, int, bool);
    void (*pwm_write)(void *, int, uint16_t duty_permille);
    bool (*environment)(void *, int sda, int scl, float *temperature_c, float *humidity_pct);
    bool (*ct_window)(void *, int pin, uint16_t mv[CARE_V3_CT_SAMPLES]);
    void (*broadcast)(void *, const uint8_t *, size_t);
} care_v3_hal_t;

/* Use care_v3_config_default first. Pin -1 means absent. IDs are 1..6.
 * peer_mask excludes self. required_mask is the subset whose observations
 * must be live. Increment boot_generation in persistent storage on each boot. */
typedef struct {
    uint8_t node_id, peer_mask, required_mask;
    uint32_t boot_generation, warmup_ms;
    int ack, door, radar, radar_gate, water, sda, scl, vbus, battery, battery_gate;
    int buzzer, light, vibration, led_red, led_green;
    int eolr[CARE_V3_LOOPS], ct_lo[CARE_V3_CT], ct_hi[CARE_V3_CT];
    bool passive_buzzer, entryway;
    bool ct_unbuffered_vref; /* DualRangeCT: 15k/10k VREF loaded by 22k + 3k3 */
} care_v3_config_t;

typedef enum {
    CARE_V3_HEARTBEAT = 1, CARE_V3_EVENT, CARE_V3_ACK, CARE_V3_AWAY_CMD
} care_v3_frame_kind_t;
enum {
    CARE_V3_DOOR_OPEN = 1, CARE_V3_PRESENT = 2, CARE_V3_VALID = 4,
    CARE_V3_WARMING = 8, CARE_V3_ACTIVITY = 16
};
/* Never transmit the native structure. All integers on the wire are LE,
 * with CRC-16/CCITT-FALSE over every byte except the final two. */
typedef struct {
    uint8_t magic, protocol_version, node_id, frame_kind;
    uint32_t boot_generation, seq_id;
    uint8_t presence_flags, ack_target;
    uint16_t battery_mv;
    int16_t dewpoint_centi_c;
    uint16_t appliance_w;
    uint32_t event_mask, event_id, ack_generation, ack_event_id;
    uint16_t crc16;
} care_v3_frame_t;

typedef enum {
    CARE_V3_LINK_STALE_FAILSAFE, CARE_V3_OCCUPIED, CARE_V3_AWAY_CONFIRMED
} care_v3_occupancy_t;

typedef struct {
    uint32_t boot_generation, seq_id, heartbeat_ms, event_mask, event_id;
    uint8_t fresh_heartbeats, presence_flags;
} care_v3_peer_t;

typedef struct {
    care_v3_peer_t peers[CARE_V3_NODES]; /* indexed by node_id - 1 */
    uint32_t seq_id, heartbeat_ms;
    bool started;
} care_mesh_link_t;

typedef struct {
    care_v3_occupancy_t state;
    uint32_t activity_ms, press_ms, release_ms, exit_ms;
    bool activity, away, pressed, eligible, armed, exit_open, exit_closed;
} care_occupancy_governor_t;

typedef struct {
    uint32_t still_ms, powered_ms;
    float dewpoint_c;
    bool tracking, has_dewpoint, powered, shower_suppressed, syncope_alarm;
} care_bathroom_syncope_t;

typedef struct {
    float watts, peak_factor, rms_mv;
    uint8_t risk_windows;
    bool high_range, valid, persistent_load_risk, alert;
    /* Keep the clipped LO cycle for phase-aligned VREF correction of HI. */
    uint16_t lo[CARE_V3_CT_SAMPLES], hi[CARE_V3_CT_SAMPLES];
    uint32_t next_us;
    uint8_t sample_count;
    bool sampling, waiting, pending_high, fault;
} care_ct_appliance_t;

typedef enum {
    CARE_V3_ARMED, CARE_V3_PANIC, CARE_V3_SHORT, CARE_V3_OPEN
} care_v3_loop_state_t;
typedef struct {
    care_v3_loop_state_t state, pending;
    uint8_t stable_frames;
    bool confirmed;
} care_eolr_safety_t;

typedef struct {
    bool peripherals_shed;
    uint16_t duty_permille;
} care_ups_blackout_t;

/* For each loop, the three bits represent panic, short and open. */
#define CARE_V3_LOOP_EVENT(i, state) (1UL << (3U * (i) + (state) - 1U))
#define CARE_V3_CT_ALERT(i) (1UL << (18U + (i)))
#define CARE_V3_CT_FAULT(i) (1UL << (21U + (i)))
#define CARE_V3_WATER (1UL << 24U)
#define CARE_V3_SYNCOPE (1UL << 25U)

typedef struct {
    care_v3_config_t config;
    care_mesh_link_t link;
    care_occupancy_governor_t governor;
    care_bathroom_syncope_t bathroom;
    care_ct_appliance_t ct[CARE_V3_CT];
    care_eolr_safety_t loops[CARE_V3_LOOPS];
    care_ups_blackout_t ups;
    uint16_t battery_mv, appliance_w;
    int16_t dewpoint_centi_c;
    uint8_t presence_flags;
    uint32_t active_events, pending_events, event_id, alarm_ms;
    bool alarm, away_received, dirty;
} care_v3_node_t;

care_v3_config_t care_v3_config_default(uint8_t node_id, uint32_t boot_generation);
bool care_v3_node_init(care_v3_node_t *node, const care_v3_config_t *config);
void care_v3_encode(const care_v3_frame_t *frame, uint8_t bytes[CARE_V3_WIRE_SIZE]);
bool care_v3_decode(care_v3_frame_t *frame, const uint8_t *bytes, size_t length);
/* Drain queued packets and tick on the same task using a monotonic ms clock.
 * The tick owns sensing, occupancy, output drive and periodic/event broadcasts. */
bool care_v3_node_receive(care_v3_node_t *node, const uint8_t *bytes, size_t length, uint32_t now_ms);
void care_v3_node_tick(care_v3_node_t *node, const care_v3_hal_t *hal, uint32_t now_ms);
/* With ct_window NULL, feed each configured channel on the tick task every
 * CARE_V3_CT_STEP_US, using the same clock epoch as now_ms. Deliver queued
 * readings before ticking. A clipped LO requires a full following HI cycle.
 * Missing a slot by half a period discards the pair and raises a CT fault. */
void care_v3_ct_sample(care_v3_node_t *node, unsigned channel, uint32_t now_us,
                       uint16_t lo_mv, uint16_t hi_mv);

#ifdef __cplusplus
}
#endif
#endif
