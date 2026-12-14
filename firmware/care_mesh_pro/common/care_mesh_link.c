#include "care_mesh_link.h"
#include <stddef.h>
#include <string.h>

/* Device ABI, also required of the host simulator. Keep the original frame
 * and CRC coverage; a packed or big-endian host must not claim compatibility. */
#if defined(__BYTE_ORDER__) && __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error "The native CareMesh transport is little endian"
#endif
typedef char care_frame_abi_matches[
    (sizeof(care_mesh_frame_t) == 20 && offsetof(care_mesh_frame_t, seq_id) == 4 &&
     offsetof(care_mesh_frame_t, event_mask) == 8 && offsetof(care_mesh_frame_t, crc16) == 16)
        ? 1 : -1];

uint16_t care_crc16_ccitt(const uint8_t *data, unsigned length) {
    uint16_t crc = 0xFFFFU;
    for (unsigned i = 0; i < length; ++i) {
        crc ^= (uint16_t)data[i] << 8U;
        for (unsigned bit = 0; bit < 8; ++bit)
            crc = (crc & 0x8000U) ? (uint16_t)((crc << 1U) ^ 0x1021U) : (uint16_t)(crc << 1U);
    }
    return crc;
}

bool care_mesh_encode(care_mesh_frame_t *frame) {
    if (!frame) return false;
    frame->magic = 0xC7U;
    /* Broadcasting sizeof(frame) also sends C padding. Zero both holes to
     * make the wire deterministic and never leak stack bytes. */
    uint8_t *bytes = (uint8_t *)frame;
    memset(bytes + 2U, 0, 2U);
    memset(bytes + 18U, 0, 2U);
    frame->crc16 = care_crc16_ccitt(bytes, offsetof(care_mesh_frame_t, crc16));
    return true;
}

bool care_mesh_accept(const care_mesh_frame_t *frame, uint32_t *last_seq) {
    if (!frame || !last_seq || frame->magic != 0xC7U || frame->seq_id <= *last_seq)
        return false;
    if (care_crc16_ccitt((const uint8_t *)frame, offsetof(care_mesh_frame_t, crc16)) != frame->crc16)
        return false;
    *last_seq = frame->seq_id;
    return true;
}
