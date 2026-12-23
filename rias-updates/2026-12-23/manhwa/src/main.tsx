import { useEffect, useRef, useState, useMemo, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import {
  AlertTriangle,
  ArrowDownToLine,
  BookOpen,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  CloudCheck,
  Download,
  FileJson,
  FolderOpen,
  GripVertical,
  History,
  ImageIcon,
  Layers,
  PanelLeft,
  Plus,
  Redo2,
  ScanLine,
  Settings2,
  Undo2,
  Upload,
  X,
} from 'lucide-react'
import { EpisodeSchema, fmtError, type Episode, type Panel, type Input } from './schema'
import { sample, sampleInput } from './sample'
import { assetUrl, exportPages } from './render'
import { audit, type Finding } from './audit'
import { generateBlueprint } from './blueprint'
import { changePanel, fix, move, restructure, revise, uid, type Operation } from './edit'
import { loadDraft, persist, request, online, download } from './storage'
import { pad, shotName } from './words'
import { Inspector, Field } from './Inspector'
import { Stage } from './Stage'
import { Auditor } from './Auditor'
import './styles.css'

type Dialog = 'export' | 'history' | 'project' | 'new' | 'review' | null
type Entry = { episode: Episode; base: number }
const jump = (id: string) =>
  requestAnimationFrame(() => document.getElementById('panel-' + id)?.scrollIntoView({ block: 'start' }))
function Modal({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  return (
    <div
      className="backdrop"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) close()
      }}
    >
      <section role="dialog" aria-modal="true" aria-label={title} className="modal">
        <div className="between">
          <h2>{title}</h2>
          <button onClick={close} title="Tutup">
            <X />
          </button>
        </div>
        {children}
      </section>
    </div>
  )
}
function SceneForm({ submit }: { submit: (q: Input) => void }) {
  const [title, setTitle] = useState('Episode baru'),
    [source, setSource] = useState(sampleInput.scene.excerpt)
  const [place, setPlace] = useState('Peron'),
    [time, setTime] = useState('Malam'),
    [style, setStyle] = useState('Manhwa noir')
  const [beats, setBeats] = useState(sampleInput.scene.beats.map((v) => v.text).join('\n'))
  return (
    <>
      <label>
        Judul
        <input value={title} onChange={(e) => setTitle(e.target.value)} />
      </label>
      <div className="grid">
        <label>
          Lokasi
          <input value={place} onChange={(e) => setPlace(e.target.value)} />
        </label>
        <label>
          Waktu
          <input value={time} onChange={(e) => setTime(e.target.value)} />
        </label>
      </div>
      <label>
        Gaya
        <input value={style} onChange={(e) => setStyle(e.target.value)} />
      </label>
      <label>
        Potongan novel
        <textarea rows={4} value={source} onChange={(e) => setSource(e.target.value)} />
      </label>
      <button onClick={() => setBeats(source.replace(/([.?!])\s+/g, '$1\n'))}>Pisah per kalimat</button>
      <label>
        Beat · satu baris per panel
        <textarea rows={6} value={beats} onChange={(e) => setBeats(e.target.value)} />
      </label>
      <p>
        Mode lokal membuat satu panel kosong per beat. Penentuan aksi, karakter, dan gambar tetap perlu
        ditinjau.
      </p>
      <button
        className="primary"
        onClick={() =>
          submit({
            id: uid('ep'),
            title,
            styleRef: style,
            scene: {
              id: 'SC01',
              excerpt: source,
              locationRef: place,
              time,
              beats: beats
                .split('\n')
                .filter((v) => v.trim())
                .map((text, i) => ({ id: 'B' + pad(i), text })),
            },
          })
        }
      >
        Buat blueprint
      </button>
    </>
  )
}
function Studio({ initial, warning }: { initial: Entry; warning: string }) {
  const [entry, setEntry] = useState(initial)
  const { episode: ep, base } = entry
  const [past, setPast] = useState<Entry[]>([]),
    [future, setFuture] = useState<Entry[]>([])
  const [selected, setSelected] = useState(ep.panels[0].id),
    [auditing, setAuditing] = useState(false)
  const [tab, setTab] = useState(0),
    [zones, setZones] = useState(false),
    [reading, setReading] = useState(false)
  const [mobile, setMobile] = useState<'list' | 'panel' | 'canvas'>('canvas')
  const [dialog, modal] = useState<Dialog>(null),
    [versions, setVersions] = useState<number[]>([])
  const [review, setReview] = useState<Finding | null>(null),
    [toast, notify] = useState(warning)
  const [saved, setSaved] = useState('Menyimpan'),
    [busy, setBusy] = useState(false)
  const importing = useRef<HTMLInputElement>(null)
  const i = Math.max(
      0,
      ep.panels.findIndex((p) => p.id === selected),
    ),
    p = ep.panels[i]
  const report = useMemo(() => audit(ep), [ep])
  const issue = (id: string) => report.findings.filter((f) => f.panelId === id)
  const approve = !!p.frame?.observed && !issue(p.id).some((f) => f.severity !== 'minor')
  const toError = (e: unknown) => notify(fmtError(e))
  useEffect(() => {
    let active = true
    setSaved('Menyimpan')
    persist(entry)
      .then(() => {
        if (active) setSaved('Tersimpan lokal')
      })
      .catch(() => {
        if (active) setSaved('Gagal simpan · ekspor JSON')
      })
    return () => {
      active = false
    }
  }, [entry])
  useEffect(() => {
    const token = setTimeout(() => notify(''), 4500)
    return () => clearTimeout(token)
  }, [toast])
  useEffect(() => {
    const esc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        modal(null)
        setMobile('canvas')
        setReading(false)
      }
    }
    window.addEventListener('keydown', esc)
    return () => window.removeEventListener('keydown', esc)
  }, [])
  function choose(id: string, scroll = false) {
    setSelected(id)
    if (scroll) {
      jump(id)
      setMobile('canvas')
    }
  }
  function put(episode: Episode, focus?: string, b = base) {
    setPast([...past, entry].slice(-24))
    setFuture([])
    setEntry({ episode, base: b })
    if (focus) choose(focus, true)
  }
  function history(redo = false) {
    const target = (redo ? future : past).at(-1)
    if (!target) return
    if (redo) {
      setFuture(future.slice(0, -1))
      setPast([...past, entry])
    } else {
      setPast(past.slice(0, -1))
      setFuture([...future, entry])
    }
    const reset = target.episode.id === ep.id ? { ...target, base } : target
    setEntry(reset)
    choose(reset.episode.panels.find((x) => x.id === p.id)?.id ?? reset.episode.panels[0].id, true)
  }
  function apply(id: string, fn: (p: Panel) => void) {
    try {
      put(changePanel(ep, id, fn))
    } catch (e) {
      toError(e)
    }
  }
  function operation(op: Operation) {
    if (
      ['split', 'merge', 'remove'].includes(op) &&
      !confirm(
        op === 'remove'
          ? 'Hapus panel ini? Anda dapat mengurungkan perubahan.'
          : 'Susun ulang draf dan teks dari panel ini? Aset dan anotasi panel terkait akan dilepas. Versi sebelumnya bisa dipulihkan dengan Urungkan.',
      )
    )
      return
    try {
      const next = restructure(ep, i, op)
      const idx = ['duplicate', 'add', 'split'].includes(op)
        ? i + 1
        : Math.min(i, next.panels.length - 1)
      put(next, next.panels[idx].id)
      setTab(0)
      setAuditing(false)
    } catch (e) {
      toError(e)
    }
  }
  function reorder(from: number, to: number) {
    if (from === to) return
    try {
      put(move(ep, from, to), ep.panels[from].id)
    } catch (e) {
      toError(e)
    }
  }
  function open(episode: Episode, revision = episode.id === ep.id ? base : 0) {
    put(EpisodeSchema.parse(episode), episode.panels[0].id, revision)
    modal(null)
    setTab(0)
    setAuditing(false)
    setReading(false)
    setZones(false)
  }
  async function run(fn: () => Promise<void>) {
    setBusy(true)
    try {
      await fn()
    } catch (e) {
      toError(e)
    } finally {
      setBusy(false)
    }
  }
  function changeMode(on: boolean) {
    setAuditing(on)
    setZones(on)
    setReading(false)
    setMobile('panel')
  }
  function correct(f: Finding) {
    try {
      choose(f.panelId, true)
      const next = fix(ep, f, true)
      if (f.fix === 'review') {
        setReview(f)
        modal('review')
      } else {
        put(next)
        notify('Jarak diperbaiki. Audit diperbarui.')
      }
    } catch (e) {
      toError(e)
    }
  }
  function showHistory() {
    modal('history')
    setVersions([])
    if (online)
      void run(async () =>
        setVersions((await request<{ versions: number[] }>('episodes/' + ep.id)).versions),
      )
  }
  async function saving() {
    const { revision } = await request<{ revision: number }>('episodes/' + ep.id, { base, episode: ep })
    setEntry((prev) => (prev.episode.id === ep.id ? { ...prev, base: revision } : prev))
    setVersions((prev) => [revision, ...prev])
    notify('Revisi ' + revision + ' tersimpan di server lokal.')
  }
  const reviewPanel = review ? ep.panels.find((v) => v.id === review.panelId) : undefined
  const proposed = dialog === 'review' && review ? fix(ep, review, true) : undefined
  const changed = proposed?.panels
    .find((v) => v.id === reviewPanel?.id)
    ?.bubbles.find((b) => b.id === review?.bubbleId)
  return (
    <main className={'app mobile-' + mobile + (reading ? ' preview' : '')}>
      <header>
        <div className="brand">
          <span className="logo">
            <i />
            <i />
            <i />
          </span>
          NovelOS
        </div>
        <button className="project" onClick={() => modal('project')}>
          <span>{ep.title}</span>
          <ChevronDown />
        </button>
        <nav>
          <button className={!auditing ? 'active' : ''} onClick={() => changeMode(false)}>
            <Layers />
            Panel Blueprint
          </button>
          <button className={auditing ? 'active' : ''} onClick={() => changeMode(true)}>
            <ScanLine />
            Layout Auditor <em>{report.findings.length}</em>
          </button>
        </nav>
        <div className="actions">
          <span className="sync" title={saved}>
            <CloudCheck />
            {saved}
          </span>
          <button title="Urungkan" disabled={!past.length} onClick={() => history()}>
            <Undo2 />
          </button>
          <button title="Ulangi" disabled={!future.length} onClick={() => history(true)}>
            <Redo2 />
          </button>
          <button title="Riwayat versi" onClick={showHistory}>
            <History />
          </button>
          <button className="primary" onClick={() => modal('export')}>
            <Download /> Ekspor
          </button>
        </div>
      </header>
      <aside className="rail">
        <div className="between railhead">
          <h2>
            Daftar panel <em>{ep.panels.length}</em>
          </h2>
          <button title="Kelola episode" onClick={() => modal('project')}>
            <FolderOpen />
          </button>
        </div>
        <div className="cards">
          {ep.panels.map((a, j) => {
            const flags = issue(a.id)
            return (
              <button
                key={a.id}
                className={'card ' + (a.id === p.id ? 'picked' : '')}
                draggable
                onDragStart={(e) => {
                  e.dataTransfer.setData('text/plain', a.id)
                }}
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault()
                  reorder(
                    ep.panels.findIndex((x) => x.id === e.dataTransfer.getData('text/plain')),
                    j,
                  )
                }}
                onClick={() => choose(a.id, true)}
              >
                <GripVertical className="grip" />
                <span className="thumb">
                  {a.frame ? (
                    <img src={assetUrl(a.frame.asset)} alt="" draggable={false} />
                  ) : (
                    <ImageIcon />
                  )}
                  <i>{pad(j)}</i>
                </span>
                <span className="info">
                  <strong>{a.title}</strong>
                  <small>{shotName[a.shot]}</small>
                </span>
                {flags.length ? (
                  <AlertTriangle
                    className={flags.some((f) => f.severity === 'critical') ? 'critical' : 'warn'}
                  />
                ) : a.status === 'approved' ? (
                  <CheckCircle2 className="good" />
                ) : a.status === 'rejected' ? (
                  <X className="critical" />
                ) : (
                  <i className="plain" />
                )}
              </button>
            )
          })}
          <button className="add" onClick={() => operation('add')}>
            <Plus />
            Tambah panel
          </button>
        </div>
        <div className="railfoot">
          <div className="between">
            <b>Persetujuan</b>
            <span>
              {ep.panels.length - report.unapproved.length} / {ep.panels.length}
            </span>
          </div>
          <div className="bar">
            <i style={{ width: (1 - report.unapproved.length / ep.panels.length) * 100 + '%' }} />
          </div>
        </div>
      </aside>
      <Stage {...{ ep, selected: p.id, choose, apply, zones, setZones, reading, setReading }} />
      {auditing ? (
        <Auditor
          ep={ep}
          report={report}
          selected={p.id}
          inspect={(id) => choose(id, true)}
          correct={correct}
          edit={(id, n) => {
            choose(id, true)
            changeMode(false)
            setTab(n)
            setZones(n === 1)
          }}
        />
      ) : (
        <Inspector
          key={p.id}
          ep={ep}
          p={p}
          i={i}
          apply={(fn) => apply(p.id, fn)}
          op={operation}
          move={(to) => reorder(i, to)}
          notify={notify}
          tab={tab}
          setTab={(n) => {
            setTab(n)
            setZones(n === 1)
          }}
          approve={approve}
        />
      )}
      <footer className="mobilebar">
        <button
          onClick={() => {
            setReading(false)
            setMobile('list')
          }}
        >
          <PanelLeft />
          Panel
        </button>
        <button onClick={() => setMobile('canvas')}>
          <BookOpen />
          Kanvas
        </button>
        <button
          onClick={() => {
            setReading(false)
            setMobile('panel')
          }}
        >
          <Settings2 />
          {auditing ? 'Audit' : 'Detail'}
        </button>
      </footer>
      {dialog === 'project' && (
        <Modal title="Kelola episode" close={() => modal(null)}>
          <Field
            label="Judul"
            value={ep.title}
            onChange={(title) => {
              try {
                put(
                  revise(ep, (d) => {
                    d.title = title
                  }),
                )
              } catch (e) {
                toError(e)
              }
            }}
          />
          <Field
            label="Referensi gaya"
            value={ep.styleRef}
            onChange={(style) => {
              try {
                put(
                  revise(ep, (d) => {
                    d.styleRef = style
                  }),
                )
              } catch (e) {
                toError(e)
              }
            }}
          />
          <label>
            Urutan balon sebaris
            <select
              value={ep.reading}
              onChange={(e) =>
                put(
                  revise(ep, (d) => {
                    d.reading = e.target.value as 'ltr' | 'rtl'
                  }),
                )
              }
            >
              <option value="ltr">Kiri ke kanan</option>
              <option value="rtl">Kanan ke kiri</option>
            </select>
          </label>
          <p>
            {ep.id} · v{ep.version} · {ep.scenes.length} scene · {ep.panels.length} panel
          </p>
          <p>{ep.scenes.find((s) => s.id === p.sceneId)?.excerpt}</p>
          <input
            type="file"
            hidden
            ref={importing}
            accept=".json"
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) void run(async () => open(EpisodeSchema.parse(JSON.parse(await f.text()))))
              e.target.value = ''
            }}
          />
          <button onClick={() => modal('new')}>
            <Plus /> Episode dari scene
          </button>
          <button onClick={() => importing.current?.click()}>
            <Upload /> Impor JSON episode
          </button>
          <button onClick={() => open(sample, ep.id === sample.id ? base : 0)}>
            <BookOpen /> Pulihkan contoh enam panel
          </button>
          <p>
            Satu draf aktif disimpan di peramban. Unduh JSON atau simpan revisi sebelum berganti proyek.
          </p>
        </Modal>
      )}
      {dialog === 'new' && (
        <Modal title="Dari novel ke panel" close={() => modal(null)}>
          <SceneForm
            submit={(q) =>
              void run(async () =>
                open(online ? await request<Episode>('blueprint', q) : await generateBlueprint(q)),
              )
            }
          />
        </Modal>
      )}
      {dialog === 'history' && (
        <Modal title="Riwayat versi" close={() => modal(null)}>
          <p>
            {saved} · {ep.id} · v{ep.version} · {past.length} langkah dapat diurungkan dalam sesi ini.
          </p>
          {online ? (
            <>
              <button disabled={busy} className="primary" onClick={() => void run(saving)}>
                <CloudCheck />
                Simpan revisi ke server lokal
              </button>
              <p>
                Basis s{base} · Versi yang dipulihkan menjadi draf aktif. Simpan kembali untuk membuat
                revisi baru.
              </p>
              {versions.map((n) => (
                <button
                  key={n}
                  onClick={() =>
                    void run(async () =>
                      open(await request<Episode>('episodes/' + ep.id + '/' + n), versions[0]),
                    )
                  }
                >
                  Pulihkan s{n}
                  {n === base ? ' · basis saat ini' : ''}
                  <ChevronRight />
                </button>
              ))}
            </>
          ) : (
            <p>Untuk riwayat permanen, jalankan server lokal atau unduh salinan JSON.</p>
          )}
          <button onClick={() => download(ep.id + '-v' + ep.version + '.json', ep)}>
            <FileJson /> Unduh versi aktif
          </button>
        </Modal>
      )}
      {dialog === 'export' && (
        <Modal title="Ekspor episode" close={() => modal(null)}>
          <p>
            {ep.title} · v{ep.version} · {report.score.toLocaleString('id-ID')}/100
          </p>
          <button onClick={() => download(ep.id + '.json', ep)}>
            <FileJson />
            Blueprint dan anotasi · JSON
          </button>
          <button onClick={() => download(ep.id + '-audit.json', report)}>
            <ScanLine />
            Laporan audit · JSON
          </button>
          <button
            disabled={!report.ready || busy}
            className="primary"
            onClick={() => void run(async () => download(ep.id + '-panels.zip', await exportPages(ep)))}
          >
            <ArrowDownToLine />
            {busy ? 'Mengemas…' : 'Panel berurutan · ZIP PNG'}
          </button>
          {!report.ready && (
            <p>
              Ekspor PNG memerlukan audit lulus dan semua panel disetujui. {report.findings.length}{' '}
              temuan, {report.unapproved.length} panel belum disetujui, {report.pending.length} belum
              dianotasi.
            </p>
          )}
          <button
            onClick={() => {
              modal(null)
              changeMode(true)
            }}
          >
            Lihat hasil audit <ChevronRight />
          </button>
        </Modal>
      )}
      {dialog === 'review' && changed && review && (
        <Modal title="Konfirmasi perubahan" close={() => modal(null)}>
          <p>
            {review.panelId} · {review.title}
          </p>
          <p>{review.evidence}</p>
          <strong>
            {review.code === 'FONT'
              ? 'Font menjadi 36 px.'
              : 'Geser balon ke x ' +
                Math.round(changed.box.x * 100) +
                '%, y ' +
                Math.round(changed.box.y * 100) +
                '%.'}
          </strong>
          <p>
            Tinjau keterbacaan dan penempatan pada gambar setelah menerapkan. Perubahan dapat diurungkan.
          </p>
          <button
            className="primary"
            onClick={() => {
              if (proposed) put(proposed)
              modal(null)
              notify('Perubahan diterapkan. Periksa panel pada kanvas.')
            }}
          >
            <Check />
            Setujui perubahan
          </button>
        </Modal>
      )}
      {toast && (
        <div className="toast" role="status">
          {toast}
          <button onClick={() => notify('')}>
            <X />
          </button>
        </div>
      )}
    </main>
  )
}
async function boot() {
  let initial: Entry = { episode: sample, base: 0 },
    warning = ''
  try {
    initial = (await loadDraft()) ?? initial
  } catch {
    warning = 'Draf lokal tidak dapat dibaca. Ekspor JSON untuk menyimpan.'
  }
  createRoot(document.getElementById('root')!).render(<Studio initial={initial} warning={warning} />)
}
void boot()
