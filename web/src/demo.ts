import base from '../../lanternwrt/demo.json'
import type { Row, Snapshot, Point, Metric, History, EventRow } from './model'

let data: Snapshot,
  backup: Snapshot | undefined,
  deadline = 0
const now = () => Math.floor(Date.now() / 1000)
let began = now(),
  wired = false
function initialize(wiredMode = false) {
  wired = wiredMode
  began = now()
  data = structuredClone(base) as unknown as Snapshot
  data.demo = data.writes = data.reservations = true
  data.board = {
    ...data.board,
    model: wired ? 'OpenWrt x86/64' : 'OpenWrt AX3000',
    hostname: 'Lantern Lab',
    kernel: '6.12',
  }
  data.configs.network!.push(
    { type: 'interface', id: 'lan', proto: 'static', device: 'br-lan', ipaddr: ['192.168.1.1/24'] },
    { type: 'interface', id: 'wan', proto: 'dhcp', device: 'wan' },
    { type: 'interface', id: 'wan6', proto: 'dhcpv6', device: 'wan' },
  )
  data.configs.dhcp!.push({ id: 'resolver', type: 'dnsmasq', server: ['192.0.2.53'] })
  data.configs.firewall!.push({
    id: 'lan',
    type: 'zone',
    name: 'lan',
    input: 'ACCEPT',
    output: 'ACCEPT',
    forward: 'ACCEPT',
  })
  const gateway = '192.0.2.1'
  const ports = ['lan1', 'lan2', 'lan3', 'wan'].map((name, i) => ({
    name,
    kind: 'ethernet',
    mtu: 1500,
    carrier: i === 2 || (wired && i !== 1),
    speed: '1000F',
  }))
  const bridge = data.ports!.find((p) => p.name === 'br-lan')!
  bridge.members = ['lan1', 'lan2', 'lan3', ...(wired ? [] : ['wlan0', 'wlan1-ap0'])]
  data.ports = [...ports, bridge]
  const wan = { name: 'wan', device: 'wan', protocol: 'dhcp', addresses: [] as string[], up: wired }
  const active = {
    addresses: ['192.0.2.8/24'],
    gateways: [gateway],
    dns: ['192.0.2.53'],
    up: true,
    uptime: 35670,
  }
  const dev = wired ? 'wan' : 'phy1-sta0'
  data.interfaces = [
    data.interfaces[1],
    { ...wan, ...(wired ? active : {}) },
    {
      name: 'wan6',
      protocol: 'dhcpv6',
      device: 'wan',
      up: wired,
      addresses: wired ? ['2001:db8::8/64'] : [],
    },
    { name: 'loopback', device: 'lo', protocol: 'static', addresses: ['127.0.0.1/8', '::1/128'], up: true },
    { name: 'vpn', device: 'tun0', protocol: 'none', addresses: ['10.8.0.1/24'], up: true },
  ]
  if (!wired) {
    data.interfaces.push({ name: 'wwan', protocol: 'dhcp', device: dev, ...active })
    data.configs.network!.push({ type: 'interface', id: 'wwan', proto: 'dhcp' })
    Object.assign(data.wifi![2], {
      up: true,
      disabled: false,
      ifname: dev,
      signal: -62,
      noise: -91,
      bitrate: 432400,
    })
    data.ports.push(...['wlan0', 'wlan1-ap0', dev].map((name) => ({ name, kind: 'wireless', carrier: true })))
  } else {
    data.wifi = []
    data.radios = []
    data.stations = []
  }
  data.neighbors = data.leases.map((l) => ({ ...l, device: 'br-lan', state: 'REACHABLE' }))
  data.routes = {
    '4': ['default via ' + gateway + ' dev ' + dev, '192.168.1.0/24 dev br-lan'],
    '6': wired ? ['2001:db8::/64 dev wan'] : [],
  }
  data.counters = { [dev]: [3538535488, 567882072], 'br-lan': [567882072, 3538535488] }
  data.monitor = {
    period: 5,
    source: 'server',
    persistent: true,
    targets: [
      { id: 'router-lan', kind: 'icmp', address: '192.168.1.1', port: 0, auto: true, label: 'Lantern Lab' },
      {
        id: 'gateway',
        source: 'router',
        kind: 'icmp',
        address: gateway,
        port: 0,
        auto: true,
        label: wired ? 'wan' : 'wwan',
      },
      {
        id: 'host-gateway',
        kind: 'icmp',
        address: gateway,
        port: 0,
        auto: true,
        label: wired ? 'wan' : 'wwan',
      },
      {
        id: 'resolver',
        source: 'router',
        kind: 'dns',
        address: '192.0.2.53',
        port: 53,
        auto: true,
        label: 'DNS',
      },
    ],
    results: {
      'router-lan': { ms: 0.7 },
      'host-gateway': { ms: 8.8 },
      gateway: { ms: 6.3 },
      resolver: { ms: 18.2 },
    },
    trace: true,
  }
}
initialize()
function history(path: string): History {
  const query = new URLSearchParams(path.split('?')[1]),
    keys = query.getAll('key'),
    span = Number(query.get('range'))
  const step = Math.max(5, Math.ceil(span / 260)),
    points: Point[] = []
  const end = Math.floor(now() / step) * step
  const eventTime = began - 330
  for (let ts = end - span; ts <= end; ts += step) {
    const bucket: Record<string, Metric> = {}
    const i = ts / step,
      n = Math.max(1, Math.round(step / 5)),
      spike = Math.exp(-(((ts - eventTime) / (step * 1.6)) ** 2))
    const curve =
      0.4 +
      0.2 * Math.sin(i * 0.37) +
      0.12 * Math.sin(i * 0.86) +
      0.15 * Math.cos(i * 0.13) +
      0.05 * Math.sin(i * 3)
    for (const k of keys) {
      const val = k.startsWith('phy-rx:')
        ? (400 + curve * 80) * 1e6
        : k.startsWith('phy-tx:')
          ? (260 + curve * 125) * 1e6
          : k.startsWith('rx')
            ? Math.max(0.1, curve) * 76000000
            : k.startsWith('tx')
              ? (curve * 0.4 + 0.07 * Math.sin(i * 0.23)) * 17000000
              : k.startsWith('signal:') || k.startsWith('rssi:')
                ? -52 - curve * 12 - spike * 15
                : k.startsWith('noise:')
                  ? -93 + curve * 4
                  : k === 'cpu'
                    ? 8 + curve * 40
                    : k.startsWith('bitrate:')
                      ? 600000 - curve * 140000
                      : k === 'probe:router-lan'
                        ? 0.4 + curve * 0.5
                        : k === 'probe:resolver'
                          ? 14 + curve * 10
                          : 3 + curve * 8 + spike * 165
      const v = k.includes('Bytes:') ? Math.round((val * step) / 8) / n : Math.round(val * 10) / 10
      const miss =
        k.startsWith('probe:') && k.includes('gateway') && Math.abs(ts - (eventTime + 65)) <= step * 0.6
      bucket[k] = miss ? [v * (n - 1), n - 1, n > 1 ? v : null, n > 1 ? v : null, 1] : [v * n, n, v, v, 0]
    }
    points.push([ts, bucket])
  }
  const events: EventRow[] = [
    [eventTime + 19, 'recovered:latency', 'gateway', 19],
    [eventTime, 'latency', 'gateway', null],
  ]
  return { step, points, events: events.filter((e) => e[0] >= end - span), persistent: true }
}
export function api(path: string, b: Row = {}): any {
  if (backup && now() >= deadline) {
    data = backup
    backup = undefined
  }
  if (path === 'demo') {
    initialize(b.wired)
    backup = undefined
    return {}
  }
  if (path === 'status') {
    const elapsed = now() - data.sampledAt
    data.sampledAt = now()
    data.uptime = 288000 + now() - began
    data.cpu = [(now() - began) * 17, 0, 0, (now() - began) * 83]
    if (elapsed > 0)
      for (const counts of Object.values(data.counters)) {
        counts[0] += Math.round(elapsed * (3000000 + 1800000 * Math.sin(now() / 7)))
        counts[1] += Math.round(elapsed * 511000)
      }
    for (const w of data.wifi || []) w.signal = Math.round(-57 + 5 * Math.cos(now() / 5))
    return structuredClone(data)
  }
  if (path.startsWith('history?')) return history(path)
  if (path === 'targets') {
    const m = data.monitor!
    if (b.action === 'add') m.targets.push({ ...b.target, id: String(Date.now()) })
    if (b.action === 'remove') m.targets = m.targets.filter((t) => t.id !== b.id)
    if (b.action === 'toggle') {
      const t = m.targets.find((t) => t.id === b.id)!
      t.disabled = !t.disabled
    }
    return m
  }
  if (path === 'diagnose') return b.kind === 'trace' ? { trace: '1  192.0.2.1  3.1 ms' } : { ms: 5.8 }
  if (path.endsWith('/apply')) {
    backup = structuredClone(data)
    deadline = now() + 60
    const { resource: r, id, values } = b
    if (path.startsWith('wifi/')) {
      const w = data.wifi!.find((w) => w.id === id)!
      if (values.ssid) w.ssid = values.ssid
      if (values.disabled !== undefined) {
        w.disabled = values.disabled === '1'
        w.up = !w.disabled
      }
    } else {
      const pkg = ['route', 'interface'].includes(r) ? 'network' : r === 'forward' ? 'firewall' : 'dhcp'
      const rows = data.configs[pkg]!
      const idx = rows.findIndex((row) => row.id === id)
      const safe = { ...values }
      delete safe.password
      delete safe.username
      if (b.remove) rows.splice(idx, 1)
      else if (idx >= 0) Object.assign(rows[idx], safe)
      else
        rows.push({
          id: 'demo' + Date.now(),
          type:
            r === 'reservation'
              ? 'host'
              : r === 'forward'
                ? 'redirect'
                : values.target?.includes(':')
                  ? 'route6'
                  : 'route',
          ...(r === 'forward' ? { target: 'DNAT' } : {}),
          ...safe,
        })
      if (r === 'interface') {
        const net = data.interfaces.find((i) => i.name === id)!
        if (safe.proto) net.protocol = safe.proto
        if (safe.ipaddr) net.addresses = [safe.ipaddr]
      }
    }
  }
  if (path.endsWith('/confirm')) backup = undefined
  if (path.endsWith('/rollback') && backup) {
    data = backup
    backup = undefined
  }
  return { pending: !!backup, remaining: Math.max(0, deadline - now()) }
}
