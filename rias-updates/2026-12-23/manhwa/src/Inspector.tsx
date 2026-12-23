import { Annotate } from './Annotate'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import {
  Check,
  ChevronDown,
  Clapperboard,
  CodeXml,
  CopyPlus,
  FileImage,
  ImagePlus,
  Layers3,
  MessageSquare,
  Plus,
  ScanFace,
  Scissors,
  Send,
  SlidersHorizontal,
  Trash2,
  Type,
  X,
  ArrowUp,
  ArrowDown,
  RefreshCw,
  ChevronRight,
  Link2,
} from 'lucide-react'
import {
  angles,
  shots,
  roles,
  axes,
  paces,
  transitions,
  kinds,
  rect,
  fmtError,
  type Episode,
  type Panel,
  type Observation,
  type Rect,
} from './schema'
import { blankBubble, imageJob } from './blueprint'
import { proposal, uid, updateText, type Operation } from './edit'
import { pad, roleName, shotName, statusName } from './words'
import { download } from './storage'

export function Field({
  label,
  value,
  onChange,
  rows = 0,
  numeric = false,
}: {
  label: string
  value: string | number
  onChange: (v: string) => void
  rows?: number
  numeric?: boolean
}) {
  const [v, set] = useState(String(value))
  useEffect(() => set(String(value)), [value])
  const save = () => {
    if (v !== String(value)) {
      onChange(v)
      set(String(value))
    }
  }
  return (
    <label>
      {label}
      {rows ? (
        <textarea rows={rows} value={v} onChange={(e) => set(e.target.value)} onBlur={save} />
      ) : (
        <input
          type={numeric ? 'number' : 'text'}
          value={v}
          onChange={(e) => set(e.target.value)}
          onBlur={save}
          onKeyDown={(e) => {
            if (e.key === 'Enter') e.currentTarget.blur()
          }}
        />
      )}
    </label>
  )
}
function Select<T extends string>({
  label,
  items,
  value,
  change,
  names,
}: {
  label: string
  items: readonly T[]
  value: T
  change: (v: T) => void
  names?: Record<T, string>
}) {
  return (
    <label>
      {label}
      <select value={value} onChange={(e) => change(e.target.value as T)}>
        {items.map((k) => (
          <option key={k} value={k}>
            {names?.[k] ?? k}
          </option>
        ))}
      </select>
    </label>
  )
}
function Box({ value, onChange }: { value: Rect; onChange: (b: Rect) => void }) {
  return (
    <div className="grid four">
      {(['x', 'y', 'w', 'h'] as const).map((k) => (
        <Field
          key={k}
          numeric
          label={k + ' %'}
          value={+(value[k] * 100).toFixed(2)}
          onChange={(v) => onChange({ ...value, [k]: Number(v) / 100 })}
        />
      ))}
    </div>
  )
}
function Group({
  label,
  icon,
  children,
  open = false,
}: {
  label: string
  icon: ReactNode
  children: ReactNode
  open?: boolean
}) {
  return (
    <details open={open}>
      <summary>
        {icon}
        {label}
        <ChevronDown />
      </summary>
      <div className="fields">{children}</div>
    </details>
  )
}
type Props = {
  ep: Episode
  p: Panel
  i: number
  apply: (fn: (p: Panel) => void) => void
  op: (name: Operation) => void
  move: (to: number) => void
  notify: (s: string) => void
  tab: number
  setTab: (n: number) => void
  approve: boolean
}
function Observations({ ep, p, apply, notify }: Props) {
  const [v, set] = useState<Observation>(p.frame?.observed ?? proposal(ep, p))
  const patch = (x: Partial<Observation>) => set({ ...v, ...x, source: 'human' })
  const upload = useRef<HTMLInputElement>(null)
  const [edited, setEdited] = useState(false)
  const job = imageJob(ep, p)
  async function read(f: File) {
    try {
      if (!['image/png', 'image/webp', 'image/jpeg'].includes(f.type) || f.size > 2000000)
        throw new Error('Pilih PNG, JPEG atau WebP maksimal 2 MB.')
      const img = await createImageBitmap(f)
      const large = img.width * img.height > 20000000
      img.close()
      if (large) throw new Error('Gambar melebihi 20 megapiksel.')
      const reader = new FileReader()
      reader.onload = () => {
        apply((t) => {
          t.frame = { asset: String(reader.result) }
        })
        set(proposal(ep, p))
        setEdited(false)
      }
      reader.onerror = () => notify('Gambar gagal dibaca')
      reader.readAsDataURL(f)
    } catch (e) {
      notify(fmtError(e))
    }
  }
  return (
    <>
      <Group open icon={<RefreshCw />} label="Regenerasi satu panel">
        <p>Salin prompt ke Flow. Muat hasilnya di sini untuk diperiksa. Panel lain tetap utuh.</p>
        {job.conflicts.length > 0 && (
          <p className="warn">
            Ruang teks {job.conflicts.join(', ')} menabrak target. Geser balon dahulu. Prompt mengabaikan
            ruang yang bertabrakan.
          </p>
        )}
        <textarea rows={6} value={job.prompt} readOnly onFocus={(e) => e.target.select()} />
        <div className="grid">
          <button
            disabled={!!job.conflicts.length}
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(job.prompt)
                notify('Prompt disalin')
              } catch {
                notify('Pilih teks prompt untuk menyalin manual.')
              }
            }}
          >
            <CopyPlus /> Salin
          </button>
          <button disabled={!!job.conflicts.length} onClick={() => download(p.id + '-job.json', job)}>
            <CodeXml /> Job JSON
          </button>
        </div>
        <input
          hidden
          type="file"
          ref={upload}
          accept="image/png,image/jpeg,image/webp"
          onChange={(e) => {
            const f = e.target.files?.[0]
            if (f) void read(f)
            e.target.value = ''
          }}
        />
        <button className="filled" onClick={() => upload.current?.click()}>
          <ImagePlus />
          {p.frame ? 'Ganti gambar' : 'Unggah gambar'}
        </button>
      </Group>
      {p.frame && (
        <Group open icon={<ScanFace />} label="Anotasi hasil">
          <p className={p.frame.observed ? 'good' : 'warn'}>
            {p.frame.observed
              ? 'Ada anotasi tersimpan.'
              : 'Belum diperiksa. Nilai awal mengikuti target.'}
          </p>
          <p>
            Catat yang tampak pada hasil crop. Periksa posisi wajah, aksi, dan fokus sebelum menyimpan.
            Perubahan baru diaudit sesudah disimpan.
          </p>
          <Annotate p={p} v={v} patch={patch} />
          <div className="grid">
            <Select
              label="Shot aktual"
              items={shots}
              value={v.shot}
              change={(shot) => patch({ shot })}
              names={shotName}
            />
            <Select
              label="Sudut aktual"
              items={angles}
              value={v.angle}
              change={(angle) => patch({ angle })}
            />
          </div>
          <Select label="Arah layar" items={axes} value={v.axis} change={(axis) => patch({ axis })} />
          <Field
            label="ID karakter · pisahkan dengan |"
            value={v.characterRefs.join(' | ')}
            onChange={(s) =>
              patch({
                characterRefs: s
                  .split('|')
                  .map((x) => x.trim())
                  .filter(Boolean),
              })
            }
          />
          {(['styleRef', 'locationRef', 'time'] as const).map((k, i) => (
            <Field
              key={k}
              label={['Gaya', 'Lokasi', 'Waktu'][i]}
              value={v[k]}
              onChange={(s) => patch({ [k]: s })}
            />
          ))}
          <label>Fokus aktual</label>
          <Box value={v.focus} onChange={(focus) => patch({ focus })} />
          {v.zones.map((z, j) => (
            <div key={j} className="subbox">
              <div className="between">
                <Select
                  label="Zona"
                  items={['face', 'action'] as const}
                  value={z.kind}
                  change={(kind) =>
                    patch({ zones: v.zones.map((t, k) => (k === j ? { ...t, kind } : t)) })
                  }
                />
                <button
                  title="Hapus zona"
                  onClick={() => patch({ zones: v.zones.filter((_, k) => k !== j) })}
                >
                  <Trash2 />
                </button>
              </div>
              <Box
                value={z.box}
                onChange={(box) =>
                  patch({ zones: v.zones.map((t, k) => (k === j ? { ...t, box } : t)) })
                }
              />
            </div>
          ))}
          <button
            onClick={() =>
              patch({ zones: [...v.zones, { kind: 'face', box: rect(0.3, 0.3, 0.3, 0.3) }] })
            }
          >
            <Plus /> Tambah zona
          </button>
          <label className="check">
            <input type="checkbox" checked={edited} onChange={(e) => setEdited(e.target.checked)} />
            Saya sudah memeriksa gambar dan semua zona penting.
          </label>
          <button
            className="primary"
            disabled={!edited}
            onClick={() => {
              apply((t) => {
                t.frame!.observed = { ...v, source: 'human' }
              })
              setEdited(false)
            }}
          >
            Simpan anotasi
          </button>
        </Group>
      )}
    </>
  )
}
export function Inspector(props: Props) {
  const { ep, p, i, apply, op, move, tab, setTab, approve } = props
  const [comment, setComment] = useState('')
  const update = (v: Partial<Panel>) => apply((t) => Object.assign(t, v))
  const scene = ep.scenes.find((s) => s.id === p.sceneId)!
  return (
    <aside className="inspector">
      <div className="panelhead">
        <div className="between">
          <h2>Panel {pad(i)}</h2>
          <span className={'badge ' + p.status}>{statusName[p.status]}</span>
        </div>
        <div className="tabs">
          {['Detail', 'Gambar', 'Komentar'].map((s, j) => (
            <button key={s} className={tab === j ? 'active' : ''} onClick={() => setTab(j)}>
              {j === 0 ? <SlidersHorizontal /> : j === 1 ? <FileImage /> : <MessageSquare />}
              {s}
              {j === 2 && p.comments.length ? ' ' + p.comments.length : ''}
            </button>
          ))}
        </div>
      </div>
      <div className="inscroll" key={p.id + tab}>
        {tab === 0 && (
          <>
            <Group open icon={<Clapperboard />} label="Rancangan panel">
              <Field label="Judul panel" value={p.title} onChange={(title) => update({ title })} />
              <div className="grid">
                <Select
                  label="Fungsi naratif"
                  items={roles}
                  names={roleName}
                  value={p.role}
                  change={(role) => update({ role })}
                />
                <Select
                  label="Tipe shot"
                  items={shots}
                  names={shotName}
                  value={p.shot}
                  change={(shot) => update({ shot })}
                />
                <Select
                  label="Sudut kamera"
                  items={angles}
                  value={p.angle}
                  change={(angle) => update({ angle })}
                />
                <Select label="Ritme" items={paces} value={p.pace} change={(pace) => update({ pace })} />
              </div>
              <Field label="Aksi" value={p.action} onChange={(action) => update({ action })} rows={2} />
              <Field
                label="Komposisi"
                value={p.composition.description}
                rows={3}
                onChange={(description) =>
                  apply((t) => {
                    t.composition.description = description
                  })
                }
              />
            </Group>
            <Group open icon={<Type />} label={'Teks & balon · ' + p.bubbles.length}>
              {p.bubbles.map((b, j) => (
                <div key={b.id} className="subbox">
                  <div className="between">
                    <b>{b.id}</b>
                    <div className="row">
                      <button
                        title="Baca lebih awal"
                        disabled={!j}
                        onClick={() =>
                          apply((t) => {
                            t.bubbles.splice(j - 1, 0, ...t.bubbles.splice(j, 1))
                          })
                        }
                      >
                        <ArrowUp />
                      </button>
                      <button
                        title="Hapus balon"
                        onClick={() =>
                          apply((t) => {
                            t.bubbles.splice(j, 1)
                          })
                        }
                      >
                        <Trash2 />
                      </button>
                    </div>
                  </div>
                  <Field
                    value={b.text}
                    label="Teks"
                    rows={2}
                    onChange={(text) => apply((t) => updateText(t, j, { text }))}
                  />
                  <div className="grid">
                    <Select
                      label="Jenis"
                      items={kinds}
                      value={b.kind}
                      change={(kind) => apply((t) => updateText(t, j, { kind }))}
                    />
                    <Field
                      numeric
                      label="Font (px)"
                      value={b.fontPx}
                      onChange={(v) => apply((t) => updateText(t, j, { fontPx: +v }))}
                    />
                  </div>
                  <Field
                    label="Pembicara"
                    value={b.speaker ?? ''}
                    onChange={(v) => apply((t) => updateText(t, j, { speaker: v || undefined }))}
                  />
                  <div className="grid">
                    {(['fg', 'bg'] as const).map((k, m) => (
                      <Field
                        key={k}
                        label={m ? 'Latar hex' : 'Huruf hex'}
                        value={b[k]}
                        onChange={(v) => apply((t) => updateText(t, j, { [k]: v }))}
                      />
                    ))}
                  </div>
                  <Box value={b.box} onChange={(box) => apply((t) => updateText(t, j, { box }))} />
                </div>
              ))}
              <button
                onClick={() =>
                  apply((t) => {
                    t.bubbles.push(blankBubble(uid('T')))
                  })
                }
              >
                <Plus /> Tambah balon
              </button>
            </Group>
            <Group icon={<Layers3 />} label="Ukuran & transisi">
              <div className="grid">
                <Field
                  numeric
                  label="Tinggi (px)"
                  value={p.size.height}
                  onChange={(s) =>
                    apply((t) => {
                      t.size.height = +s
                    })
                  }
                />
                <Field
                  numeric
                  label="Jarak bawah (px)"
                  value={p.gutterAfter}
                  onChange={(s) => update({ gutterAfter: +s })}
                />
              </div>
              <label className="check">
                <input
                  type="checkbox"
                  checked={p.size.fullBleed}
                  onChange={() =>
                    apply((t) => {
                      t.size.fullBleed = !t.size.fullBleed
                    })
                  }
                />
                Penuh sampai tepi
              </label>
              <p>Perubahan tinggi membatalkan anotasi gambar.</p>
              <Select
                label="Transisi masuk"
                items={transitions}
                value={p.transition}
                change={(transition) => update({ transition })}
              />
              <label>Area aman</label>
              <Box value={p.safeArea} onChange={(safeArea) => update({ safeArea })} />
              <label>Target fokus</label>
              <Box
                value={p.composition.focus}
                onChange={(focus) =>
                  apply((t) => {
                    t.composition.focus = focus
                  })
                }
              />
            </Group>
            <Group icon={<Link2 />} label="Karakter & kontinuitas">
              <p>
                {scene.locationRef} · {scene.time} · {ep.styleRef}
              </p>
              <label>Beat sumber</label>
              {scene.beats.map((b) => (
                <label className="check" key={b.id}>
                  <input
                    type="checkbox"
                    checked={p.beatIds.includes(b.id)}
                    onChange={() =>
                      apply((t) => {
                        t.beatIds = t.beatIds.includes(b.id)
                          ? t.beatIds.filter((id) => id !== b.id)
                          : [...t.beatIds, b.id]
                      })
                    }
                  />
                  {b.id} · {b.text}
                </label>
              ))}
              <Select
                label="Arah layar"
                items={axes}
                value={p.axis}
                change={(axis) => update({ axis })}
              />
              <Field
                label="Latar"
                value={p.background}
                onChange={(background) => update({ background })}
                rows={2}
              />
              <Field
                label="Kontinuitas"
                value={p.continuity}
                onChange={(continuity) => update({ continuity })}
                rows={3}
              />
              <Field
                label="Hindari · satu per baris"
                value={p.negative.join('\n')}
                onChange={(v) => update({ negative: v.split('\n').filter(Boolean) })}
                rows={3}
              />
              {p.characters.map((c, j) => (
                <div className="subbox" key={j}>
                  {(['ref', 'pose', 'expression'] as const).map((k, n) => (
                    <Field
                      key={k}
                      label={['ID karakter', 'Pose', 'Ekspresi'][n]}
                      value={c[k]}
                      onChange={(v) =>
                        apply((t) => {
                          t.characters[j][k] = v
                        })
                      }
                    />
                  ))}
                  <button
                    onClick={() =>
                      apply((t) => {
                        t.characters.splice(j, 1)
                      })
                    }
                  >
                    Hapus karakter
                  </button>
                </div>
              ))}
              <button
                onClick={() =>
                  apply((t) => {
                    t.characters.push({ ref: uid('C'), pose: 'Berdiri', expression: 'Netral' })
                  })
                }
              >
                <Plus /> Karakter
              </button>
            </Group>
            <button className="regen" onClick={() => setTab(1)}>
              <RefreshCw /> Prompt & regenerasi <ChevronRight />
            </button>
            <p className="meta">
              {p.id} · v{p.version} · {p.sceneId} / {p.beatIds.join(', ')}
            </p>
          </>
        )}
        {tab === 1 && <Observations {...props} key={p.id + String(p.size.height)} />}
        {tab === 2 && (
          <div className="fields comments">
            {p.comments.length === 0 && <p>Belum ada komentar untuk panel ini.</p>}
            {p.comments.map((c, j) => (
              <div className="subbox" key={j}>
                {c.text}
                <small>{new Date(c.at).toLocaleString('id-ID')}</small>
              </div>
            ))}
            <textarea
              placeholder="Tulis catatan untuk panel…"
              rows={4}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
            />
            <button
              disabled={!comment.trim()}
              onClick={() => {
                apply((t) => {
                  t.comments.push({ text: comment, at: new Date().toISOString() })
                })
                setComment('')
              }}
            >
              <Send /> Simpan komentar
            </button>
          </div>
        )}
      </div>
      <div className="bottom">
        <div className="row smalltools">
          <button title="Naik" disabled={!i} onClick={() => move(i - 1)}>
            <ArrowUp />
          </button>
          <button title="Turun" disabled={i === ep.panels.length - 1} onClick={() => move(i + 1)}>
            <ArrowDown />
          </button>
          <button title="Duplikat panel" onClick={() => op('duplicate')}>
            <CopyPlus />
          </button>
          <button title="Pecah panel" onClick={() => op('split')}>
            <Scissors />
          </button>
          <button
            title="Gabung dengan berikutnya"
            disabled={i === ep.panels.length - 1}
            onClick={() => op('merge')}
          >
            <Layers3 />
          </button>
          <button title="Hapus panel" disabled={ep.panels.length === 1} onClick={() => op('remove')}>
            <Trash2 />
          </button>
        </div>
        <div className="grid">
          <button disabled={p.status === 'rejected'} onClick={() => update({ status: 'rejected' })}>
            <X /> Tolak
          </button>
          <button
            className="primary"
            title={approve ? 'Setujui panel' : 'Periksa gambar dan selesaikan masalah besar/kritis'}
            disabled={!approve || p.status === 'approved'}
            onClick={() => update({ status: 'approved' })}
          >
            <Check />
            {p.status === 'approved' ? 'Disetujui' : 'Setujui'}
          </button>
        </div>
      </div>
    </aside>
  )
}
