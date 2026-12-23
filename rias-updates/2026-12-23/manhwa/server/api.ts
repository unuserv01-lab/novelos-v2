import { mkdir, readdir, readFile, writeFile, link, unlink } from 'node:fs/promises'
import { join } from 'node:path'
import { randomUUID } from 'node:crypto'
import type { IncomingMessage, ServerResponse } from 'node:http'
import { z } from 'zod'
import { EpisodeSchema, id, fmtError } from '../src/schema'
import { generateBlueprint, imageJob, mock, type BlueprintAdapter } from '../src/blueprint'
import { audit } from '../src/audit'

class HttpError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}
async function body(req: IncomingMessage) {
  if (req.headers['content-type']?.split(';')[0] !== 'application/json')
    throw new HttpError(415, 'Kirim application/json')
  const chunks: Buffer[] = []
  let size = 0
  for await (const data of req) {
    size += data.length
    if (size > 24 * 1024 * 1024) throw new HttpError(413, 'Maksimal 24 MiB per permintaan')
    chunks.push(data)
  }
  try {
    return JSON.parse(Buffer.concat(chunks).toString('utf8')) as unknown
  } catch {
    throw new HttpError(400, 'JSON tidak valid')
  }
}
const saveSchema = z.strictObject({ base: z.number().int().nonnegative(), episode: EpisodeSchema })
export function api(dir: string, adapter: BlueprintAdapter = mock) {
  return async (req: IncomingMessage, res: ServerResponse, path: string) => {
    const send = (status: number, value: unknown) => {
      res.writeHead(status, {
        'Content-Type': 'application/json; charset=utf-8',
        'Cache-Control': 'no-store',
      })
      res.end(JSON.stringify(value))
    }
    try {
      if (req.method === 'POST' && !path.startsWith('/api/episodes/')) {
        const data = await body(req)
        if (path === '/api/blueprint') return send(200, await generateBlueprint(data, adapter))
        if (path === '/api/audit') return send(200, audit(EpisodeSchema.parse(data)))
        if (path === '/api/prompt') {
          const { episode, panelId } = z
            .strictObject({ episode: EpisodeSchema, panelId: id })
            .parse(data)
          const p = episode.panels.find((p) => p.id === panelId)
          if (!p) throw new HttpError(404, 'Panel tidak ada')
          return send(200, imageJob(episode, p))
        }
      }
      const m = path.match(/^\/api\/episodes\/([a-zA-Z0-9_-]+)(?:\/(\d+))?$/)
      if (m) {
        const folder = join(dir, 'ep-' + id.parse(m[1]))
        await mkdir(folder, { recursive: true })
        const versions = (await readdir(folder))
          .filter((n) => /^\d+\.json$/.test(n))
          .map((n) => parseInt(n))
          .sort((a, b) => b - a)
        const head = versions[0] ?? 0
        if (req.method === 'GET') {
          if (!m[2]) return send(200, { head, versions })
          const v = Number(m[2])
          if (!versions.includes(v)) throw new HttpError(404, 'Revisi tidak ditemukan')
          return send(
            200,
            EpisodeSchema.parse(JSON.parse(await readFile(join(folder, v + '.json'), 'utf8'))),
          )
        }
        if (req.method === 'POST' && !m[2]) {
          const { episode, base } = saveSchema.parse(await body(req))
          if (episode.id !== m[1]) throw new HttpError(422, 'ID episode berbeda')
          if (base !== head)
            throw new HttpError(409, 'Riwayat server berubah. Muat revisi terkini lebih dulu.')
          // Publikasi snapshot atomik. Link tidak menimpa revisi yang sudah ada.
          const temp = join(folder, randomUUID() + '.tmp')
          await writeFile(temp, JSON.stringify(episode), { flag: 'wx' })
          try {
            await link(temp, join(folder, head + 1 + '.json'))
          } finally {
            await unlink(temp)
          }
          return send(201, { revision: head + 1 })
        }
      }
      throw new HttpError(404, 'Rute tidak ditemukan')
    } catch (e) {
      if (e instanceof HttpError) return send(e.status, { error: e.message })
      if (e instanceof z.ZodError) return send(422, { error: fmtError(e) })
      if ((e as NodeJS.ErrnoException).code === 'EEXIST') return send(409, { error: 'Konflik revisi' })
      console.error(e)
      send(500, { error: 'Operasi gagal. Periksa log lokal.' })
    }
  }
}
