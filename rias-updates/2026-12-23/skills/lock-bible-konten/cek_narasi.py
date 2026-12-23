#!/usr/bin/env python3
"""Pemeriksaan kebaruan narasi writer konten (Lock Bible Konten).

Keputusan: LOLOS / TAHAN / DITOLAK.
- DITOLAK: unsur khas terdaftar terulang, atau tumpang-tindih frasa
  4-kata >= 0.25 terhadap satu narasi registry, atau formula terlarang.
- TAHAN: tumpang-tindih 0.10-0.25 (parafrase tipis dicurigai, nilai manual).
- LOLOS: di bawah itu dan tanpa unsur khas/formula terlarang.
Stdlib saja, offline.
"""
import argparse, json, re, sys, unicodedata

TERLARANG = ["melainkan"]
STOP = set("yang dan di ke dari untuk kamu aku ia dia ini itu dengan pada adalah tidak akan sudah hanya lalu atau juga saat ketika sebelum sesudah karena tetapi namun jadi ada bisa".split())

def norm(teks):
    teks = unicodedata.normalize("NFKD", teks.lower())
    teks = re.sub(r"[^a-z0-9\s]", " ", teks)
    return re.sub(r"\s+", " ", teks).strip()

def ngram(kata, n=4):
    return {" ".join(kata[i:i+n]) for i in range(max(0, len(kata)-n+1))}

def cek(registry, kandidat):
    k_norm = norm(kandidat)
    k_kata = k_norm.split()
    k_gram = ngram(k_kata)
    temuan = []
    for kata in TERLARANG:
        if re.search(rf"\b{kata}\b", k_norm):
            temuan.append({"jenis": "formula_terlarang", "detail": kata})
    if re.search(r"\bbukan\b[^.]{0,60}\bmelainkan\b", kandidat.lower()):
        temuan.append({"jenis": "formula_terlarang", "detail": "bukan X melainkan Y"})
    skor_tertinggi, lawan, kata_isi_tertinggi = 0.0, None, 0.0
    k_isi = {k for k in k_kata if k not in STOP and len(k) > 2}
    for nar in registry["narasi"]:
        for unsur in nar.get("unsur_khas", []):
            if norm(unsur) in k_norm:
                temuan.append({"jenis": "unsur_khas_terulang",
                               "id": nar["id"], "detail": unsur})
        r_gram = ngram(norm(nar["teks"]).split())
        if k_gram and r_gram:
            skor = len(k_gram & r_gram) / len(k_gram)
            if skor > skor_tertinggi:
                skor_tertinggi, lawan = skor, nar["id"]
        r_isi = {k for k in norm(nar["teks"]).split()
                 if k not in STOP and len(k) > 2}
        if k_isi and r_isi:
            kata_isi_tertinggi = max(kata_isi_tertinggi,
                                     len(k_isi & r_isi) / len(k_isi))
    if temuan or skor_tertinggi >= 0.25:
        keputusan = "DITOLAK"
    elif skor_tertinggi >= 0.10 or kata_isi_tertinggi >= 0.30:
        keputusan = "TAHAN"
    else:
        keputusan = "LOLOS"
    return {"keputusan": keputusan,
            "tumpang_tindih_frasa4": round(skor_tertinggi, 3),
            "tumpang_tindih_kata_isi": round(kata_isi_tertinggi, 3),
            "melawan": lawan, "temuan": temuan,
            "kata_kandidat": len(k_kata)}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--registry", required=True)
    p.add_argument("--kandidat", required=True)
    a = p.parse_args()
    registry = json.load(open(a.registry, encoding="utf-8"))
    kandidat = open(a.kandidat, encoding="utf-8").read()
    hasil = cek(registry, kandidat)
    print(json.dumps(hasil, ensure_ascii=False, indent=2))
    sys.exit(0 if hasil["keputusan"] == "LOLOS" else 1)

if __name__ == "__main__":
    main()
