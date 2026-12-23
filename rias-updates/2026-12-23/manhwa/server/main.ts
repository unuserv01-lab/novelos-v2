import { textAdapter } from './adapter'
import { createServer } from 'node:http'
import { readFile } from 'node:fs/promises'
import { resolve, join } from 'node:path'
import { homedir } from 'node:os'
import { api } from './api'

const dev = process.argv.includes('--dev'),
  port = Number(process.env.PORT || 4173)
const handler = api(
  resolve(process.env.NOVELOS_DATA || join(homedir(), '.novelos', 'manhwa')),
  textAdapter(process.env.NOVELOS_TEXT_URL, process.env.NOVELOS_TEXT_TOKEN),
)
const html = dev ? null : await readFile('dist/index.html')
const server = createServer()
const vite = dev
  ? await (
      await import('vite')
    ).createServer({ server: { middlewareMode: true, hmr: { server } }, appType: 'spa' })
  : null
server.on('request', (req, res) => {
  const host = req.headers.host
  if (
    !['localhost:' + port, '127.0.0.1:' + port].includes(host ?? '') ||
    (req.headers.origin && req.headers.origin !== 'http://' + host)
  ) {
    res.writeHead(403)
    res.end()
    return
  }
  const path = (req.url || '/').split('?')[0]
  if (path.startsWith('/api/')) return void handler(req, res, path)
  if (vite) return vite.middlewares(req, res)
  if (path !== '/' && path !== '/index.html') {
    res.writeHead(404)
    res.end()
    return
  }
  res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' })
  res.end(html)
})
server.listen(port, '127.0.0.1', () => console.log('NovelOS tersedia di http://127.0.0.1:' + port))
