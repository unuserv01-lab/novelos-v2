import { z } from 'zod'

export const roles = [
  'establishing',
  'dialogue',
  'detail',
  'action',
  'emotion',
  'silence',
  'cliffhanger',
] as const
export const shots = [
  'extreme-wide',
  'wide',
  'medium',
  'close-up',
  'extreme-close-up',
  'insert',
] as const
export const angles = ['eye-level', 'high', 'low', 'overhead', 'dutch'] as const
export const transitions = ['cut', 'match', 'dissolve', 'jump', 'reestablish'] as const
export const axes = ['left', 'right', 'neutral'] as const
export const paces = ['fast', 'normal', 'hold'] as const
export const kinds = ['dialogue', 'narration', 'sfx', 'thought'] as const
export const builtin = ['peron-0', 'peron-1', 'peron-2', 'peron-3', 'peron-4', 'peron-5'] as const
export const WIDTH = 1080
export const id = z.string().regex(/^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$/)
const phrase = z.string().trim().min(1).max(1000)
const rev = z.number().int().positive().max(1e9)
const fraction = z.number().min(0).max(1)
export const RectSchema = z
  .strictObject({
    x: fraction,
    y: fraction,
    w: fraction.min(0.01),
    h: fraction.min(0.01),
  })
  .refine((b) => b.x + b.w <= 1.000001 && b.y + b.h <= 1.000001, 'Kotak melewati bidang panel')
export type Rect = z.infer<typeof RectSchema>
export const rect = (x: number, y: number, w: number, h: number): Rect => ({ x, y, w, h })
const unique = (a: string[]) => new Set(a).size === a.length
const uniqueIds = (a: { id: string }[]) => unique(a.map((v) => v.id))
export const BeatSchema = z.strictObject({ id, text: phrase, role: z.enum(roles).optional() })
export const SceneSchema = z.strictObject({
  id,
  excerpt: z.string().trim().min(1).max(40000),
  locationRef: phrase,
  time: phrase,
  beats: z.array(BeatSchema).min(1).max(120).refine(uniqueIds, 'ID beat ganda'),
})
export const RequestSchema = z.strictObject({ id, title: phrase, styleRef: phrase, scene: SceneSchema })
const color = z.string().regex(/^#[0-9a-fA-F]{6}$/)
export const BubbleSchema = z.strictObject({
  id,
  kind: z.enum(kinds),
  text: phrase,
  speaker: phrase.optional(),
  box: RectSchema,
  fontPx: z.number().int().min(8).max(180),
  fg: color,
  bg: color,
})
const CharacterSchema = z.strictObject({ ref: phrase, pose: phrase, expression: phrase })
const ZoneSchema = z.strictObject({ kind: z.enum(['face', 'action']), box: RectSchema })
const bitmap = z
  .string()
  .max(2800000)
  .regex(/^data:image\/(png|jpeg|webp);base64,[a-zA-Z0-9+/]+={0,2}$/)
export const FrameSchema = z.strictObject({
  asset: z.union([z.enum(builtin), bitmap]),
  observed: z
    .strictObject({
      source: z.enum(['human', 'vision']),
      shot: z.enum(shots),
      angle: z.enum(angles),
      focus: RectSchema,
      zones: z.array(ZoneSchema).max(30),
      characterRefs: z.array(phrase).max(20).refine(unique),
      locationRef: phrase,
      time: phrase,
      styleRef: phrase,
      axis: z.enum(axes),
    })
    .optional(),
})
export const PanelSchema = z.strictObject({
  id,
  version: rev,
  prevId: id.nullable(),
  sceneId: id,
  beatIds: z.array(id).min(1).max(120).refine(unique),
  title: phrase,
  role: z.enum(roles),
  shot: z.enum(shots),
  angle: z.enum(angles),
  composition: z.strictObject({ description: phrase, focus: RectSchema }),
  characters: z
    .array(CharacterSchema)
    .max(20)
    .refine((c) => unique(c.map((v) => v.ref)), 'Referensi karakter ganda'),
  background: phrase,
  action: phrase,
  axis: z.enum(axes),
  continuity: phrase,
  transition: z.enum(transitions),
  pace: z.enum(paces),
  size: z.strictObject({
    width: z.literal(WIDTH),
    height: z.number().int().min(400).max(3240),
    fullBleed: z.boolean(),
  }),
  safeArea: RectSchema,
  gutterAfter: z.number().int().min(0).max(1080),
  negative: z.array(phrase).max(40),
  bubbles: z.array(BubbleSchema).max(12).refine(uniqueIds, 'ID balon ganda'),
  frame: FrameSchema.optional(),
  status: z.enum(['draft', 'approved', 'rejected']),
  comments: z.array(z.strictObject({ text: phrase, at: z.iso.datetime() })).max(200),
})
export const EpisodeSchema = z
  .strictObject({
    schemaVersion: z.literal(1),
    id,
    version: rev,
    title: phrase,
    styleRef: phrase,
    reading: z.enum(['ltr', 'rtl']),
    scenes: z.array(SceneSchema).min(1).max(120).refine(uniqueIds, 'ID scene ganda'),
    panels: z.array(PanelSchema).min(1).max(120).refine(uniqueIds, 'ID panel ganda'),
  })
  .superRefine((ep, ctx) => {
    ep.panels.forEach((p, i) => {
      const issue = (field: string, message: string) =>
        ctx.addIssue({ code: 'custom', path: ['panels', i, field], message })
      const s = ep.scenes.find((v) => v.id === p.sceneId)
      if (!s) issue('sceneId', 'Scene hilang')
      else if (p.beatIds.some((b) => !s.beats.some((v) => v.id === b)))
        issue('beatIds', 'Beat tidak termasuk dalam scene')
      if (p.prevId !== (ep.panels[i - 1]?.id ?? null)) issue('prevId', 'Rantai panel salah')
      if (p.status === 'approved' && !p.frame?.observed)
        issue('status', 'Persetujuan memerlukan pemeriksaan gambar')
    })
  })
export type Scene = z.infer<typeof SceneSchema>
export type Input = z.infer<typeof RequestSchema>
export type Panel = z.infer<typeof PanelSchema>
export type Bubble = z.infer<typeof BubbleSchema>
export type Episode = z.infer<typeof EpisodeSchema>
export type Observation = NonNullable<NonNullable<Panel['frame']>['observed']>
export const fmtError = (e: unknown) =>
  e instanceof z.ZodError
    ? e.issues
        .slice(0, 3)
        .map((i) => i.path.join('.') + ' · ' + i.message)
        .join(' / ')
    : e instanceof Error
      ? e.message
      : String(e)
