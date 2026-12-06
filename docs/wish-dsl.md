# Wish DSL v0.1

```json
{
  "project": "care_node_mini",
  "goal": "privacy-first home care node",
  "constraints": {
    "camera": false,
    "offline_mode": true,
    "power": "usb_c_5v",
    "logic_voltage": "3.3V",
    "budget_rmb": 800
  },
  "capabilities": [
    "detect_presence",
    "night_light",
    "detect_water_leak",
    "local_alarm"
  ],
  "locked": {
    "board_outline": "60x40mm",
    "logic_voltage": "3.3V"
  }
}
```

The DSL is intentionally small. Natural-language parsing and model adapters can be added later, but all model outputs must be normalized into this shape before planning.
