#!/usr/bin/env python3
"""split | check | build | auto. Stdlib saja."""
import json, os, re, sys, argparse, pathlib, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = {"wide", "medium", "close-up", "insert"}
RATIOS = {"9:16", "3:4", "1:1", "16:9"}
ABSTRACT = r"\b(feels?|feeling|seems?|as if|like a|like the|memory of|realizes?|thinks?|remembers?)\b"
STYLE = "Korean manhwa webtoon panel, full color, clean linework, cel shading"

def norm(s):
    for a, b in ("“\"", "”\"", "‘'", "’'", "*\0", "_\0"):
        s = s.replace(a, "" if b == "\0" else b)
    return " ".join(s.split()).lower()

def paragraphs(text):
    return [" ".join(x.split()) for x in re.split(r"\n\s*\n", text.strip())
            if x.strip() and not x.lstrip().startswith("#") and x.strip() not in ("***", "---")]

def load(d, name):
    return json.loads((d / name).read_text(encoding="utf-8"))

def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")

def split(chapter, d):
    d.mkdir(parents=True, exist_ok=True)
    ps = paragraphs(pathlib.Path(chapter).read_text(encoding="utf-8"))
    if not ps: sys.exit("Bab kosong")
    dump(d / "paragraphs.json", ps)
    (d / "paragraf.txt").write_text("\n\n".join(f"[{i}] {p}" for i, p in enumerate(ps, 1)), encoding="utf-8")
    if not (d / "bible.json").exists():
        dump(d / "bible.json", {"style": STYLE, "characters": {}, "places": {}})
    print(f"{len(ps)} paragraf -> {d}/paragraf.txt")

def check_panels(ps, bible, data, partial=None, target=0):
    """partial=(awal,akhir) untuk memeriksa satu potongan bab."""
    err, warn, covered, seen, last = [], [], set(), set(), 0
    lo, hi = partial or (1, len(ps))
    for i, x in enumerate(data.get("panels", []), 1):
        e = lambda m: err.append(f"panel {i}: {m}")
        need = {"p", "evidence", "place", "time", "characters", "shot", "ratio", "direction", "text"}
        if not isinstance(x, dict) or need - set(x):
            e(f"field kurang {sorted(need - set(x)) if isinstance(x, dict) else 'bukan objek'}"); continue
        nums = x["p"]
        if not nums or any(type(n) is not int or not lo <= n <= hi for n in nums):
            e(f"nomor paragraf harus {lo}-{hi}"); continue
        src = norm(" ".join(ps[n - 1] for n in nums))
        if min(nums) < last: e("urutan mundur dari bab")
        last = min(nums); covered.update(nums)
        if len(norm(x["evidence"])) < 8 or norm(x["evidence"]) not in src: e("evidence bukan kutipan persis paragrafnya")
        for t in x["text"]:
            if norm(t).strip('" ') not in src: e(f"teks tidak ada di paragraf: {t[:40]}")
        if x["place"] not in bible["places"]: e(f"lokasi '{x['place']}' tidak ada di bible")
        for c in x["characters"]:
            if c not in bible["characters"]: e(f"tokoh '{c}' tidak ada di bible")
        if x["shot"] not in SHOTS: e("shot tidak dikenal")
        if x["ratio"] not in RATIOS: e("ratio tidak dikenal")
        if not x["time"].strip(): e("time kosong")
        d = x["direction"]
        if len(d.split()) < 15: e("direction terlalu pendek (<15 kata)")
        if m := re.search(ABSTRACT, d, re.I): e(f"'{m[0]}' tidak bisa digambar")
        if norm(d) in seen: e("direction duplikat")
        seen.add(norm(d))
        if len(nums) > 3: warn.append(f"panel {i}: memadatkan {len(nums)} paragraf")
    need_n = int(0.8 * target * (hi - lo + 1) / len(ps))
    if len(data.get("panels", [])) < need_n:
        err.append(f"hanya {len(data.get('panels', []))} panel, minimal {need_n}: pecah aksi, tambah reaksi dan establishing")
    skip = {int(k): v for k, v in data.get("skip", {}).items()}
    for n, why in skip.items():
        if len(str(why).split()) < 2: err.append(f"skip {n}: alasan kosong")
    missing = [n for n in range(lo, hi + 1) if n not in covered and n not in skip]
    if missing: err.append(f"paragraf belum digambar/di-skip: {missing}")
    if len(skip) > 0.25 * (hi - lo + 1): warn.append(f"{len(skip)} paragraf di-skip (>25%)")
    pn = [x for x in data.get("panels", []) if isinstance(x, dict)]
    for i in range(len(pn) - 3):
        if len({x.get("shot") for x in pn[i:i+4]}) == 1: warn.append(f"panel {i+1}-{i+4}: shot sama terus")
    used = norm(" ".join(t for x in pn for t in x.get("text", [])))
    for n in range(lo, hi + 1):
        for q in re.findall(r'"([^"]{3,})"', norm(ps[n - 1])):
            if q not in used: warn.append(f"dialog paragraf {n} belum masuk lettering: {q[:40]}")
    return err, warn

def target_of(d):
    """target.json -> (jumlah episode, total panel)"""
    if not (d / "target.json").exists(): return 1, 0
    t = load(d, "target.json")
    return t["episodes"], t["episodes"] * t["panels_per_episode"]

def cuts(panels, n):
    """Indeks akhir tiap episode: titik 'hook' terdekat dari pembagian rata."""
    ends, start = [], 0
    for k in range(1, n):
        ideal = round(len(panels) * k / n)
        near = [i + 1 for i, x in enumerate(panels) if x.get("hook") is True and i + 1 > start and abs(i + 1 - ideal) <= len(panels) // (4 * n)]
        start = min(near, key=lambda i: abs(i - ideal)) if near else ideal
        ends.append(start)
    return ends + [len(panels)]

def check(d, quiet=False):
    err, warn = check_panels(load(d, "paragraphs.json"), load(d, "bible.json"), load(d, "panels.json"), target=target_of(d)[1])
    for w in warn: print("PERINGATAN", w)
    for e in err: print("ERROR", e)
    if err: sys.exit(f"CHECK GAGAL: {len(err)} error")
    if not quiet: print("CHECK LOLOS")

def build(d):
    check(d, quiet=True)
    b, data = load(d, "bible.json"), load(d, "panels.json")
    out, let = ["# Prompt panel"], ["# Lettering"]
    ends = cuts(data["panels"], target_of(d)[0])
    for i, x in enumerate(data["panels"], 1):
        if i == 1 or i - 1 in ends:
            ep = sum(1 for c in ends if c < i) + 1
            out.append(f"\n# Episode {ep}"); let.append(f"\n# Episode {ep}")
        pid = f"P{i:03d}"
        body = [x["direction"]] + [b["characters"][c] for c in x["characters"]] + [
            f"Setting: {b['places'][x['place']]}. Time and light: {x['time']}.", b["style"] + ".",
            "One single panel, no text, letters or speech bubbles. Keep the upper area uncluttered."]
        out += [f"\n## {pid} · {x['ratio']} · referensi: {', '.join(x['characters'] + [x['place']])} · paragraf {x['p']}",
                "```", *body, "```"]
        if x["text"]: let += [f"\n## {pid}"] + [f"- {t}" for t in x["text"]]
    (d / "PROMPT.md").write_text("\n".join(out), encoding="utf-8")
    (d / "LETTERING.md").write_text("\n".join(let), encoding="utf-8")
    print(f"{len(data['panels'])} panel -> {d}/PROMPT.md, LETTERING.md")

# ---------- mode otomatis (API kompatibel OpenAI) ----------
def ask(system, user):
    base = os.environ.get("LLM_BASE_URL", "").rstrip("/")
    model, key = os.environ.get("LLM_MODEL"), os.environ.get("LLM_API_KEY", "")
    if not base or not model: sys.exit("Set LLM_BASE_URL, LLM_MODEL, LLM_API_KEY")
    req = urllib.request.Request(base + "/chat/completions", json.dumps({"model": model, "temperature": 0.4,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}).encode(),
        {"Content-Type": "application/json", "Authorization": "Bearer " + key})
    with urllib.request.urlopen(req, timeout=300) as r:
        s = json.load(r)["choices"][0]["message"]["content"]
    return json.loads(s[s.index("{"):s.rindex("}") + 1])

def auto(d, chunk, tries):
    ps, b = load(d, "paragraphs.json"), load(d, "bible.json")
    rules = (ROOT / "references/format.md").read_text(encoding="utf-8")
    number = lambda a, z: "\n".join(f"[{n}] {ps[n-1]}" for n in range(a, z + 1))
    if not (d / "bible.approved").exists():
        new = ask("Balas hanya JSON bible.json.\n" + rules,
                  f"Bible sekarang:\n{json.dumps(b, ensure_ascii=False)}\nTambahkan tokoh/lokasi dari bab ini:\n{number(1, len(ps))}")
        for k in ("characters", "places"):
            b[k] = {**new.get(k, {}), **b[k]}   # entri lama tidak pernah ditimpa
        dump(d / "bible.json", b)
        sys.exit(f"Periksa {d}/bible.json, lalu buat file kosong {d}/bible.approved dan jalankan auto lagi.")
    panels, skip = [], {}
    total = target_of(d)[1]
    for a in range(1, len(ps) + 1, chunk):
        z, feedback = min(a + chunk - 1, len(ps)), ""
        for _ in range(tries):
            try:
                r = ask("Kamu storyboard artist. Balas hanya JSON panels.json.\n" + rules,
                    f"BIBLE:\n{json.dumps(b, ensure_ascii=False)}\nPANEL SEBELUMNYA:\n{json.dumps(panels[-3:], ensure_ascii=False)}\n"
                    f"GAMBAR PARAGRAF {a}-{z}:\n{number(a, z)}\nBUAT SEKITAR {round(total * (z - a + 1) / len(ps)) or 'secukupnya'} PANEL.\n{feedback}")
                err, _ = check_panels(ps, b, r, (a, z), total)
            except (ValueError, KeyError, TypeError, AttributeError) as ex:
                r, err = None, [f"JSON tidak valid: {ex}"]
            if not err: break
            feedback = f"Hasil sebelumnya:\n{json.dumps(r, ensure_ascii=False)}\nPerbaiki error ini:\n" + "\n".join(err)
        else:
            sys.exit(f"Paragraf {a}-{z} tetap gagal: {err}")
        panels += r["panels"]; skip.update(r.get("skip", {}))
        dump(d / "panels.json", {"panels": panels, "skip": skip})
        print(f"paragraf {a}-{z} ok, total {len(panels)} panel")
    build(d)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["split", "check", "build", "auto"])
    ap.add_argument("path", help="file bab (split) atau folder kerja")
    ap.add_argument("-o", default="kerja")
    ap.add_argument("--chunk", type=int, default=15)
    ap.add_argument("--tries", type=int, default=3)
    a = ap.parse_args()
    if a.cmd == "split": split(a.path, pathlib.Path(a.o))
    elif a.cmd == "auto": auto(pathlib.Path(a.path), a.chunk, a.tries)
    else: {"check": check, "build": build}[a.cmd](pathlib.Path(a.path))
