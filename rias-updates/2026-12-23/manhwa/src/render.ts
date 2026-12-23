import { zipSync } from 'fflate'
import { audit, linesFor, fits } from './audit'
import { type Episode, type Panel } from './schema'
const assets = import.meta.glob('./art/*.webp', {
  eager: true,
  query: '?inline',
  import: 'default',
}) as Record<string, string>
export function assetUrl(asset: string) {
  return asset.startsWith('data:') ? asset : assets['./art/' + asset + '.webp']
}
// Simpan maksimal enam gambar terdekode agar seret teks tetap responsif.
const recent = new Map<string, Promise<HTMLImageElement>>()
function load(src: string) {
  const cached = recent.get(src)
  if (cached) return cached
  const image = new Image()
  image.src = src
  const promise = image.decode().then(() => image)
  recent.set(src, promise)
  if (recent.size > 6) recent.delete(recent.keys().next().value!)
  return promise
}
export async function render(p: Panel, text = true, final = false) {
  const { width: w, height: h } = p.size
  const c = document.createElement('canvas')
  c.width = w
  c.height = h
  const ctx = c.getContext('2d')!
  ctx.fillStyle = '#282d34'
  ctx.fillRect(0, 0, w, h)
  if (p.frame) {
    const image = await load(assetUrl(p.frame.asset))
    const scale = Math.max(w / image.naturalWidth, h / image.naturalHeight)
    const sw = w / scale,
      sh = h / scale
    ctx.drawImage(
      image,
      (image.naturalWidth - sw) / 2,
      (image.naturalHeight - sh) / 2,
      sw,
      sh,
      0,
      0,
      w,
      h,
    )
  }
  if (text)
    for (const b of p.bubbles) {
      const x = b.box.x * w,
        y = b.box.y * h,
        bw = b.box.w * w,
        bh = b.box.h * h
      ctx.save()
      ctx.fillStyle = b.bg
      ctx.strokeStyle = '#111619'
      ctx.lineWidth = 4
      ctx.beginPath()
      ctx.roundRect(
        x,
        y,
        bw,
        bh,
        b.kind === 'narration' ? 4 : b.kind === 'sfx' ? 12 : Math.min(bw, bh) * 0.43,
      )
      ctx.fill()
      ctx.stroke()
      ctx.clip()
      ctx.fillStyle = b.fg
      ctx.textAlign = 'center'
      ctx.textBaseline = 'middle'
      ctx.font = (b.kind === 'sfx' ? 'italic 900 ' : '600 ') + b.fontPx + 'px Arial, sans-serif'
      const measure = (s: string) => ctx.measureText(s).width
      if (final && !fits(b, p, measure))
        throw new Error(p.id + ' / ' + b.id + ' terlalu panjang saat dirender. Perbesar balon.')
      const lines = linesFor(b.text, bw * 0.84, measure)
      lines.forEach((line, i) =>
        ctx.fillText(line, x + bw / 2, y + bh / 2 + (i - (lines.length - 1) / 2) * 1.22 * b.fontPx),
      )
      ctx.restore()
    }
  return c
}
export async function exportPages(ep: Episode) {
  if (!audit(ep).ready) throw new Error('Audit dan persetujuan belum lengkap.')
  const pages: Record<string, Uint8Array> = {}
  for (const [i, p] of ep.panels.entries()) {
    const art = await render(p, true, true)
    const c = document.createElement('canvas')
    c.width = 1080
    c.height = art.height + p.gutterAfter
    const ctx = c.getContext('2d')!
    ctx.fillStyle = '#ffffff'
    ctx.fillRect(0, 0, c.width, c.height)
    // Inset sisi untuk panel biasa. Pertahankan rasio dan ukuran lettering.
    const inset = p.size.fullBleed ? 0 : 24
    if (
      inset &&
      p.bubbles.some((b) => b.box.x * 1080 < inset || b.box.x * 1080 + b.box.w * 1080 > 1080 - inset)
    )
      throw new Error(p.id + ' · Teks menyentuh margin cetak. Geser atau pilih penuh.')
    ctx.drawImage(
      art,
      inset,
      0,
      art.width - 2 * inset,
      art.height,
      inset,
      0,
      art.width - 2 * inset,
      art.height,
    )
    const blob = await new Promise<Blob | null>((resolve) => c.toBlob(resolve, 'image/png'))
    if (!blob) throw new Error('Ekspor gambar gagal')
    pages[String(i + 1).padStart(3, '0') + '-' + p.id + '.png'] = new Uint8Array(
      await blob.arrayBuffer(),
    )
  }
  return new Blob([zipSync(pages, { level: 0 }).slice().buffer], { type: 'application/zip' })
}
