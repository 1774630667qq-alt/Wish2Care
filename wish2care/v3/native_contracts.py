"""External profiles attach to physical connectors independently of their supply."""
from dataclasses import replace

from .contracts import ConnectorContract, ExternalLoadContract, PowerCase, power_qualification


# These are the external profiles under evaluation. Native board records can
# establish actual wiring, but cannot prove the rating of an unplugged module.
LEGACY_RADAR = ExternalLoadContract(load_id="mmwave_presence", name="legacy 5V radar",
                                   input_voltage_v=(4.5, 5.5), startup_current_ma=200,
                                   steady_current_ma=80, requires_controlled_rail=True)


def bind_connectors(parts: dict, board: str):
    connectors, loads = {}, {}
    for ref, part in parts.items():
        if not part["catalog_id"].startswith(("conn_", "jack_", "usb_c_")):
            continue
        pins = part["pin_nets"]
        nets = set(pins.values()) - {""}
        radar = "RADAR_OUT" in nets or "RADAR_RETURN" in nets
        supply = pins["1"] if radar else next((n for n in ("3V3", "VBAT", "VBUS", "VSYS") if n in nets), None)
        ground = pins["2"] if radar else next((n for n in ("VIB_LOW", "NIGHT_LIGHT_LOW", "GND") if n in nets), None)
        signals = tuple(sorted(nets - {supply, ground, "GND"}))
        connector = ConnectorContract(ref, supply, ground, signals, "top" if part["layer"] == 1 else "bottom", board)
        connectors[ref] = connector
        if radar:
            loads[ref] = replace(LEGACY_RADAR, connector=connector, supply_net=supply, return_net=ground)
        elif ground in ("VIB_LOW", "NIGHT_LIGHT_LOW"):
            # Neither the connector C number nor its rail specifies a load rating.
            loads[ref] = ExternalLoadContract(load_id=ground, name=ground, connector=connector,
                                               supply_net=supply, return_net=ground)
    return connectors, loads


def audit_radar(board, ref, profile):
    connector = board.connectors[ref]
    pins = board.components[ref]["pin_nets"]
    switch, = [part for part in board.components.values() if part["catalog_id"] == "nmos_ao3400a"
               and part["pin_nets"]["1"] == "MMWAVE_PWR_GATE"]
    switch_pins = switch["pin_nets"]
    if not all((pins["1"], pins["2"], pins["3"], pins["4"], switch_pins["2"], switch_pins["3"])):
        raise ValueError("incomplete radar power path")
    if switch_pins["2"] != "GND" or switch_pins["3"] != "RADAR_RETURN" or pins["4"] != "GND":
        raise ValueError("unresolved radar low-side return")
    if connector.supply_net == "3V3" and not any(
            p["catalog_id"].startswith("ldo_") and p["pin_nets"].get("5") == connector.supply_net
            for p in board.components.values()):
        raise ValueError("missing regulated radar supply")
    # Rail intervals, maximum losses and peak budgets are M0 design assumptions.
    voltage, peak = {"VBAT": ((3.0, 4.2), 500), "3V3": ((3.2, 3.5), 250),
                     "VBUS": ((4.75, 5.25), 500)}[connector.supply_net]
    case = PowerCase(case_id=profile.load_id, source_rail=connector.supply_net,
                     source_voltage_v=voltage, available_peak_current_ma=peak,
                     path_drop_v=(0.0, 0.04), switch_drop_v=(0.0, 0.06),
                     load_voltage_v=profile.input_voltage_v, startup_current_ma=profile.startup_current_ma,
                     connector_ref=ref, return_net=switch_pins["3"], harness_return_net=connector.return_net,
                     supply_controlled=switch_pins["2"] == "GND" and switch_pins["3"] == connector.return_net,
                     backfeed=pins["3"] in {"VBAT", "3V3", "VBUS"},
                     backfeed_protection_present=profile.backfeed_protection_present,
                     power_loss_behavior=profile.power_loss_behavior, load_name=profile.name)
    return power_qualification(case)
