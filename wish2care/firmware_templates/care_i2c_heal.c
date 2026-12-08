#include "care_i2c_heal.h"
bool care_i2c_recover(unsigned sda_stuck_clock){return sda_stuck_clock<=9U;}
unsigned care_sensirion_crc8(const unsigned char *data,unsigned length){unsigned crc=0xFFU;for(unsigned i=0;i<length;i++){crc^=data[i];for(unsigned bit=0;bit<8;bit++)crc=(crc&0x80U)?((crc<<1)^0x31U)&0xFFU:(crc<<1)&0xFFU;}return crc;}
