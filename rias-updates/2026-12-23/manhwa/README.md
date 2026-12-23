# NovelOS · Studio Manhwa 1.0.0

Panel Blueprint serta Layout Auditor untuk satu editor lokal. Seluruh demo bekerja tanpa API key. Versi awal membawa enam ilustrasi orisinal **Peron Terakhir**, anotasi manual dan tiga masalah yang sengaja disisipkan. Baca [PRD](docs/PRD.md) untuk spesifikasi, rumus dan batas otomatisasi.

## Mulai

Buka **dist/index.html** langsung di peramban modern untuk mode mandiri. Ini berkas hasil build. Kode sumber tetap tersedia terpisah. Untuk API, penyimpanan revisi dan pengembangan gunakan Node.js 22.13+ dan npm. Pengujian paket dilakukan dengan Node 24. Buka terminal dalam folder yang memuat package.json.

```bash
npm ci
npm run dev
```

Buka [http://127.0.0.1:4173](http://127.0.0.1:4173). Gunakan Ctrl+C untuk menghentikan server. Jangan menjalankan server dev dan produksi di port yang sama. Alternatif instalasi adalah `npm install`. Paket tidak memuat node_modules. Unduhan dependensi memerlukan akses ke registry npm.

| Perintah | Hasil |
| --- | --- |
| `npm test` | Unit test dan tes integrasi HTTP. Port pengujian diambil otomatis. |
| `npm run typecheck` | Pemeriksaan TypeScript strict |
| `npm run examples` | Tulis ulang berkas JSON dalam examples dari sumber bertipe |
| `npm run build` | Periksa tipe dan bangun dist/index.html dengan gambar, font, JS dan CSS tertanam |
| `npm start` | Sajikan hasil build dan API pada alamat lokal yang sama |
| `npm run check` | Tes, contoh, typecheck dan build |
| `npm run test:browser` | Setelah build. Memerlukan Google Chrome terpasang atau variabel CHROME_BIN menunjuk Chromium. Memulai server tes, menguji server dan HTML langsung, lalu membersihkan data uji. |

Untuk menguji Vite juga, jalankan `TEST_DEV=1 npm run test:browser` pada shell POSIX. Port bawaan pengujian peramban 4381 dapat diganti lewat BROWSER_TEST_PORT. Skrip mematikan gateway eksternal saat pengujian.

## Lima menit pertama

1. Klik nama episode di atas untuk membuka menu proyek. Pilih **Pulihkan contoh enam panel** bila draf aktif berbeda. Cadangkan pekerjaan lama lewat **Ekspor** lebih dulu.
2. Klik **Layout Auditor**. Skor 75,2 dan status Gagal. Klik baris Kritis di kartu temuan untuk menuju P004. Area tangan ditandai merah. Pilih **Tinjau posisi baru**, lalu **Setujui perubahan**. SFX berpindah ke x 10%, y 72%.
3. Terima usulan huruf 36 px pada P002. Jalankan **Perbaiki jarak otomatis** pada P005. Skor kini 100. Unduh audit JSON untuk melihat bahwa ready masih false.
4. Buka **Panel Blueprint**. Pilih panel lewat daftar atau langsung di kanvas. Periksa pratinjau, lalu **Setujui** satu per satu. Setelah seluruhnya valid, gunakan **Ekspor** untuk mengunduh ZIP enam PNG bernomor. Susun sesuai urutan nama tanpa menambahkan jarak lagi.
5. Coba ganti gambar panel 2. Tab **Gambar** menyediakan prompt per panel, unggah hasil, tandai fokus, wajah, dan aksi. Ubah shot aktual menjadi wide lalu simpan anotasi. Audit akan melaporkan MISMATCH_shot. Kembalikan nilai hanya jika itu sesuai gambar.
6. Untuk novel lain, klik nama episode, pilih **Episode dari scene**, ubah sumber, klik **Pisah per kalimat**, koreksi beat, lalu buat blueprint. Memperbarui potongan novel saja tidak menulis ulang beat. Untuk multi-scene, impor Episode JSON yang tervalidasi.

## Cara mengedit

- Seret kartu untuk mengurutkan. Tombol naik/turun, duplikat, pecah, gabung, dan hapus berada di bawah inspektur. Operasi pecah/gabung menyusun draf baru. Simpan revisi lebih dulu bila aset lama perlu diarsipkan.
- Pilih panel sebelum menyeret teks. Tarik sudut kanan bawah balon untuk mengubah ukuran. Tarik pegangan hijau bawah panel untuk mengubah tinggi. Angka kotak di layar berupa persentase, JSON memakai 0–1. Input dikomit ketika fokus berpindah. Buka grup di bawah **Detail** untuk mengatur teks, jarak, transisi, karakter dan beat.
- **Gambar** memuat prompt dan job JSON. Tombol salin dan unduh job dikunci jika target bertabrakan dengan ruang teks. Pindahkan teks dahulu. Flow tetap dijalankan manual. Muat satu PNG/JPEG/WebP maksimal 2 MB dan 20 megapiksel. Gambar mengisi bidang memakai crop tengah.
- Nilai awal formulir anotasi mengikuti rencana. Koreksi terhadap gambar aktual, tarik kotak **Fokus**, **Wajah** dan **Aksi** pada gambar kecil, lalu konfirmasi dan simpan. Posisi kotak menggunakan hasil crop akhir. Simpan sebelum pindah tab. Gambar atau tinggi baru membatalkan anotasi.
- **Area aman** menampilkan garis putus-putus. **Zona** menandai target biru muda, aktual kuning dan zona penting merah. Ikon T menyembunyikan teks di editor. **Pratinjau** menampilkan pengalaman baca dengan margin, gutter dan teks, tanpa panduan.
- Draf aktif disimpan di IndexedDB pada origin peramban yang sama. Riwayat undo/redo terbatas 24 langkah per sesi. Dalam mode file, perilaku penyimpanan tergantung peramban. Cadangkan melalui ekspor JSON. Aplikasi hanya menahan satu draf aktif per origin. Hindari membuka dua tab editor secara bersamaan.
- Tombol jam **Riwayat versi** menyimpan snapshot server secara eksplisit. Setiap revisi tetap dapat dibuka. Nomor sN adalah urutan server, sedangkan vN adalah versi isi. Setelah konflik 409, unduh draf Anda, pulihkan sN terbaru lalu bandingkan sebelum menyimpan ulang. Tidak ada merge otomatis.

## API

Jalankan server, buka terminal kedua di akar proyek dan kirim JSON UTF-8.

```bash
curl -sS http://127.0.0.1:4173/api/blueprint -H 'Content-Type: application/json' --data-binary @examples/scene.json
curl -sS http://127.0.0.1:4173/api/audit -H 'Content-Type: application/json' --data-binary @examples/episode.json
curl -sS http://127.0.0.1:4173/api/audit -H 'Content-Type: application/json' --data-binary @examples/corrected.json
```

Contoh lengkap dari Node, termasuk prompt dan penyimpanan atomik. Contoh ini menambahkan satu snapshot di folder lokal.

```bash
node --input-type=module <<'JS'
import {readFile} from 'node:fs/promises'
const episode=JSON.parse(await readFile('examples/corrected.json','utf8'))
const call=async (path,body)=>{
  const res=await fetch('http://127.0.0.1:4173/api/'+path,body?{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)
  }:{})
  const data=await res.json()
  if(!res.ok)throw new Error(data.error)
  return data
}
console.log(await call('prompt',{episode,panelId:'P004'}))
const path='episodes/'+episode.id
const {head}=await call(path)
const {revision}=await call(path,{base:head,episode})
console.log((await call(path+'/'+revision)).title)
JS
```

Kode respons HTTP tercantum dalam PRD. Batas badan JSON per POST adalah 24 MiB. Server hanya mendengarkan 127.0.0.1. Gunakan PORT untuk mengganti port dan NOVELOS_DATA untuk folder penyimpanan. Folder default berada di `~/.novelos/manhwa/ep-{id}/`. Jangan gunakan server lokal sebagai server bersama. Tidak ada akun, otorisasi, enkripsi data aplikasi atau rekonsiliasi perubahan serentak pada draf browser.

## Adapter

- **Teks**. Default memakai mock satu beat per panel tanpa inferensi. Opsional, arahkan NOVELOS_TEXT_URL ke gateway Anda sendiri. NOVELOS_TEXT_TOKEN mengisi Authorization Bearer hanya dari server. Terapkan hanya ke endpoint tepercaya karena teks scene dikirim ke sana. Gateway menerima bentuk examples/scene.json via POST, mengembalikan Episode seperti examples/draft.json langsung tanpa pembungkus. Timeout 45 detik. Bila layanan gagal, hasil palsu tidak disisipkan. Untuk protokol lain, implementasikan BlueprintAdapter dan pasang pada api(dir, adapter) di server/main.ts.
- **Gambar**. Gunakan hasil imageJob. Tolak job jika conflicts tidak kosong. Cocokkan kembali episodeId, episodeVersion, panelId, panelVersion dan isi job sebelum memasang hasil. Frame aset baru wajib diperiksa. Tidak ada klien atau klaim API Flow dalam paket ini.
- **Vision/OCR**. Hasil terstruktur kelak mengisi frame.observed setelah pemeriksaan manusia. Saat ini anotasi dilakukan editor. OCR, segmentasi, pengenalan identitas, anatomi, serta pemahaman pose dan emosi dari piksel belum tersedia. Hasil audit tidak menjamin kualitas artistik atau izin publikasi.

## Isi proyek

| Lokasi | Tanggung jawab |
| --- | --- |
| package.json, package-lock.json, tsconfig.json, vite.config.ts, index.html | Dependensi terkunci, konfigurasi dan titik masuk |
| src/schema.ts | Skema Zod dan tipe TypeScript |
| src/blueprint.ts, src/sample.ts | Adapter, prompt, mock dan episode contoh beranotasi |
| src/audit.ts, src/edit.ts | Mesin aturan, keputusan, mutasi, versi, fix |
| src/main.tsx, src/Stage.tsx, src/Inspector.tsx, src/Annotate.tsx, src/Auditor.tsx | Editor dan alur audit |
| src/render.ts, src/storage.ts, src/words.ts, src/styles.css | Render Canvas, ZIP, IndexedDB, HTTP, tampilan |
| src/art/ | Enam ilustrasi WebP contoh. Referensi peron-0 sampai peron-5 menunjuk aset tertanam |
| server/main.ts, server/api.ts, server/adapter.ts | Server lokal, snapshot dan gateway teks |
| scripts/examples.ts, scripts/browser.ts, tests/ | Fixture, uji UI, tes unit dan API |
| examples/ | Sumber, draf, episode, audit, versi terkoreksi, prompt sebelum/sesudah dan JSON Schema |
| docs/ | PRD, catatan pengujian dan lisensi dependensi antarmuka |
| dist/index.html | Salinan aplikasi mandiri siap dibuka |

JSON Schema bersifat pelengkap. Validasi relasi, keunikan, batas gabungan kotak, dan pemeriksaan cakupan beat dilakukan oleh kode TS. Enam ilustrasi demo dibuat khusus untuk contoh ini. Resolusi sumber tiap ilustrasi 512 × 512. Ekspor 1080 px memperbesar gambar tersebut. Gunakan aset produksi beresolusi memadai sebelum terbit.
