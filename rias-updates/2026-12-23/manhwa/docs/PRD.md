# Panel Blueprint & Layout Auditor

NovelOS · Studio Manhwa · PRD awal 1.0 · 22 Desember 2026

Satu panel menyimpan maksud sutradara, hasil gambar dan keputusan editor secara terpisah. Jika Flow meletakkan tangan di bawah teks, editor bisa membuktikan letak benturannya dan menentukan apakah cukup menggeser balon atau perlu mengganti gambar.

## Alur produksi

| Tahap | Keputusan dan hasil |
| --- | --- |
| Bab → scene → beat | Editor memilih perubahan tujuan, informasi, emosi atau aksi. Satu beat dapat dipecah ke beberapa panel. Beberapa beat dapat berbagi satu panel. |
| Panel Blueprint | Editor menetapkan peran, shot, sumbu, fokus dan ruang teks. Generator menyusun prompt per panel dari data tersebut. |
| Generasi | Operator menjalankan prompt dan referensi di Flow, lalu memasang hasil ke panel terkait. Teks dan SFX ditempatkan di NovelOS. |
| Layout Auditor | Mesin mengecek geometri dan narasi terstruktur. Editor menandai hasil aktual, menilai kualitas visual, lalu memperbaiki atau menolak panel. |
| Revisi → ekspor | Perubahan diaudit ulang. Episode yang lulus dan disetujui dapat diunduh sebagai ZIP berisi PNG berurutan dengan gutter. |

## Asumsi dan batas MVP

Satu editor lokal, komik vertikal berbahasa Indonesia, satu kolom dengan lebar kerja 1080 px. Arah baca awal kiri ke kanan. React, Vite, TypeScript, Zod dan Node.js dipilih agar satu mesin aturan dapat berjalan di browser maupun server. Proyek berdiri sendiri dan belum terhubung ke basis data NovelOS yang sudah ada.

> Hasil yang diinginkan adalah lebih sedikit generasi ulang yang sia-sia. Jumlah klik perbaikan, waktu koreksi dan biaya per panel perlu diukur dengan aset produksi sesungguhnya.

# Kontrak satu episode

Sumber kebenaran runtime adalah src/schema.ts. Berkas examples/episode.json memuat enam panel lengkap. examples/scene.json masuk ke generator dan menghasilkan examples/draft.json. Draf otomatis dan episode contoh yang sudah disutradarai mempunyai tingkat kelengkapan berbeda.

## Data wajib

| Objek | Field dan tipe | Arti |
| --- | --- | --- |
| Input | id, title, styleRef berupa string. scene berupa Scene | Satu scene per panggilan generator. |
| Episode | schemaVersion = 1, id, version, title, styleRef, reading, scenes[], panels[] | reading bernilai ltr atau rtl. Tiap larik berisi 1–120 entri. |
| Scene | id, excerpt, locationRef, time, beats[] | Potongan naskah, lokasi dan waktu acuan. |
| Beat | id, text | Satu unit perubahan yang ingin ditunjukkan. |
| Panel | id, version, prevId, sceneId, beatIds[], title, status | prevId wajib null untuk panel pertama. Panel lain menunjuk panel sebelumnya. |
| Komentar | text, at | Teks dan waktu ISO UTC. Larik comments tetap ada saat kosong. |

## Relasi dan perubahan

ID berisi 1–64 karakter alfanumerik, garis bawah atau tanda hubung, diawali alfanumerik. ID panel dan scene unik per episode. ID beat unik di dalam scene. ID balon unik di dalam panel. Urutan larik panels menentukan alur vertikal. Setiap beatIds wajib merujuk sedikitnya satu beat di sceneId milik panel.

EpisodeSchema menolak properti asing, ID ganda, kotak tak valid, referensi putus dan urutan prevId salah. Auditor melaporkan beat tanpa panel lewat uncovered. Penghapusan panel terakhir suatu beat tetap dapat disimpan sebagai draf, dengan ekspor final terkunci.

## Tiga versi dengan fungsi berbeda

schemaVersion mengatur migrasi format. version adalah bilangan bulat positif di episode dan panel. Perubahan menaikkan versi episode dan panel terdampak. Undo dan pemulihan salinan dapat kembali ke nomor lama. Nomor revisi server sN selalu bertambah per ID episode dan menjadi acuan konflik penulisan.

> Field opsional utama adalah Beat.role, Panel.frame, Frame.observed dan Bubble.speaker. Field lain pada kontrak episode wajib, termasuk larik yang boleh kosong. Validasi lintas objek tetap membutuhkan Zod meskipun JSON Schema ikut disertakan.

# Anatomi Panel Blueprint

Sebelum menulis prompt, rumuskan satu perubahan yang harus terlihat. Pada P004, Lila terlambat meraih pintu. Tangan dan celah pintu merupakan pusat aksi. SFX dapat bergerak selama pembaca tetap memahami saat pintu membanting.

| Field wajib pada Panel | Tipe dan penggunaan |
| --- | --- |
| role | Enum establishing, dialogue, detail, action, emotion, silence, cliffhanger. Pilih satu fungsi dominan. |
| shot, angle | Shot berupa extreme-wide, wide, medium, close-up, extreme-close-up atau insert. Sudut berupa eye-level, high, low, overhead atau dutch. |
| composition | Objek berisi description berupa string dan focus berupa Rect untuk titik perhatian utama. |
| characters[] | Hingga 20 objek dengan ref, pose dan expression berupa string. Ref memuat versi desain karakter dan harus unik per panel. |
| background, action | String untuk latar yang terlihat dan aksi konkret. Waktu serta referensi lokasi diwarisi dari Scene. |
| axis, continuity | Arah layar left, right atau neutral dan catatan kontinuitas berupa string. |
| transition, pace | Transisi masuk cut, match, dissolve, jump atau reestablish. Ritme fast, normal atau hold. |
| size, gutterAfter | width bernilai 1080, height bilangan bulat 400–3240 dan fullBleed boolean. Rasio adalah width dibagi height. Jarak sesudah panel 0–1080 px. |
| safeArea, bubbles[] | Rect untuk batas teks dan hingga 12 Bubble. Urutan larik menyatakan urutan baca yang dimaksud. |
| negative[], comments[] | Larangan visual berupa string dan catatan editor. Maksimal 40 larangan dan 200 komentar. |
| status | draft, approved atau rejected. Menyetujui memerlukan anotasi dan tidak ada temuan besar atau kritis pada panel. |

## Geometri dan lettering

Rect memiliki x, y, w, h relatif terhadap gambar sesudah crop, diukur dari kiri atas. Nilai 0–1. Lebar dan tinggi minimal 0,01. Sisi kanan dan bawah tidak boleh melampaui bidang. UI menampilkan persen. Untuk gambar 1080 × 1200, x = 0,1 dan y = 0,72 berarti 108 px dari kiri dan 864 px dari atas.

Bubble memakai id, kind, text, box, fontPx, fg dan bg. Jenisnya dialogue, narration, sfx atau thought. Warna solid memakai #RRGGBB. speaker bersifat opsional. fontPx berupa bilangan bulat 8–180. Audit editorial memberi batas lebih ketat daripada validasi tipe.

# Dari target ke hasil gambar

Generator deterministik membuat satu panel dasar per beat, menerapkan peran eksplisit bila ada dan menyiapkan ruang untuk tindakan editor. Mock tidak menyimpulkan siapa yang berbicara, arah tatapan atau fakta cerita baru. Pengisian data tersebut ada pada tahap penyutradaraan.

## Prompt sebagai hasil turunan

imageJob menyatukan gaya, lokasi, waktu, latar, kamera, sumbu, komposisi, fokus, karakter, pose, ekspresi, aksi, kontinuitas, ukuran dan batas negatif. Isi dialog tetap berada di layer teks. Posisi kosong ditulis per balon. Mengubah komposisi atau balon memperbarui job berikutnya.

Keluaran memuat recipe, conflicts, episodeId, episodeVersion, panelId, panelVersion, sceneId, beatIds, characterRefs, locationRef, styleRef, width, height, prompt dan negative. Bila balon menutup lebih dari 2% target fokus, ID balon masuk conflicts. UI menonaktifkan salin dan unduh job serta membuang instruksi ruang kosong yang berlawanan. Konsumen API juga perlu memeriksa conflicts.

## Observasi hasil aktual

| Field | Tipe dan cara mengisinya |
| --- | --- |
| frame.asset | ID aset contoh peron-0 sampai peron-5 atau data URI PNG, JPEG, WebP. Gambar ditampilkan dengan crop tengah yang memenuhi panel. |
| frame.observed | Opsional selama proses. Jika ada, seluruh field berikut wajib terisi. |
| source | human atau vision. Pengisian editor memakai human. |
| shot, angle, axis | Enum sama dengan target. Catat sudut dan arah yang benar-benar tampak. |
| focus, zones[] | Rect fokus aktual dan hingga 30 objek berisi kind berupa face atau action, serta box berupa Rect. Tandai setiap zona penting. |
| characterRefs[] | Daftar referensi unik yang tampak. Pemeriksaan identitas visual dilakukan reviewer. |
| styleRef, locationRef, time | String yang mewakili gaya, lokasi dan waktu aktual menurut reviewer. |

> Nilai awal formulir berasal dari target agar input cepat. Editor harus mengoreksinya berdasarkan gambar. Nilai yang dibiarkan sama tidak membuktikan bahwa model berhasil. Perubahan gambar atau tinggi membatalkan anotasi yang tersimpan.

# Tata baca manhwa vertikal

Angka berikut adalah profil editorial vertical-id/1.0 untuk diuji oleh Rivalisme. Ini bukan spesifikasi resmi suatu platform. Gunakan Pratinjau untuk mengecek pergantian gambar pada lebar ponsel sebelum menyetujui.

| Situasi | Pedoman produksi | Pemeriksaan aktif |
| --- | --- | --- |
| Membuka tempat | Beri pembaca orientasi lokasi, waktu dan posisi tokoh. Tahan detail jika ingin membuka dengan misteri. | OPEN memperingatkan bila pembuka bukan establishing lebar tanpa penanda jump atau reestablish. |
| Menjaga variasi | Wide untuk ruang, medium untuk interaksi, insert untuk informasi kecil. Tiga framing identik boleh untuk penantian yang disengaja. | REPEAT menandai panel ketiga dan berikutnya dalam rangkaian shot identik pada satu scene. |
| Emosi | Dekatkan wajah saat keputusan berubah. Biarkan reaksi terbaca sebelum dialog berikut. | EMOTION menyarankan close-up atau extreme-close-up untuk role emotion. |
| Aksi | Tunjukkan antisipasi, kontak lalu akibat. Jaga arah lintasan. Coba jeda 32–96 px. | FAST bila jarak melebihi 96 px. AXIS mendeteksi pembalikan arah langsung. |
| Panel hening | Lepas dialog. Pakai ruang kosong untuk menunda jawaban atau memberi bobot pada reaksi. | SILENCE mengizinkan SFX saja. HOLD meminta minimal 160 px bila masih ada panel berikutnya. |
| Dialog | Utamakan satu gagasan per balon. Susun atas ke bawah. Balon sebaris mengikuti arah episode. | DENSE di atas 40 kata atau tiga balon. ORDER memperlakukan selisih y sampai 4% sebagai satu baris. |
| Jeda normal | Mulai dari 96 px. Bedakan perpindahan pembicara dan pergantian adegan. | GAP di bawah 48 px. Gutter setelah panel terakhir tidak dinilai sebagai jeda. |
| Penutup | Tunjukkan konsekuensi, informasi ganjil, atau pertanyaan spesifik. Akhir tuntas tetap mungkin. | ENDING adalah saran bila panel akhir bukan cliffhanger. |

## Panel panjang dan tepi penuh

Gunakan tinggi melebihi lebar untuk mengikuti jatuh, perjalanan mata atau pengungkapan bertahap. Pilih fullBleed untuk menjaga energi benturan atau memperluas siluet. Panel biasa memakai margin putih 24 px per sisi yang menutup tepi luar. Area aman bawaan 6% tiap sisi tetap berlaku pada panel penuh. Hindari menumpuk kejutan berurutan tanpa jeda.

# Cara kerja Layout Auditor

Setiap perubahan yang valid menjalankan ulang audit satu episode. API dan UI memakai fungsi yang sama. Selama observasi belum tersedia, audit menjalankan pemeriksaan struktur, tipografi, ritme dan target. Panel terkait masuk pending. Keputusan lulus memerlukan seluruh panel diperiksa dan seluruh beat terwakili.

## Pemeriksaan aturan

| Aturan | Bukti, batas dan severity |
| --- | --- |
| FONT, FIT | Major bila font di bawah 36 px, setara 12 px pada lebar 360. FIT memperkirakan panjang huruf 0,56 em dan tinggi baris 1,22 em, dengan 84% bidang tersedia. Saat ekspor, Canvas mengukur ulang lebar glif aktual. |
| CONTRAST | Major bila rasio luminans relatif fg terhadap bg solid di bawah 4,5 banding 1. Kontras gambar mentah di luar balon tidak dinilai. |
| SAFE, HIERARCHY | Major bila kotak teks tidak seluruhnya berada di safeArea atau jumlah luas semua kotak melebihi 35% panel. Luas ini proksi hierarki. |
| ORDER, COLLISION | Major bila urutan spasial dua balon berurutan terbalik. Tiap pasang balon yang bertumpuk menghasilkan critical. |
| TARGET, OCCLUSION | Tanpa anotasi, tutupan target di atas 2% menghasilkan major. Dengan anotasi, bagi luas irisan dengan luas zona wajah atau aksi. Di atas 2% menghasilkan major dan mulai 15% menjadi critical. |
| FOCUS | Major bila jarak Euclidean pusat target dan aktual melebihi 0,16 dalam koordinat relatif, atau rasio luas aktual terhadap target di luar 0,5–2. |
| CAST, MISMATCH_* | Major untuk karakter berbeda atau ketidakcocokan shot, angle, axis, styleRef, locationRef, time. Referensi karakter dibandingkan tanpa mempersoalkan urutan. |
| SPACE_TIME, AXIS | Major untuk lompatan lokasi atau waktu dan pembalikan kiri-kanan langsung dalam satu scene untuk AXIS. jump dan reestablish mengecualikan kedua cek lintas panel itu. |
| Ritme dan dialog | SILENCE dan DENSE bernilai major. OPEN, REPEAT, EMOTION, FAST, HOLD, GAP dan ENDING bernilai minor. |

## Yang tetap diperiksa manusia

Pastikan pose, anatomi, arah pandang, detail kostum, identitas wajah, kesetiaan emosi, urutan sebab-akibat dan nilai dramatik penutup. OCR kelak dapat menandai tulisan liar dan teks terpotong. Vision dapat mengusulkan kotak objek. MVP tidak membaca semua itu langsung dari piksel.

# Skor, keputusan dan persetujuan

Setiap kategori dimulai dari 100. Kurangi 60 untuk tiap critical, 32 untuk major dan 12 untuk minor pada kategori terkait. Batasi nilai terendah di nol. Kalikan skor kategori dengan bobot dalam persen, jumlahkan, lalu bulatkan satu angka desimal. Sebuah pelanggaran bisa memicu beberapa aturan berbeda.

| Kategori | Bobot | Contoh awal | Kontribusi |
| --- | --- | --- | --- |
| Keterbacaan · readability | 25% | 68 | 17,0 |
| Komposisi · composition | 25% | 40 | 10,0 |
| Kontinuitas · continuity | 20% | 100 | 20,0 |
| Ritme · rhythm | 15% | 88 | 13,2 |
| Kesesuaian · fidelity | 15% | 100 | 15,0 |
| Total | 100% | Gagal | 75,2 |

## Urutan keputusan

| Kondisi pertama yang cocok | Keluaran |
| --- | --- |
| Ada critical atau skor di bawah 70 | fail. Perbaiki penyebab utama dahulu. |
| Skor kurang dari 90, ada major, pending atau uncovered | revise. Lengkapi bukti atau koreksi panel. |
| Sisanya | pass. Minor boleh tersisa jika skor mencukupi. |
| pass dan unapproved kosong | ready = true. Izinkan render final, lalu periksa glif dan margin pada Canvas. |

## Laporan yang dapat ditindaklanjuti

Laporan membawa ruleset, episodeId, version, score, decision, categories, findings, pending, uncovered, unapproved dan ready. Setiap temuan berisi id, code, panelId, category, severity, title, evidence, impact, recommendation dan fix. bubbleId serta box hanya muncul jika relevan. id temuan berlaku lokal dalam laporan itu.

Hanya HOLD berlabel safe. Setelah diklik, jarak diubah ke 160 px. FONT dan OCCLUSION memerlukan konfirmasi. Yang lain dikerjakan di editor. Tombol revisi memeriksa kembali keberadaan temuan. Semua perubahan diaudit ulang dan keputusan panel yang berubah kembali menjadi draf.

> Skor ini alat triase per episode. Penalti dihitung per kejadian sehingga episode panjang berisiko lebih cepat mencapai nol per kategori. Gunakan jumlah temuan per 100 panel untuk membandingkan episode berbeda panjang.

# Alur kerja editor dan reviewer

Di desktop, daftar panel berada di kiri, kanvas vertikal di tengah dan pemeriksa di kanan. Di layar sempit, gunakan navigasi Panel, Kanvas dan Detail atau Audit. Area penyuntingan menampilkan label teknis. Gunakan Pratinjau untuk menilai ritme sebenarnya, termasuk jeda dan margin.

| Tindakan | Respons sistem dan konsekuensi |
| --- | --- |
| Buka nama episode | Buat episode dari potongan novel, pisahkan kalimat sebagai titik awal, sunting beat, impor JSON atau pulihkan contoh. |
| Edit Detail | Ubah judul, peran, shot, kamera, ritme, teks, karakter, target dan kontinuitas. Klik keluar dari input untuk memvalidasi. |
| Seret panel atau balon | Urutan panel memperbarui prevId. Balon dapat dipindahkan atau diubah ukurannya dari sudut. Tarik batas bawah panel untuk mengubah tinggi. |
| Tambah atau duplikat | Tambah membuat draf memakai beat aktif pertama. Duplikat mempertahankan isi dengan ID baru, komentar kosong dan persetujuan baru. |
| Pecah atau gabung | Pecah membagi tinggi, balon dan beat, atau berbagi beat tunggal. Gabung memakai panel berikutnya di scene yang sama, menyatukan aksi, beat dan karakter, serta menata ulang balon. Keduanya melepas gambar. |
| Periksa Gambar | Salin prompt terpilih atau unduh job. Ganti gambar, tandai zona aktual, verifikasi lalu simpan. Tinjau lagi pose, subjek dan ruang negatif. |
| Audit dan revisi | Pilih temuan untuk melompat ke panel. Pindahkan balon yang menutup aksi. Bila subjek memang salah atau hilang, tolak dan buat ulang satu panel. |
| Diskusi dan keputusan | Tab Komentar menyimpan catatan bertanggal. Setujui hanya bila gambar diperiksa. Tolak menahan ekspor. Perbaikan visual mengembalikan status draft. |
| Riwayat dan ekspor | Simpan snapshot lokal secara eksplisit. Pulihkan, unduh JSON atau ekspor render siap susun. ZIP berisi urutan PNG, tanpa unggah ke platform. |

## Prioritas koreksi

Pilih perbaikan paling kecil yang memulihkan maksud adegan. Untuk teks yang menutupi wajah, uji geser dan ukur ulang teks dahulu. Jika orientasi atau identitas salah, koreksi prompt dan referensi, lalu regenerasi satu panel. Jika masalah ada pada urutan sebab-akibat, perbaiki beat sebelum membayar generasi berikutnya.

# Peron Terakhir

Hujan belum reda ketika Lila kembali ke peron yang ditutup sepuluh tahun lalu. Dari rel gelap terdengar peluit. Kunci kuningan di tangannya bergetar. Ia melompat meraih pintu kereta yang mulai menutup. Di balik kaca, pantulan matanya membeku. Adiknya menempelkan telapak tangan ke jendela. Anak itu tak bertambah usia sehari pun.

## Enam keputusan penyutradaraan

| Panel | Shot dan fungsi | Yang perlu terbaca | Tinggi / jarak |
| --- | --- | --- | --- |
| P001 | Wide, establishing | Lila kiri bawah dan jam kanan atas. Narasi memberi jarak sepuluh tahun. | 1080 / 96 |
| P002 | Medium, dialog | Lila menoleh ke kanan. Satu pertanyaan pendek, “Kereta…?” | 1080 / 96 |
| P003 | Insert, detail | Kunci kuningan bergetar. Tali merah menuntun mata ke bawah. | 1080 / 64 |
| P004 | Wide, aksi | Sudut rendah. Tangan menyambar celah pintu. SFX “BRAK!” mengunci benturan. | 1200 / 40 |
| P005 | Extreme close-up, hening | Mata Lila membeku. Tanpa teks. Tahan jawaban satu ketukan. | 600 / 36 |
| P006 | Medium, cliffhanger | Anak bersyal merah menatap dari balik kaca. Narasi “Bima masih berusia tujuh tahun.” | 1440 / 0 |

## Dari adegan ke data

SC01 memuat B01 sampai B06. Setiap baris di atas memetakan satu beat ke satu panel. Tinggi dan jarak awal dalam px. P004 dan P006 memakai fullBleed. Jeda sesudah P005 sengaja terlalu kecil untuk menguji apakah pengungkapan Bima datang terlalu cepat.

> Contoh ini memakai gambar ilustratif dan anotasi yang disiapkan untuk demo. Draf mock berisi enam panel kosong. Tidak ada klaim bahwa model eksternal menghasilkan enam gambar yang patuh pada prompt dalam satu percobaan.

# Tiga temuan, satu putaran revisi

Audit awal peron-01 v1 menghasilkan 75,2 dari 100. Keenam panel memiliki anotasi dan semua beat terwakili. Satu temuan critical tetap menggagalkan episode. Contoh ini memperlihatkan kapan revisi dapat selesai tanpa membuat satu pun gambar baru.

| Lokasi | Bukti dan dampak | Tindakan teruji |
| --- | --- | --- |
| P004 · T01 | OCCLUSION, critical. SFX menutup 93% zona tangan. Kontak dengan pintu sulit terlihat. | Tinjau dan terima posisi x 10%, y 72%. Ukuran 32% × 14% tetap. |
| P002 · T01 | FONT, major. Ukuran 24 px setara 8 px pada layar 360 px. | Setujui 36 px lalu lihat ulang pemenggalan “Kereta…?” dalam balon. |
| P005 | HOLD, minor. Jeda 36 px membuat pengungkapan setelah reaksi terlalu cepat. | Terapkan fix aman menjadi 160 px. Tidak mengubah posisi teks atau gambar. |

## Penelusuran P004

Target tangan x 66%, y 34%, lebar 20% dan tinggi 15%. Balon semula x 59%, y 34%, lebar 32% dan tinggi 14%. Irisannya 0,20 × 0,14 dibagi luas target 0,20 × 0,15 menghasilkan 93,33%. Sesudah teks dipindahkan, irisan menjadi nol. Pemeriksaan sebelum generasi juga berhenti melaporkan konflik.

## Keputusan setelah perbaikan

Episode v4 mendapat 100,0, decision pass dan findings kosong. ready masih false karena keenam panel berstatus draft. Uji browser kemudian menyetujui tiap panel dan membuka ZIP hasil ekspor. Lebar semua PNG 1080 px dengan tinggi termasuk gutter berturut-turut 1176, 1176, 1144, 1240, 760 dan 1440 px.

> Verifikasi data melalui examples/audit.json, examples/corrected.json dan examples/audit-corrected.json. Bandingkan prompt-P004.json dengan prompt-P004-corrected.json untuk melihat perbedaan sebelum dan setelah ruang teks diperbaiki.

# Arsitektur dan API

React menyajikan editor. Canvas merender pratinjau serta PNG. TypeScript dan Zod mengikat UI, API dan tes pada kontrak yang sama. Vite menyatukan aset ke berkas HTML mandiri. Node HTTP melayani mode server lokal tanpa kunci model. README menyediakan perintah lengkap.

| Metode dan path | Request → response |
| --- | --- |
| POST /api/blueprint | Input berisi id, title, styleRef dan scene. Kembalikan Episode draf melalui BlueprintAdapter. |
| POST /api/audit | Episode → Report yang sama dengan UI, tanpa menyimpan data. |
| POST /api/prompt | Objek berisi episode dan panelId → job prompt per panel. Cek conflicts sebelum generasi. |
| GET /api/episodes/{id} | Ambil head dan versions dari snapshot lokal. Nilai head awal 0. |
| POST /api/episodes/{id} | Kirim base dan episode. Berhasil dengan 201 serta revision baru. Konflik 409 bila base usang. |
| GET /api/episodes/{id}/{n} | Ambil snapshot n sebagai Episode. Pemulihan membuat salinan untuk diedit. |

Semua POST menggunakan application/json. Kode 400 berarti JSON rusak, 403 host atau origin tidak diterima, 404 rute atau entitas hilang, 413 lebih dari 24 MiB, 415 tipe tidak didukung, 422 pelanggaran skema atau ID tidak cocok. Kegagalan layanan internal dapat menghasilkan 500.

## Penyimpanan dan determinisme

IndexedDB menyimpan satu draf aktif per origin. Snapshot server menyimpan metadata dan data URI dalam JSON dengan publikasi atomik tanpa menimpa revisi. Enam gambar bawaan direferensikan lewat ID. Cache browser menahan maksimal enam gambar terdekode. Render kanvas diaktifkan di sekitar area terlihat.

Audit sinkron berjalan saat data berubah, tanpa antrean persisten atau pekerja latar. Skor deterministik untuk input tervalidasi dan ruleset yang sama. ID operasi edit, waktu komentar dan rasterisasi font antarmesin dapat berbeda. Simpan JSON episode, laporan, job, versi dan aset ketika melakukan uji ulang.

## Integrasi model

Tanpa konfigurasi, mock berjalan lokal. NOVELOS_TEXT_URL mengaktifkan gateway POST yang menerima Input dan mengembalikan Episode. NOVELOS_TEXT_TOKEN opsional hanya di server. Adapter menolak perubahan sumber, beat hilang, status selain draft dan gambar bawaan model. Flow masih manual. OCR dan vision belum dipanggil.

# Prioritas pengembangan

Jadikan koleksi panel hasil Flow nyata sebagai bahan evaluasi berikutnya. Kumpulkan target, aset sebelum koreksi, zona aktual, alasan editor, hasil akhir dan biaya keputusan. Pisahkan episode untuk penyetelan dari episode uji yang belum pernah dilihat.

| Fase | Prioritas dan hasil | Risiko dan mitigasi |
| --- | --- | --- |
| MVP · P0 | Kontrak data, editor, anotasi, audit aturan, persetujuan, snapshot dan ZIP. Sudah tersedia. | Editor bisa membiarkan anotasi sama dengan target. Tinjau silang hasil aktual pada sampel acak. |
| V1 · P0 | Penyimpanan objek terpisah, basis data revisi, hak akses, antrean dan job gambar per panel bila integrasi berizin tersedia. | Biaya ganda dan hasil terlambat. Deduplicasi berdasarkan isi job, versi, model dan seed. Tolak hasil usang. |
| V1 · P1 | Vision memberi usulan zona dan shot. OCR membaca teks tak diinginkan. Simpan confidence dan keputusan reviewer. | Salah deteksi wajah atau teks artistik. Wajibkan tinjauan untuk bukti ambigu dan catat koreksi. |
| V2 · P2 | Audit kontinuitas lintas scene, preferensi per seri, alternatif layout dan ekspor per platform. | Aturan meratakan gaya. Izinkan pengecualian terlacak dan uji pada episode lain. |

## Arsitektur lanjutan

Worker menerima ID episode, revisi, panel, versi aset dan versi model. Gunakan status queued, running, succeeded, failed atau stale. Simpan hasil pengamatan dan biaya per percobaan. Cache observasi berdasarkan isi aset, crop dan model. Cache audit berdasarkan isi episode dan ruleset. Ulangi hanya kegagalan sementara dengan batas percobaan. Jangan mengganti aset lama tanpa pengecekan ulang versi.

## Ukuran keberhasilan yang diusulkan

Baseline belum tersedia. Bandingkan kerja manual dan workflow MVP pada scene setara. Ukur median waktu per panel disetujui, regenerasi per 100 panel dan biaya total dibagi panel disetujui. Sasaran pilot adalah waktu turun 20% tanpa kenaikan biaya per panel.

Dua reviewer menetapkan label acuan lalu menyelesaikan perbedaan. Gunakan kontrol negatif berupa panel benar dan gangguan terukur berupa pergeseran, pembalikan arah atau zona yang sengaja ditutup. Target awal recall critical minimal 95% dan precision major atau critical minimal 85% pada holdout. Laporkan pembilang, penyebut, kesalahan per aturan dan ukuran sampel. Enam panel demo belum mengukur target ini.

> Keputusan tim berikutnya adalah ukuran keluaran platform pertama dan izin mengirim potongan naskah atau gambar ke layanan eksternal. Sampai diputuskan, gunakan profil lokal dan pertukaran manual.
