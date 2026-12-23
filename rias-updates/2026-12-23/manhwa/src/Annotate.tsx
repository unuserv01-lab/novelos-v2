import { useRef, useState, type PointerEvent } from 'react'
import { rect, type Panel, type Observation, type Rect } from './schema'
import { assetUrl } from './render'
import { styleBox } from './Stage'

export function Annotate({
  p,
  v,
  patch,
}: {
  p: Panel
  v: Observation
  patch: (x: Partial<Observation>) => void
}) {
  const [mode, choose] = useState<'focus' | 'face' | 'action'>('focus')
  const anchor = useRef<[number, number] | null>(null)
  const [preview, set] = useState<Rect | null>(null)
  function pos(e: PointerEvent<HTMLDivElement>): [number, number] {
    const bounds = e.currentTarget.getBoundingClientRect()
    const clamp = (x: number) => Math.min(1, Math.max(0, x))
    return [clamp((e.clientX - bounds.x) / bounds.width), clamp((e.clientY - bounds.y) / bounds.height)]
  }
  function box(e: PointerEvent<HTMLDivElement>) {
    const [x, y] = pos(e),
      [a, b] = anchor.current!
    return rect(Math.min(x, a), Math.min(y, b), Math.abs(x - a), Math.abs(y - b))
  }
  function end() {
    anchor.current = null
    set(null)
  }
  return (
    <>
      <p>
        Pilih jenis, lalu tarik kotak di gambar ini. Fokus mengganti kotak kuning. Wajah dan aksi
        menambahkan zona merah.
      </p>
      <div className="row drawtools">
        {(['focus', 'face', 'action'] as const).map((m, j) => (
          <button key={m} className={mode === m ? 'on' : ''} onClick={() => choose(m)}>
            {['Fokus', 'Wajah', 'Aksi'][j]}
          </button>
        ))}
      </div>
      <div
        className="mark"
        style={{
          aspectRatio: 1080 / p.size.height,
          backgroundImage: 'url("' + assetUrl(p.frame!.asset) + '")',
        }}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId)
          anchor.current = pos(e)
        }}
        onPointerMove={(e) => {
          if (anchor.current) set(box(e))
        }}
        onPointerCancel={end}
        onPointerUp={(e) => {
          if (!anchor.current) return
          const r = box(e)
          if (r.w >= 0.01 && r.h >= 0.01) {
            if (mode === 'focus') patch({ focus: r })
            else patch({ zones: [...v.zones, { kind: mode, box: r }] })
          }
          end()
        }}
      >
        <div className="planned" style={styleBox(p.composition.focus)} />
        <div className="observed" style={styleBox(v.focus)} />
        {v.zones.map((z, i) => (
          <div key={i} className="zone" style={styleBox(z.box)}>
            <span>{i + 1}</span>
          </div>
        ))}
        {preview && <div className="draftzone" style={styleBox(preview)} />}
      </div>
    </>
  )
}
