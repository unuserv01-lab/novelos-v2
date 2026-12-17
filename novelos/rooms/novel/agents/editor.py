"""Editor agent (Fase 2): separate from the Writer.

(a) Deterministic checks on the draft text: unknown characters/locations,
name changes (a near-miss spelling of a Story Bible name), chapter length
vs the per-project target.
(b) LLM critique (via the text provider interface; a fake provider in tests):
continuity + quality.

Output: pass/fail + issue list. A failed review sends the draft back to
the Writer; the loop is bounded by the pipeline (max_regen).
"""

from __future__ import annotations

import difflib
import json
import re

from novelos.rooms.novel.texting import complete_novel_json, word_count

# Mid-sentence capitalised words that are NOT names (pronouns, honorifics,
# deities, the word "Bab"). Sentence-initial words are ignored by the
# extractor unless they match a Story Bible name, so ordinary sentence
# starters never need to be listed here.
_STOPWORDS = {
    "Saya", "Aku", "Kamu", "Dia", "Ia", "Mereka", "Kami", "Kita", "Beliau",
    "Tuan", "Nyonya", "Bapak", "Ibu", "Saudara", "Tuhan", "Allah", "Bab",
}

# A mentioned name preceded by one of these is read as a place, else a person.
_LOCATION_PREPS = {"di", "ke", "dari", "menuju"}

# Honorifics / forms of address (lowercase). A capitalised token that only
# ever appears right behind one of these ("Bu Inah", "Mak Iyem",
# "Bang Jum", "Mbah Karwo") is a background figure addressed by title, not
# a canon character being introduced — the noise filter below skips that
# occurrence. The token itself is also never a name ("Mbah", "Bu").
_HONORIFICS = {
    "bu", "pak", "mas", "mbak", "kak", "bang", "om", "tante", "nyonya",
    "tuan", "saudara", "bapak", "ibu", "mak", "emak", "mbok", "kang",
    "teh", "aa", "abang", "adik", "kakak", "nenek", "kakek", "mbah",
    "nona", "nyai", "juragan", "nak", "dek", "dik", "bibi", "paman",
    "uwak", "romo", "den", "ndoro", "gusti", "cuy", "bro", "datuk",
    "encik",
}

# Ordinary Indonesian words (lowercase) that prose capitalises mid-sentence:
# after a quote or colon, at the start of a quoted utterance, for emphasis,
# or on a poster/sign. None of these is a person's or place's name. The
# list is deliberately broad — a capitalised token is guilty of being a
# name only when it is NOT an everyday word. Bible character/location
# names are resolved before this list is consulted, so a real name that
# happens to look like a common word ("Sari", "Mayang") still resolves to
# its character.
_COMMON_WORDS = {
    # pronouns, discourse, connectors
    "saya", "aku", "kamu", "dia", "ia", "mereka", "kami", "kita",
    "beliau", "gue", "lo", "lu", "elu", "ente", "ane", "anda", "kalian",
    "kau", "engkau", "dikau", "situ", "sini", "sana", "yang", "itu",
    "ini", "tersebut", "sendiri", "masing", "semua", "segala", "setiap",
    "beberapa", "banyak", "sedikit", "seluruh", "segenap", "dan", "atau",
    "tapi", "tetapi", "namun", "kalau", "jika", "jikalau", "karena",
    "sebab", "maka", "lalu", "kemudian", "justru", "bahkan", "malah",
    "padahal", "meskipun", "walaupun", "supaya", "agar", "sehingga",
    "sampai", "ketika", "saat", "setelah", "sebelum", "sesudah",
    "sambil", "sementara", "akhirnya", "ternyata", "sebenarnya",
    "mungkin", "pasti", "tentu", "jelas", "memang", "bukan", "tidak",
    "jangan", "belum", "sudah", "sedang", "akan", "harus", "bisa",
    "boleh", "mau", "ingin", "suka", "tahu", "ingat", "lupa", "lihat",
    "dengar", "rasa", "pikir", "kata", "bilang", "tanya", "jawab",
    "cerita", "sebut", "panggil", "anggap", "kira", "duga", "harap",
    "yakin", "percaya", "ragu", "heran", "kaget", "senyum", "tertawa",
    "menangis", "diam", "bicara", "ucap", "bisik", "teriak", "jerit",
    "seru", "sapa", "salam", "apa", "siapa", "mana", "kapan", "mengapa",
    "kenapa", "bagaimana", "berapa", "ya", "iya", "oh", "wah", "aduh",
    "astaga", "eh", "hah", "loh", "kok", "sih", "dong", "deh", "lah",
    "pun", "kah", "nih", "tuh", "udah", "dah", "gak", "nggak",
    "enggak", "kagak", "emang", "ke", "dari", "di", "pada", "untuk",
    "dengan", "tanpa", "oleh", "antara", "lewat", "menuju", "sejak",
    "hingga", "demi", "tentang", "soal", "perihal", "mengenai", "per",
    "sebagai", "adalah", "ialah",
    # time
    "pagi", "siang", "sore", "malam", "subuh", "fajar", "senja",
    "tengah", "hari", "minggu", "bulan", "tahun", "abad", "zaman",
    "era", "masa", "waktu", "jam", "menit", "detik", "kemarin",
    "besok", "lusa", "tadi", "nanti", "sekarang", "dulu", "kini",
    "esok", "semalam", "sepekan", "sebulan", "setahun", "senin",
    "selasa", "rabu", "kamis", "jumat", "sabtu", "ahad", "jum",
    # numbers
    "satu", "dua", "tiga", "empat", "lima", "enam", "tujuh",
    "delapan", "sembilan", "sepuluh", "sebelas", "belas", "puluh",
    "ratus", "ribu", "seribu", "juta", "miliar", "triliun", "pertama", "kedua",
    "ketiga", "keempat", "kelima", "keenam", "ketujuh", "kedelapan",
    "kesembilan", "kesepuluh", "setengah", "seperempat", "sepertiga",
    "nol", "kosong",
    # directions / positions
    "atas", "bawah", "depan", "belakang", "samping", "kiri", "kanan",
    "dalam", "luar", "jauh", "dekat", "utara", "selatan", "timur",
    "barat", "ujung", "tepi", "pinggir", "pojok", "sudut", "seberang",
    "sekitar", "arah", "hadap",
    # qualities, states, common verbs
    "baik", "buruk", "bagus", "jelek", "cantik", "tampan", "besar",
    "kecil", "tinggi", "rendah", "panjang", "pendek", "lebar",
    "sempit", "luas", "dangkal", "tebal", "tipis", "berat", "ringan",
    "kuat", "lemah", "cepat", "lambat", "panas", "dingin", "hangat",
    "sejuk", "basah", "kering", "gelap", "terang", "sunyi", "ramai",
    "sepi", "sibuk", "tenang", "gugup", "takut", "berani", "malu",
    "bangga", "sedih", "senang", "marah", "kesal", "lelah", "lapar",
    "haus", "sakit", "sehat", "hidup", "mati", "baru", "lama", "muda",
    "tua", "kaya", "miskin", "mahal", "murah", "gratis", "penting",
    "biasa", "aneh", "lucu", "serius", "santai", "senggang", "pusing",
    "bingung", "gembira", "bahagia", "susah", "aman", "selamat",
    "lolos", "kabur", "lari", "sembunyi", "intip", "curi", "rampok",
    "tipu", "bohong", "jujur", "setia", "khianat", "dendam", "benci",
    "cinta", "sayang", "rindu", "kangen", "kasihan", "iba", "hormat",
    "sopan", "santun", "gengsi", "harga", "diri", "martabat", "sosok",
    "bayangan", "suara", "langkah", "jejak", "pintu", "kunci",
    "rahasia", "misteri", "teka", "teki", "dongeng", "legenda", "mitos",
    "sejarah", "kenangan", "mimpi", "angan", "harapan", "impian",
    "takdir", "nasib", "jodoh", "rezeki", "berkah", "kutukan", "sial",
    "hoki", "untung", "malang", "celaka", "bahaya", "berhasil",
    "dipindahkan", "dipindah", "pindah", "datang", "pergi", "pulang",
    "balik", "masuk", "keluar", "naik", "turun", "duduk", "berdiri", "jalan",
    "berlari", "tidur", "bangun", "makan", "minum", "kerja",
    "belajar", "mengajar", "membaca", "menulis", "menghitung",
    "melihat", "mendengar", "merasa", "berpikir", "berkata",
    "bertanya", "menjawab", "bercerita", "menyebut", "memanggil",
    "menganggap", "mengira", "menduga", "berharap", "tersenyum",
    "tertawa", "menangis", "terdiam", "berbicara", "mengucapkan",
    "berbisik", "berteriak", "menjerit", "berseru", "menyapa",
    "memberi", "mulai", "selesai", "lanjut", "berhenti", "tunggu",
    "cari", "temukan", "dapat", "peroleh", "hilang", "simpan", "bawa",
    "ambil", "taruh", "letak", "pakai", "guna", "butuh", "perlu",
    "cukup", "kurang", "lebih", "sangat", "amat", "begitu", "begini",
    "demikian", "seperti", "bagai", "ibarat", "sesama", "bersama",
    "berdua", "bertiga", "sungsang", "welut", "nyambung", "ingetin",
    "sambung", "hubung", "kait", "sangkut", "paut", "urusan",
    "perkara", "masalah", "hal", "contoh", "nama", "kejadian", "peristiwa", "keadaan",
    "situasi", "kondisi", "suasana", "nuansa", "kesan", "pesan",
    "amanat", "wasiat", "nasihat", "saran", "usul", "ide", "gagasan",
    "pikiran", "pendapat", "pandangan", "sisi", "segi", "aspek",
    "unsur", "elemen", "bagian", "komponen", "faktor", "penyebab",
    "akibat", "dampak", "efek", "hasil", "buah", "karya", "ciptaan",
    "buatan", "bikinan", "produk", "barang", "benda", "alat",
    "perangkat", "mesin", "kendaraan", "motor", "mobil", "sepeda",
    "becak", "delman", "kereta", "bus", "truk", "angkot", "ojek",
    "taksi", "pesawat", "kapal", "perahu", "sampan", "rakit",
    # body, things
    "mata", "hidung", "mulut", "telinga", "tangan", "kaki", "kepala",
    "rambut", "wajah", "muka", "pipi", "bibir", "dagu", "leher", "bahu", "dada",
    "perut", "punggung", "jari", "kuku", "kulit", "darah", "tulang",
    "jantung", "otak", "hati", "jiwa", "raga", "badan", "tubuh", "bau",
    "aroma", "rasa", "warna", "merah", "putih", "hitam", "biru",
    "hijau", "kuning", "coklat", "abu", "oranye", "ungu", "pink",
    "emas", "perak", "besi", "kayu", "batu", "tanah", "air", "api",
    "asap", "debu", "lumpur", "pasir", "kerikil", "daun", "bunga",
    "pohon", "rumput", "akar", "batang", "ranting", "dahan", "semak",
    "duri", "senyum", "senyuman", "tawa", "tangis",
    # people, roles
    "orang", "manusia", "anak", "perempuan", "laki", "wanita", "pria",
    "teman", "kawan", "tetangga", "warga", "rakyat", "penduduk",
    "pegawai", "petugas", "polisi", "tentara", "dokter", "guru",
    "murid", "siswa", "mahasiswa", "dosen", "pedagang", "pembeli",
    "penjual", "tukang", "sopir", "satpam", "bos", "majikan",
    "pembantu", "karyawan", "buruh", "petani", "nelayan", "pengusaha",
    "pejabat", "kepala", "ketua", "anggota", "tamu", "pengunjung",
    "penonton", "pembaca", "penulis", "penyanyi", "aktor", "artis",
    "bayi", "balita", "remaja", "pemuda", "pemudi", "dewasa", "lansia",
    "janda", "duda", "suami", "istri", "ayah", "bunda", "mama", "papa",
    "sepupu", "keponakan", "cucu", "cicit", "mertua", "menantu",
    "ipar", "besan", "saudara", "keluarga", "kerabat", "pemilik",
    "penghuni", "penyewa", "tetamu", "pengemis", "gelandangan",
    "pemulung", "pengepul",
    # places
    "pasar", "gang", "rumah", "gudang", "kantor", "sekolah", "masjid",
    "gereja", "warung", "toko", "kios", "los", "lapak", "terminal",
    "stasiun", "halte", "pelabuhan", "bandara", "jembatan", "sungai",
    "laut", "danau", "gunung", "bukit", "sawah", "ladang", "kebun",
    "taman", "lapangan", "alun", "kota", "desa", "kampung", "dusun",
    "kelurahan", "kecamatan", "kabupaten", "provinsi", "negara",
    "pulau", "pantai", "teluk", "selat", "muara", "bendungan",
    "waduk", "sumur", "kolam", "parit", "selokan", "gorong",
    "trotoar", "tikungan", "perempatan", "prapatan", "simpang",
    "pertigaan", "lampu", "tiang", "pagar", "jendela", "atap",
    "dinding", "lantai", "tangga", "kamar", "dapur", "ruang", "aula",
    "gedung", "blok", "barak", "sel", "penjara", "lapas", "rutan",
    "markas", "pos", "gardu", "pabrik", "bengkel", "garasi",
    "kandang", "sarang", "lubang", "terowongan", "lorong", "koridor",
    "warkop", "kedai", "restoran", "kafe", "hotel", "losmen",
    "wisma", "asrama", "panti", "klinik", "sakit", "puskesmas",
    "apotek", "mal", "plaza", "ruko", "balai", "musala", "pura",
    "vihara", "klenteng", "makam", "kuburan", "tegalan", "belukar",
    "rawa", "paya", "situ", "empang", "tambak", "kali", "pancuran",
    "keran", "bak", "mandi", "jamban", "wc", "loteng", "beranda",
    "teras", "halaman", "pekarangan", "gerbang", "gapura", "tugu",
    "patung", "monumen", "prasasti", "kuala",
    # food, market
    "nasi", "roti", "kopi", "teh", "susu", "gula", "garam", "minyak",
    "jelantah", "sabun", "ikan", "daging", "ayam", "telur", "sayur",
    "beras", "jagung", "singkong", "ubi", "kentang", "bawang",
    "cabai", "tomat", "jeruk", "pisang", "mangga", "kelapa", "kacang",
    "tempe", "tahu", "soto", "bakso", "mie", "gado", "pecel",
    "rawon", "rendang", "sate", "gorengan", "kerupuk", "kue", "es",
    "jus", "bir", "rokok", "kretek", "ote", "onde", "klepon",
    "getuk", "cenil", "lupis", "lemper", "arem", "lontong",
    "ketupat", "opor", "lodeh", "gudeg", "geprek", "penyet",
    "lalapan", "sambal", "kecap", "saus", "cuka", "merica",
    "ketumbar", "kunyit", "jahe", "lengkuas", "sereh", "salam",
    "wortel", "kol", "sawi", "bayam", "kangkung", "buncis", "labu",
    "timun", "terong", "pare", "oyong", "gambas",
    # money, admin
    "uang", "rupiah", "harga", "bayar", "beli", "jual", "tawar",
    "rugi", "utang", "modal", "gaji", "upah", "pajak", "denda",
    "tilang", "ktp", "sim", "kk", "npwp", "nik", "rt", "rw", "sd",
    "smp", "sma", "sk", "surat", "dokumen", "berkas", "formulir",
    "daftar", "nomor", "alamat", "telepon", "hp", "kartu",
    "rekening", "bank", "atm", "transfer", "tunai", "cicilan",
    "kredit", "debit", "tabungan", "deposito", "asuransi", "dana",
    "bantuan", "subsidi", "jatah", "kuota", "sampel", "audit",
    "konsumsi", "belanja", "utilitas", "indeks", "skor", "data",
    "sensor", "sistem", "program", "dinas", "lurah", "camat",
    "bupati", "wali", "gubernur", "menteri", "presiden", "dewan",
    "rapat", "sidang", "musyawarah", "pemilu", "pilkada", "partai",
    "ormas", "yayasan", "lembaga", "instansi", "perusahaan",
    "usaha", "dagang", "bisnis", "ekonomi", "saham", "investasi",
    "proyek", "kontrak", "tender", "lelang", "izin", "lisensi",
    "sertifikat", "ijazah", "rapor", "nilai", "ujian", "tes",
    "seleksi", "wawancara", "lowongan", "pekerjaan", "profesi",
    "jabatan", "pangkat", "golongan", "eselon", "kades", "kadus",
}

# Real-world Indonesian place names (lowercase). A story set in Indonesia
# that mentions a real district or city is using shared geography, not
# inventing a canon location — so these are never unknown locations.
# Multi-word districts mostly decompose into common words already
# ("Kebon Jeruk" = kebon + jeruk); this set holds the single-token ones.
_GEO_WORDS = {
    "cilincing", "koja", "priok", "penjaringan", "cengkareng", "tebet",
    "menteng", "gambir", "senen", "cakung", "jagakarsa", "cilandak",
    "pancoran", "mampang", "setiabudi", "kemayoran", "tambora",
    "grogol", "palmerah", "kembangan", "kalideres", "cipayung",
    "ciracas", "makasar", "matraman", "pulogadung", "jatinegara",
    "cempaka", "bandung", "surabaya", "medan", "semarang",
    "yogyakarta", "jogja", "makassar", "palembang", "bekasi",
    "tangerang", "depok", "bogor", "malang", "solo", "surakarta",
    "denpasar", "balikpapan", "samarinda", "pontianak", "manado",
    "padang", "pekanbaru", "batam", "cirebon", "purwokerto",
    "magelang", "salatiga", "madiun", "kediri", "jember",
    "banyuwangi", "tasikmalaya", "sukabumi", "cianjur", "garut",
    "sumedang", "purwakarta", "karawang", "serang", "cilegon",
    "pandeglang", "lebak", "majalengka", "indramayu", "subang",
    "kuningan", "ciamis", "banjar", "cibinong", "cimahi", "cikarang",
    "cibubur", "cinere", "sawangan", "bojonggede", "cilebut",
    "margonda", "klaten", "boyolali", "sukoharjo", "karanganyar",
    "wonogiri", "sragen", "ngawi", "ponorogo", "trenggalek",
    "tulungagung", "blitar", "lumajang", "probolinggo", "pasuruan",
    "mojokerto", "sidoarjo", "gresik", "lamongan", "tuban",
    "bojonegoro", "rembang", "pati", "kudus", "jepara", "demak",
    "kendal", "pekalongan", "tegal", "brebes", "pemalang", "batang",
    "banjarnegara", "purbalingga", "kebumen", "wonosobo",
    "temanggung", "blora", "grobogan", "jakarta", "ciliwung",
    "cisadane", "citarum",
}

_WORD_RE = re.compile(r"[A-Za-zÀ-ÿ]+(?:-[A-Za-zÀ-ÿ]+)?")


def _lore_vocabulary(bible_ctx: dict) -> set[str]:
    """Lowercase words the Story Bible itself uses with emphasis or as
    names: every word inside **bold** / "..." spans, plus every capitalised
    word, across lore, style and world rules. Some projects never parsed
    their locations into Location rows, so location names ("Kantor
    Kelurahan Cilincing Atas", "Warkop Mbah Karwo", "Pasar Sungsang")
    live only in this text — a draft that reuses them is consistent with
    canon, not inventing a name. A word that never appears in the Bible
    at all is untouched by this set."""
    texts = [str(bible_ctx.get("lore") or ""), str(bible_ctx.get("style") or "")]
    for rule in bible_ctx.get("world_rules") or []:
        texts.append(str(rule))
    vocab: set[str] = set()
    for text in texts:
        for span in re.findall(r"\*\*([^*]+)\*\*", text):
            vocab.update(w.lower() for w in _WORD_RE.findall(span))
        for span in re.findall(r'"([^"]+)"', text):
            vocab.update(w.lower() for w in _WORD_RE.findall(span))
        for w in _WORD_RE.findall(text):
            if w[0].isupper():
                vocab.add(w.lower())
    return vocab


def _is_common(word: str) -> bool:
    """True when the token is an ordinary Indonesian word: in the list,
    a hyphenated pair of ordinary words ("nama-nama"), or an ordinary
    word with a possessive suffix ("senyumnya")."""
    norm = word.strip("*").lower()
    if norm in _COMMON_WORDS:
        return True
    if "-" in norm:
        parts = [p for p in norm.split("-") if p]
        if parts and all(p in _COMMON_WORDS for p in parts):
            return True
    for suffix in ("nya", "ku", "mu"):
        if norm.endswith(suffix) and len(norm) > len(suffix) + 1:
            if norm[: -len(suffix)] in _COMMON_WORDS:
                return True
    return False


def _is_noise(word: str, prev: str | None, lore_vocab: set[str]) -> bool:
    """True when a capitalised token is not a name at all: an ordinary
    Indonesian word, an honorific, an acronym / poster heading in ALL
    CAPS, a 1-2 letter token, a real-world place name, a word the Story
    Bible itself uses, or a name that only ever appears behind an
    honorific ("Bu Inah", "Mak Iyem", "Bang Jum") — a background address,
    not a canon introduction. The filter is per occurrence and the flag
    is per name, so a name that also appears bare ("nama Marfuah") is
    still flagged."""
    stripped = word.strip("*")
    if len(stripped) <= 2:
        return True
    if stripped.isupper():
        return True
    norm = stripped.lower()
    if norm in _HONORIFICS or norm in _GEO_WORDS or norm in lore_vocab:
        return True
    if _is_common(word):
        return True
    prev_norm = (prev or "").strip("*").lower()
    if prev_norm in _HONORIFICS:
        return True
    return False

# Length tolerance around the per-project target (words).
LENGTH_LOW, LENGTH_HIGH = 0.75, 1.25

SYSTEM = (
    "You are the Editor Agent of an autonomous novel studio. "
    "Critique ONE chapter draft for continuity (against the Story Bible and "
    "the summaries of approved chapters) and quality (pacing, voice, "
    "internal logic). Return ONLY JSON: "
    "'{\"passed\": bool, \"issues\": [{\"kind\": str, \"detail\": str}]}'. "
    "Pass only when the draft is coherent and consistent; list every real "
    "problem, never invent one."
)


def _tokenise(text: str) -> list[tuple[int, int, str, str | None]]:
    """Yield (sentence_no, word_no, word, previous_word) for every word.
    Words keep internal hyphens; surrounding punctuation is stripped."""
    out = []
    for si, sentence in enumerate(re.split(r"[.!?]+\s*", text)):
        prev = None
        for wi, raw in enumerate(sentence.split()):
            word = raw.strip(" \t\n\r\"'()[]{}:;,*")
            if not word:
                continue
            out.append((si, wi, word, prev))
            prev = word
    return out


def _base_variants(name: str) -> list[str]:
    """Base forms of a stored Story Bible name.

    Stored names carry annotations a draft never writes: parenthetical
    notes ("Sel Blok C-7 (kamar Rehan)") and slash alternatives
    ("Rumah Kontrakan Sari / Rumah Nenek di Cianjur"). A draft uses the
    base name, so the base forms are what the text is matched against.
    The stored full name itself is kept as a variant too."""
    stripped = re.sub(r"\s*\([^)]*\)", "", name).replace('"', "").strip()
    out: list[str] = []
    for part in stripped.split(" / "):
        part = part.strip()
        if part and part not in out:
            out.append(part)
    if name not in out:
        out.append(name)
    return out


def _phrase_index(char_names, loc_names):
    """Matching tables for multi-word names.

    Returns (variant_to_canonical, first_name_to_char, last_name_to_char,
    phrases):
    - variant_to_canonical: every base form -> stored full name.
    - first_name_to_char: first token of a multi-word character name ->
      that character, only when unambiguous (None = ambiguous, never
      resolved).
    - last_name_to_char: last token of a multi-word character name ->
      that character, only when unambiguous. A draft that writes a lone
      "Ahyar" means the same person as "Bang Ahyar".
    - phrases: (tokens, stored name, kind) for every multi-word base
      form, longest first, for phrase matching."""
    variant_to_canonical: dict[str, str] = {}
    for name in list(char_names) + list(loc_names):
        for variant in _base_variants(name):
            variant_to_canonical.setdefault(variant, name)
    first_name_to_char: dict[str, str | None] = {}
    last_name_to_char: dict[str, str | None] = {}
    for name in char_names:
        for variant in _base_variants(name):
            toks = variant.split()
            if len(toks) >= 2:
                first = toks[0]
                if first not in first_name_to_char:
                    first_name_to_char[first] = name
                elif first_name_to_char[first] != name:
                    first_name_to_char[first] = None
                last = toks[-1]
                if last not in last_name_to_char:
                    last_name_to_char[last] = name
                elif last_name_to_char[last] != name:
                    last_name_to_char[last] = None
    phrases = [(tuple(v.split()), canonical,
                "location" if canonical in loc_names else "character")
               for v, canonical in variant_to_canonical.items()
               if len(v.split()) >= 2]
    phrases.sort(key=lambda p: -len(p[0]))
    return variant_to_canonical, first_name_to_char, last_name_to_char, phrases


def extract_mentioned_names(text: str, bible_ctx: dict) -> list[dict]:
    """Capitalised words that read as names. A sentence-initial word only
    counts when it matches (or nearly matches) a Story Bible name — ordinary
    sentence capitalisation is ignored. Multi-word names are matched as
    phrases ("Sel Blok C-7", "Ruang Kunjungan"), or by their leading
    abbreviation ("Kantor Rehan" for "Kantor Rehan Dulu"), and a lone
    first name ("Rehan", "Damar") resolves to its character. A matched
    phrase or first name is reported under the stored full name, so the
    unknown-name check in check_draft sees a known name. Returns
    [{"name", "kind": "character"|"location", "close_to": str|None}]."""
    char_names = [c["name"] for c in bible_ctx.get("characters", [])]
    loc_names = [loc["name"] for loc in bible_ctx.get("locations", [])]
    known = set(char_names) | set(loc_names)
    variant_to_canonical, first_name_to_char, last_name_to_char, phrases = (
        _phrase_index(char_names, loc_names))
    lore_vocab = _lore_vocabulary(bible_ctx)
    tokens = _tokenise(text)
    mentioned: dict[str, dict] = {}
    consumed: set[int] = set()
    # 1. Multi-word phrases. Phrases never cross a sentence boundary.
    for i, (si, _wi, word, _prev) in enumerate(tokens):
        if i in consumed or not word or not word[0].isupper():
            continue
        for toks, canonical, kind in phrases:
            n = len(toks)
            if i + n > len(tokens):
                continue
            if any(tokens[i + k][0] != si for k in range(n)):
                continue
            words = tuple(tokens[i + k][2] for k in range(n))
            if words == toks:
                mentioned[canonical] = {"name": canonical, "kind": kind,
                                        "close_to": None}
                consumed.update(range(i, i + n))
                break
            # Leading abbreviation: first k>=2 tokens of a longer name.
            for k in range(n - 1, 1, -1):
                if words[:k] == toks[:k]:
                    mentioned[canonical] = {"name": canonical, "kind": kind,
                                            "close_to": None}
                    consumed.update(range(i, i + k))
                    break
            else:
                continue
            break
    # 2. Single words, as before, plus base variants and first names.
    for idx, (_si, wi, word, prev) in enumerate(tokens):
        if idx in consumed:
            continue
        if not word or not word[0].isupper():
            continue
        if word in _STOPWORDS:
            continue
        if word in known:
            kind = "location" if word in loc_names else "character"
            mentioned[word] = {"name": word, "kind": kind, "close_to": None}
            continue
        if word in variant_to_canonical:
            canonical = variant_to_canonical[word]
            kind = "location" if canonical in loc_names else "character"
            mentioned[canonical] = {"name": canonical, "kind": kind,
                                    "close_to": None}
            continue
        if word in first_name_to_char and first_name_to_char[word]:
            canonical = first_name_to_char[word]
            mentioned[canonical] = {"name": canonical, "kind": "character",
                                    "close_to": None}
            continue
        if word in last_name_to_char and last_name_to_char[word]:
            canonical = last_name_to_char[word]
            mentioned[canonical] = {"name": canonical, "kind": "character",
                                    "close_to": None}
            continue
        if _is_noise(word, prev, lore_vocab):
            continue
        close = difflib.get_close_matches(word, list(known), n=1, cutoff=0.8)
        if wi == 0 and not close:
            # Sentence-initial capitalisation of an ordinary word: ignore.
            continue
        kind = "location" if (prev or "").lower() in _LOCATION_PREPS else "character"
        mentioned[word] = {"name": word, "kind": kind,
                           "close_to": close[0] if close else None}
    return list(mentioned.values())


def check_draft(text: str, bible_ctx: dict, target_words: int) -> list[dict]:
    """Deterministic checks only. Returns a list of issue dicts."""
    issues: list[dict] = []
    for m in extract_mentioned_names(text, bible_ctx):
        if m["close_to"] is not None and m["name"] != m["close_to"]:
            issues.append({
                "kind": "name_change",
                "detail": f"Nama {m['name']!r} mirip dengan {m['close_to']!r} di Story Bible "
                          f"(kemungkinan salah eja / ganti nama)."})
        elif m["close_to"] is None and m["name"] not in (
                {c["name"] for c in bible_ctx.get("characters", [])}
                | {loc["name"] for loc in bible_ctx.get("locations", [])}):
            if m["kind"] == "location":
                issues.append({
                    "kind": "unknown_location",
                    "detail": f"Lokasi {m['name']!r} tidak ada di Story Bible."})
            else:
                issues.append({
                    "kind": "unknown_character",
                    "detail": f"Karakter {m['name']!r} tidak ada di Story Bible."})
    words = word_count(text)
    low, high = int(target_words * LENGTH_LOW), int(target_words * LENGTH_HIGH)
    if words < low or words > high:
        issues.append({
            "kind": "length",
            "detail": f"Bab ini {words} kata, target {target_words} kata "
                      f"(toleransi {low}-{high})."})
    return issues


def critique(text, draft_text: str, chapter: dict, bible_ctx: dict,
             summaries: list) -> dict:
    """LLM critique. Returns {"passed": bool, "issues": [...]}."""
    payload = {
        "draft_text": draft_text,
        "chapter": chapter,
        "bible": bible_ctx,
        "summaries": summaries,
    }
    raw = complete_novel_json(
        text, "editor_critique", SYSTEM,
        "Critique the chapter draft.\n" + json.dumps(payload, ensure_ascii=False), payload)
    if not isinstance(raw, dict):
        raise ValueError("editor critique returned no object")
    return {"passed": bool(raw.get("passed", True)),
            "issues": list(raw.get("issues") or [])}


def review(text, draft_text: str, chapter: dict, bible_ctx: dict,
           summaries: list, target_words: int) -> dict:
    """Deterministic checks + LLM critique. Returns
    {"passed", "issues", "deterministic", "critique"}."""
    deterministic = check_draft(draft_text, bible_ctx, target_words)
    crit = critique(text, draft_text, chapter, bible_ctx, summaries)
    issues = list(deterministic) + list(crit.get("issues") or [])
    passed = not issues and bool(crit.get("passed", True))
    return {"passed": passed, "issues": issues,
            "deterministic": deterministic, "critique": crit}
