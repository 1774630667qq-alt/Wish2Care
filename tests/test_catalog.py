import unittest

from wish2care.catalog import BASE_COMPONENTS, CATALOG, HARDWARE_PROFILES


class CatalogTests(unittest.TestCase):
    def test_offline_exact_bindings(self):
        expected = {
            "cc_pulldown_5k1": "C23186",
            "res_1k_basic": "C21190",
            "cap_100nf_basic": "C14663",
            "cap_10uf_basic": "C15850",
            "water_leak": "C146125",
            "door_contact": "C146125",
            "panic_button": "C146125",
            "night_light": "C146125",
            "mmwave_presence": "C146127",
            "mcu_esp32_wroom_32": "C82899",
        }
        for key, lcsc_id in expected.items():
            with self.subTest(key=key):
                self.assertEqual(CATALOG[key]["lcsc_id"], lcsc_id)
                self.assertEqual(CATALOG[key]["selection_status"], "exact-offline-library-match")

    def test_offline_profile_is_the_default_and_s3_stays_pending(self):
        self.assertEqual(BASE_COMPONENTS[0], "mcu_esp32_wroom_32")
        self.assertEqual(HARDWARE_PROFILES["offline-default"]["mcu"], "mcu_esp32_wroom_32")
        self.assertEqual(CATALOG["mcu_esp32_s3"]["selection_status"], "pending-exact-lcsc-id")
        self.assertIsNone(CATALOG["mcu_esp32_s3"]["lcsc_id"])

    def test_buzzer_requires_a_driver(self):
        self.assertTrue(CATALOG["buzzer"]["requires_driver"])


if __name__ == "__main__":
    unittest.main()
