#include "care_hal.h"
#include <stddef.h>
static uint16_t adc_mv[40];
static bool gpio_state[40];
uint16_t hal_adc1_read_mv(uint8_t channel){return channel<40?adc_mv[channel]:0U;}
void hal_pwm_set_tone_hz(uint8_t channel,uint16_t hz){(void)channel;(void)hz;}
void hal_pwm_set_duty_permille(uint8_t channel,uint16_t duty){(void)channel;(void)duty;}
bool hal_gpio_read(uint8_t pin){return pin<40?gpio_state[pin]:false;}
void hal_gpio_write(uint8_t pin,bool level){if(pin<40)gpio_state[pin]=level;}
bool hal_i2c_xfer(uint8_t address,const uint8_t *tx,uint8_t tx_len,uint8_t *rx,uint8_t rx_len){(void)address;(void)tx;(void)tx_len;for(uint8_t i=0;i<rx_len;i++)rx[i]=0;return true;}
bool hal_i2c_bus_recover_9clk(void){return true;}
bool hal_mesh_broadcast(const uint8_t *frame,uint8_t length){(void)frame;(void)length;return true;}
bool hal_rs485_send(const uint8_t *frame,uint8_t length){(void)frame;(void)length;return true;}
void hal_nvs_append_event(const char *event){(void)event;}
void hal_enter_deep_sleep(uint32_t seconds){(void)seconds;}
