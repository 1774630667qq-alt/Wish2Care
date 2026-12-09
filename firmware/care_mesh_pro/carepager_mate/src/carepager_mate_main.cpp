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
void loop(void) { g_carepager_mate_ticks++; hal_pwm_set_duty_permille(0U, (uint16_t)(g_carepager_mate_ticks % 1000U)); hal_pwm_set_tone_hz(0U, care_elder_tone_hz(g_carepager_mate_ticks)); hal_pwm_set_duty_permille(0U, care_elder_breath_duty(g_carepager_mate_ticks)); (void)care_mesh_encode(&g_frame); /* pager */ }
