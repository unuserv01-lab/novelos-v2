import { mock, type BlueprintAdapter } from '../src/blueprint'

// URL hanya berasal dari konfigurasi proses. Draf lokal adalah default.
export function textAdapter(url?: string, token?: string): BlueprintAdapter {
  if (!url) return mock
  const endpoint = new URL(url)
  if (
    endpoint.protocol !== 'https:' &&
    !(endpoint.protocol === 'http:' && ['localhost', '127.0.0.1'].includes(endpoint.hostname))
  )
    throw new Error('Gunakan HTTPS atau gateway loopback')
  return {
    name: 'novelos-http-v1',
    async generate(input) {
      const res = await fetch(endpoint, {
        method: 'POST',
        redirect: 'error',
        signal: AbortSignal.timeout(45000),
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: 'Bearer ' + token } : {}),
        },
        body: JSON.stringify(input),
      })
      if (!res.ok) throw new Error('Gateway teks mengembalikan HTTP ' + res.status)
      return await res.json()
    },
  }
}
