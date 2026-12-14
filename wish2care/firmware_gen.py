"""Generate an offline-first ESP-IDF skeleton from a synthesized board."""
from __future__ import annotations

from pathlib import Path
import json
import re
from typing import Any

from .synthesizer import SynthesisError, SynthesizedDesign, synthesize_wish
from .families.care_mesh_pro import build_care_mesh_pro
from .ir import FamilyDesignIR, validate_ir
from .z3_architect import solve_family_architecture, gpio_to_symbol_pin


class FirmwareGenerationError(ValueError):
    """Raised when firmware cannot be generated from the board contract."""


def _macro(name: str) -> str:
    value = re.sub(r"[^A-Za-z0-9]+", "_", name.upper()).strip("_")
    return f"PIN_{value}"


def _header(design: SynthesizedDesign) -> str:
    lines = [
        "#pragma once",
        "",
        "/* Generated from Wish2Care BoardBuildSpec. Do not hand-edit pin values. */",
        f'#define WISH2CARE_HARDWARE_VERSION "{design.board_spec.hardware_version}"',
        f"#define WISH2CARE_BOARD_WIDTH_MM {design.board_spec.board_width_mm:g}",
        f"#define WISH2CARE_BOARD_HEIGHT_MM {design.board_spec.board_height_mm:g}",
        "#define WISH2CARE_HAS_CAMERA 0",
        "#define PIN_ACTIVE_LOW_SENSORS 1",
    ]
    for item in design.pins:
        lines.append(f"#define {_macro(item.name)} {item.gpio}")
    lines.extend(("", "#define WISH2CARE_PIN_COUNT %d" % len(design.pins), ""))
    return "\n".join(lines)


def _rule_header() -> str:
    return """#pragma once

#include <stdbool.h>
#include <stdint.h>

typedef enum {
    CARE_ALERT_NONE = 0,
    CARE_ALERT_NOTICE = 1,
    CARE_ALERT_WARNING = 2,
    CARE_ALERT_EMERGENCY = 3,
} care_alert_level_t;

typedef struct {
    bool presence;
    bool water_leak;
    bool door_open;
    bool panic_pressed;
    bool quiet_hours;
    uint32_t last_activity_ms;
    uint32_t now_ms;
} care_inputs_t;

typedef struct {
    bool night_light;
    bool buzzer;
    bool status_led;
    care_alert_level_t alert;
} care_outputs_t;

typedef struct {
    bool water_latched;
    uint32_t water_since_ms;
} care_rule_engine_t;

void care_rule_engine_init(care_rule_engine_t *engine);
void care_rule_engine_step(care_rule_engine_t *engine, const care_inputs_t *inputs, care_outputs_t *outputs);
"""


def _rule_source() -> str:
    return """#include \"care_rule_engine.h\"

#include <stddef.h>

static const uint32_t k_water_debounce_ms = 250U;
static const uint32_t k_inactivity_notice_ms = 2U * 60U * 60U * 1000U;

void care_rule_engine_init(care_rule_engine_t *engine) {
    if (engine == NULL) {
        return;
    }
    engine->water_latched = false;
    engine->water_since_ms = 0U;
}

void care_rule_engine_step(care_rule_engine_t *engine, const care_inputs_t *inputs, care_outputs_t *outputs) {
    if (engine == NULL || inputs == NULL || outputs == NULL) {
        return;
    }
    outputs->night_light = false;
    outputs->buzzer = false;
    outputs->status_led = false;
    outputs->alert = CARE_ALERT_NONE;

    if (inputs->panic_pressed) {
        outputs->buzzer = true;
        outputs->status_led = true;
        outputs->alert = CARE_ALERT_EMERGENCY;
        return;
    }

    if (inputs->water_leak) {
        if (engine->water_since_ms == 0U) {
            engine->water_since_ms = inputs->now_ms;
        }
        if ((inputs->now_ms - engine->water_since_ms) >= k_water_debounce_ms) {
            engine->water_latched = true;
        }
    } else {
        engine->water_since_ms = 0U;
    }
    if (engine->water_latched) {
        outputs->buzzer = true;
        outputs->status_led = true;
        outputs->alert = CARE_ALERT_WARNING;
    }

    if (inputs->quiet_hours && inputs->presence) {
        outputs->night_light = true;
        if (outputs->alert < CARE_ALERT_NOTICE) {
            outputs->alert = CARE_ALERT_NOTICE;
        }
    }
    if (inputs->now_ms - inputs->last_activity_ms >= k_inactivity_notice_ms && outputs->alert < CARE_ALERT_NOTICE) {
        outputs->status_led = true;
        outputs->alert = CARE_ALERT_NOTICE;
    }
}
"""


def _main_source(design: SynthesizedDesign) -> str:
    macros = design.pin_map
    output_lines = []
    if "BUZZER_DRV" in macros:
        output_lines.append("    gpio_set_level(PIN_BUZZER_DRV, outputs->buzzer ? 1 : 0);")
    if "NIGHT_LIGHT_DRV" in macros:
        output_lines.append("    gpio_set_level(PIN_NIGHT_LIGHT_DRV, outputs->night_light ? 1 : 0);")
    if "STATUS_LED_DRV" in macros:
        output_lines.append("    gpio_set_level(PIN_STATUS_LED_DRV, outputs->status_led ? 1 : 0);")
    input_lines = []
    if "WATER_LEAK_IN" in macros:
        input_lines.append("        .water_leak = gpio_get_level(PIN_WATER_LEAK_IN) == 0,")
    if "DOOR_CONTACT_IN" in macros:
        input_lines.append("        .door_open = gpio_get_level(PIN_DOOR_CONTACT_IN) == 0,")
    if "PANIC_BUTTON_IN" in macros:
        input_lines.append("        .panic_pressed = gpio_get_level(PIN_PANIC_BUTTON_IN) == 0,")
    configure_lines = []
    for item in design.pins:
        macro = _macro(item.name)
        # Peripheral drivers may reconfigure the bus pins when implemented.
        driver = item.direction == "output"
        mode = "GPIO_MODE_OUTPUT" if driver else "GPIO_MODE_INPUT"
        if driver:
            configure_lines.append(f"    ESP_ERROR_CHECK(gpio_set_level({macro}, 0));")
        configure_lines.extend([
            "    {",
            f"        const gpio_config_t config = {{ .pin_bit_mask = (1ULL << {macro}),",
            f"            .mode = {mode}, .pull_up_en = GPIO_PULLUP_DISABLE,",
            "            .pull_down_en = GPIO_PULLDOWN_DISABLE, .intr_type = GPIO_INTR_DISABLE };",
            "        ESP_ERROR_CHECK(gpio_config(&config));",
            "    }",
        ])
    return """#include <stdbool.h>
#include <stdint.h>

#include \"driver/gpio.h\"
#include \"esp_err.h\"
#include \"freertos/FreeRTOS.h\"
#include \"freertos/task.h\"

#include \"board_pins.h\"
#include \"care_rule_engine.h\"

static void configure_pins(void) {
%s
}

static void apply_outputs(const care_outputs_t *outputs) {
%s
}

static void care_task(void *context) {
    care_rule_engine_t engine;
    care_rule_engine_init(&engine);
    for (;;) {
        const uint32_t now_ms = (uint32_t)(xTaskGetTickCount() * portTICK_PERIOD_MS);
        care_inputs_t inputs = {
%s
            .presence = false,
            .quiet_hours = false,
            .last_activity_ms = now_ms,
            .now_ms = now_ms,
        };
        care_outputs_t outputs;
        care_rule_engine_step(&engine, &inputs, &outputs);
        apply_outputs(&outputs);
        vTaskDelay(pdMS_TO_TICKS(100));
    }
}

void app_main(void) {
    configure_pins();
    xTaskCreate(care_task, \"care_task\", 4096, NULL, 5, NULL);
}
""" % ("\n".join(configure_lines), "\n".join(output_lines) or "    (void)outputs;", "\n".join(input_lines))


def _top_cmake() -> str:
    return """cmake_minimum_required(VERSION 3.16)

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(care_node_mini)
"""


def _main_cmake() -> str:
    return """idf_component_register(
    SRCS \"main.c\" \"care_rule_engine.c\"
    INCLUDE_DIRS \".\" \"../include\"
    REQUIRES driver
)
"""


def generate_firmware(design: SynthesizedDesign, output: Path) -> dict[str, Any]:
    """Write a deterministic ESP-IDF project and return its manifest."""
    output = Path(output)
    files = {
        output / "include" / "board_pins.h": _header(design),
        output / "main" / "care_rule_engine.h": _rule_header(),
        output / "main" / "care_rule_engine.c": _rule_source(),
        output / "main" / "main.c": _main_source(design),
        output / "CMakeLists.txt": _top_cmake(),
        output / "main" / "CMakeLists.txt": _main_cmake(),
    }
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    manifest = {
        "schema": "wish2care.firmware/v1",
        "hardwareVersion": design.board_spec.hardware_version,
        "pinMap": design.pin_map,
        "workflows": design.plan.get("workflows", []),
        "files": [str(path.relative_to(output)).replace("\\", "/") for path in sorted(files)],
    }
    (output / "generation.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def _design_from_source(source: Any) -> SynthesizedDesign:
    if isinstance(source, SynthesizedDesign):
        return source
    if isinstance(source, Path) and source.name.lower() == "synthesis.json":
        plan_path = source.parent / "plan.json"
        if not plan_path.is_file():
            raise FirmwareGenerationError(f"synthesis artifact has no sibling plan.json: {source}")
        try:
            plan = json.loads(plan_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise FirmwareGenerationError(f"cannot read synthesis plan: {plan_path}") from exc
        return synthesize_wish(plan)
    try:
        return synthesize_wish(source)
    except SynthesisError as exc:
        raise FirmwareGenerationError(str(exc)) from exc


def generate_from_source(source: Any, output: Path) -> dict[str, Any]:
    return generate_firmware(_design_from_source(source), output)


def generate_family(family: FamilyDesignIR | None = None, output: Path = Path("firmware/care_mesh_pro")) -> dict[str, Any]:
    """Generate one shared C99 runtime and three board-only entry points.

    The generated tree is intentionally boring.  Every business module lives
    exactly once in ``common`` and each board owns only its pin header and
    ``main.cpp``.  This makes source audits and PlatformIO dependency traces
    deterministic and prevents the historical four-way mirror from returning.
    """
    family = family or build_care_mesh_pro()
    # An invalid or mismatched IR must never partially overwrite a build tree.
    errors = validate_ir(family)
    pin_maps = solve_family_architecture()
    if {b.name for b in family.boards} != set(pin_maps):
        errors.append("the generated family requires all three known boards")
    for board in family.boards:
        solution = pin_maps.get(board.name, {})
        mcus = [c.ref for c in board.components if c.catalog_id == "mcu_esp32_wroom_32u"]
        if solution.get("status") != "sat" or len(mcus) != 1:
            errors.append(f"{board.name}: no unique validated controller")
            continue
        nets = {pin: net.name for net in board.nets for pin in net.pins}
        for role, gpio in solution["assignments"].items():
            if nets.get(f"{mcus[0]}.{gpio_to_symbol_pin(gpio)}") != role:
                errors.append(f"{board.name}: PCB GPIO{gpio} does not carry {role}")
    if errors:
        raise FirmwareGenerationError("; ".join(errors))
    output = Path(output)
    if (output / "src").exists():
        raise FirmwareGenerationError("legacy src directory present; inspect before migrating")
    output.mkdir(parents=True, exist_ok=True)
    common = output / "common"
    common.mkdir(parents=True, exist_ok=True)
    template_root = Path(__file__).parent / "firmware_templates"
    common_sources = [template_root / "common" / name for name in ("care_hal.h", "hal_esp32.c")]
    common_sources += sorted(template_root.glob("care_*.c"))
    common_sources += sorted(template_root.glob("care_*.h"))
    for source in common_sources:
        (common / source.name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    boards: list[dict[str, Any]] = []
    envs: list[str] = []
    runtime_sources = [path.name for path in sorted(template_root.glob("care_*.c"))] + ["hal_esp32.c"]
    for board in family.boards:
        env_name = board.name.lower().replace("-", "_")
        board_dir = output / env_name
        src_dir = board_dir / "src"
        src_dir.mkdir(parents=True, exist_ok=True)
        assignments = pin_maps[board.name].get("assignments", {})
        pin_lines = ["#pragma once", f"/* PCB pin contract for {board.name}; validated by solve_family_architecture(). */"]
        pin_lines.extend(f"#define PIN_{role.upper()} {gpio}" for role, gpio in assignments.items())
        (src_dir / "board_pins.h").write_text("\n".join(pin_lines) + "\n", encoding="utf-8")
        role = "gateway" if "Core" in board.name else "wet sentinel" if "Sentinel" in board.name else "pager"
        if role == "gateway":
            includes = "#include \"care_ct_appliance.h\"\n#include \"care_eolr_safety.h\"\n#include \"care_mesh_link.h\"\n#include \"care_ups_blackout.h\""
            state = "static care_ct_tracker_t g_ct;\nstatic care_eolr_engine_t g_eolr1;\nstatic care_eolr_engine_t g_eolr2;\nstatic care_mesh_frame_t g_frame;"
            setup = "care_ct_tracker_init(&g_ct); care_eolr_engine_init(&g_eolr1); care_eolr_engine_init(&g_eolr2);"
            body = """float samples[CARE_CT_SAMPLES];
    bool high_range = false;
    const bool valid = care_ct_capture(PIN_CT_LO_ADC, PIN_CT_HI_ADC, samples, &high_range);
    care_ct_result_t ct = {};
    if (valid) {
        ct = care_ct_tracker_step(&g_ct, samples, CARE_CT_SAMPLES, !hal_gpio_read(PIN_LOCAL_ACK_BTN), true);
        g_ct.high_range = high_range;
    }
    care_eolr_state_t eolr1 = care_eolr_engine_step(&g_eolr1, (float)hal_adc1_read_mv(PIN_EOLR1_ADC) / 1000.0f);
    care_eolr_state_t eolr2 = care_eolr_engine_step(&g_eolr2, (float)hal_adc1_read_mv(PIN_EOLR2_ADC) / 1000.0f);
    /* VBUS_SENSE_ADC is the 10k leg of the 15k/10k divider. The Hub has no ALS. */
    const uint32_t vbus_mv = 5U * hal_adc1_read_mv(PIN_VBUS_SENSE_ADC) / 2U;
    const care_ups_state_t ups = care_ups_blackout_with_ambient(vbus_mv >= 4350U, false, -1.0f);
    const bool alarm = ct.unattended_alert || eolr1 == CARE_EOLR_PANIC || eolr2 == CARE_EOLR_PANIC;
    hal_pwm_set_tone_hz(0U, alarm ? 2700U : 2200U);
    hal_pwm_set_duty_permille(0U, alarm ? 200U : 0U);
    hal_pwm_set_duty_permille(1U, ups.peripherals_shed ? ups.duty_permille : (alarm ? 600U : 0U));
    const uint16_t loop_events = care_eolr_events(&g_eolr1, 0U) | care_eolr_events(&g_eolr2, 1U);
    g_frame.board_id = 1U;
    g_frame.seq_id = g_carecore_hub_ticks;
    g_frame.event_mask = (alarm ? 1U : 0U) | loop_events;
    g_frame.battery_mv = (uint16_t)(2U * hal_adc1_read_mv(PIN_BAT_ADC));
    g_frame.appliance_w = (uint16_t)ct.watts;
    if (g_frame.event_mask && care_mesh_encode(&g_frame)) {
        hal_nvs_append_event(alarm ? "core-alarm" : "loop-fault");
        hal_mesh_broadcast((const uint8_t *)&g_frame, (uint8_t)sizeof(g_frame));
        hal_rs485_send((const uint8_t *)&g_frame, (uint8_t)sizeof(g_frame));
    }"""
        elif role == "wet sentinel":
            includes = "#include \"care_bathroom_syncope.h\"\n#include \"care_i2c_heal.h\"\n#include \"care_mesh_link.h\""
            state = "static bool g_i2c_recovered;\nstatic care_mesh_frame_t g_frame;"
            setup = "g_i2c_recovered = false;"
            body = """unsigned char tx[2] = {0x2CU, 0x06U}; unsigned char rx[6] = {0};
    const bool sensor_ok = hal_i2c_xfer(0x44U, tx, 2U, rx, 6U);
    if (!sensor_ok) g_i2c_recovered = care_i2c_recover_report(true).reinitialized;
    care_sensor_reading_t environment = care_env_decode(CARE_SENSOR_SHT30, rx, sensor_ok ? 6U : 0U);
    const bool occupied = hal_gpio_read(PIN_MMWAVE_OUT); const bool water = hal_adc1_read_mv(PIN_WATER_ADC) > 1000U;
    care_bathroom_output_t bathroom;
    care_bathroom_step((care_bathroom_input_t){occupied, hal_gpio_read(PIN_DOOR_CONTACT), water, environment.valid ? environment.temperature_c : 0.0f, environment.valid ? environment.humidity_pct : 0.0f, hal_time_ms()}, &bathroom);
    hal_gpio_write(PIN_MMWAVE_PWR_GATE, bathroom.mmwave_power_gate);
    const bool alarm = bathroom.syncope_alarm || (water && !bathroom.shower_suppressed);
    g_frame.board_id = 2U; g_frame.seq_id = g_caresentinel_wet_ticks; g_frame.event_mask = alarm ? 2U : 0U;
    g_frame.dewpoint_centi_c = environment.valid
        ? (int16_t)(care_bathroom_dewpoint_c(environment.temperature_c, environment.humidity_pct) * 100.0f) : 0;
    g_frame.battery_mv = (uint16_t)(2U * hal_adc1_read_mv(PIN_BAT_ADC));
    if (alarm && care_mesh_encode(&g_frame)) { hal_nvs_append_event("wet-alarm"); hal_mesh_broadcast((const uint8_t *)&g_frame, (uint8_t)sizeof(g_frame)); }"""
        else:
            includes = "#include \"care_elder_ux.h\"\n#include \"care_mesh_link.h\""
            state = "static care_mesh_frame_t g_frame;"
            setup = "g_frame.magic = 0xC7U; g_frame.board_id = 3U;"
            body = """const bool acknowledged = !hal_gpio_read(PIN_ACK_BTN); const uint16_t tone = care_elder_tone_hz(hal_time_ms());
    g_frame.battery_mv = (uint16_t)(2U * hal_adc1_read_mv(PIN_BAT_ADC));
    hal_pwm_set_tone_hz(0U, tone); hal_pwm_set_duty_permille(0U, acknowledged ? 0U : care_elder_breath_duty(hal_time_ms()));
    hal_pwm_set_duty_permille(2U, acknowledged ? 0U : 700U); hal_gpio_write(PIN_LED_R, !acknowledged); hal_gpio_write(PIN_LED_G, acknowledged);
    hal_gpio_write(PIN_LED_A, !acknowledged); hal_gpio_write(PIN_LED_W, acknowledged); g_frame.seq_id = g_carepager_mate_ticks; g_frame.event_mask = acknowledged ? 4U : 0U;
    if (acknowledged && care_mesh_encode(&g_frame)) { hal_mesh_broadcast((const uint8_t *)&g_frame, (uint8_t)sizeof(g_frame)); hal_rs485_send((const uint8_t *)&g_frame, (uint8_t)sizeof(g_frame)); }"""
        main = f'''#include <stdint.h>\n#include <stdbool.h>\nextern "C" {{\n#include "care_hal.h"\n#include "care_bist.h"\n#include "care_env_drivers.h"\n{includes}\n}}\n#include "board_pins.h"\n{state}\nstatic uint32_t g_{env_name}_ticks;\nvoid setup(void) {{ g_{env_name}_ticks = 0U; {setup} }}\nvoid loop(void) {{ g_{env_name}_ticks++; {body} /* {role} */ }}\n'''
        (src_dir / "main.cpp").write_text(main, encoding="utf-8")
        (board_dir / "board.json").write_text(json.dumps({"board": board.name, "width_mm": board.width_mm, "height_mm": board.height_mm, "components": [item.__dict__ for item in board.components]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        boards.append({"name": board.name, "path": str(board_dir.relative_to(output)).replace("\\", "/"), "source": f"{env_name}/src/main.cpp", "entry_source": f"{env_name}/src/main.cpp", "hal": "hal_esp32.c", "hal_source": "common/hal_esp32.c", "pin_map": assignments, "flash_bytes": 0, "ram_bytes": 0})
        filters = " ".join(f"+<common/{name}>" for name in runtime_sources)
        filters += f" +<{env_name}/src/main.cpp>"
        envs.append(f"[env:{env_name}]\nplatform = espressif32\nboard = esp32dev\nframework = arduino\nbuild_flags = -Icommon -I{env_name}/src\nbuild_src_filter = {filters}")
    ini = "[platformio]\nsrc_dir = .\ndefault_envs = " + ", ".join(item["name"].lower().replace("-", "_") for item in boards) + "\n\n" + "\n\n".join(envs) + "\n"
    (output / "platformio.ini").write_text(ini, encoding="utf-8")
    root_manifest = {"schema": "wish2care.family-firmware/v4", "family": family.name, "boards": boards, "shared_source": "common", "ir": family.to_dict()}
    (output / "generation.json").write_text(json.dumps(root_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return root_manifest

