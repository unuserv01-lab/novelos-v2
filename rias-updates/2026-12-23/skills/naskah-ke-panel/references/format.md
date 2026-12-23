# Format

bible.json (deskripsi dalam bahasa Inggris, hanya ciri yang terlihat):
{"style": "...", "characters": {"ID": "nama, umur, tubuh, rambut, wajah, pakaian"}, "places": {"ID": "bentuk, bahan, ada/tidak langit, sumber cahaya"}}
Tokoh yang berganti tubuh/kostum besar = ID terpisah.

panels.json:
{"panels": [{
 "p": [1,2],            // nomor paragraf yang digambar
 "evidence": "kutipan persis dari paragraf itu",
 "place": "ID", "time": "midday, overcast",
 "characters": ["ID"],  // hanya yang terlihat
 "shot": "wide|medium|close-up|insert", "ratio": "9:16|3:4|1:1|16:9",
 "direction": "English. Satu momen beku: sudut kamera, posisi tiap tokoh, gerak tubuh, ekspresi wajah",
 "text": ["dialog/narasi persis dari paragraf, untuk lettering"]
}],
 "skip": {"7": "alasan paragraf tidak digambar"}}

Field opsional panel: "hook": true bila panel cocok jadi penutup episode (kejutan atau pertanyaan).

target.json (opsional, di folder kerja): {"episodes": 3, "panels_per_episode": 45}

## Memanjangkan tanpa mengarang
Satu paragraf boleh jadi beberapa panel: establishing, awal aksi, puncak aksi, reaksi wajah, detail benda. Kejadian dan dialog baru dilarang.

## Aturan arahan
- Gambarkan yang dilihat kamera. Perasaan diterjemahkan ke wajah dan tubuh.
- Kiasan tidak digambar harfiah.
- Satu panel satu aksi. Aksi berurutan = panel terpisah.
- Posisi kiri/kanan tokoh konsisten dalam satu adegan.
- Teks, angka, label: kosongkan di gambar, isi saat lettering.
- Jangan menambah kejadian yang tidak ada di bab.
