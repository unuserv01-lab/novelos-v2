import { EpisodeSchema, type Episode } from './schema'
const key = 'current'
let connection: Promise<IDBDatabase> | undefined
function db() {
  return (connection ??= new Promise<IDBDatabase>((resolve, reject) => {
    const req = indexedDB.open('novelos-vertical-1', 1)
    req.onupgradeneeded = () => req.result.createObjectStore('drafts')
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  }))
}
export type Draft = { episode: Episode; base: number }
export async function loadDraft() {
  const store = (await db()).transaction('drafts').objectStore('drafts')
  return new Promise<Draft | undefined>((resolve, reject) => {
    const r = store.get(key)
    r.onsuccess = () => {
      try {
        resolve(
          r.result ? { episode: EpisodeSchema.parse(r.result.episode), base: r.result.base } : undefined,
        )
      } catch (e) {
        reject(e)
      }
    }
    r.onerror = () => reject(r.error)
  })
}
export async function persist(draft: Draft) {
  const tx = (await db()).transaction('drafts', 'readwrite')
  return new Promise<void>((resolve, reject) => {
    tx.oncomplete = () => resolve()
    tx.onabort = () => reject(tx.error)
    tx.objectStore('drafts').put(draft, key)
  })
}
export const online = location.protocol === 'http:' || location.protocol === 'https:'
export async function request<T>(url: string, data?: unknown): Promise<T> {
  const res = await fetch(
    '/api/' + url,
    data
      ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }
      : {},
  )
  const out = await res.json()
  if (!res.ok) throw new Error(out.error ?? String(res.status))
  return out
}
export function download(name: string, data: unknown) {
  const url = URL.createObjectURL(
    data instanceof Blob
      ? data
      : new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }),
  )
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 5000)
}
