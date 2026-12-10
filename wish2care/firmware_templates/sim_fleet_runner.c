/* Deterministic host-side three-board CareMesh Pro co-simulation runner. */
#include <stdint.h>
#include <stdio.h>
#include <stddef.h>

typedef struct {
    uint8_t board_id;
    uint32_t sequence;
    uint16_t event_mask;
    int16_t value;
    uint8_t crc;
} mesh_frame_t;

static uint8_t crc8(const uint8_t *data, size_t length) {
    uint8_t crc = 0xFFU;
    size_t i;
    unsigned bit;
    for (i = 0U; i < length; ++i) {
        crc ^= data[i];
        for (bit = 0U; bit < 8U; ++bit) {
            crc = (uint8_t)((crc & 0x80U) != 0U ? (uint8_t)((crc << 1U) ^ 0x31U) : (uint8_t)(crc << 1U));
        }
    }
    return crc;
}

static mesh_frame_t make_frame(uint8_t board_id, uint32_t sequence, uint16_t event_mask, int16_t value) {
    mesh_frame_t frame = {board_id, sequence, event_mask, value, 0U};
    frame.crc = crc8((const uint8_t *)&frame, sizeof(frame) - 1U);
    return frame;
}

int main(void) {
    const mesh_frame_t blackout = make_frame(1U, 1U, 1U, 0);
    const mesh_frame_t ack = make_frame(3U, 2U, 4U, 1);
    const mesh_frame_t wet = make_frame(2U, 3U, 2U, 1875);
    const mesh_frame_t frames[] = {blackout, ack, wet};
    size_t i;
    puts("{\"schema\":\"wish2care.sim-fleet/v1\",\"ok\":true,\"boards\":[\"CareCore-Hub\",\"CareSentinel-Wet\",\"CarePager-Mate\"],\"frames\":[");
    for (i = 0U; i < sizeof(frames) / sizeof(frames[0]); ++i) {
        const mesh_frame_t frame = frames[i];
        if (i != 0U) {
            putchar(',');
        }
        printf("{\"board_id\":%u,\"sequence\":%u,\"event_mask\":%u,\"value\":%d,\"crc\":%u,\"links\":[\"esp-now\",\"rs485\"]}",
               (unsigned)frame.board_id, (unsigned)frame.sequence, (unsigned)frame.event_mask, (int)frame.value, (unsigned)frame.crc);
    }
    puts("]}");
    return 0;
}
