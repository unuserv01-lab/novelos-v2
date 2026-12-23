import { useEffect, useRef, useState, type CSSProperties, type PointerEvent } from 'react'
import { ImageIcon, Minus, Plus, Scan, ScanFace, Type, Maximize, Eye, EyeOff } from 'lucide-react'
import { type Panel, type Rect, type Episode } from './schema'
import { render } from './render'
import { shotName, pad } from './words'
export const styleBox = (r: Rect): CSSProperties => ({
  left: r.x * 100 + '%',
  top: r.y * 100 + '%',
  width: r.w * 100 + '%',
  height: r.h * 100 + '%',
})
const clamp = (n: number, a: number, b: number) => Math.max(a, Math.min(b, n))
type Drag = { box: Rect; index: number; x: number; y: number; mode: 'move' | 'resize' }
function Artwork({
  p,
  current,
  safe,
  zones,
  showText,
  reading,
  select,
  update,
}: {
  p: Panel
  current: boolean
  safe: boolean
  zones: boolean
  showText: boolean
  reading: boolean
  select: () => void
  update: (i: number, r: Rect) => void
}) {
  const surface = useRef<HTMLDivElement>(null)
  const [error, setError] = useState(false)
  const [visible, setVisible] = useState(false)
  useEffect(() => {
    const observer = new IntersectionObserver((entries) => setVisible(entries[0].isIntersecting), {
      rootMargin: '1100px',
    })
    observer.observe(surface.current!)
    return () => observer.disconnect()
  }, [])
  const content = JSON.stringify(p.bubbles)
  const start = useRef<Drag | null>(null)
  const [draft, setDraft] = useState<{ index: number; box: Rect } | null>(null)
  const frame = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    if (!visible) return
    let active = true
    const preview = draft
      ? { ...p, bubbles: p.bubbles.map((b, i) => (i === draft.index ? { ...b, box: draft.box } : b)) }
      : p
    render(preview, showText)
      .then((c) => {
        if (!active || !frame.current) return
        frame.current.getContext('2d')!.drawImage(c, 0, 0)
        setError(false)
      })
      .catch(() => {
        if (active) setError(true)
      })
    return () => {
      active = false
    }
  }, [visible, p.frame?.asset, p.size.height, content, draft, showText])
  function begin(e: PointerEvent<HTMLDivElement>, index: number) {
    e.stopPropagation()
    if (!current) {
      select()
      return
    }
    const mode = (e.target as HTMLElement).tagName === 'I' ? 'resize' : 'move'
    start.current = { box: p.bubbles[index].box, index, x: e.clientX, y: e.clientY, mode }
    e.currentTarget.setPointerCapture(e.pointerId)
  }
  function drag(e: PointerEvent) {
    const a = start.current
    if (!a || !surface.current) return
    const view = surface.current.getBoundingClientRect(),
      b = a.box
    const dx = (e.clientX - a.x) / view.width,
      dy = (e.clientY - a.y) / view.height
    const box =
      a.mode === 'move'
        ? { ...b, x: clamp(b.x + dx, 0, 1 - b.w), y: clamp(b.y + dy, 0, 1 - b.h) }
        : { ...b, w: clamp(b.w + dx, 0.01, 1 - b.x), h: clamp(b.h + dy, 0.01, 1 - b.y) }
    setDraft({ box, index: a.index })
  }
  const obs = p.frame?.observed
  return (
    <div
      className={'art ' + (current && !reading ? 'selected' : '')}
      ref={surface}
      onClick={select}
      style={{ aspectRatio: 1080 / p.size.height }}
    >
      <canvas
        ref={frame}
        width={visible ? 1080 : 1}
        height={visible ? p.size.height : 1}
        aria-label={p.title}
      />
      {(!p.frame || error) && (
        <div className="placeholder">
          <ImageIcon size={32} />
          {error ? 'Gambar gagal dimuat' : 'Belum ada gambar'}
          <small>{p.action}</small>
        </div>
      )}
      {reading && !p.size.fullBleed && <div className="inset" />}
      {!reading && (
        <>
          {safe && <div className="guide" style={styleBox(p.safeArea)} />}
          {zones && (
            <>
              <div className="planned" style={styleBox(p.composition.focus)}>
                <span>Target</span>
              </div>
              {obs && (
                <div className="observed" style={styleBox(obs.focus)}>
                  <span>Aktual</span>
                </div>
              )}
              {obs?.zones.map((z, j) => (
                <div key={j} className="zone" style={styleBox(z.box)}>
                  <span>{z.kind === 'face' ? 'Wajah' : 'Aksi'}</span>
                </div>
              ))}
            </>
          )}
          {showText &&
            p.bubbles.map((b, j) => (
              <div
                key={b.id}
                title="Seret untuk memindahkan atau tarik sudut untuk mengubah ukuran"
                className="handle"
                style={styleBox(draft?.index === j ? draft.box : b.box)}
                onPointerDown={(e) => begin(e, j)}
                onPointerMove={drag}
                onPointerCancel={() => {
                  start.current = null
                  setDraft(null)
                }}
                onPointerUp={() => {
                  if (draft) update(draft.index, draft.box)
                  start.current = null
                  setDraft(null)
                }}
              >
                <i />
              </div>
            ))}
        </>
      )}
    </div>
  )
}
export function Stage({
  ep,
  selected,
  choose,
  apply,
  zones,
  setZones,
  reading,
  setReading,
}: {
  ep: Episode
  selected: string
  choose: (id: string) => void
  apply: (id: string, fn: (p: Panel) => void) => void
  zones: boolean
  setZones: (x: boolean) => void
  reading: boolean
  setReading: (x: boolean) => void
}) {
  const [safe, setSafe] = useState(true),
    [text, setText] = useState(true),
    [zoom, setZoom] = useState(100)
  const [height, setHeight] = useState<{ id: string; value: number } | null>(null)
  const scroll = useRef<HTMLDivElement>(null)
  return (
    <section className={'stage ' + (reading ? 'reading' : '')}>
      <div className="tools">
        {!reading && (
          <div className="row">
            <button
              className={safe ? 'on' : ''}
              title="Area aman"
              aria-pressed={safe}
              onClick={() => setSafe(!safe)}
            >
              <Scan /> <span>Area aman</span>
            </button>
            <button
              className={zones ? 'on' : ''}
              aria-pressed={zones}
              title="Zona fokus, wajah dan aksi"
              onClick={() => setZones(!zones)}
            >
              <ScanFace />
              <span>Zona</span>
            </button>
            <button
              className={text ? 'on' : ''}
              title="Teks"
              aria-pressed={text}
              onClick={() => setText(!text)}
            >
              <Type />
            </button>
          </div>
        )}
        <div className="row zoom">
          <button title="Perkecil" disabled={zoom <= 60} onClick={() => setZoom(zoom - 10)}>
            <Minus />
          </button>
          <button title="Kembali ke 100%" onClick={() => setZoom(100)}>
            {zoom}%
          </button>
          <button title="Perbesar" disabled={zoom >= 160} onClick={() => setZoom(zoom + 10)}>
            <Plus />
          </button>
        </div>
        <button
          title="Pratinjau baca"
          className={reading ? 'on' : ''}
          onClick={() => setReading(!reading)}
        >
          {reading ? <EyeOff /> : <Eye />}
          <span>{reading ? 'Kembali' : 'Pratinjau'}</span>
        </button>
      </div>
      <div className="scroll" ref={scroll}>
        <div className="strip" style={{ width: ((reading ? 360 : 426) * zoom) / 100 }}>
          {ep.panels.map((p, i) => (
            <article key={p.id} id={'panel-' + p.id} className={p.id === selected ? 'current' : ''}>
              {!reading && (
                <div className="cap" onClick={() => choose(p.id)}>
                  <strong>
                    {pad(i)} <em>/</em> {shotName[p.shot]}
                  </strong>
                  <span>
                    {p.size.width} × {height?.id === p.id ? height.value : p.size.height}
                  </span>
                </div>
              )}
              <div
                style={
                  height?.id === p.id
                    ? {
                        height:
                          (height.value * (scroll.current?.querySelector('.art')?.clientWidth ?? 426)) /
                          1080,
                        overflow: 'hidden',
                      }
                    : undefined
                }
              >
                <Artwork
                  p={p}
                  current={selected === p.id}
                  safe={safe}
                  showText={reading || text}
                  zones={zones}
                  reading={reading}
                  select={() => {
                    if (!reading) choose(p.id)
                  }}
                  update={(j, box) =>
                    apply(p.id, (p) => {
                      p.bubbles[j].box = box
                    })
                  }
                />
              </div>
              {!reading && selected === p.id && (
                <button
                  className="height"
                  title="Tarik untuk mengubah tinggi. Perubahan membatalkan anotasi."
                  onPointerDown={(e) => {
                    const btn = e.currentTarget,
                      initial = e.clientY,
                      width = btn.parentElement!.clientWidth
                    btn.setPointerCapture(e.pointerId)
                    btn.onpointermove = (ev) =>
                      setHeight({
                        id: p.id,
                        value: clamp(
                          Math.round(p.size.height + ((ev.clientY - initial) * 1080) / width),
                          400,
                          3240,
                        ),
                      })
                    btn.onpointerup = (ev) => {
                      btn.onpointermove = null
                      setHeight(null)
                      const val = clamp(
                        Math.round(p.size.height + ((ev.clientY - initial) * 1080) / width),
                        400,
                        3240,
                      )
                      if (val !== p.size.height)
                        apply(p.id, (v) => {
                          v.size.height = val
                        })
                    }
                    btn.onpointercancel = () => {
                      btn.onpointermove = null
                      setHeight(null)
                    }
                  }}
                >
                  <Maximize size={12} />
                </button>
              )}
              <div className="gutter" style={{ paddingTop: (p.gutterAfter / 1080) * 100 + '%' }} />
            </article>
          ))}
        </div>
      </div>
    </section>
  )
}
