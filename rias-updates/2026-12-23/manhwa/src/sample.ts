import { draftPanel, blankBubble } from './blueprint'
import {
  EpisodeSchema,
  rect as r,
  builtin,
  type Panel,
  type Input,
  type Observation,
  type Rect,
} from './schema'

export const sampleInput: Input = {
  id: 'peron-01',
  title: 'Peron Terakhir',
  styleRef: 'Noir hujan · tinta biru minyak dan cahaya ambar',
  scene: {
    id: 'SC01',
    locationRef: 'Stasiun Kota · peron 3',
    time: 'Malam, hujan',
    excerpt:
      'Hujan belum reda ketika Lila kembali ke peron yang ditutup sepuluh tahun lalu. Dari rel gelap terdengar peluit. Kunci kuningan di tangannya bergetar. Ia melompat meraih pintu kereta yang mulai menutup. Di balik kaca, pantulan matanya membeku. Adiknya menempelkan telapak tangan ke jendela. Anak itu tak bertambah usia sehari pun.',
    beats: [
      { id: 'B01', role: 'establishing', text: 'Lila kembali ke peron lama di tengah hujan.' },
      { id: 'B02', role: 'dialogue', text: 'Lila menoleh ke arah bunyi peluit.' },
      { id: 'B03', role: 'detail', text: 'Kunci kuningan bergetar di telapak Lila.' },
      { id: 'B04', role: 'action', text: 'Lila melompat meraih pintu yang menutup.' },
      { id: 'B05', role: 'silence', text: 'Mata Lila membeku. Tahan satu ketukan.' },
      { id: 'B06', role: 'cliffhanger', text: 'Adiknya menatap dari balik kaca. Ia tetap anak-anak.' },
    ],
  },
}
const scene = sampleInput.scene
const bubble = (kind: 'dialogue' | 'narration' | 'sfx', text: string, box: Rect, fontPx: number) => ({
  ...blankBubble('T01', text),
  kind,
  box,
  fontPx,
  ...(kind === 'dialogue' ? { speaker: 'Lila' } : {}),
  ...(kind === 'sfx' ? { fg: '#fffaf1', bg: '#992b18' } : {}),
})
const lila = (pose: string, expression: string) => [
  { ref: 'Lila-v1 · bob hitam, jas hujan kuning', pose, expression },
]
function make(i: number, props: Partial<Panel>, focus: Rect, zones: Observation['zones']): Panel {
  const p = { ...draftPanel(sampleInput, i), ...props }
  p.composition = { description: descriptions[i], focus }
  // Anotasi tangan pada ilustrasi tetap, bukan deteksi model.
  p.frame = {
    asset: builtin[i],
    observed: {
      source: 'human',
      shot: p.shot,
      angle: p.angle,
      focus: { ...focus },
      zones,
      characterRefs: p.characters.map((c) => c.ref),
      locationRef: scene.locationRef,
      time: scene.time,
      styleRef: sampleInput.styleRef,
      axis: p.axis,
    },
  }
  return p
}
const descriptions = [
  'Lila di kiri bawah. Jam peron di kanan atas. Rel mengarah ke titik hilang di kanan.',
  'Profil tiga perempat di kanan. Sisakan sisi kiri untuk suara Lila.',
  'Kunci di telapak tangan, tali merah jatuh dari atas.',
  'Lengan menyapu diagonal dari kiri bawah menuju celah pintu di kanan.',
  'Mata memenuhi bingkai. Pantulan jendela membelah iris.',
  'Anak di tengah jendela. Tangan menempel pada kaca di kiri wajah.',
]
export const sample = EpisodeSchema.parse({
  schemaVersion: 1,
  id: sampleInput.id,
  version: 1,
  title: sampleInput.title,
  styleRef: sampleInput.styleRef,
  reading: 'ltr',
  scenes: [scene],
  panels: [
    make(
      0,
      {
        title: 'Peron yang sunyi',
        axis: 'right',
        characters: lila('Membelakangi kamera', 'Waspada'),
        background: 'Peron art deco, jam gantung, rel basah',
        continuity: 'Tetapkan arah kedatangan kereta dari kanan dan posisi Lila di kiri.',
        bubbles: [
          bubble('narration', 'Sepuluh tahun lalu, peron ini ditutup.', r(0.09, 0.1, 0.49, 0.19), 40),
        ],
      },
      r(0.07, 0.56, 0.22, 0.41),
      [],
    ),
    make(
      1,
      {
        title: 'Suara peluit',
        axis: 'right',
        characters: lila('Menoleh ke kanan', 'Curiga'),
        bubbles: [bubble('dialogue', 'Kereta…?', r(0.09, 0.56, 0.34, 0.15), 24)],
      },
      r(0.54, 0.05, 0.34, 0.42),
      [{ kind: 'face', box: r(0.54, 0.05, 0.34, 0.42) }],
    ),
    make(
      2,
      {
        title: 'Kunci kuningan',
        angle: 'high',
        transition: 'match',
        characters: lila('Telapak terbuka', 'Wajah di luar bingkai'),
        continuity: 'Pertahankan tali merah dan lengan jas kuning.',
        gutterAfter: 64,
      },
      r(0.43, 0.15, 0.27, 0.61),
      [{ kind: 'action', box: r(0.43, 0.15, 0.27, 0.61) }],
    ),
    make(
      3,
      {
        title: 'Pintu menutup',
        axis: 'right',
        angle: 'low',
        shot: 'wide',
        characters: lila('Menjangkau pintu', 'Panik'),
        size: { width: 1080, height: 1200, fullBleed: true },
        bubbles: [bubble('sfx', 'BRAK!', r(0.59, 0.34, 0.32, 0.14), 52)],
      },
      r(0.66, 0.34, 0.2, 0.15),
      [
        { kind: 'face', box: r(0.28, 0.21, 0.2, 0.19) },
        { kind: 'action', box: r(0.66, 0.34, 0.2, 0.15) },
      ],
    ),
    make(
      4,
      {
        title: 'Tatapan beku',
        shot: 'extreme-close-up',
        transition: 'match',
        gutterAfter: 36,
        size: { width: 1080, height: 600, fullBleed: false },
        characters: lila('Terpaku', 'Terkejut'),
      },
      r(0.02, 0.22, 0.96, 0.41),
      [{ kind: 'face', box: r(0.02, 0.22, 0.96, 0.41) }],
    ),
    make(
      5,
      {
        title: 'Di balik kaca',
        characters: [
          { ref: 'Bima-v1 · syal merah', pose: 'Menempelkan tangan di kaca', expression: 'Sendu' },
        ],
        continuity: 'Syal merah Bima tetap terlihat melalui kaca berembun.',
        bubbles: [bubble('narration', 'Bima masih berusia tujuh tahun.', r(0.12, 0.76, 0.75, 0.14), 42)],
      },
      r(0.51, 0.17, 0.33, 0.34),
      [
        { kind: 'face', box: r(0.51, 0.17, 0.33, 0.34) },
        { kind: 'action', box: r(0.24, 0.42, 0.25, 0.31) },
      ],
    ),
  ],
})
