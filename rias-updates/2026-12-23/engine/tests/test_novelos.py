import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLI = [sys.executable, str(ROOT / "novelos.py")]


def run(*args, expect=0):
    p = subprocess.run(CLI + list(args), capture_output=True, text=True)
    assert p.returncode == expect, f"{args} -> {p.returncode}\n{p.stdout}\n{p.stderr}"
    return p.stdout


BAB = """# Bab {n} — Dermaga {n}

{nama} mengangkat peti basah dari perahu yang miring. Tali putus di tangan
kirinya. Ia menahan peti itu dengan bahu, lalu berjalan melewati genangan
minyak menuju gudang garam. Penjaga gudang, seorang perempuan tua dari
Lisbon, mencatat berat peti tanpa bertanya isinya. Di dalam peti, botol-botol
kaca berdenting setiap langkah. {nama} tahu botol itu milik klinik di bukit.
Ia menolak upah tambahan yang ditawarkan pedagang di gerbang. Pedagang itu
tertawa, lalu menyebut nama adiknya yang sudah tiga tahun tidak pulang.
"{nama}," kata penjaga gudang, "besok dermaga ini ditutup." Ia meletakkan
peti, membuka tutupnya, dan menemukan surat tanpa nama di atas botol.
""" * 3


class NovelOSTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = Path(self.tmp.name) / "novel-uji"

    def tearDown(self):
        self.tmp.cleanup()

    def init(self):
        run("init", str(self.proj), "--title", "Novel Uji", "--genre", "fantasi")

    def fill_bible(self):
        isi = ("Kebenaran cerita terkunci penuh di sini. " * 40)
        for f in (self.proj / "bible").glob("*.md"):
            text = f.read_text()
            text = text.replace("[ISI: premis satu paragraf + pusat konflik emosional/sosial]", isi)
            import re
            text = re.sub(r"\[ISI[^\]]*\]", isi, text)
            f.write_text(text)

    def write_chapters(self, banned=False):
        for n, nama in [(1, "Raka"), (2, "Ingrid"), (3, "Mateo")]:
            text = BAB.format(n=n, nama=nama)
            if banned and n == 2:
                text += "\nIa bukan porter biasa, melainkan pewaris dermaga.\n"
            (self.proj / "bab" / f"bab-{n:02d}.md").write_text(text)

    def test_bible_gate_blocks_writing_stage(self):
        self.init()
        out = run("bible-check", str(self.proj), expect=1)
        self.assertIn("FAIL", out)
        run("stage", str(self.proj), "TULIS", expect=1)
        self.fill_bible()
        out = run("bible-check", str(self.proj), "--lock")
        self.assertIn("TERKUNCI", out)
        self.assertIn("TULIS", run("status", str(self.proj)))

    def test_gate_catches_banned_formula_and_gaps(self):
        self.init(); self.fill_bible()
        run("bible-check", str(self.proj), "--lock")
        self.write_chapters(banned=True)
        out = run("gate", str(self.proj / "bab"), expect=1)
        self.assertIn("formula terlarang", out)
        (self.proj / "bab" / "bab-02.md").write_text(BAB.format(n=2, nama="Ingrid"))
        self.assertIn("GATE: PASS", run("gate", str(self.proj / "bab")))
        (self.proj / "bab" / "bab-02.md").unlink()
        self.assertIn("bolong", run("gate", str(self.proj / "bab"), expect=1))

    def test_audit_interrogate_compare_package(self):
        self.init(); self.fill_bible()
        run("bible-check", str(self.proj), "--lock")
        self.write_chapters()
        run1 = Path(self.tmp.name) / "run1"
        out = run("audit", str(self.proj / "bab"), "-o", str(run1), "--label", "uji1")
        self.assertIn("Skor generik paket", out)
        rec = json.loads((run1 / "run.json").read_text())
        self.assertTrue(1 <= rec["score"] <= 10)
        self.assertTrue((run1 / "RINGKASAN-AUDIT.md").exists())
        self.assertTrue((run1 / "laporan.html").exists())
        out = run("interrogate", str(run1))
        self.assertIn("INTENTIONAL", out)
        self.assertTrue((run1 / "INTEROGASI-EDITORIAL.md").exists())
        run2 = Path(self.tmp.name) / "run2"
        run("audit", str(self.proj / "bab"), "-o", str(run2), "--label", "uji2")
        self.assertIn("COMPARE", run("compare", str(run1), str(run2)))
        pkg = Path(self.tmp.name) / "paket.zip"
        out = run("package", str(self.proj), "-o", str(pkg))
        self.assertIn("SHA-256 paket", out)
        with zipfile.ZipFile(pkg) as z:
            self.assertIn("MANIFEST-NOVELOS.json", z.namelist())
            self.assertIn("novel-uji/bab/bab-01.md", z.namelist())


if __name__ == "__main__":
    unittest.main()
