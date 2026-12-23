import { test } from 'node:test'
import assert from 'node:assert/strict'
import { mkdtemp, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { createServer } from 'node:http'
import { api } from '../server/api'
import { sample, sampleInput } from '../src/sample'
test('API lokal · blueprint, audit, prompt, validasi, riwayat atomik dan konflik penulis', async (t) => {
  const dir = await mkdtemp(join(tmpdir(), 'novelos-test-'))
  const handler = api(dir)
  const server = createServer((req, res) => void handler(req, res, req.url!))
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve))
  t.after(async () => {
    server.close()
    await rm(dir, { recursive: true, force: true })
  })
  const addr = server.address()
  if (!addr || typeof addr === 'string') throw Error()
  const req = (path: string, data?: unknown) =>
    fetch(
      'http://127.0.0.1:' + addr.port + '/api/' + path,
      data
        ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }
        : {},
    )
  assert.equal((await (await req('audit', sample)).json()).score, 75.2)
  assert.equal((await (await req('blueprint', sampleInput)).json()).panels.length, 6)
  assert.equal(
    (await (await req('prompt', { episode: sample, panelId: 'P002' })).json()).panelId,
    'P002',
  )
  assert.equal((await req('audit', { foo: 1 })).status, 422)
  const path = 'episodes/' + sample.id,
    payload = { episode: sample, base: 0 }
  const writes = await Promise.all([req(path, payload), req(path, payload)])
  assert.deepEqual(writes.map((r) => r.status).sort(), [201, 409])
  assert.equal((await req(path, payload)).status, 409)
  assert.deepEqual(await (await req(path)).json(), { head: 1, versions: [1] })
  assert.deepEqual(await (await req(path + '/1')).json(), sample)
  assert.equal((await req(path + '/99')).status, 404)
})

import { textAdapter } from '../server/adapter'
import { mock, generateBlueprint } from '../src/blueprint'
test('adapter HTTP opsional memakai gateway tiruan lokal dan format draf yang sama', async (t) => {
  assert.equal(textAdapter(), mock)
  const server = createServer(async (req, res) => {
    const chunks = []
    for await (const data of req) chunks.push(data)
    const incoming = JSON.parse(Buffer.concat(chunks).toString('utf8'))
    if (req.headers.authorization !== 'Bearer test-only') {
      res.writeHead(401)
      res.end()
      return
    }
    res.end(JSON.stringify(await mock.generate(incoming)))
  })
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve))
  t.after(() => {
    server.close()
  })
  const a = server.address()
  if (!a || typeof a === 'string') throw Error()
  const url = 'http://127.0.0.1:' + a.port
  assert.deepEqual(
    await generateBlueprint(sampleInput, textAdapter(url, 'test-only')),
    await generateBlueprint(sampleInput),
  )
  await assert.rejects(() => generateBlueprint(sampleInput, textAdapter(url)), /401/)
})
