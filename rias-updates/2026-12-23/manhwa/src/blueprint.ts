import { overlap } from './audit'
import {
  EpisodeSchema,
  RequestSchema,
  rect,
  WIDTH,
  type Input,
  type Episode,
  type Panel,
  type Bubble,
} from './schema'
export const blankBubble = (id: string, text = 'Teks baru'): Bubble => ({
  id,
  text,
  kind: 'dialogue',
  box: rect(0.1, 0.1, 0.5, 0.17),
  fontPx: 40,
  fg: '#151718',
  bg: '#ffffff',
})
function shotFor(role: Panel['role']): Panel['shot'] {
  switch (role) {
    case 'establishing':
      return 'wide'
    case 'emotion':
      return 'close-up'
    case 'detail':
      return 'insert'
    default:
      return 'medium'
  }
}
export function draftPanel(input: Input, i: number): Panel {
  const s = input.scene,
    b = s.beats[i]
  const role =
    b.role ?? (i === 0 ? 'establishing' : i === s.beats.length - 1 ? 'cliffhanger' : 'dialogue')
  const hold = ['emotion', 'silence', 'cliffhanger'].includes(role)
  return {
    id: 'P' + String(i + 1).padStart(3, '0'),
    prevId: i ? 'P' + String(i).padStart(3, '0') : null,
    version: 1,
    sceneId: s.id,
    beatIds: [b.id],
    title: b.text.slice(0, 40),
    role,
    shot: shotFor(role),
    angle: 'eye-level',
    composition: {
      description: 'Subjek di tengah, sisakan ruang teks di atas',
      focus: rect(0.28, 0.34, 0.44, 0.38),
    },
    characters: [],
    background: s.locationRef + ' · ' + s.time,
    action: b.text,
    axis: 'neutral',
    continuity: 'Pertahankan kostum, properti, cuaca dan orientasi shot sebelumnya.',
    transition: 'cut',
    pace: hold ? 'hold' : role === 'action' ? 'fast' : 'normal',
    size: {
      width: WIDTH,
      height: role === 'cliffhanger' ? 1440 : 1080,
      fullBleed: role === 'cliffhanger',
    },
    safeArea: rect(0.06, 0.06, 0.88, 0.88),
    gutterAfter: i === s.beats.length - 1 ? 0 : hold ? 180 : role === 'action' ? 40 : 96,
    negative: ['teks tertanam', 'watermark', 'objek ganda'],
    bubbles: [],
    status: 'draft',
    comments: [],
  }
}
export interface BlueprintAdapter {
  readonly name: string
  generate(input: Input): Promise<unknown>
}
export const mock: BlueprintAdapter = {
  name: 'one-beat-v1',
  async generate(q) {
    return {
      schemaVersion: 1,
      id: q.id,
      version: 1,
      title: q.title,
      styleRef: q.styleRef,
      reading: 'ltr',
      scenes: [q.scene],
      panels: q.scene.beats.map((_, i) => draftPanel(q, i)),
    }
  },
}
export async function generateBlueprint(
  raw: unknown,
  adapter: BlueprintAdapter = mock,
): Promise<Episode> {
  const q = RequestSchema.parse(raw)
  const ep = EpisodeSchema.parse(await adapter.generate(structuredClone(q)))
  if (
    ep.id !== q.id ||
    ep.styleRef !== q.styleRef ||
    ep.title !== q.title ||
    ep.scenes.length !== 1 ||
    JSON.stringify(ep.scenes[0]) !== JSON.stringify(q.scene)
  )
    throw new Error('Adapter mengubah sumber')
  if (ep.panels.some((p) => p.status !== 'draft' || p.frame))
    throw new Error('Adapter hanya boleh mengusulkan draf kosong tanpa aset')
  const covered = new Set(ep.panels.flatMap((p) => p.beatIds))
  if (q.scene.beats.some((b) => !covered.has(b.id))) throw new Error('Ada beat yang hilang')
  return ep
}
export function imageJob(ep: Episode, p: Panel) {
  const scene = ep.scenes.find((s) => s.id === p.sceneId)!
  const { width, height } = p.size
  const target = p.composition.focus
  const conflicts = p.bubbles
    .filter((b) => overlap(b.box, target) / (target.w * target.h) > 0.02)
    .map((b) => b.id)
  const prompt = [
    ep.styleRef,
    scene.locationRef + ' · ' + scene.time,
    ...(p.background === scene.locationRef + ' · ' + scene.time ? [] : [p.background]),
    p.role + ' / ' + p.shot + ' / ' + p.angle + ' / ' + p.axis,
    p.composition.description,
    'Fokus relatif (x,y,w,h) ' + JSON.stringify(p.composition.focus),
    ...p.characters.map((c) => [c.ref, c.pose, c.expression].join(' — ')),
    p.action,
    p.continuity,
    'Rasio ' + width + ':' + height + (p.size.fullBleed ? ', penuh sampai tepi' : ''),
    ...p.bubbles
      .filter((b) => !conflicts.includes(b.id))
      .map((b) => 'Sisakan ruang kosong di ' + JSON.stringify(b.box)),
    'Tanpa tulisan, balon, subtitle, atau logo. Hindari ' + p.negative.join(', ') + '.',
  ].join('\n')
  return {
    recipe: 'prompt-v1',
    conflicts,
    episodeId: ep.id,
    episodeVersion: ep.version,
    panelId: p.id,
    panelVersion: p.version,
    sceneId: p.sceneId,
    beatIds: p.beatIds,
    characterRefs: p.characters.map((c) => c.ref),
    locationRef: scene.locationRef,
    styleRef: ep.styleRef,
    width,
    height,
    prompt,
    negative: p.negative,
  }
}
