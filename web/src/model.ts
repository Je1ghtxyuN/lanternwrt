export type Row = Record<string, any>
export interface Port {
  name: string
  kind: string
  carrier?: boolean
  speed?: string
  mtu?: number
  mac?: string
  members?: string[]
  conduit?: string
  statistics?: Record<string, number>
}
export interface Net {
  name: string
  protocol: string
  up: boolean | null
  pending?: boolean
  uptime?: number
  device?: string
  lowerDevice?: string
  addresses: string[]
  dns?: string[]
  gateways?: string[]
}
export interface Target {
  id: string
  kind: string
  label: string
  address: string
  port: number
  auto?: boolean
  disabled?: boolean
  source?: string
}
export interface Monitor {
  source: 'server' | 'router'
  targets: Target[]
  results: Record<string, { ms?: number | null; unsupported?: boolean; time?: number }>
  persistent: boolean
  period: number
  wireless?: Record<string, Record<string, number>>
  trace?: boolean
  kinds?: string[]
}
export interface Snapshot {
  board: Row
  cpu: number[]
  uptime?: number
  storage?: number
  memory?: Row
  ports: Port[] | null
  interfaces: Net[]
  wifi: Row[] | null
  radios: Row[]
  stations: Row[] | null
  leases: Row[]
  neighbors?: Row[]
  configs: Record<string, Row[] | null>
  counters: Record<string, [number, number]>
  routes: Record<string, string[]>
  demo: boolean
  stale?: boolean
  writes: boolean
  reservations?: boolean
  sampledAt: number
  monitor?: Monitor
}
export type Metric = [number, number, number | null, number | null, number]
export type EventRow = [number, string, string, number | null]
export type Point = [number, Record<string, Metric>]
export interface History {
  step: number
  points: Point[]
  events: EventRow[]
  persistent: boolean
}
export interface Client {
  mac: string
  name: string
  alias?: string
  ips: string[]
  ssid?: string
  medium?: string
  station?: Row
  lease?: Row
  seen: boolean
  active: boolean
  reserved?: Row
}
export type Editor = { resource: string; row: Row; create?: boolean }
export type Panel = {
  type: 'port' | 'net' | 'client' | 'event' | 'edit' | 'wifi' | 'share' | 'target'
  name: string
  edit?: Editor
  event?: EventRow
}
export function physical(ports: Port[]) {
  const internal = new Set(ports.map((p) => p.conduit).filter(Boolean))
  return ports
    .filter((p) => p.kind === 'ethernet' && !internal.has(p.name))
    .sort((a, b) => a.name.localeCompare(b.name, 'en', { numeric: true }))
}
export function routePorts(s: Snapshot) {
  const ports = new Set<string>()
  for (const line of Object.values(s.routes).flat()) {
    if (/^(default|0\.0\.0\.0\/0|::\/0)\s/.test(line)) {
      const matches = line.matchAll(/\bdev\s+(\S+)/g)
      for (const match of matches) ports.add(match[1])
    }
  }
  return ports
}
export function linked(data: Snapshot, port: string) {
  const devices = new Map((data.ports || []).map((p) => [p.name, p]))
  const contains = (dev?: string, seen = new Set<string>()): boolean => {
    if (!dev || seen.has(dev)) return false
    if (dev === port) return true
    seen.add(dev)
    return !!devices.get(dev)?.members?.some((name) => contains(name, seen))
  }
  return data.interfaces.filter((net) => contains(net.device) || contains(net.lowerDevice))
}
export function clients(data: Snapshot): Client[] {
  const map = new Map<string, Client>()
  const item = (mac: string) => {
    const id = mac.toLowerCase()
    if (!map.has(id)) map.set(id, { mac: id, name: '', active: false, seen: false, ips: [] })
    return map.get(id)!
  }
  const addr = (c: Client, ip: string) => {
    if (ip && !c.ips.includes(ip)) c.ips.push(ip)
  }
  for (const r of data.configs.dhcp || [])
    if (r.type === 'host') {
      for (const mac of [r.mac].flat().filter(Boolean)) {
        const c = item(mac)
        c.reserved = r
        c.name = r.name || ''
        addr(c, r.ip)
      }
    }
  for (const r of data.leases) {
    const c = item(r.mac)
    c.lease = r
    if (r.name && r.name !== '*') c.name = r.name
    addr(c, r.ip)
  }
  const uplinks = routePorts(data)
  for (const r of data.neighbors || []) {
    if (uplinks.has(r.device) || !r.mac || r.mac === '00:00:00:00:00:00') continue
    const c = item(r.mac)
    c.medium = r.device
    c.seen = true
    c.active ||= r.state === 'REACHABLE'
    addr(c, r.ip)
  }
  for (const r of data.stations || []) {
    const c = item(r.mac)
    c.station = r
    c.active = c.seen = true
    c.ssid = data.wifi?.find((w) => w.id === r.wifi)?.ssid
    if (r.host) c.name = r.host
    for (const a of r.addresses || []) addr(c, a)
  }
  return [...map.values()].sort((a, b) => Number(b.active) - Number(a.active) || a.name.localeCompare(b.name))
}
