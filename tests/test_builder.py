import json
import unittest
from pathlib import Path
from wish2care.synthesizer import synthesize_wish

from eda_adapter.builder import (
    BodyBBox,
    BoardBuildSpec,
    BuilderError,
    SchematicComponentSpec,
    SchematicWireSpec,
    baseline_spec,
    build_stage_script,
    compare_locked_layout,
    incremental_spec,
    locked_delta,
    validate_schematic_geometry,
)


class BuilderTests(unittest.TestCase):
    def test_baseline_and_incremental_keep_locked_snapshot(self):
        baseline = baseline_spec()
        incremental = incremental_spec(baseline)
        self.assertEqual(compare_locked_layout(baseline, incremental), 0)
        self.assertEqual(locked_delta(baseline.locked_snapshot(), incremental.locked_snapshot()), 0)
        self.assertIn('EPCB_LayerId', build_stage_script(baseline))
        self.assertIn("getAllLayers", build_stage_script(baseline))
        self.assertNotIn('pcb_PrimitiveLine.create("VBUS",1,', build_stage_script(baseline))

    def test_body_bbox_crossing_is_rejected(self):
        component = SchematicComponentSpec('U1', 'reg_3v3', 100, 100, BodyBBox(90, 90, 110, 110))
        wire = SchematicWireSpec('3V3', ((80, 100), (120, 100)))
        self.assertEqual(validate_schematic_geometry((component,), (wire,))[0]['ref'], 'U1')
        invalid = BoardBuildSpec('Wish2Care temp', 'Board', schematic_components=(component,), schematic_wires=(wire,))
        with self.assertRaises(BuilderError):
            invalid.validate()

    def test_incremental_builder_preserves_existing_endpoints(self):
        baseline = baseline_spec()
        incremental = incremental_spec(baseline)
        script = build_stage_script(incremental, incremental_from=baseline, phase='schematic_signals')
        payload_start = script.index('const spec=') + len('const spec=')
        payload_end = script.index('}; const normalizedProjectName') + 1
        payload = json.loads(script[payload_start:payload_end])
        new_refs = {'J2', 'R4', 'C5'}
        self.assertTrue(payload['connections'])
        self.assertIn('allConnections', payload)
        self.assertTrue(all(ref in new_refs for group in payload['connections'] for ref, _pin in group['endpoints']))
        self.assertIn(
            {'net': 'WATER_SENSE', 'endpoints': [['J2', '2'], ['R4', '2']]},
            payload['connections'],
        )
        self.assertIn(
            {'net': '3V3', 'endpoints': [['J2', '1'], ['R4', '1'], ['C5', '1']]},
            payload['connections'],
        )
        self.assertIn('createNetPort', script)
        self.assertNotIn('createNetLabel', script)
        self.assertIn('isMechanicalUsbShield', script)
        self.assertIn('connectedKeys', script)

    def test_water_eco_connects_existing_mcu_pin(self):
        cases = Path(__file__).parent / 'cases'
        baseline = synthesize_wish(cases / 'night_care.json').board_spec
        incremental = synthesize_wish(cases / 'add_water_sensor.json').board_spec
        script = build_stage_script(incremental, incremental_from=baseline, phase='schematic_signals')
        payload = json.loads(script.split('const spec=', 1)[1].split('; const normalizedProjectName', 1)[0])
        water = next(group for group in payload['connections'] if group['net'] == 'WATER_SENSE')
        self.assertIn(['U1', '12'], water['endpoints'])
        self.assertNotIn('U1', payload['newRefs'])
        self.assertIn('noConnected:!shouldConnect', script)

    def test_title_block_and_stub_envelopes_are_rejected(self):
        def part(ref, x, y):
            return SchematicComponentSpec(ref, 'res_1k_basic', x, y, BodyBBox(x-8, y-6, x+8, y+6))
        violations = validate_schematic_geometry((part('R1', 540, 90),), ())
        self.assertIn('a4_title_block', [v['rule'] for v in violations])
        violations = validate_schematic_geometry((part('R1', 500, 400), part('R2', 630, 400)), ())
        self.assertIn('symbol_envelope_overlap', [v['rule'] for v in violations])

    def test_usb_c_vertical_envelope_catches_shield_neighbor(self):
        usb = SchematicComponentSpec('J1', 'usb_c_input', 80, 550, BodyBBox(66, 537, 94, 563))
        neighbor = SchematicComponentSpec('R10', 'res_1k_basic', 80, 450, BodyBBox(72, 444, 88, 456))
        violations = validate_schematic_geometry((usb, neighbor), ())
        self.assertIn('symbol_envelope_overlap', [v['rule'] for v in violations])

    def test_drc_warning_exception_is_narrow(self):
        from eda_adapter.run_e2e_suite import _schematic_drc_clean
        self.assertTrue(_schematic_drc_clean([{'type':'warn','rule':'ATTRMATCHCODE'}]))
        for value in (None, [None], [{'type':'error','rule':'ATTRMATCHCODE'}], [{'type':'warn','rule':'WIRE'}]):
            self.assertFalse(_schematic_drc_clean(value))

    def test_schematic_components_emit_matching_transfer_identity(self):
        baseline = baseline_spec()
        script = build_stage_script(baseline, phase='schematic_place')
        payload_start = script.index('const spec=') + len('const spec=')
        payload_end = script.index('}; const normalizedProjectName') + 1
        payload = json.loads(script[payload_start:payload_end])
        self.assertEqual(payload['components'][0]['uniqueId'], 'gge1')
        self.assertEqual(payload['components'][0]['channelId'], '$1I2')
        self.assertEqual(payload['components'][-1]['uniqueId'], 'gge10')
        self.assertEqual(payload['components'][-1]['channelId'], '$1I11')
        self.assertIn("persistedComponents", script)
        self.assertIn("getState_UniqueId", script)
        self.assertNotIn("setState_OtherProperty", script)
        self.assertIn("waitForPersistReady", script)

    def test_formal_project_is_blocked(self):
        with self.assertRaises(BuilderError):
            BoardBuildSpec('CareNode-Mini', 'Board').validate()


if __name__ == '__main__':
    unittest.main()
