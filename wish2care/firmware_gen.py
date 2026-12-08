"""Generate an offline-first ESP-IDF skeleton from a synthesized board."""
from __future__ import annotations

from pathlib import Path
import json
import re
from typing import Any

from .synthesizer import SynthesisError, SynthesizedDesign, synthesize_wish
from .families.care_mesh_pro import build_care_mesh_pro
from .ir import FamilyDesignIR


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
    """Generate three reproducible PlatformIO projects and family manifests."""
    family = family or build_care_mesh_pro()
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    boards = []
    for board in family.boards:
        name = board.name.lower().replace("-", "_")
        board_dir = output / name
        board_dir.mkdir(parents=True, exist_ok=True)
        manifest = {"board": board.name, "width_mm": board.width_mm, "height_mm": board.height_mm, "components": [item.__dict__ for item in board.components], "test_points": [item.__dict__ for item in board.test_points]}
        (board_dir / "board.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        src_dir = board_dir / "src"; src_dir.mkdir(parents=True, exist_ok=True)
        (src_dir / "main.c").unlink(missing_ok=True)
        (src_dir / "main.cpp").write_text("""#include <stdint.h>\nextern \"C\" {\n#include \"care_hal.h\"\n#include \"care_bist.h\"\n#include \"care_env_drivers.h\"\n}\n\nstatic bool g_bist_ok;\n\nvoid setup(void) {\n    const care_bist_report_t report = care_bist_run(3300U, 1320U, true, true);\n    unsigned char sample[4] = {0U, 0U, 0U, 0U};\n    const care_sensor_reading_t reading = care_env_decode(CARE_SENSOR_HDC1080, sample, sizeof(sample));\n    g_bist_ok = report.rail_3v3 && report.vref && report.eolr && report.i2c && reading.valid;\n}\n\nvoid loop(void) {\n    if (!g_bist_ok) {\n        hal_gpio_write(2U, false);\n    }\n}\n""", encoding="utf-8")
        common = output / "common"; common.mkdir(parents=True, exist_ok=True)
        for source in [Path(__file__).parent / "firmware_templates" / "common" / "care_hal.h", Path(__file__).parent / "firmware_templates" / "common" / "hal_sim_host.c", *[Path(__file__).parent / "firmware_templates" / name for name in ("care_bist.h", "care_bist.c", "care_env_drivers.h", "care_env_drivers.c")]]:
            target = common / source.name
            if source.is_file(): target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
            if source.is_file() and source.suffix in {".c", ".h"}: (src_dir / source.name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
        (board_dir / "platformio.ini").write_text("[env:esp32dev]\nplatform = espressif32\nboard = esp32dev\nframework = arduino\nbuild_flags = -Isrc\n", encoding="utf-8")
        boards.append({"name": board.name, "path": str(board_dir.relative_to(output)).replace("\\", "/"), "flash_bytes": 0, "ram_bytes": 0})
    envs = []
    shared_src = output / "src"; shared_src.mkdir(parents=True, exist_ok=True)
    for stale in shared_src.glob("*_main.c"):
        stale.unlink()
    shared_names = ("hal_sim_host.c", "care_bist.c", "care_env_drivers.c")
    for shared_name in shared_names:
        source = output / "common" / shared_name
        if source.is_file(): (shared_src / shared_name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    for board in family.boards:
        env_name = board.name.lower().replace("-", "_")
        main = output / env_name / "src" / "main.c"
        main = output / env_name / "src" / "main.cpp"
        if main.is_file(): (shared_src / f"{env_name}_main.cpp").write_text(main.read_text(encoding="utf-8"), encoding="utf-8")
        envs.append(f"[env:{env_name}]\nplatform = espressif32\nboard = esp32dev\nframework = arduino\nbuild_src_filter = +<{env_name}_main.cpp> +<hal_sim_host.c> +<care_bist.c> +<care_env_drivers.c>")
    (output / "platformio.ini").write_text("[platformio]\ndefault_envs = " + ", ".join(board.name.lower().replace("-", "_") for board in family.boards) + "\n\n" + "\n\n".join(env.replace("framework = arduino", "framework = arduino\nbuild_flags = -Icommon") for env in envs) + "\n", encoding="utf-8")
    root_manifest = {"schema": "wish2care.family-firmware/v2", "family": family.name, "boards": boards, "ir": family.to_dict()}
    (output / "generation.json").write_text(json.dumps(root_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return root_manifest

