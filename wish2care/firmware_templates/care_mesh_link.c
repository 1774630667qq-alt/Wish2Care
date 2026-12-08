#include "care_mesh_link.h"
#include <stddef.h>
uint16_t care_crc16_ccitt(const uint8_t *data,unsigned length){uint16_t crc=0xFFFFU;for(unsigned i=0;i<length;i++){crc^=(uint16_t)data[i]<<8;for(unsigned bit=0;bit<8;bit++)crc=(crc&0x8000U)?(uint16_t)((crc<<1)^0x1021U):(uint16_t)(crc<<1);}return crc;}
bool care_mesh_encode(care_mesh_frame_t *frame){if(!frame)return false;frame->magic=0xC7U;frame->crc16=0;frame->crc16=care_crc16_ccitt((const uint8_t*)frame,sizeof(*frame)-sizeof(frame->crc16));return true;}
bool care_mesh_accept(const care_mesh_frame_t *frame,uint32_t *last_seq){if(!frame||!last_seq||frame->magic!=0xC7U||frame->seq_id<=*last_seq)return false;return care_crc16_ccitt((const uint8_t*)frame,sizeof(*frame)-sizeof(frame->crc16))==frame->crc16?(*last_seq=frame->seq_id,true):false;}
