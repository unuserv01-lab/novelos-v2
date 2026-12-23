import { EpisodeSchema, rect, type Episode, type Panel, type Observation, type Bubble } from './schema'
import { draftPanel } from './blueprint'
import { audit, holdGap, type Finding } from './audit'

export const uid = (prefix: string) => prefix + crypto.randomUUID().slice(0, 12)
export function proposal(ep: Episode, p: Panel): Observation {
  const s = ep.scenes.find((s) => s.id === p.sceneId)!
  return {
    source: 'human',
    characterRefs: p.characters.map((c) => c.ref),
    styleRef: ep.styleRef,
    locationRef: s.locationRef,
    time: s.time,
    shot: p.shot,
    angle: p.angle,
    axis: p.axis,
    focus: { ...p.composition.focus },
    zones: [],
  }
}
export function revise(ep: Episode, change: (copy: Episode) => void): Episode {
  const copy = structuredClone(ep)
  change(copy)
  copy.version++
  const old = new Map(ep.panels.map((p) => [p.id, p]))
  copy.panels.forEach((p, i) => {
    p.prevId = copy.panels[i - 1]?.id ?? null
    const was = old.get(p.id)
    if (!was) {
      p.version = 1
      p.status = 'draft'
      return
    }
    const resized = was.size.height !== p.size.height
    if (p.frame && (resized || was.frame?.asset !== p.frame.asset)) delete p.frame.observed
    const comparable = (a: Panel) =>
      JSON.stringify({ ...a, status: undefined, comments: undefined, version: undefined })
    const contextChanged = ep.styleRef !== copy.styleRef || ep.reading !== copy.reading
    const visual = comparable(was) !== comparable(p) || contextChanged
    if (visual) p.status = 'draft'
    if (visual || p.status !== was.status || JSON.stringify(p.comments) !== JSON.stringify(was.comments))
      p.version = was.version + 1
  })
  const parsed = EpisodeSchema.parse(copy)
  const report = audit(parsed)
  for (const p of parsed.panels) {
    if (
      p.status === 'approved' &&
      report.findings.some((f) => f.panelId === p.id && f.severity !== 'minor')
    ) {
      if (old.get(p.id)?.status !== 'approved')
        throw new Error('Selesaikan temuan besar atau kritis sebelum menyetujui.')
      p.status = 'draft'
      p.version = (old.get(p.id)?.version ?? 0) + 1
    }
  }
  return parsed
}
export function changePanel(ep: Episode, id: string, fn: (p: Panel) => void) {
  return revise(ep, (d) => {
    const p = d.panels.find((x) => x.id === id)
    if (!p) throw new Error('Panel tidak ditemukan')
    fn(p)
  })
}
export function move(ep: Episode, from: number, to: number) {
  if (!ep.panels[from] || !ep.panels[to]) throw new Error('Posisi tidak valid')
  return revise(ep, (d) => {
    d.panels.splice(to, 0, ...d.panels.splice(from, 1))
  })
}
export type Operation = 'add' | 'duplicate' | 'remove' | 'split' | 'merge'
export function restructure(ep: Episode, index: number, op: Operation) {
  const fresh = uid('P')
  return revise(ep, (d) => {
    const p = d.panels[index],
      q = d.panels[index + 1]
    if (!p) throw new Error('Panel tidak ada')
    const s = d.scenes.find((v) => v.id === p.sceneId)!
    if (op === 'remove') {
      if (d.panels.length === 1) throw new Error('Sisakan satu panel')
      d.panels.splice(index, 1)
      return
    }
    if (op === 'merge') {
      if (!q || q.sceneId !== p.sceneId)
        throw new Error('Gabungkan dua panel bersebelahan dalam satu scene.')
      p.beatIds = [...new Set([...p.beatIds, ...q.beatIds])]
      p.action += ' / ' + q.action
      p.gutterAfter = q.gutterAfter
      p.size.height = Math.min(3240, p.size.height + q.size.height)
      p.bubbles = [...p.bubbles, ...q.bubbles.map((b) => ({ ...b, id: uid('T') }))].map((b, j, all) => ({
        ...b,
        box: rect(0.1, 0.08 + (j * 0.84) / all.length, 0.8, Math.min(0.19, 0.78 / all.length)),
      }))
      p.characters.push(...q.characters.filter((c) => !p.characters.some((x) => x.ref === c.ref)))
      p.comments.push(...q.comments)
      delete p.frame
      d.panels.splice(index + 1, 1)
      return
    }
    const copy =
      op === 'add'
        ? draftPanel(
            { id: d.id, title: d.title, styleRef: d.styleRef, scene: s },
            s.beats.findIndex((b) => b.id === p.beatIds[0]),
          )
        : structuredClone(p)
    copy.id = fresh
    copy.comments = []
    copy.status = 'draft'
    copy.title = (
      op === 'add' ? 'Panel baru' : p.title + (op === 'split' ? ' · B' : ' · salinan')
    ).slice(0, 1000)
    if (op === 'split') {
      p.size.height = copy.size.height = Math.max(400, Math.round(p.size.height / 2))
      copy.bubbles = p.bubbles.splice(Math.ceil(p.bubbles.length / 2))
      if (p.beatIds.length > 1) copy.beatIds = p.beatIds.splice(Math.ceil(p.beatIds.length / 2))
      p.gutterAfter = 72
      delete p.frame
      delete copy.frame
    }
    d.panels.splice(index + 1, 0, copy)
  })
}
export function fix(ep: Episode, f: Finding, confirmed = false) {
  if (!audit(ep).findings.some((v) => JSON.stringify(v) === JSON.stringify(f)))
    throw new Error('Temuan sudah berubah. Audit ulang.')
  if (f.fix !== 'safe' && !confirmed) throw new Error('Perlu persetujuan editor')
  return changePanel(ep, f.panelId, (p) => {
    const b = p.bubbles.find((v) => v.id === f.bubbleId)
    if (f.code === 'HOLD') {
      p.gutterAfter = holdGap
      return
    }
    if (b && f.code === 'FONT') {
      b.fontPx = 36
      return
    }
    if (b && f.code === 'OCCLUSION') {
      const trial = structuredClone(ep)
      const target = trial.panels.find((v) => v.id === p.id)!.bubbles.find((v) => v.id === b.id)!
      for (const [x, y] of [
        [0.1, 0.72],
        [0.1, 0.1],
        [0.55, 0.72],
        [0.55, 0.1],
      ]) {
        if (x + b.box.w > 1 || y + b.box.h > 1) continue
        target.box = { ...b.box, x, y }
        if (
          !audit(trial).findings.some(
            (v) => v.panelId === p.id && ['SAFE', 'COLLISION', 'OCCLUSION', 'ORDER'].includes(v.code),
          )
        ) {
          b.box = target.box
          return
        }
      }
      throw new Error('Tidak ada kandidat aman. Geser balon secara manual.')
    }
    throw new Error('Perbaiki melalui editor')
  })
}
export const blankObservation = (ep: Episode, p: Panel) => JSON.stringify(proposal(ep, p), null, 2)
export function updateText(p: Panel, j: number, patch: Partial<Bubble>) {
  Object.assign(p.bubbles[j], patch)
}
