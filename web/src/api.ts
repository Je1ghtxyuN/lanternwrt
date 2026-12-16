import type { Row, Snapshot, History, Target } from './model'
export const native = location.pathname.startsWith('/lantern/') && !import.meta.env.DEV
export let mode: 'server' | 'native' | 'demo' = 'server'
let demo: typeof import('./demo') | undefined

export async function request<T = Row>(path: string, body?: Row): Promise<T> {
  if (demo) return demo.api(path, body) as T
  const post = body !== undefined || mode === 'native'
  const url = mode === 'native' ? '/cgi-bin/lantern/' + path : './api/' + path
  const res = await fetch(url, {
    method: post ? 'POST' : 'GET',
    headers: post ? { 'Content-Type': 'application/json' } : {},
    body: post ? JSON.stringify(body ?? {}) : undefined,
    signal: AbortSignal.timeout(path.endsWith('apply') ? 90000 : 25000),
    cache: 'no-store',
  })
  const json = await res.json()
  if (!res.ok || json.error) throw new Error(json.error || 'router_unavailable')
  return json
}
export async function session() {
  const runtime =
    location.protocol === 'file:'
      ? { mode: 'demo' }
      : await (await fetch('./runtime.json', { cache: 'no-store' })).json()
  mode = runtime.mode
  const info = mode === 'demo' || demo ? { demo: true } : await request('session')
  if (info.demo) {
    mode = 'demo'
    demo = await import('./demo')
    return { demo: true, connected: true, loggedIn: true }
  }
  return info
}
export async function history(range: number, keys: string[]) {
  if (mode === 'native') return request<History>('history', { range, keys })
  const params = new URLSearchParams({ range: String(range) })
  keys.forEach((k) => params.append('key', k))
  return request<History>('history?' + params)
}
export const snapshot = () => request<Snapshot>('status')
export const diagnostic = (target: Partial<Target>) => request('diagnose', target)
