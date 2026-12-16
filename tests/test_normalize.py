import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from normalizer.normalize import normalize_brand, normalize_model, guess_category


class TestNormalize(unittest.TestCase):
    def test_brand(self):
        self.assertEqual(
            normalize_brand("Carte graphique msi GeForce RTX 5090 32G VENTUS 3X OC - Black"), "msi")

    def test_model_strips_noise(self):
        m = normalize_model("ÉCRAN LG 22MR400 21.45\" FHD VA 100Hz 5ms HDMI/VGA NOIR")
        self.assertNotIn("tunisie", m)
        self.assertIn("lg", m)

    def test_category_gpu(self):
        self.assertEqual(guess_category("Carte graphique MSI RTX 5070 Ti 16G"), "gpu")

    def test_category_monitor(self):
        self.assertEqual(guess_category("Ecran LG 27\" FHD 100Hz"), "monitor")

    def test_category_keyboard_with_gpu_word(self):
        self.assertEqual(guess_category("Clavier Gamer avec rétroéclairage RGB GTX"), "keyboard")

    def test_category_ssd_with_screen_sup(self):
        self.assertEqual(guess_category("CRUCIAL BX500 SSD 2.5\" 480GB"), "ssd")

    def test_category_mouse_with_gpu_word(self):
        self.assertEqual(guess_category("Souris ROG RGB 8000 DPI"), "mouse")

    def test_category_url_hint_keyboard(self):
        self.assertEqual(
            guess_category("PC portable 16 Go RAM", "https://www.mytek.tn/informatique/ordinateurs-portables/pc-gamer.html"),
            "pc-laptop")
        self.assertEqual(
            guess_category("Mechanical Switch Red", "https://www.mytek.tn/informatique/peripheriques-accessoires/clavier-souris/clavier.html"),
            "keyboard")
        self.assertEqual(
            guess_category("Wireless 8000dpi", "https://www.mytek.tn/informatique/peripheriques-accessoires/clavier-souris/souris.html"),
            "mouse")

    # ── Unicode size / unit regressions ───────────────────────────────
    def test_unicode_ram_not_matched_as_ssd(self):
        self.assertEqual(guess_category("PC Portable 8Go 256Go SSD"), "pc-laptop")
        self.assertEqual(guess_category("Mémoire RAM DDR4 16Go 3200MHz"), "ram")

    def test_unicode_ssd_not_matched_as_ram(self):
        self.assertEqual(guess_category("SSD 256Go NVMe"), "ssd")
        self.assertEqual(guess_category("Disque Dur SSD 512Go"), "ssd")

    def test_ssd_go_unit(self):
        self.assertEqual(guess_category("Samsung 980 PRO SSD 1To"), "ssd")
        self.assertEqual(guess_category("Crucial P3 Plus 500Go M.2 NVMe"), "ssd")

    # ── ASUS ROG product lines (non-laptop peripherals) ────────────────
    def test_rog_mouse_lines(self):
        self.assertEqual(guess_category("ASUS ROG Keris Gaming Mouse"), "mouse")
        self.assertEqual(guess_category("ASUS ROG Gladius III Wireless"), "mouse")
        self.assertEqual(guess_category("ASUS ROG Strix Impact III"), "mouse")
        self.assertEqual(guess_category("ASUS ROG Chakram X"), "mouse")
        self.assertEqual(guess_category("ASUS ROG P507 Mouse"), "mouse")

    def test_rog_headset_lines(self):
        self.assertEqual(guess_category("ASUS ROG Delta S Animate"), "headset")
        self.assertEqual(guess_category("ASUS ROG Strix Go BT"), "headset")
        self.assertEqual(guess_category("ASUS ROG Theta 7.1"), "headset")

    def test_rog_case_line(self):
        self.assertEqual(guess_category("ASUS ROG Strix Helios GX601"), "case")

    def test_rog_motherboard_lines(self):
        self.assertEqual(guess_category("ASUS ROG Maximus Z790 Hero"), "motherboard")
        self.assertEqual(guess_category("ASUS ROG Crosshair X670E Hero"), "motherboard")
        self.assertEqual(guess_category("ASUS TUF Gaming B650-Plus"), "motherboard")

    def test_rog_mousepad_lines(self):
        self.assertEqual(guess_category("ASUS ROG Strix Sheath XL Mousepad"), "mousepad")
        self.assertEqual(guess_category("ASUS ROG Scabbard II"), "mousepad")
        self.assertEqual(guess_category("ASUS ROG Strix Slice Mouse Pad"), "mousepad")

    def test_motherboard_bare_word(self):
        self.assertEqual(guess_category("Carte Mère ASUS B650M Plus"), "motherboard")

    # ── Laptop series ─────────────────────────────────────────────────
    def test_laptop_series_stays_pc_laptop(self):
        self.assertEqual(guess_category("ASUS ROG G16 2024"), "pc-laptop")
        self.assertEqual(guess_category("Lenovo Legion Pro 5 16"), "pc-laptop")
        self.assertEqual(guess_category("Acer Nitro V 15"), "pc-laptop")
        self.assertEqual(guess_category("HP Omen 16"), "pc-laptop")

    def test_xfx_swift_not_laptop(self):
        self.assertEqual(guess_category("XFX Swift RX 7900 GRE"), "gpu")

    def test_lenovo_legion_peripherals_not_laptops(self):
        self.assertEqual(guess_category("Lenovo Legion Gaming Control L"), "mouse")
        self.assertEqual(guess_category("LENOVO LEGION M200 RGB"), "mouse")
        self.assertEqual(guess_category("Lenovo Legion M300s RGB Noir"), "mouse")
        self.assertEqual(guess_category("Lenovo Legion M600 sans fil"), "mouse")
        self.assertEqual(guess_category("LENOVO LEGION K300 RGB"), "keyboard")
        self.assertEqual(guess_category("Lenovo Legion KM300 RGB"), "keyboard")
        self.assertEqual(guess_category("Lenovo Legion H300 Stereo"), "headset")
        self.assertEqual(guess_category("Lenovo IdeaPad Gaming H100"), "headset")
        self.assertEqual(guess_category("Lenovo Legion R24s 23.8\" FHD IPS 144Hz"), "monitor")

    def test_lenovo_legion_laptops_stay_laptops(self):
        self.assertEqual(guess_category("Lenovo Legion 5 16IRX9 i7 RTX 4060"), "pc-laptop")
        self.assertEqual(guess_category("Lenovo Legion Pro 7i 16 i9 RTX 4090"), "pc-laptop")
        self.assertEqual(guess_category("Lenovo Legion Y9000P i9 RTX 4080"), "pc-laptop")

    def test_ram_stick_for_laptop_not_laptop(self):
        self.assertEqual(
            guess_category("BARRETTE MÉMOIRE ADATA 32GO DDR5 4800 MHZ POUR PC PORTABLE (AD5S480032G-S)"),
            "ram",
        )

    def test_case_model_code_not_laptop(self):
        self.assertEqual(guess_category("ARKTEK G17 CASE"), "case")
        self.assertEqual(guess_category("ASUS ROG Strix G17 gaming laptop RTX 4070"), "pc-laptop")

    def test_bare_cpu_not_machine_or_other(self):
        self.assertEqual(guess_category("Processeur AMD Ryzen 9 7950X BOX"), "cpu")
        self.assertEqual(guess_category("AMD Ryzen 5 7600X"), "cpu")
        self.assertEqual(guess_category("Intel Core i7-13700KF"), "cpu")
        self.assertEqual(guess_category("Intel Xeon E5-2670 v3"), "cpu")
        self.assertEqual(guess_category("PC Gamer i5 RTX 4070 Tour"), "pc-desktop")
        self.assertEqual(guess_category("ASUS ROG Strix G16 Core i7 RTX 4060 laptop"), "pc-laptop")

    def test_pc_config_desktop_not_cpu(self):
        self.assertEqual(
            guess_category("PC PROBOX NEXT PACK - Intel Core i5-12400F - 16Go - 512Go"),
            "pc-desktop",
        )
        self.assertEqual(
            guess_category("PC PROBOX ONYX PACK- Ryzen 5 5600GT - 16Go - 256Go"),
            "pc-desktop",
        )
        self.assertEqual(
            guess_category("PC Portable ASUS Ryzen 5 16Go RTX 3050"),
            "pc-laptop",
        )

    # ── Screen-lead (monitor) ─────────────────────────────────────────
    def test_screen_lead_anchored(self):
        self.assertEqual(guess_category("Ecran LG 27MR400 100Hz IPS"), "monitor")
        self.assertEqual(guess_category("Écran Tactile 15.6\" USB-C"), "monitor")
        self.assertEqual(guess_category("Monitor Dell S2722QC 4K"), "monitor")

    def test_screen_mid_title_not_monitor(self):
        self.assertEqual(guess_category("Full Set Up PC Gamer i5 + Ecran MAG 24\""), "pc-desktop")

    # ── Case vs Desktop ───────────────────────────────────────────────
    def test_case_not_desktop(self):
        self.assertEqual(guess_category("Boitier PC Gamer MIDTOWER Noir"), "case")
        self.assertEqual(guess_category("Boitier Moyen Tour ATX"), "case")
        self.assertEqual(guess_category("NZXT H7 Flow PC Case"), "case")
        self.assertEqual(guess_category("Grand Tour PC Gaming"), "case")

    def test_desktop_tower(self):
        self.assertEqual(guess_category("PC Gamer Tour i7 RTX 4070"), "pc-desktop")
        self.assertEqual(guess_category("PC de Bureau i5 RTX 3060"), "pc-desktop")
        self.assertEqual(guess_category("Full Set Up PC Gamer i5 + Clavier + Souris"), "pc-desktop")

    # ── PROBOX edge cases ─────────────────────────────────────────────
    def test_bare_intel_not_cpu(self):
        self.assertNotIn("intel", normalize_brand("PC Gamer"))
        self.assertNotIn("intel", normalize_brand("Tour Gamer"))

    def test_gt_730_gpu_chipset(self):
        from normalizer.normalize import GPU_CHIPSET_RE
        m = GPU_CHIPSET_RE.search("NVIDIA GeForce GT 730 4GB DDR3")
        self.assertIsNotNone(m)
        self.assertEqual(m.group(2), "730")

    def test_pentium_celeron_tightened(self):
        from normalizer.normalize import CPU_RE
        m = CPU_RE.search("Intel Celeron N4500")
        self.assertIsNotNone(m)
        m2 = CPU_RE.search("Pentium Gold G7400")
        self.assertIsNotNone(m2)

    def test_ram_from_tail_not_storage(self):
        from normalizer.normalize import extract_machine_config
        cfg = extract_machine_config("PC Gamer Intel i5-13400F 8Go 256Go SSD RTX 4060")
        # extract_machine_config returns (cpu_key, gpu_key, ram_gb)
        self.assertEqual(cfg[0], "i5-13400f")
        self.assertEqual(cfg[1], "rtx-4060")
        self.assertEqual(cfg[2], "8")

    def test_config_base_requires_only_cpu_ram(self):
        from normalizer.normalize import extract_machine_config
        cfg = extract_machine_config("PC Gamer Ryzen 5 5600 16Go 512Go SSD")
        # ram_gb should be 16 (not from the 512Go SSD)
        self.assertEqual(cfg[2], "16")

    def test_storage_capacity_extraction(self):
        from normalizer.normalize import extract_storage_gb
        # Adjacent drive word → trusted capacity
        self.assertEqual(extract_storage_gb("FULL SETUP LOKI 4 | Ryzen 5 4600G | 16 GB RAM | 256 GB SSD + ECRAN"), 256)
        self.assertEqual(extract_storage_gb("FULL SETUP LOKI 5 | Ryzen 5 4600G | 16 GB RAM | 512 GB SSD"), 512)
        self.assertEqual(extract_storage_gb("PC Portable Lenovo IdeaPad 1 8G 256 G SSD - Gris"), 256)
        self.assertEqual(extract_storage_gb("PC Gamer 1 TO SSD RTX 4060"), 1000)
        # VRAM 6G and RAM 16Go must never count as storage
        self.assertEqual(extract_storage_gb("Setup Gamer Pc de Bureau / Ryzen 5 5500GT / 16 Go Avec Écran MSI 24"), 0)
        self.assertEqual(extract_storage_gb("PC Gamer RTX 3050 6G 16Go"), 0)

    def test_config_base_includes_storage(self):
        from normalizer.normalize import extract_specs
        sp = extract_specs("FULL SETUP LOKI 4 | Ryzen 5 4600G | Vega 7 | 16 GB RAM | 256 GB SSD",
                           "pc-desktop", specs_raw={"reference": ""})
        self.assertEqual(sp["ram_gb"], "16")
        self.assertEqual(sp["storage_gb"], "256")
        self.assertIn("|256", sp["config_base"])
        sp2 = extract_specs("FULL SETUP LOKI 6 | Ryzen 5 4600G | Vega 7 | 16 GB RAM | 512 GB SSD",
                            "pc-desktop", specs_raw={"reference": ""})
        self.assertNotEqual(sp["config_base"], sp2["config_base"])

    # ── Category: mousepad ────────────────────────────────────────────
    def test_mousepad_category(self):
        self.assertEqual(guess_category("Tapis de Souris XXL RGB"), "mousepad")
        self.assertEqual(guess_category("Logitech G840 XL Mouse Pad"), "mousepad")

    # ── Category: motherboard tile ────────────────────────────────────
    def test_motherboard_category_with_chipset(self):
        self.assertEqual(guess_category("ASUS TUF Gaming A620M-Plus WiFi"), "motherboard")
        self.assertEqual(guess_category("ASUS ROG Strix B760-A Gaming WiFi"), "motherboard")


if __name__ == "__main__":
    unittest.main()
