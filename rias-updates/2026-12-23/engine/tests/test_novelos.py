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

    def test_plan_revision_marks_stale_until_interrogated(self):
        self.init(); self.fill_bible()
        run("bible-check", str(self.proj), "--lock")
        self.write_chapters()
        out = run("plan-revise", str(self.proj), "--bab", "2,3",
                  "--alasan", "ending digeser")
        self.assertIn("plan_revision -> 2", out)
        self.assertIn("STALE: [2, 3]", run("status", str(self.proj)))
        run("stage", str(self.proj), "REVISI", expect=1)
        run("chapter-clear-stale", str(self.proj), "--bab", "2",
            "--jawaban", "INTENTIONAL: petunjuk bab 2 tetap dibayar bab 3")
        self.assertIn("STALE: [3]", run("status", str(self.proj)))
        run("chapter-clear-stale", str(self.proj), "--bab", "3",
            "--jawaban", "ERROR: rancangan bab 3 disesuaikan")
        self.assertIn("STALE: tidak ada", run("status", str(self.proj)))
        run("stage", str(self.proj), "REVISI")

    def test_locked_field_patch_is_proposal_not_silent_change(self):
        self.init(); self.fill_bible()
        run("bible-check", str(self.proj), "--lock")
        self.write_chapters()
        run("bible-field-lock", str(self.proj),
            "--field", "Tokoh.Raka.agenda", "--value", "menebus utang adik")
        out = run("bible-field-patch", str(self.proj),
                  "--field", "Tokoh.Raka.agenda",
                  "--value", "merebut dermaga", expect=1)
        self.assertIn("KONFLIK", out)
        self.assertIn("usulan P001", out)
        locked = (self.proj / "bible" / "LOCKED-FIELDS.md").read_text()
        self.assertIn("menebus utang adik", locked)
        self.assertIn("menunggu ACC Founder", locked)
        run("bible-field-approve", str(self.proj),
            "--proposal", "P001", expect=1)
        run("bible-field-approve", str(self.proj),
            "--proposal", "P001", "--acc-founder")
        locked = (self.proj / "bible" / "LOCKED-FIELDS.md").read_text()
        self.assertIn("Tokoh.Raka.agenda**: merebut dermaga", locked)

    def test_foreshadow_ledger_deadline_gate(self):
        self.init(); self.fill_bible()
        run("bible-check", str(self.proj), "--lock")
        self.write_chapters()
        run("foreshadow-add", str(self.proj), "--janji", "surat tanpa nama",
            "--ditanam-bab", "1", "--tenggat-bab", "3")
        out = run("foreshadow-check", str(self.proj),
                  "--bab-sekarang", "3")
        self.assertIn("TENGGAT BAB INI", out)
        out = run("foreshadow-check", str(self.proj),
                  "--bab-sekarang", "4", expect=1)
        self.assertIn("LEWAT TENGGAT", out)
        run("foreshadow-payoff", str(self.proj), "--id", "F001",
            "--bab", "4")
        out = run("foreshadow-check", str(self.proj),
                  "--bab-sekarang", "4")
        self.assertIn("GATE TENGGAT: PASS", out)


if __name__ == "__main__":
    unittest.main()
