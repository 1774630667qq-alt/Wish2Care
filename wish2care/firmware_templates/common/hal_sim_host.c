#include "hal_sim_host.h"
#include <string.h>
#include <stddef.h>
static uint16_t adc_mv[40], adc_window[40][16];
static unsigned length[40];
bool sim_set_adc_window(uint8_t gpio, const uint16_t *mv, unsigned count) {
    if (gpio >= 40U || !mv || !count || count > 16U) return false;
    memcpy(adc_window[gpio], mv, count * sizeof *mv);
    sim_set_adc(gpio, mv[count - 1U]);
    length[gpio] = count;
    return true;
}
static uint32_t now_us;
static unsigned samples[40];
static uint16_t duty_permille[8];
uint32_t hal_time_us(void) { return now_us; }
uint32_t hal_time_ms(void) { return now_us / 1000U; }
void hal_wait_until_us(uint32_t deadline) {
    if ((int32_t)(deadline - now_us) > 0) now_us = deadline;
}
void sim_set_adc(uint8_t gpio, uint16_t mv) {
    if (gpio < 40U) { adc_mv[gpio] = mv; samples[gpio] = 0U; length[gpio] = 0U; }
}
unsigned sim_adc_reads(uint8_t gpio) { return gpio < 40U ? samples[gpio] : 0U; }
uint16_t sim_duty(uint8_t channel) { return channel < 8U ? duty_permille[channel] : 0U; }
static bool gpio_state[40];
uint16_t hal_adc1_read_mv(uint8_t channel) {
    if (channel >= 40U) return 0U;
    const unsigned n = samples[channel]++;
    return n < length[channel] ? adc_window[channel][n] : adc_mv[channel];
}
void hal_pwm_set_tone_hz(uint8_t channel,uint16_t hz){(void)channel;(void)hz;}
void hal_pwm_set_duty_permille(uint8_t channel, uint16_t duty) {
    if (channel < 8U) duty_permille[channel] = duty > 1000U ? 1000U : duty;
}
bool hal_gpio_read(uint8_t pin){return pin<40?gpio_state[pin]:false;}
void hal_gpio_write(uint8_t pin,bool level){if(pin<40)gpio_state[pin]=level;}
bool hal_i2c_xfer(uint8_t address,const uint8_t *tx,uint8_t tx_len,uint8_t *rx,uint8_t rx_len){(void)address;(void)tx;(void)tx_len;for(uint8_t i=0;i<rx_len;i++)rx[i]=0;return true;}
bool hal_i2c_bus_recover_9clk(void){return true;}
bool hal_mesh_broadcast(const uint8_t *frame,uint8_t length){(void)frame;(void)length;return true;}
bool hal_rs485_send(const uint8_t *frame,uint8_t length){(void)frame;(void)length;return true;}
void hal_nvs_append_event(const char *event){(void)event;}
void hal_enter_deep_sleep(uint32_t seconds){(void)seconds;}
