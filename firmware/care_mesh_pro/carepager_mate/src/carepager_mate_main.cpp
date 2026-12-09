#include <stdint.h>
extern "C" {
#include "care_hal.h"
#include "care_bist.h"
#include "care_env_drivers.h"
#include "care_elder_ux.h"
#include "care_mesh_link.h"
}
#include "board_pins.h"
static care_mesh_frame_t g_frame;
static volatile uint32_t g_carepager_mate_ticks;
void setup(void) { g_carepager_mate_ticks = 0U; g_frame.magic = 0xC7U; g_frame.board_id = 3U; }
void loop(void) { g_carepager_mate_ticks++; hal_pwm_set_duty_permille(0U, (uint16_t)(g_carepager_mate_ticks % 1000U)); const bool acknowledged = hal_gpio_read(PIN_ACK_BTN); const uint16_t tone = care_elder_tone_hz(g_carepager_mate_ticks); const uint16_t breath = care_elder_breath_duty(g_carepager_mate_ticks); hal_pwm_set_tone_hz(0U, tone); hal_pwm_set_duty_permille(0U, acknowledged ? 0U : breath); hal_pwm_set_duty_permille(2U, acknowledged ? 0U : 700U); hal_gpio_write(PIN_LED_R, !acknowledged); hal_gpio_write(PIN_LED_G, acknowledged); hal_gpio_write(PIN_LED_A, !acknowledged); hal_gpio_write(PIN_LED_W, acknowledged); g_frame.seq_id = g_carepager_mate_ticks; g_frame.event_mask = acknowledged ? 4U : 0U; const bool frame_ready = care_mesh_encode(&g_frame); if (acknowledged && frame_ready) { hal_mesh_broadcast((const uint8_t *)&g_frame, (uint8_t)sizeof(g_frame)); hal_rs485_send((const uint8_t *)&g_frame, (uint8_t)sizeof(g_frame)); } /* pager */ }
