import { test } from 'node:test'
import assert from 'node:assert/strict'
import { audit, contrast, overlap } from '../src/audit'
import { sample, sampleInput } from '../src/sample'
import { EpisodeSchema, RectSchema, rect, type Episode } from '../src/schema'
import { generateBlueprint, imageJob, mock } from '../src/blueprint'
import { changePanel, fix, move, restructure, revise } from '../src/edit'
function corrected() {
  let ep = structuredClone(sample)
  for (let i = 0; i < 3; i++) ep = fix(ep, audit(ep).findings[0], true)
  return ep
}
function flags(set: (ep: Episode) => void) {
  const ep = corrected()
  set(ep)
  return audit(ep).findings.map((f) => f.code)
}
test('contoh menghasilkan tepat tiga temuan, bobot dan keputusan yang dijanjikan', () => {
  const r = audit(sample)
  assert.deepEqual(
    r.findings.map((f) => [f.panelId, f.code, f.severity, f.fix]),
    [
      ['P002', 'FONT', 'major', 'review'],
      ['P004', 'OCCLUSION', 'critical', 'review'],
      ['P005', 'HOLD', 'minor', 'safe'],
    ],
  )
  assert.equal(r.score, 75.2)
  assert.equal(r.decision, 'fail')
  assert.equal(
    r.categories.reduce((n, c) => n + c.weight, 0),
    100,
  )
  assert.deepEqual(
    r.categories.map((c) => c.score),
    [68, 40, 100, 88, 100],
  )
  assert.deepEqual(r, audit(JSON.parse(JSON.stringify(sample))))
})
test('kritis mengalahkan skor 85 dan major mengalahkan skor 92', () => {
  const ep = corrected()
  ep.panels[3].bubbles = sample.panels[3].bubbles
  assert.equal(audit(ep).score, 85)
  assert.equal(audit(ep).decision, 'fail')
  ep.panels[3].bubbles = []
  ep.panels[1].bubbles[0].fontPx = 35
  assert.equal(audit(ep).score, 92)
  assert.equal(audit(ep).decision, 'revise')
})
test('fix menghormati consent, menolak temuan usang dan menjaga input', () => {
  const report = audit(sample)
  assert.throws(() => fix(sample, report.findings[0]), /persetujuan/)
  const next = fix(sample, report.findings[2])
  assert.equal(next.panels[4].gutterAfter, 160)
  assert.throws(() => fix(next, report.findings[2]), /berubah/)
  assert.equal(sample.panels[4].gutterAfter, 36)
  assert.equal(corrected().panels[3].bubbles[0].box.x, 0.1)
})
test('skor 100 tidak otomatis siap ekspor, approval hangus setelah revisi', () => {
  const ep = corrected()
  assert.equal(audit(ep).score, 100)
  assert.equal(audit(ep).ready, false)
  const approved = revise(ep, (d) => {
    for (const p of d.panels) p.status = 'approved'
  })
  assert.equal(audit(approved).ready, true)
  const edited = changePanel(approved, 'P001', (p) => {
    p.action = 'Langkah pertama'
  })
  assert.equal(edited.panels[0].status, 'draft')
  assert.deepEqual(audit(edited).unapproved, ['P001'])
  assert.throws(() =>
    changePanel(sample, 'P004', (p) => {
      p.status = 'approved'
    }),
  )
})
test('penilaian parsial dan gambar yang diganti memerlukan pemeriksaan', () => {
  const ep = changePanel(corrected(), 'P002', (p) => {
    p.frame!.asset = 'peron-5'
  })
  assert.deepEqual(audit(ep).pending, ['P002'])
  assert.equal(audit(ep).decision, 'revise')
  assert.throws(() =>
    changePanel(ep, 'P002', (p) => {
      p.status = 'approved'
    }),
  )
  assert.ok(
    !changePanel(sample, 'P001', (p) => {
      p.size.height++
    }).panels[0].frame?.observed,
  )
})
test('geometri, sentuhan tepi, hitam putih dan nilai ambang', () => {
  assert.equal(contrast('#000000', '#ffffff'), 21)
  assert.equal(overlap(rect(0, 0, 0.5, 0.5), rect(0.5, 0, 0.5, 0.5)), 0)
  assert.deepEqual(
    flags((ep) => {
      ep.panels[1].bubbles[0].fontPx = 36
      ep.panels[4].gutterAfter = 160
    }),
    [],
  )
  assert.deepEqual(
    flags((ep) => {
      ep.panels[0].bubbles[0].fg = '#ffffff'
    }),
    ['CONTRAST'],
  )
  assert.ok(
    flags((ep) => {
      ep.panels[1].bubbles[0].box.x = 0
    }).includes('SAFE'),
  )
})
test('kontras, kepadatan, estimasi muat, luas teks, jeda hening', () => {
  const found = flags((ep) => {
    const b = structuredClone(ep.panels[0].bubbles[0])
    b.box = rect(0.1, 0.1, 0.8, 0.7)
    b.text = 'kata '.repeat(70)
    b.fg = b.bg
    ep.panels[4].bubbles = [b]
  })
  for (const c of ['DENSE', 'FIT', 'HIERARCHY', 'SILENCE', 'CONTRAST', 'OCCLUSION'])
    assert.ok(found.includes(c), c)
})
test('urutan LTR/RTL dan benturan antarbalon', () => {
  const ep = corrected(),
    p = ep.panels[0]
  p.bubbles[0].box = rect(0.5, 0.1, 0.4, 0.25)
  p.bubbles.push({ ...p.bubbles[0], id: 'T02', box: rect(0.07, 0.1, 0.4, 0.25) })
  assert.ok(audit(ep).findings.some((f) => f.code === 'ORDER'))
  ep.reading = 'rtl'
  assert.ok(!audit(ep).findings.some((f) => f.code === 'ORDER'))
  p.bubbles[1].box.x = 0.48
  assert.ok(audit(ep).findings.some((f) => f.code === 'COLLISION' && f.severity === 'critical'))
})
test('uji negatif hasil Flow melenceng meskipun prompt tetap', () => {
  const found = flags((ep) => {
    Object.assign(ep.panels[1].frame!.observed!, {
      shot: 'wide',
      styleRef: 'Foto',
      angle: 'low',
      locationRef: 'Dermaga',
      time: 'Siang',
      characterRefs: [],
      focus: rect(0.1, 0.5, 0.1, 0.1),
      axis: 'left',
    })
  })
  for (const c of [
    'CAST',
    'FOCUS',
    'MISMATCH_shot',
    'MISMATCH_styleRef',
    'MISMATCH_locationRef',
    'MISMATCH_time',
    'MISMATCH_axis',
    'MISMATCH_angle',
  ])
    assert.ok(found.includes(c), c)
})
test('pacing, pengulangan, sumbu dan transisi ruang/waktu', () => {
  const found = flags((ep) => {
    ep.panels.slice(0, 3).forEach((p) => (p.shot = 'medium'))
    ep.panels[1].axis = 'left'
    ep.panels[3].gutterAfter = 190
    ep.scenes.push({ ...ep.scenes[0], id: 'SC02', time: 'Besok' })
    ep.panels[5].sceneId = 'SC02'
  })
  for (const c of ['REPEAT', 'OPEN', 'AXIS', 'FAST', 'SPACE_TIME']) assert.ok(found.includes(c), c)
})
test('batas kategori tidak negatif', () => {
  const ep = corrected()
  for (const p of ep.panels) p.bubbles = [{ ...ep.panels[0].bubbles[0], fontPx: 8 }]
  assert.equal(audit(ep).categories[0].score, 0)
})
test('runtime menolak koordinat, enum, ID ganda, beat asing, prevId dan bidang liar', () => {
  assert.equal(RectSchema.safeParse(rect(0.5, 0, 0.51, 0.5)).success, false)
  const bad = (mutate: (d: Episode) => void) => {
    const d = structuredClone(sample)
    mutate(d)
    assert.equal(EpisodeSchema.safeParse(d).success, false)
  }
  bad((d) => {
    d.panels[1].id = d.panels[0].id
  })
  bad((d) => {
    d.panels[1].beatIds = ['B99']
  })
  bad((d) => {
    d.panels[1].prevId = null
  })
  bad((d) => {
    Object.assign(d.panels[1], { role: 'punch' })
  })
  bad((d) => {
    Object.assign(d, { rogue: 'a' })
  })
  bad((d) => {
    d.panels[1].bubbles.push(d.panels[1].bubbles[0])
  })
  bad((d) => {
    d.panels[1].frame!.asset = 'https://example.org/a.png'
  })
  bad((d) => {
    d.panels[1].size.height = -1
  })
})
test('mock deterministik, job bersifat lokal per panel dan kontrak model ketat', async () => {
  const a = await generateBlueprint(sampleInput),
    b = await generateBlueprint(sampleInput)
  assert.deepEqual(a, b)
  assert.equal(a.panels.length, 6)
  assert.equal(audit(a).pending.length, 6)
  const job = imageJob(sample, sample.panels[1])
  assert.ok(job.prompt.includes('Lila'))
  assert.ok(!job.prompt.includes('Kereta…?'))
  assert.equal(job.panelId, 'P002')
  await assert.rejects(() =>
    generateBlueprint(sampleInput, { name: 'bad', generate: async () => sample }),
  )
  await assert.rejects(
    () =>
      generateBlueprint(sampleInput, {
        ...mock,
        generate: async () => ({ ...a, panels: a.panels.slice(0, 3) }),
      }),
    /beat/,
  )
})
test('pecah, gabung, duplikat dan drag menjaga relasi dan urutan', () => {
  const two = restructure(sample, 0, 'split')
  assert.equal(two.panels.length, 7)
  assert.equal(two.panels[1].frame, undefined)
  const merged = restructure(two, 0, 'merge')
  assert.equal(merged.panels.length, 6)
  const dup = restructure(merged, 0, 'duplicate')
  assert.notEqual(dup.panels[1].id, dup.panels[0].id)
  const result = move(dup, 2, 0)
  assert.equal(result.panels[0].id, 'P002')
  assert.equal(result.panels[1].prevId, 'P002')
  assert.ok(EpisodeSchema.safeParse(result).success)
})
test('hapus panel tidak menyembunyikan beat yang hilang', () => {
  const next = restructure(corrected(), 2, 'remove')
  assert.deepEqual(audit(next).uncovered, [{ sceneId: 'SC01', beatId: 'B03' }])
  assert.equal(audit(next).decision, 'revise')
})
test('pragenerasi mencegah permintaan posisi subjek sekaligus ruang kosong', () => {
  const ep = structuredClone(sample),
    p = ep.panels[3]
  delete p.frame
  const job = imageJob(ep, p)
  assert.deepEqual(job.conflicts, ['T01'])
  assert.ok(!job.prompt.includes('Sisakan ruang kosong'))
  assert.ok(audit(ep).findings.some((f) => f.code === 'TARGET'))
  const ok = corrected()
  assert.deepEqual(imageJob(ok, ok.panels[3]).conflicts, [])
})
