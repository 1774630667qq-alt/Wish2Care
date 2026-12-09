#include <stdint.h>
extern "C" {
#include "care_hal.h"
#include "care_bist.h"
#include "care_env_drivers.h"
#include "care_bathroom_syncope.h"
#include "care_env_drivers.h"
#include "care_i2c_heal.h"
#include "care_mesh_link.h"
}
#include "board_pins.h"
static bool g_i2c_recovered;
static care_mesh_frame_t g_frame;
static volatile uint32_t g_caresentinel_wet_ticks;
void setup(void) { g_caresentinel_wet_ticks = 0U; g_i2c_recovered = false; }
void loop(void) { g_caresentinel_wet_ticks++; hal_pwm_set_duty_permille(0U, (uint16_t)(g_caresentinel_wet_ticks % 1000U)); unsigned char tx[2] = {0x2CU, 0x06U}; unsigned char rx[6] = {0}; const bool sensor_ok = hal_i2c_xfer(0x44U, tx, 2U, rx, 6U); if (!sensor_ok) g_i2c_recovered = care_i2c_recover_report(true).reinitialized; care_sensor_reading_t environment = care_env_decode(CARE_SENSOR_SHT30, rx, 6U); const bool occupied = hal_gpio_read(PIN_MMWAVE_OUT); const bool water = hal_adc1_read_mv(PIN_WATER_ADC) > 1000U; care_bathroom_output_t bathroom; care_bathroom_step((care_bathroom_input_t){occupied, hal_gpio_read(PIN_DOOR_CONTACT), water, environment.valid ? environment.temperature_c : 0.0f, environment.valid ? environment.humidity_pct : 0.0f, g_caresentinel_wet_ticks}, &bathroom); hal_gpio_write(PIN_MMWAVE_PWR_GATE, !bathroom.mmwave_power_gate); const bool alarm = bathroom.syncope_alarm || (water && bathroom.shower_suppressed == false); g_frame.board_id = 2U; g_frame.seq_id = g_caresentinel_wet_ticks; g_frame.event_mask = alarm ? 2U : 0U; g_frame.dewpoint_centi_c = (int16_t)(environment.temperature_c * 100.0f); const bool frame_ready = care_mesh_encode(&g_frame); if (alarm) { hal_nvs_append_event("wet-alarm"); if (frame_ready) hal_mesh_broadcast((const uint8_t *)&g_frame, (uint8_t)sizeof(g_frame)); } if (!occupied && !hal_gpio_read(PIN_DOOR_CONTACT)) hal_enter_deep_sleep(5U); /* wet sentinel */ }
