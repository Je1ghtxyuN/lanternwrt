import { computed, ref, shallowRef, watch } from 'vue'
import { mode, request, snapshot, session } from './api'
import { clients, physical, routePorts, type Row, type Panel, type Snapshot } from './model'

export const lang = ref(localStorage.getItem('lantern.lang') || localStorage.getItem('lang') || 'en')
export const zh = computed(() => lang.value.startsWith('zh'))
export const t = (cn: string, en: string) => (zh.value ? cn : en)
export const theme = ref(localStorage.getItem('lantern.theme') || 'system')
export const refreshRate = ref(Math.max(2, Math.min(30, Number(localStorage.getItem('lantern.rate')) || 2)))
export const osDark = matchMedia('(prefers-color-scheme: dark)')
export const dark = ref(false)
function applyTheme() {
  dark.value = theme.value === 'dark' || (theme.value === 'system' && osDark.matches)
  document.documentElement.dataset.theme = dark.value ? 'dark' : 'light'
  document.documentElement.lang = t('zh-CN', 'en')
  localStorage.setItem('lantern.theme', theme.value)
  localStorage.setItem('lantern.lang', lang.value)
  localStorage.setItem('lantern.rate', String(refreshRate.value))
}
watch([theme, lang, refreshRate], applyTheme, { immediate: true })
osDark.addEventListener('change', applyTheme)
export const data = shallowRef<Snapshot>()
export const auth = ref<Row>()
export const online = ref(false),
  error = ref(''),
  busy = ref(false),
  message = ref(''),
  stale = ref(false)
export const now = ref(Date.now() / 1000),
  deadline = ref(0),
  cpu = ref<number>(),
  latency = ref<number>()
export const remaining = computed(() => Math.max(0, Math.ceil(deadline.value - now.value)))
export const route = ref(location.hash.slice(1) || 'overview')
export const page = computed(() => route.value.split('/')[0])
export const panes = ref<Panel[]>([])
export const pane = computed(() => panes.value.at(-1))
export const show = (type: Panel['type'], name: string, extra: Partial<Panel> = {}) =>
  panes.value.push({ type, name, ...extra })
export function edit(resource: string, row: Row = {}, create = false) {
  show('edit', row.id || resource, { edit: { resource, row: JSON.parse(JSON.stringify(row)), create } })
}
export const close = () => {
  panes.value = []
}
export function back() {
  panes.value.pop()
}
export const ports = computed(() => physical(data.value?.ports || []))
export const uplinks = computed(() => (data.value ? routePorts(data.value) : new Set<string>()))
function readNames(): Record<string, string> {
  try {
    const raw = JSON.parse(localStorage.getItem('lantern.names') || '{}')
    return raw && typeof raw === 'object' && !Array.isArray(raw) ? raw : {}
  } catch {
    return {}
  }
}
const localNames = ref(readNames())
const identifier = (mac: string) =>
  [data.value?.demo ? 'demo' : 'router', data.value?.board.hostname || '', mac].join('/')
export const hosts = computed(() =>
  data.value ? clients(data.value).map((c) => ({ ...c, alias: localNames.value[identifier(c.mac)] })) : [],
)
export function saveName(mac: string, value: string) {
  const names = { ...localNames.value }
  if (value.trim()) names[identifier(mac)] = value.trim().slice(0, 48)
  else delete names[identifier(mac)]
  localStorage.setItem('lantern.names', JSON.stringify(names))
  localNames.value = names
}
export const editable = computed(
  () => !!data.value?.writes && !remaining.value && !busy.value && !stale.value,
)
export const device = ref('')
export const netDevices = computed(() => [
  ...new Set(
    [
      ...uplinks.value,
      ...(data.value?.interfaces.map((i) => i.device) || []),
      ...Object.keys(data.value?.counters || {}),
    ].filter((d): d is string => !!d && d !== 'lo' && !!data.value?.counters?.[d]),
  ),
])
export const defaultDev = computed(() =>
  netDevices.value.includes(device.value) ? device.value : netDevices.value[0],
)
export function keyName(key: string) {
  const target = data.value?.monitor?.targets.find((i) => i.id === key)
  if (!target) return data.value?.wifi?.find((w) => w.id === key)?.ssid || key
  const source =
    target.source === 'router' || data.value?.monitor?.source === 'router'
      ? t('路由器', 'Router')
      : t('部署主机', 'Server')
  return source + ' → ' + target.label + ' · ' + target.kind.toUpperCase() + ' · ' + target.address
}
let messageTimer: number
export function notify(text: string) {
  clearTimeout(messageTimer)
  message.value = text
  messageTimer = window.setTimeout(() => (message.value = ''), 4200)
}
export function errorText(e: unknown) {
  const key = e instanceof Error ? e.message : String(e)
  const map: Record<string, string> = {
    invalid_config: t(
      '请检查输入、地址及配置是否有变化',
      'Check the fields, address and whether anything changed',
    ),
    forbidden: t('权限或凭据无效', 'Check credentials and permissions'),
    read_only: t('当前只读', 'Read only'),
    pending_conflict: t('操作冲突或请求过于频繁', 'Conflict or too many attempts'),
    unsupported: t('此环境不支持该功能', 'Unavailable on this system'),
    unauthorized: t('请重新登录', 'Please sign in again'),
    router_unavailable: t(
      '无法连接路由器，请检查服务和 SSH 授权',
      'Router unavailable. Check the service and SSH access.',
    ),
  }
  return map[key] || t('连接中断，请重试', 'Connection interrupted. Retry.')
}
export const duration = (s?: number | null) => {
  if (s == null || !Number.isFinite(s)) return '—'
  const f = Math.floor
  return [
    s >= 86400 ? f(s / 86400) + t('天', 'd') : '',
    s >= 3600 ? f((s % 86400) / 3600) + t('时', 'h') : '',
    s >= 60 ? f((s % 3600) / 60) + t('分', 'm') : f(s) + 's',
  ]
    .filter(Boolean)
    .join(' ')
}
export const dateTime = (ts?: number | null, day = false) =>
  ts
    ? new Date(ts * 1000).toLocaleString(t('zh-CN', 'en-GB'), {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false,
        ...(day ? { month: '2-digit', day: '2-digit' } : {}),
      })
    : '—'
export const num = (v?: number | null, d = 1) =>
  v == null || !Number.isFinite(v) ? '—' : v.toLocaleString(t('zh-CN', 'en-US'), { maximumFractionDigits: d })
export const unit = (v: number | null | undefined, u: string, d = 1) =>
  v == null || !Number.isFinite(v) ? '—' : num(v, d) + ' ' + u
export const bytes = (v?: number | null) => {
  if (v == null || !Number.isFinite(v)) return '—'
  const i = Math.max(0, Math.min(4, Math.floor(Math.log(Math.max(1, v)) / Math.log(1024))))
  return unit(v / 1024 ** i, ['B', 'KiB', 'MiB', 'GiB', 'TiB'][i], 2)
}
export const rate = (v?: number | null) =>
  v == null || !Number.isFinite(v)
    ? '—'
    : v >= 1e9
      ? unit(v / 1e9, 'Gbps', 2)
      : v >= 1e6
        ? unit(v / 1e6, 'Mbps', 2)
        : v >= 1000
          ? unit(v / 1000, 'Kbps')
          : unit(v, 'bps')
export const speed = (s?: string) => (s ? rate(parseFloat(s) * 1e6) : '—')
export const band = (r: Row) => {
  const f = r.frequency
  return f >= 57000
    ? '60 GHz'
    : f >= 5925
      ? '6 GHz'
      : f >= 4900
        ? '5 GHz'
        : f >= 2400
          ? '2.4 GHz'
          : ({ '2g': '2.4 GHz', '5g': '5 GHz', '6g': '6 GHz', '60g': '60 GHz' } as Row)[r.band] ||
            r.band ||
            r.id
}
export const security = (r: Row) => {
  const key = r.encryption?.split('+')[0]
  if (key === 'none' || r.security?.enabled === false) return t('开放', 'Open')
  return (
    (
      {
        psk: 'WPA-PSK',
        psk2: 'WPA2-PSK',
        sae: 'WPA3-SAE',
        'sae-mixed': 'WPA2/WPA3',
        'psk-mixed': 'WPA/WPA2',
        wpa2: 'WPA2-Enterprise',
        owe: 'OWE',
      } as Row
    )[key] ||
    key ||
    '—'
  )
}
export const protocol = (name: string) =>
  (
    ({
      static: t('静态地址', 'Static'),
      none: t('未托管', 'Unmanaged'),
      dhcp: 'DHCP',
      dhcpv6: 'DHCPv6',
      pppoe: 'PPPoE',
    }) as Row
  )[name] ||
  name ||
  '—'
export const str = (v: any) => (Array.isArray(v) ? v.join(' ') : String(v ?? ''))
export const updatePending = (response: Row) => {
  deadline.value = response.pending ? Date.now() / 1000 + response.remaining : 0
}
let refreshing = false,
  generation = 0,
  checking = false
export async function refresh(force = false) {
  if (refreshing || !online.value || (!force && document.hidden)) return
  refreshing = true
  const id = generation
  try {
    const s = await snapshot()
    if (id !== generation) return
    const old = data.value
    if (old && old.sampledAt !== s.sampledAt) {
      const deltas = s.cpu.map((x, i) => x - old.cpu[i])
      const total = deltas.reduce((a, b) => a + b, 0)
      cpu.value =
        total > 0 && deltas.length >= 4 && deltas.every((x) => x >= 0)
          ? 100 * (1 - (deltas[3] + (deltas[4] || 0)) / total)
          : undefined
    }
    data.value = s
    stale.value = !!s.stale
    error.value = s.stale ? errorText('router_unavailable') : ''
  } catch (e) {
    stale.value = true
    error.value = errorText(e)
    if ((e as Error).message === 'unauthorized') void init()
  } finally {
    refreshing = false
  }
}
export async function check() {
  if (checking || !online.value || busy.value || document.hidden) return
  checking = true
  try {
    const p = await request('change')
    if (deadline.value && !p.pending) void refresh(true)
    updatePending(p)
  } catch {
    /* an outage must never cause an implicit confirmation */
  } finally {
    checking = false
  }
}
export async function modify(action: string, body: Row = {}, wifi = false) {
  if (busy.value) return
  busy.value = true
  try {
    const resp = await request((wifi ? 'wifi' : 'change') + '/' + action, body)
    updatePending(resp)
    close()
    if (resp.unconfirmed)
      notify(t('连接中断，等待确认或自动回退', 'Connection interrupted. Confirm or allow rollback.'))
    if (action !== 'apply')
      notify(action === 'confirm' ? t('已保留更改', 'Changes kept') : t('已回退', 'Reverted'))
    await refresh(true)
  } catch (e) {
    if (action === 'apply')
      notify(t('未收到成功响应，请检查待确认状态', 'Apply not acknowledged. Check pending changes.'))
    throw e
  } finally {
    busy.value = false
    void check()
  }
}
export async function init() {
  generation++
  online.value = false
  auth.value = undefined
  data.value = undefined
  error.value = ''
  close()
  deadline.value = 0
  try {
    auth.value = await session()
    online.value = !!auth.value.connected
    if (online.value) {
      void check()
      await refresh(true)
    }
  } catch (e) {
    error.value = errorText(e)
  }
}
export async function measure() {
  const start = performance.now()
  await request('ping')
  latency.value = performance.now() - start
}
const scrolls = new Map<string, number>()
window.addEventListener('hashchange', () => {
  scrolls.set(route.value, scrollY)
  close()
  route.value = location.hash.slice(1) || 'overview'
  requestAnimationFrame(() => window.scrollTo({ top: scrolls.get(route.value) || 0, behavior: 'instant' }))
})
let last = 0
setInterval(() => {
  now.value = Date.now() / 1000
  if (now.value - last >= refreshRate.value) {
    last = now.value
    void refresh()
  }
}, 500)
setInterval(() => void check(), 5000)
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) {
    void refresh()
    void check()
  }
})
export { mode, request }
