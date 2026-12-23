#!/usr/bin/env python3
"""NovelOS Engine 1.0.0 (EXPERIMENTAL) — Rivalisme Content Production.

Pipeline: BIBLE -> TULIS -> GATE -> AUDIT (Astra Auditor Lokal 1.0.0)
          -> INTEROGASI -> REVISI -> AUDIT ULANG -> REVIEW FOUNDER.

Prinsip terkunci Founder (22 Des 2026):
- Story Bible dikunci tuntas SEBELUM bab ditulis.
- Interogasi editorial sebelum revisi: INTENTIONAL / ERROR / UNRESOLVED.
- Auditor menguji, tidak mengambil alih kepenulisan.
- Skor alat heuristik, bukan pengganti penilaian editorial Astra/Founder.
- Engine TIDAK pernah mempublikasikan. Publikasi = ACC eksplisit Founder.
- Formula "bukan X, melainkan Y" dilarang total di naskah Rias.

Stdlib saja. Auditor Astra di vendor/astra-auditor-1.0.0 (kode Astra,
tidak diubah; lihat README di folder itu untuk atribusi & batasan).
"""
import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parent
AUDITOR = ROOT / "vendor" / "astra-auditor-1.0.0" / "astra.py"

STAGES = ["BIBLE", "TULIS", "GATE", "AUDIT", "INTEROGASI", "REVISI",
          "AUDIT_ULANG", "REVIEW_FOUNDER"]
NEXT_STEP = {
    "BIBLE": "Lengkapi bible lalu: novelos.py bible-check <dir> --lock",
    "TULIS": "Writer menulis bab di bab/ (bab-01.md, dst), lalu gate.",
    "GATE": "novelos.py gate <dir> — perbaiki FAIL, lalu audit.",
    "AUDIT": "novelos.py audit <dir> — lalu interogasi dari hasilnya.",
    "INTEROGASI": "Writer jawab INTENTIONAL/ERROR/UNRESOLVED, tanpa revisi dulu.",
    "REVISI": "Writer revisi berdasar jawaban interogasi, lalu audit ulang.",
    "AUDIT_ULANG": "novelos.py audit <dir> + compare lawan run sebelumnya.",
    "REVIEW_FOUNDER": "Tunggu ACC Founder. Engine tidak mempublikasikan.",
}

BIBLE_FILES = {
    "bible/STORY-BIBLE.md": """# Story Bible — {title}
Status: DRAF (belum terkunci)

## Premis dan pusat konflik
[ISI: premis satu paragraf + pusat konflik emosional/sosial]

## Kebenaran cerita (rahasia)
[ISI: kebenaran di balik seluruh misteri, identitas, motif, sebab-akibat]

## Tokoh
[ISI: nama lintas etnis/negara, agenda pribadi, kelemahan berkonsekuensi]

## Aturan dunia / sistem
[ISI: aturan yang tidak boleh dilanggar, termasuk pengecualian]

## Ending terkunci
[ISI: akhir keseluruhan cerita]

## Estimasi total bab
[ISI: angka + dasar estimasi]
""",
    "bible/KRONOLOGI.md": """# Kronologi Kejadian Sebenarnya — {title}

## Sebelum Bab 1
[ISI: kejadian sebenarnya sebelum bab pertama]

## Selama cerita
[ISI: urutan kejadian sebenarnya, bukan urutan pengungkapan]

## Pengetahuan tokoh vs penonton
[ISI: apa yang diketahui tiap tokoh, apa yang diketahui pembaca, per tahap]
""",
    "bible/RANCANGAN-BAB.md": """# Rancangan Bab — {title}

[ISI: rancangan tiap bab/arc sampai bab terakhir: konflik, perubahan,
penutup yang divariasikan. Jangan semua bab ditutup syarat resmi + tenggat.]
""",
    "bible/PETA-PETUNJUK-PAYOFF.md": """# Peta Petunjuk dan Payoff — {title}

| Petunjuk | Ditanam di | Dibayar di | Status |
|---|---|---|---|
| [ISI] | | | |
""",
}
BIBLE_REQUIRED_SECTIONS = ["Premis dan pusat konflik", "Kebenaran cerita",
                           "Tokoh", "Aturan dunia", "Ending terkunci",
                           "Estimasi total bab"]
PLACEHOLDER = re.compile(r"\[ISI[:\]]|\bTODO\b|\bXXX\b")
CHAPTER_RE = re.compile(r"bab[-_ ]?(\d+)", re.I)
BANNED_FORMULA = re.compile(r"\bbukan\b[^.!?\n]{0,120}?\bmelainkan\b", re.I)


def now_iso():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def state_path(project):
    return Path(project) / ".novelos" / "state.json"


def load_state(project):
    p = state_path(project)
    if not p.exists():
        sys.exit(f"Belum ada proyek NovelOS di {project} (jalankan init dulu).")
    return json.loads(p.read_text(encoding="utf-8"))


def save_state(project, state):
    p = state_path(project)
    p.parent.mkdir(parents=True, exist_ok=True)
    state["updated"] = now_iso()
    p.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                 encoding="utf-8")


def log_event(state, event, detail=""):
    state.setdefault("history", []).append(
        {"at": now_iso(), "event": event, "detail": detail})


def chapters_in(path):
    """Daftar (nomor, Path) bab-*.md/.txt, urut nomor."""
    path = Path(path)
    files = []
    if path.is_file():
        return [(None, path)]
    for f in sorted(path.rglob("*")):
        if f.is_file() and f.suffix.lower() in (".md", ".txt"):
            m = CHAPTER_RE.search(f.name)
            if m and ".novelos" not in f.parts and "vendor" not in f.parts:
                files.append((int(m.group(1)), f))
    return sorted(files, key=lambda t: (t[0], str(t[1])))


def word_count(text):
    return len(re.findall(r"[A-Za-zÀ-ÿ']+", text))


# ---------------------------------------------------------------- init
def cmd_init(args):
    project = Path(args.dir)
    if state_path(project).exists():
        sys.exit(f"Proyek sudah ada di {project}.")
    project.mkdir(parents=True, exist_ok=True)
    (project / "bab").mkdir(exist_ok=True)
    for rel, tpl in BIBLE_FILES.items():
        f = project / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        if not f.exists():
            f.write_text(tpl.format(title=args.title), encoding="utf-8")
    state = {"engine": VERSION, "title": args.title, "genre": args.genre,
             "stage": "BIBLE", "bible_locked": False, "created": now_iso(),
             "audit_runs": [], "history": []}
    log_event(state, "init", args.title)
    save_state(project, state)
    print(f"Proyek '{args.title}' dibuat di {project}")
    print("Tahap: BIBLE — kunci bible dulu sebelum menulis bab.")
    print("Berikutnya:", NEXT_STEP["BIBLE"])
    return 0


# ---------------------------------------------------------------- bible
def bible_problems(project):
    problems = []
    bible = Path(project) / "bible" / "STORY-BIBLE.md"
    if not bible.exists():
        return ["bible/STORY-BIBLE.md tidak ada"]
    text = bible.read_text(encoding="utf-8")
    for section in BIBLE_REQUIRED_SECTIONS:
        if section.lower() not in text.lower():
            problems.append(f"Bagian wajib hilang: {section}")
    for rel in BIBLE_FILES:
        f = Path(project) / rel
        if not f.exists():
            problems.append(f"Berkas bible hilang: {rel}")
        elif PLACEHOLDER.search(f.read_text(encoding="utf-8")):
            problems.append(f"Masih ada placeholder [ISI]/TODO di {rel}")
    if word_count(text) < 300:
        problems.append(f"Story Bible terlalu tipis ({word_count(text)} kata, min 300)")
    return problems


def cmd_bible_check(args):
    state = load_state(args.dir)
    problems = bible_problems(args.dir)
    if problems:
        print("BIBLE: FAIL — belum boleh menulis bab.")
        for p in problems:
            print(" -", p)
        return 1
    print("BIBLE: PASS — lengkap, tanpa placeholder.")
    if args.lock:
        state["bible_locked"] = True
        if state["stage"] == "BIBLE":
            state["stage"] = "TULIS"
        log_event(state, "bible_locked")
        save_state(args.dir, state)
        print("Bible TERKUNCI. Tahap -> TULIS.")
        print("Berikutnya:", NEXT_STEP["TULIS"])
    return 0


# ---------------------------------------------------------------- gate
def gate_report(path):
    """Cek deterministik. Return (fail_list, warn_list, stats)."""
    fails, warns, stats = [], [], []
    chs = chapters_in(path)
    if not chs:
        return [f"Tidak ada berkas bab-*.md/.txt di {path}"], [], []
    nums = [n for n, _ in chs if n is not None]
    if nums:
        missing = [n for n in range(min(nums), max(nums) + 1) if n not in nums]
        dupes = sorted({n for n in nums if nums.count(n) > 1})
        if missing:
            fails.append(f"Nomor bab bolong: {missing}")
        if dupes:
            fails.append(f"Nomor bab ganda: {dupes}")
    titles = {}
    for num, f in chs:
        text = f.read_text(encoding="utf-8", errors="replace")
        wc = word_count(text)
        stats.append((num, f.name, wc))
        for i, line in enumerate(text.splitlines(), 1):
            if BANNED_FORMULA.search(line):
                fails.append(f"{f.name}:{i} formula terlarang 'bukan…melainkan'")
            if PLACEHOLDER.search(line):
                warns.append(f"{f.name}:{i} placeholder/TODO tertinggal")
        melainkan = len(re.findall(r"\bmelainkan\b", text, re.I))
        if melainkan:
            warns.append(f"{f.name}: kata 'melainkan' x{melainkan} (Founder melarang formulanya; periksa)")
        first = next((l.strip("# ").strip() for l in text.splitlines() if l.strip()), "")
        if first in titles:
            warns.append(f"Judul bab sama: '{first}' di {titles[first]} dan {f.name}")
        titles[first] = f.name
        if wc < 300:
            warns.append(f"{f.name}: hanya {wc} kata (bab sangat pendek)")
    return fails, warns, stats


def cmd_gate(args):
    fails, warns, stats = gate_report(args.path)
    total = sum(w for _, _, w in stats)
    print(f"GATE {args.path}: {len(stats)} bab, {total:,} kata")
    for num, name, wc in stats:
        print(f"  bab {num}: {name} — {wc:,} kata")
    for w in warns:
        print("  WARN:", w)
    if fails:
        print("GATE: FAIL")
        for f_ in fails:
            print("  FAIL:", f_)
        return 1
    print("GATE: PASS" + (" (dengan peringatan)" if warns else ""))
    return 0


# ---------------------------------------------------------------- audit
def verdict(score):
    if score <= 4.0:
        return "KHAS — layak lanjut sesudah perbaikan terarah"
    if score <= 5.0:
        return "LAYAK DENGAN REVISI TERARAH"
    if score <= 6.5:
        return "GENERIK — revisi substantif dulu sebelum lanjut"
    return "FAIL GENERIK — jangan lanjut sebelum rombak"


def run_auditor(source, outdir):
    outdir = Path(outdir)
    if outdir.exists() and any(outdir.iterdir()):
        sys.exit(f"Folder hasil {outdir} sudah berisi; pilih folder baru.")
    t0 = time.time()
    proc = subprocess.run(
        [sys.executable, str(AUDITOR), str(source), "-o", str(outdir)],
        capture_output=True, text=True)
    dur = time.time() - t0
    if proc.returncode not in (0, 1) or not (outdir / "audit.json").exists():
        sys.exit(f"Auditor Astra gagal (kode {proc.returncode}):\n"
                 f"{proc.stdout}\n{proc.stderr}")
    data = json.loads((outdir / "audit.json").read_text(encoding="utf-8"))
    return data, dur, proc.stdout.strip()


def summarize_audit(data, source, dur):
    paket = data["paket"]
    aspek = paket["skor_aspek"]
    weakest = sorted(aspek.items(), key=lambda kv: -kv[1])[:3]
    strongest = sorted(aspek.items(), key=lambda kv: kv[1])[:3]
    lines = [
        f"# Ringkasan Audit NovelOS — {source}",
        f"Waktu: {now_iso()} · Auditor: Astra Auditor Lokal {data['versi']} "
        f"(heuristik, bukan penilaian editorial) · Durasi alat: {dur:.1f} dtk",
        "",
        f"**Skor generik paket: {paket['skor_total']:.2f}/10** "
        f"(semakin rendah semakin khas) — {verdict(paket['skor_total'])}",
        f"Bab terbaca: {paket['jumlah_bab']} · Kata: {paket['kata']:,} · "
        f"Novel: {paket.get('jumlah_novel', len(data['novel']))}",
        "",
        "## Per novel",
    ]
    for n in data["novel"]:
        lines.append(f"- {n['judul']}: **{n['skor_total']:.2f}/10** "
                     f"({n['jumlah_bab']} bab) — {verdict(n['skor_total'])}")
    counts = [n["jumlah_bab"] for n in data["novel"]]
    if len(counts) > 1 and min(counts) == 1 and max(counts) >= 5:
        lines.append("- ⚠️ Ada kelompok 1 bab di antara novel panjang — "
                     "kemungkinan berkas pendukung (mis. HASIL/PROMPT) ikut "
                     "terhitung. Paketkan ulang hanya folder bab, lalu audit lagi.")
    lines += ["", "## Aspek terlemah (skor tertinggi = paling generik)"]
    lines += [f"- {k}: {v:.2f}" for k, v in weakest]
    lines += ["", "## Aspek terkuat"]
    lines += [f"- {k}: {v:.2f}" for k, v in strongest]
    periksa = [t for t in paket.get("temuan", []) if t.get("arah") == "periksa"]
    lines += ["", f"## Temuan 'periksa' lintas paket ({len(periksa)})"]
    lines += [f"- [{data['aspek'][t['aspek']-1]}] {t['uraian']}"
              for t in periksa[:15]]
    if data.get("peringatan"):
        lines += ["", "## Peringatan alat"] + [f"- {p}" for p in data["peringatan"]]
    lines += ["", "> Skor alat menandai pola permukaan. Keputusan lanjut/revisi "
                  "tetap lewat interogasi editorial + penilaian Astra/Founder."]
    return "\n".join(lines) + "\n"


def cmd_audit(args):
    label = args.label or datetime.now().strftime("%Y%m%d-%H%M%S")
    outdir = Path(args.output) if args.output else ROOT / "runs" / label
    data, dur, stdout = run_auditor(args.path, outdir)
    summary = summarize_audit(data, args.path, dur)
    (outdir / "RINGKASAN-AUDIT.md").write_text(summary, encoding="utf-8")
    record = {"label": label, "at": now_iso(), "source": str(args.path),
              "outdir": str(outdir), "score": data["paket"]["skor_total"],
              "aspek": data["paket"]["skor_aspek"],
              "novel": {n["judul"]: n["skor_total"] for n in data["novel"]},
              "duration_s": round(dur, 2)}
    (outdir / "run.json").write_text(json.dumps(record, indent=2) + "\n",
                                     encoding="utf-8")
    print(stdout)
    print()
    print(summary)
    print(f"Hasil lengkap: {outdir}/ (laporan.html, audit.json, skor.csv, bukti.csv)")
    # catat ke state proyek bila path adalah proyek NovelOS
    if state_path(args.path).exists():
        state = load_state(args.path)
        state["audit_runs"].append(record)
        if state["stage"] in ("TULIS", "GATE"):
            state["stage"] = "AUDIT"
        log_event(state, "audit", f"{label} skor {record['score']}")
        save_state(args.path, state)
    return 0


def load_run(path):
    p = Path(path)
    f = p / "run.json" if p.is_dir() else p
    if f.name == "audit.json" or (p.is_dir() and not (p / "run.json").exists()):
        data = json.loads((p / "audit.json").read_text(encoding="utf-8"))
        return {"label": p.name, "score": data["paket"]["skor_total"],
                "aspek": data["paket"]["skor_aspek"],
                "novel": {n["judul"]: n["skor_total"] for n in data["novel"]}}
    return json.loads(f.read_text(encoding="utf-8"))


def cmd_compare(args):
    a, b = load_run(args.before), load_run(args.after)
    print(f"COMPARE {a['label']} -> {b['label']} (turun = makin khas)")
    print(f"Paket: {a['score']:.2f} -> {b['score']:.2f} "
          f"({b['score']-a['score']:+.2f})")
    for judul in sorted(set(a["novel"]) | set(b["novel"])):
        if judul in a["novel"] and judul in b["novel"]:
            print(f"  {judul}: {a['novel'][judul]:.2f} -> {b['novel'][judul]:.2f} "
                  f"({b['novel'][judul]-a['novel'][judul]:+.2f})")
    for aspek in a["aspek"]:
        if aspek in b["aspek"]:
            d = b["aspek"][aspek] - a["aspek"][aspek]
            flag = "  <-- memburuk" if d >= 0.3 else ""
            print(f"  {aspek}: {a['aspek'][aspek]:.2f} -> {b['aspek'][aspek]:.2f} ({d:+.2f}){flag}")
    return 0


# ---------------------------------------------------------------- interogasi
def cmd_interrogate(args):
    run = Path(args.run)
    data = json.loads((run / "audit.json").read_text(encoding="utf-8"))
    aspek = data["paket"]["skor_aspek"]
    weakest = sorted(aspek.items(), key=lambda kv: -kv[1])[:3]
    periksa = [t for t in data["paket"].get("temuan", [])
               if t.get("arah") == "periksa"][:10]
    lines = [
        "# Interogasi Editorial — hasil audit " + run.name,
        f"Dibuat {now_iso()} oleh NovelOS Engine dari Astra Auditor Lokal.",
        "",
        "Writer: JANGAN merevisi dulu. Jawab tiap pertanyaan, klasifikasikan:",
        "- INTENTIONAL — keputusan kreatif disengaja (tunjukkan dasar + payoff)",
        "- ERROR — kekeliruan tidak disengaja",
        "- UNRESOLVED — belum ada penyelesaian",
        "Jangan pembenaran retrospektif. Bedakan intensi awal vs gagasan baru.",
        "",
        f"Skor paket {data['paket']['skor_total']:.2f}/10. Aspek terlemah: "
        + ", ".join(f"{k} {v:.2f}" for k, v in weakest),
        "",
        "## Pertanyaan",
    ]
    n = 0
    for k, v in weakest:
        n += 1
        lines.append(f"{n}. Aspek '{k}' skor {v:.2f}. Pola apa yang berulang, "
                     f"apakah disengaja, dan apa payoff-nya?")
    for t in periksa:
        n += 1
        lines.append(f"{n}. [{data['aspek'][t['aspek']-1]}] {t['uraian']} "
                     f"— disengaja, error, atau belum selesai?")
    n += 1
    lines.append(f"{n}. Apakah seluruh misteri sudah punya penyelesaian di "
                 f"bible terkunci, atau masih improvisasional?")
    n += 1
    lines.append(f"{n}. Adakah foreshadowing/simbolisme/keputusan kreatif "
                 f"lain yang belum dipahami auditor?")
    lines += ["", "Sesudah Founder mengevaluasi jawaban: writer bebas "
                  "menyelesaikan rancangan, keputusan baru ditandai "
                  "[PENGEMBANGAN SETELAH INTEROGASI]. Belum boleh submission."]
    out = run / "INTEROGASI-EDITORIAL.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\nTersimpan: {out}")
    return 0


# ---------------------------------------------------------------- package
def cmd_package(args):
    out = Path(args.output)
    entries = []  # (arcname, Path)
    for raw in args.path:
        src = Path(raw)
        if src.is_dir():
            for f in sorted(src.rglob("*")):
                if f.is_file() and ".novelos" not in f.parts \
                   and f.suffix.lower() in (".md", ".txt", ".json", ".csv"):
                    entries.append((f"{src.name}/{f.relative_to(src)}", f))
        elif src.is_file():
            entries.append((src.name, src))
    if not entries:
        sys.exit(f"Tidak ada berkas untuk dipaket dari {args.path}")
    files = entries
    manifest = []
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for arc, f in entries:
            data = f.read_bytes()
            manifest.append({"file": arc, "bytes": len(data),
                             "sha256": hashlib.sha256(data).hexdigest()})
            z.writestr(arc, data)
        z.writestr("MANIFEST-NOVELOS.json", json.dumps(
            {"created": now_iso(), "source": args.path, "files": manifest},
            indent=2))
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    print(f"Paket: {out} ({out.stat().st_size:,} byte, {len(files)} berkas)")
    print(f"SHA-256 paket: {digest}")
    print("Cocokkan hash ini sebelum kirim — jangan sampai paket lama terkirim.")
    return 0


# ---------------------------------------------------------------- status/stage
def cmd_status(args):
    state = load_state(args.dir)
    chs = chapters_in(Path(args.dir) / "bab") or chapters_in(args.dir)
    print(f"{state['title']} · tahap {state['stage']} · "
          f"bible {'TERKUNCI' if state['bible_locked'] else 'belum terkunci'} · "
          f"{len(chs)} bab · {len(state['audit_runs'])} run audit")
    if state["audit_runs"]:
        last = state["audit_runs"][-1]
        print(f"Audit terakhir: {last['label']} skor {last['score']:.2f}/10")
    print("Berikutnya:", NEXT_STEP[state["stage"]])
    return 0


def cmd_stage(args):
    state = load_state(args.dir)
    target = args.stage.upper()
    if target not in STAGES:
        sys.exit(f"Tahap tidak dikenal. Pilihan: {', '.join(STAGES)}")
    if target != "BIBLE" and not state["bible_locked"]:
        sys.exit("DITOLAK: bible belum terkunci. Bible dulu, baru menulis.")
    if target == "REVIEW_FOUNDER" and not state["audit_runs"]:
        sys.exit("DITOLAK: belum ada run audit. Audit dulu sebelum review Founder.")
    state["stage"] = target
    log_event(state, "stage", target)
    save_state(args.dir, state)
    print(f"Tahap -> {target}. Berikutnya: {NEXT_STEP[target]}")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="novelos",
                                description=f"NovelOS Engine {VERSION} (EXPERIMENTAL)")
    p.add_argument("--versi", action="version", version=f"NovelOS Engine {VERSION}")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="Buat proyek baru (tahap BIBLE)")
    s.add_argument("dir"); s.add_argument("--title", required=True)
    s.add_argument("--genre", default="")
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("bible-check", help="Periksa kelengkapan bible")
    s.add_argument("dir"); s.add_argument("--lock", action="store_true")
    s.set_defaults(fn=cmd_bible_check)

    s = sub.add_parser("gate", help="Cek deterministik naskah bab")
    s.add_argument("path"); s.set_defaults(fn=cmd_gate)

    s = sub.add_parser("audit", help="Audit generik Astra Auditor Lokal")
    s.add_argument("path"); s.add_argument("-o", "--output")
    s.add_argument("--label")
    s.set_defaults(fn=cmd_audit)

    s = sub.add_parser("compare", help="Bandingkan dua run audit")
    s.add_argument("before"); s.add_argument("after")
    s.set_defaults(fn=cmd_compare)

    s = sub.add_parser("interrogate", help="Buat interogasi editorial dari run audit")
    s.add_argument("run"); s.set_defaults(fn=cmd_interrogate)

    s = sub.add_parser("package", help="ZIP paket + manifest SHA-256")
    s.add_argument("path", nargs="+"); s.add_argument("-o", "--output", required=True)
    s.set_defaults(fn=cmd_package)

    s = sub.add_parser("status", help="Status proyek")
    s.add_argument("dir"); s.set_defaults(fn=cmd_status)

    s = sub.add_parser("stage", help="Pindah tahap (dengan gerbang)")
    s.add_argument("dir"); s.add_argument("stage")
    s.set_defaults(fn=cmd_stage)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
