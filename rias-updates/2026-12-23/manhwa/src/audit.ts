import { EpisodeSchema, type Episode, type Panel, type Rect, type Bubble } from './schema'
export const weights = {
  readability: 25,
  composition: 25,
  continuity: 20,
  rhythm: 15,
  fidelity: 15,
} as const
export const categoryNames = {
  readability: 'Keterbacaan',
  composition: 'Komposisi',
  continuity: 'Kontinuitas',
  rhythm: 'Ritme',
  fidelity: 'Kesesuaian',
}
export const penalties = { critical: 60, major: 32, minor: 12 } as const
type Category = keyof typeof weights
type Severity = keyof typeof penalties
export type Finding = {
  id: string
  code: string
  panelId: string
  bubbleId?: string
  category: Category
  severity: Severity
  title: string
  evidence: string
  impact: string
  recommendation: string
  fix: 'safe' | 'review'
  box?: Rect
}
const area = (r: Rect) => r.w * r.h
export function overlap(a: Rect, b: Rect) {
  const side = (x: number, w: number, y: number, h: number) =>
    Math.max(0, Math.min(x + w, y + h) - Math.max(x, y))
  return side(a.x, a.w, b.x, b.w) * side(a.y, a.h, b.y, b.h)
}
function luminance(hex: string) {
  const v = [1, 3, 5]
    .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((n) => (n <= 0.04045 ? n / 12.92 : ((n + 0.055) / 1.055) ** 2.4))
  return v[0] * 0.2126 + v[1] * 0.7152 + v[2] * 0.0722
}
export function contrast(a: string, b: string) {
  const x = luminance(a),
    y = luminance(b)
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05)
}
// Satuan relatif untuk triase. Pemeriksaan akhir di kanvas memakai ukuran glif peramban.
export function linesFor(text: string, width: number, measure: (s: string) => number) {
  const lines: string[] = []
  for (const para of text.split('\n')) {
    let line = ''
    for (const word of para.trim().split(/\s+/)) {
      const next = line ? line + ' ' + word : word
      if (line && measure(next) > width) {
        lines.push(line)
        line = word
      } else line = next
    }
    lines.push(line)
  }
  return lines
}
export function fits(
  b: Bubble,
  p: Panel,
  measure = (s: string) => Array.from(s).length * b.fontPx * 0.56,
) {
  const w = b.box.w * p.size.width * 0.84,
    h = b.box.h * p.size.height * 0.84
  const lines = linesFor(b.text, w, measure)
  return lines.length * 1.22 * b.fontPx <= h && lines.every((l) => measure(l) <= w)
}
export const holdGap = 160
export function audit(input: Episode) {
  const ep = EpisodeSchema.parse(input)
  const findings: Finding[] = []
  const pending: string[] = []
  const uncovered: { sceneId: string; beatId: string }[] = []
  for (const scene of ep.scenes) {
    const covered = new Set(ep.panels.filter((p) => p.sceneId === scene.id).flatMap((p) => p.beatIds))
    for (const b of scene.beats)
      if (!covered.has(b.id)) uncovered.push({ sceneId: scene.id, beatId: b.id })
  }
  ep.panels.forEach((p, i) => {
    const prev = ep.panels[i - 1],
      next = ep.panels[i + 1],
      obs = p.frame?.observed,
      s = ep.scenes.find((s) => s.id === p.sceneId)!
    const add = (
      code: string,
      category: Category,
      severity: Severity,
      title: string,
      evidence: string,
      impact: string,
      recommendation: string,
      b?: Bubble,
      fix: Finding['fix'] = 'review',
    ) => {
      findings.push({
        id: [p.id, code, b?.id ?? '-', findings.length + 1].join(':'),
        code,
        panelId: p.id,
        category,
        severity,
        title,
        evidence,
        impact,
        recommendation,
        fix,
        ...(b ? { bubbleId: b.id, box: b.box } : {}),
      })
    }
    const words = p.bubbles.reduce((n, b) => n + b.text.split(/\s+/).length, 0)
    if (words > 40 || p.bubbles.length > 3)
      add(
        'DENSE',
        'readability',
        'major',
        'Teks terlalu padat',
        words + ' kata / ' + p.bubbles.length + ' balon',
        'Gambar kehilangan waktu baca.',
        'Ringkas menjadi maksimal 40 kata dan 3 balon atau pecah panel.',
      )
    if (p.bubbles.reduce((sum, b) => sum + area(b.box), 0) > 0.35)
      add(
        'HIERARCHY',
        'composition',
        'major',
        'Teks mendominasi bidang',
        'Luas kotak teks melebihi 35%',
        'Hierarki subjek melemah.',
        'Pindahkan sebagian dialog ke panel reaksi.',
      )
    for (const [j, b] of p.bubbles.entries()) {
      const box = b.box
      if (b.fontPx < 36)
        add(
          'FONT',
          'readability',
          'major',
          'Huruf terlalu kecil',
          b.fontPx + ' px pada lebar 1080 px ≈ ' + (b.fontPx / 3).toFixed(1) + ' px pada 360 px',
          'Pembaca ponsel sulit membaca.',
          'Naikkan ke 36 px dan periksa kembali pemenggalan.',
          b,
        )
      if (!fits(b, p))
        add(
          'FIT',
          'readability',
          'major',
          'Teks berisiko terpotong',
          'Estimasi teks melebihi 84% bidang balon',
          'Sebagian kalimat bisa hilang.',
          'Perbesar kotak atau pendekkan teks.',
          b,
        )
      const cr = contrast(b.fg, b.bg)
      if (cr < 4.5)
        add(
          'CONTRAST',
          'readability',
          'major',
          'Kontras rendah',
          cr.toFixed(2) + ' : 1',
          'Huruf sulit dibedakan dari latar balon.',
          'Pilih kombinasi warna dengan rasio minimal 4,5 : 1.',
          b,
        )
      if (overlap(box, p.safeArea) < area(box) - 1e-7)
        add(
          'SAFE',
          'composition',
          'major',
          'Teks di luar area aman',
          'Bagian kotak melewati batas panduan',
          'Huruf rawan terpotong.',
          'Geser seluruh kotak ke dalam batas putus-putus.',
          b,
        )
      const before = p.bubbles[j - 1]?.box
      if (
        before &&
        (box.y < before.y - 0.04 ||
          (Math.abs(box.y - before.y) <= 0.04 &&
            (ep.reading === 'ltr' ? box.x < before.x : box.x > before.x)))
      )
        add(
          'ORDER',
          'composition',
          'major',
          'Urutan balon terbalik',
          'Urutan ' + j + ' → ' + (j + 1) + ' berbeda dengan posisi ' + ep.reading,
          'Dialog dapat tertukar.',
          'Susun sesuai urutan narasi dari atas ke bawah.',
          b,
        )
      for (const a of p.bubbles.slice(0, j))
        if (overlap(box, a.box) > 1e-7)
          add(
            'COLLISION',
            'composition',
            'critical',
            'Balon berimpit',
            'Beririsan dengan ' + a.id,
            'Teks saling menutup.',
            'Pisahkan kotak balon.',
            b,
          )
      const target = p.composition.focus
      if (!obs && overlap(box, target) / area(target) > 0.02)
        add(
          'TARGET',
          'composition',
          'major',
          'Teks mengenai target',
          'Balon menutupi lebih dari 2% area fokus rencana',
          'Prompt berisiko meminta ruang teks dan subjek di tempat yang sama.',
          'Geser balon sebelum generasi.',
          b,
        )
      for (const zone of obs?.zones ?? []) {
        const ratio = overlap(box, zone.box) / area(zone.box)
        if (ratio > 0.02)
          add(
            'OCCLUSION',
            'composition',
            ratio >= 0.15 ? 'critical' : 'major',
            zone.kind === 'face' ? 'Teks menutup wajah' : 'Teks menutup aksi',
            Math.round(ratio * 100) + '% zona ' + zone.kind + ' tertutup ' + b.id,
            'Titik penting gambar tersembunyi.',
            'Seret balon menjauh dari zona merah dan tinjau hasilnya.',
            b,
          )
      }
    }
    if (!obs) pending.push(p.id)
    else {
      const expected = {
        shot: p.shot,
        angle: p.angle,
        axis: p.axis,
        styleRef: ep.styleRef,
        time: s.time,
        locationRef: s.locationRef,
      }
      for (const k of Object.keys(expected) as (keyof typeof expected)[]) {
        if (obs[k] !== expected[k])
          add(
            'MISMATCH_' + k,
            k === 'shot' || k === 'angle' ? 'fidelity' : 'continuity',
            'major',
            'Hasil berbeda · ' + k,
            obs[k] + ' ≠ ' + expected[k],
            'Gambar menyimpang dari rancangan.',
            'Periksa anotasi, lalu buat ulang panel bila hasil meleset.',
          )
      }
      const planned = p.characters.map((c) => c.ref).sort(),
        actual = [...obs.characterRefs].sort()
      if (JSON.stringify(planned) !== JSON.stringify(actual))
        add(
          'CAST',
          'continuity',
          'major',
          'Karakter tidak sesuai',
          actual.join(', ') + ' ≠ ' + planned.join(', '),
          'Identitas atau kostum dapat tertukar.',
          'Bandingkan dengan lembar karakter dan perbaiki aset.',
        )
      const a = p.composition.focus,
        b = obs.focus
      const d = Math.hypot(a.x + a.w / 2 - b.x - b.w / 2, a.y + a.h / 2 - b.y - b.h / 2)
      if (d > 0.16 || area(b) / area(a) > 2 || area(b) / area(a) < 0.5)
        add(
          'FOCUS',
          'fidelity',
          'major',
          'Fokus gambar meleset',
          'Jarak pusat ' + d.toFixed(2) + ', rasio luas ' + (area(b) / area(a)).toFixed(2),
          'Penekanan visual berubah.',
          'Sesuaikan crop atau regenerasi dengan posisi subjek yang terkunci.',
        )
    }
    const reset = ['jump', 'reestablish'].includes(p.transition)
    if (
      (!prev || prev.sceneId !== p.sceneId) &&
      (!['wide', 'extreme-wide'].includes(p.shot) || p.role !== 'establishing') &&
      !reset
    )
      add(
        'OPEN',
        'rhythm',
        'minor',
        'Orientasi belum jelas',
        'Scene dibuka dengan ' + p.shot,
        'Lokasi belum terbaca.',
        'Tambahkan establishing atau tandai lompatan yang disengaja.',
      )
    if (prev && !reset) {
      const ps = ep.scenes.find((s) => s.id === prev.sceneId)!
      if (ps.locationRef !== s.locationRef || ps.time !== s.time)
        add(
          'SPACE_TIME',
          'continuity',
          'major',
          'Ruang atau waktu meloncat',
          ps.locationRef + ' / ' + ps.time + ' → ' + s.locationRef + ' / ' + s.time,
          'Pembaca kehilangan orientasi.',
          'Gunakan jump atau reestablish setelah transisi diverifikasi.',
        )
      if (
        prev.sceneId === p.sceneId &&
        prev.axis !== 'neutral' &&
        p.axis !== 'neutral' &&
        prev.axis !== p.axis
      )
        add(
          'AXIS',
          'continuity',
          'major',
          'Arah layar berbalik',
          prev.axis + ' → ' + p.axis,
          'Arah gerak sulit diikuti.',
          'Sisipkan shot netral atau tetapkan ulang sumbu.',
        )
    }
    if (
      i >= 2 &&
      prev.shot === p.shot &&
      ep.panels[i - 2].shot === p.shot &&
      p.sceneId === ep.panels[i - 2].sceneId &&
      prev.sceneId === p.sceneId
    )
      add(
        'REPEAT',
        'rhythm',
        'minor',
        'Tiga shot serupa',
        p.shot + ' × 3',
        'Ritme bisa terasa datar.',
        'Ubah skala atau konfirmasi bahwa ini pengulangan sengaja.',
      )
    if (next && p.pace === 'hold' && p.gutterAfter < holdGap)
      add(
        'HOLD',
        'rhythm',
        'minor',
        'Jeda terlalu pendek',
        p.gutterAfter + ' px dari minimum ' + holdGap + ' px',
        'Revelasi berikutnya muncul terlalu cepat.',
        'Ubah jarak setelah panel ke 160 px.',
        undefined,
        'safe',
      )
    if (next && p.pace === 'fast' && p.gutterAfter > 96)
      add(
        'FAST',
        'rhythm',
        'minor',
        'Aksi kehilangan momentum',
        p.gutterAfter + ' px',
        'Jeda memutus gerak.',
        'Coba jarak 32–96 px.',
      )
    if (next && p.pace === 'normal' && p.gutterAfter < 48)
      add(
        'GAP',
        'rhythm',
        'minor',
        'Panel terlalu rapat',
        p.gutterAfter + ' px',
        'Dua momen bisa terbaca sebagai satu.',
        'Beri jarak minimal 48 px.',
      )
    if (p.role === 'silence' && p.bubbles.some((b) => b.kind !== 'sfx'))
      add(
        'SILENCE',
        'rhythm',
        'major',
        'Panel diam berisi suara naratif',
        'Ada teks selain SFX',
        'Jeda emosi hilang.',
        'Pindahkan kalimat atau ubah fungsi panel.',
      )
    if (p.role === 'emotion' && !['close-up', 'extreme-close-up'].includes(p.shot))
      add(
        'EMOTION',
        'rhythm',
        'minor',
        'Emosi dari jarak jauh',
        p.shot,
        'Ekspresi mungkin tidak terbaca.',
        'Pertimbangkan close-up.',
      )
    if (!next && p.role !== 'cliffhanger')
      add(
        'ENDING',
        'rhythm',
        'minor',
        'Periksa penutup',
        p.role,
        'Dorongan ke episode lanjutan bisa lemah.',
        'Verifikasi akhir tertutup atau gunakan cliffhanger.',
      )
  })
  const categories = (Object.keys(weights) as Category[]).map((key) => ({
    key,
    weight: weights[key],
    score: Math.max(
      0,
      100 - findings.filter((f) => f.category === key).reduce((t, f) => t + penalties[f.severity], 0),
    ),
  }))
  const score = Math.round(categories.reduce((t, c) => t + c.weight * c.score, 0) / 10) / 10
  const critical = findings.some((f) => f.severity === 'critical'),
    major = findings.some((f) => f.severity === 'major')
  const decision: 'pass' | 'fail' | 'revise' =
    critical || score < 70
      ? 'fail'
      : score < 90 || major || pending.length || uncovered.length
        ? 'revise'
        : 'pass'
  const unapproved = ep.panels.filter((p) => p.status !== 'approved').map((p) => p.id)
  return {
    ruleset: 'vertical-id/1.0',
    episodeId: ep.id,
    version: ep.version,
    score,
    decision,
    categories,
    findings,
    pending,
    uncovered,
    unapproved,
    ready: decision === 'pass' && !unapproved.length,
  }
}
export type Report = ReturnType<typeof audit>
