#pragma once
#include <stdint.h>
#include <stdbool.h>
typedef struct { uint8_t magic; uint8_t board_id; uint32_t seq_id; uint16_t event_mask; uint16_t battery_mv; int16_t dewpoint_centi_c; uint16_t appliance_w; uint16_t crc16; } care_mesh_frame_t;
uint16_t care_crc16_ccitt(const uint8_t *data, unsigned length);
bool care_mesh_encode(care_mesh_frame_t *frame);
bool care_mesh_accept(const care_mesh_frame_t *frame, uint32_t *last_seq);
