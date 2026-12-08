"""Jalankan alur browser Chromium terhadap API dan SQLite sementara."""

from contextlib import ExitStack
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from playwright.sync_api import expect, sync_playwright

from tests.support import live_server


class BrowserFlowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        engine = sync_playwright().start()
        cls.addClassCleanup(engine.stop)
        cls.browser = engine.chromium.launch(
            executable_path=os.environ.get("KUNCIRELASI_CHROMIUM") or None, args=["--no-sandbox"],
        )
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        work = Path(stack.enter_context(TemporaryDirectory()))
        self.server = stack.enter_context(live_server(work / "browser.sqlite3"))
        context = self.browser.new_context(viewport={"width": 1366, "height": 768}, accept_downloads=True)
        self.addCleanup(context.close)
        self.page = context.new_page()
        self.page.set_default_timeout(4500)
        self.requested = []
        self.errors = []
        self.page.on("request", lambda req: self.requested.append(req.url))
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.goto(self.server.url)
        expect(self.page.get_by_role("heading", name="Normalisasi basis data")).to_be_visible()

    def tearDown(self):
        self.assertEqual(self.errors, [])
        self.assertFalse([url for url in self.requested if url.startswith(("http:", "https:"))
                          and not url.startswith(self.server.url + "/")])

    def button(self, name):
        return self.page.get_by_role("button", name=name, exact=True)

    def screenshot(self, name):
        directory = os.environ.get("KUNCIRELASI_SCREENSHOTS")
        if directory:
            self.page.screenshot(path=Path(directory) / name, full_page=True, quality=78)

    def assert_example(self):
        expect(self.page.locator("#key-count")).to_have_text("2")
        expect(self.page.locator("#nf3")).to_have_text("Memenuhi")
        expect(self.page.locator("#bcnf")).to_have_text("Tidak memenuhi")
        expect(self.page.get_by_role("row").last).to_contain_text("Kurang SISWA")

    def test_example_trace_and_markdown_export(self):
        expect(self.button("Unduh Markdown")).to_be_disabled()
        primary = self.button("Analisis skema").bounding_box()
        self.assertLessEqual(primary["y"] + primary["height"], 768)
        self.screenshot("awal.jpg")
        self.button("Muat contoh").focus()
        self.page.keyboard.press("Enter")
        self.assert_example()
        expect(self.page.locator("#trace-summary")).to_have_text("{TUTOR}⁺ = {MODUL, TUTOR} · bukan superkey.")
        expect(self.page.locator("#trace-steps")).to_contain_text("TUTOR → MODUL menambah MODUL")
        self.screenshot("hasil.jpg")
        with self.page.expect_download() as opened:
            self.button("Unduh Markdown").click()
        file = opened.value
        self.assertEqual(file.suggested_filename, "analisis-relasi.md")
        report = file.path().read_text(encoding="utf-8")
        self.assertIn("{MODUL, SISWA}", report)
        self.assertIn("{TUTOR}⁺ = {MODUL, TUTOR}", report)
        self.assertIn("BCNF — Tidak memenuhi", report)
        self.button("Pakai kunci {SISWA, TUTOR}").click()
        expect(self.page.get_by_label("Atribut awal")).to_be_focused()
        self.button("Hitung penutupan").click()
        expect(self.page.locator("#trace-summary")).to_have_text(
            "{SISWA, TUTOR}⁺ = {MODUL, SISWA, TUTOR} · superkey.",
        )

    def test_archive_save_conflict_reload_and_delete(self):
        self.button("Arsip skema").click()
        expect(self.page.locator("#archive-status")).to_have_text("Arsip masih kosong.")
        self.button("Tutup").click()
        self.button("Muat contoh").click()
        self.assert_example()
        self.button("Simpan ke arsip").click()
        expect(self.page.locator("#editor-status")).to_contain_text("tersimpan di arsip")
        self.page.get_by_label("Nama skema").fill("PENEMPATAN TUTOR")
        self.button("Simpan ke arsip").click()
        expect(self.page.locator("#editor-status")).to_contain_text("Nama skema sudah dipakai.")
        expect(self.page.get_by_label("Nama skema")).to_be_focused()
        self.page.reload()
        self.button("Arsip skema").click()
        expect(self.page.locator("#archive-items li")).to_have_count(1)
        self.button("Buka Penempatan tutor").click()
        self.assert_example()
        self.button("Arsip skema").click()
        self.page.once("dialog", lambda dialog: dialog.accept())
        self.button("Hapus Penempatan tutor").click()
        expect(self.page.locator("#archive-status")).to_contain_text("Arsip sekarang kosong.")
        expect(self.page.locator("#archive-items li")).to_have_count(0)

    def test_invalid_dependency_and_mobile_empty_seed(self):
        self.page.get_by_label("Atribut", exact=True).fill("A, B")
        rules = self.page.get_by_label("Dependensi fungsional")
        rules.fill("A → OUTSIDE")
        self.button("Analisis skema").click()
        expect(self.page.locator("#editor-status")).to_contain_text("Baris 1 memakai atribut OUTSIDE")
        expect(rules).to_have_attribute("aria-invalid", "true")
        expect(self.button("Simpan ke arsip")).to_be_disabled()
        self.screenshot("gagal.jpg")

        self.page.set_viewport_size({"width": 390, "height": 844})
        rules.fill("∅ → A\nA → B")
        self.button("Analisis skema").click()
        expect(self.button("Pakai kunci ∅")).to_be_visible()
        expect(self.page.locator("#bcnf")).to_have_text("Memenuhi")
        self.button("Hitung penutupan").click()
        expect(self.page.locator("#trace-summary")).to_have_text("∅⁺ = {A, B} · superkey.")
        self.screenshot("ponsel.jpg")
        for width in (390, 320):
            self.page.set_viewport_size({"width": width, "height": 844})
            self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), width)


if __name__ == "__main__":
    unittest.main(verbosity=2)
