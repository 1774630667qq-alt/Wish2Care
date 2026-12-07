import json
import unittest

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

    def test_incremental_schematic_connections_only_reference_new_primitives(self):
        baseline = baseline_spec()
        incremental = incremental_spec(baseline)
        script = build_stage_script(incremental, incremental_from=baseline, phase='schematic_signals')
        payload_start = script.index('const spec=') + len('const spec=')
        payload_end = script.index('}; const normalizedProjectName') + 1
        payload = json.loads(script[payload_start:payload_end])
        new_refs = {'J2', 'R4', 'C5'}
        self.assertTrue(payload['connections'])
        self.assertTrue(
            all(ref in new_refs for group in payload['connections'] for ref, _pin in group['endpoints'])
        )
        self.assertIn(
            {'net': '3V3', 'endpoints': [['J2', '1'], ['R4', '1'], ['C5', '1']]},
            payload['connections'],
        )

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
