import { AlertTriangle, ArrowUpRight, CheckCheck, CircleAlert, WandSparkles } from 'lucide-react'
import { categoryNames, type Finding, type Report } from './audit'
import { decisionName, pad, severityName } from './words'
import { type Episode } from './schema'
export function Auditor({
  ep,
  report,
  selected,
  inspect,
  correct,
  edit,
}: {
  ep: Episode
  report: Report
  selected: string
  inspect: (id: string) => void
  correct: (f: Finding) => void
  edit: (id: string, tab: number) => void
}) {
  const number = (id: string) => pad(ep.panels.findIndex((p) => p.id === id))
  const findings = [...report.findings].sort(
    (a, b) =>
      ['critical', 'major', 'minor'].indexOf(a.severity) -
      ['critical', 'major', 'minor'].indexOf(b.severity),
  )
  return (
    <aside className="inspector audit">
      <div className="panelhead">
        <div className="between">
          <h2>Hasil audit</h2>
          <span className={'badge ' + report.decision}>{decisionName[report.decision]}</span>
        </div>
      </div>
      <div className="inscroll">
        <div className="results">
          <div className="score">
            <div
              className="dial"
              style={{ background: 'conic-gradient(var(--mint) ' + report.score + '%,#33383e 0)' }}
            >
              <strong>
                {report.score.toLocaleString('id-ID')}
                <small>/100</small>
              </strong>
            </div>
            <div className="bars">
              {report.categories.map((c) => (
                <div key={c.key}>
                  <div className="between">
                    {categoryNames[c.key]} <span>{c.score}</span>
                  </div>
                  <div className="bar">
                    <i style={{ width: c.score + '%' }} />
                  </div>
                </div>
              ))}
            </div>
          </div>
          <p>
            {ep.panels.length - report.pending.length}/{ep.panels.length} dianotasi ·{' '}
            {ep.panels.length - report.unapproved.length}/{ep.panels.length} disetujui
          </p>
          {report.pending.length > 0 && (
            <div className="notice">
              <b>Gambar belum diperiksa</b>
              <p>Skor masih parsial. Buka panel untuk anotasi.</p>
              {report.pending.map((id) => (
                <button key={id} onClick={() => edit(id, 1)}>
                  {number(id)} <ArrowUpRight />
                </button>
              ))}
            </div>
          )}
          {report.uncovered.length > 0 && (
            <div className="notice">
              Beat tanpa panel · {report.uncovered.map((v) => v.sceneId + '/' + v.beatId).join(', ')}
            </div>
          )}
        </div>
        <div className="fields results">
          <h3>{findings.length} temuan</h3>
          {findings.map((f) => (
            <section key={f.id} className={'finding ' + (selected === f.panelId ? 'point' : '')}>
              <button className="link" onClick={() => inspect(f.panelId)}>
                <span className={'badge ' + f.severity}>
                  {f.severity === 'critical' ? <AlertTriangle /> : <CircleAlert />}
                  {severityName[f.severity]}
                </span>
                Panel {number(f.panelId)} <ArrowUpRight />
              </button>
              <h3>{f.title}</h3>
              <p>{f.evidence}</p>
              <p>
                {f.impact} {f.recommendation}
              </p>
              {['HOLD', 'FONT', 'OCCLUSION'].includes(f.code) ? (
                <button className="filled" onClick={() => correct(f)}>
                  <WandSparkles />
                  {f.fix === 'safe'
                    ? 'Perbaiki jarak otomatis'
                    : f.code === 'FONT'
                      ? 'Tinjau ukuran 36 px'
                      : 'Tinjau posisi baru'}
                </button>
              ) : (
                <button onClick={() => edit(f.panelId, 0)}>
                  Buka editor <ArrowUpRight />
                </button>
              )}
            </section>
          ))}
          {!findings.length && (
            <div className="good">
              <CheckCheck /> Tidak ada pelanggaran aturan terdeteksi.
            </div>
          )}
          {report.unapproved.length > 0 && (
            <button onClick={() => edit(report.unapproved[0], 0)}>
              Tinjau panel {number(report.unapproved[0])}
              <ArrowUpRight />
            </button>
          )}
          <p>
            {report.ready
              ? 'Siap untuk ekspor final.'
              : 'Ekspor final memerlukan audit lulus dan persetujuan tiap panel.'}
          </p>
        </div>
      </div>
    </aside>
  )
}
