<script setup lang="ts">
import Tabs from './Tabs.vue'
import { computed, ref } from 'vue'
import {
  Wifi,
  Radio,
  ChevronRight,
  ChevronDown,
  Network,
  EthernetPort,
  Shield,
  Monitor,
  Plus,
  QrCode,
  Pencil,
  Globe,
} from '@lucide/vue'
import {
  data,
  show,
  t,
  route,
  protocol,
  editable,
  edit,
  band,
  security,
  rate,
  unit,
  str,
  uplinks,
} from './state'
import type { Row, Net } from './model'
import Ports from './Ports.vue'
const d = computed(() => data.value!)
const tabs = computed(() => [
  ['interfaces', t('接口', 'Interfaces')],
  ...(d.value.radios.length || d.value.wifi?.length ? [['wifi', 'Wi-Fi']] : []),
  ['dhcp', 'DHCP / DNS'],
  ['firewall', t('防火墙', 'Firewall')],
  ['routes', t('路由', 'Routes')],
])
const tab = computed(
  () => tabs.value.find((row) => row[0] === route.value.split('/')[1])?.[0] || 'interfaces',
)
const advanced = ref(false)
const internal = (n: Net) => n.device === 'lo' || n.name === 'loopback'
const uplink = (n: Net) => !!n.device && n.up && uplinks.value.has(n.device)
const order = (n: Net) => (internal(n) ? 4 : uplink(n) ? 0 : n.up ? 1 : 2)
const sorted = computed(() => [...d.value.interfaces].sort((a, b) => order(a) - order(b)))
const networks = computed(() => sorted.value.filter((n) => !internal(n) || advanced.value))
function glyph(n: Net) {
  if (internal(n)) return Monitor
  const p = d.value.ports?.find((p) => p.name === n.device)
  if (p?.kind === 'wireless' || d.value.wifi?.some((w) => w.ifname && w.ifname === n.device)) return Wifi
  if (p?.kind === 'bridge') return Network
  if (p?.kind === 'ethernet') return EthernetPort
  return n.protocol === 'pppoe' ? Globe : Shield
}
const wifiFor = (id: string) => d.value.wifi?.filter((w) => w.device === id) || []
const resources = computed(() =>
  tab.value === 'routes'
    ? [['route', 'network', 'route route6', t('静态路由', 'Static routes')]]
    : tab.value === 'dhcp'
      ? [
          ['dhcp', 'dhcp', 'dhcp', t('地址池', 'Address pools')],
          ['dns', 'dhcp', 'dnsmasq', t('上游 DNS', 'Upstream DNS')],
          ['reservation', 'dhcp', 'host', t('静态租约', 'Reservations')],
        ]
      : [['forward', 'firewall', 'redirect', t('端口转发', 'Port forwards')]],
)
function summary(key: string, r: Row) {
  if (key === 'dhcp')
    return [
      r.interface || r.id,
      t('起始偏移 ', 'Start ') + (r.start ?? '—') + ' · ' + t('数量 ', 'Limit ') + (r.limit ?? '—'),
      r.leasetime,
    ]
  if (key === 'dns') return [r.id, str(r.server) || t('使用系统默认值', 'System default')]
  if (key === 'reservation') return [r.name || r.id, str(r.mac), r.ip]
  if (key === 'route')
    return [
      r.target + (r.netmask ? ' · ' + r.netmask : ''),
      [r.interface, r.gateway].filter(Boolean).join(' → '),
      r.metric ? 'Metric ' + r.metric : '',
    ]
  return [
    r.name || r.id,
    str(r.proto).toUpperCase() + ' · ' + r.src + ':' + r.src_dport + ' → ' + r.dest_ip + ':' + r.dest_port,
    r.enabled === '0' ? t('停用', 'Disabled') : '',
  ]
}
const configRows = (resource: string, pkg: string, types: string) =>
  d.value.configs[pkg]?.filter(
    (r) => types.split(' ').includes(r.type) && (resource !== 'forward' || r.target === 'DNAT'),
  )
const createAllowed = (resource: string) => ['route', 'forward', 'reservation'].includes(resource)
const enabled = (r: string) => editable.value && (r !== 'reservation' || d.value.reservations)
const family = ref('4')
</script>
<template>
  <div class="stack">
    <Tabs :items="tabs" :current="tab" section="network" />
    <Transition name="fade" mode="out-in"
      ><div class="stack" :key="tab">
        <template v-if="tab === 'interfaces'">
          <Ports />
          <article>
            <div class="head">
              <h2>{{ t('逻辑接口', 'Logical interfaces') }}</h2>
              <span v-if="sorted.some(uplink)" class="badge"
                >{{ t('默认路由', 'Default route') }} ·
                {{
                  sorted
                    .filter(uplink)
                    .map((n) => n.name)
                    .join(' / ')
                }}</span
              >
            </div>
            <div class="net-row table-head">
              <span>{{ t('接口', 'Interface') }}</span><span>{{ t('协议', 'Protocol') }}</span
              ><span>{{ t('地址', 'Addresses') }}</span
              ><span>{{ t('状态', 'Status') }}</span>
            </div>
            <button class="net-row list" v-for="n in networks" :key="n.name" @click="show('net', n.name)">
              <span class="identity"
                ><span class="tile"><component :is="glyph(n)" /></span
                ><span
                  ><b>{{ n.name }}</b
                  ><small>{{ n.device }}</small></span
                ></span
              >
              <span>{{ protocol(n.protocol) }}</span>
              <span class="ip"
                >{{ n.addresses[0] || '—' }}
                <small v-if="n.addresses.length > 1">+{{ n.addresses.length - 1 }}</small></span
              >
              <span class="pill" :class="{ good: n.up }">{{
                n.pending
                  ? t('连接中', 'Pending')
                  : n.up
                    ? t('运行中', 'Up')
                    : n.up === false
                      ? t('未连接', 'Down')
                      : t('未知', 'Unknown')
              }}</span>
              <ChevronRight />
            </button>
            <button
              v-if="sorted.some(internal)"
              class="list subtle"
              :aria-expanded="advanced"
              @click="advanced = !advanced"
            >
              <ChevronDown :class="{ flip: advanced }" />{{ t('系统接口', 'System interfaces') }} ({{
                sorted.filter(internal).length
              }})
            </button>
          </article>
        </template>
        <template v-else-if="tab === 'wifi'">
          <article v-for="r in d.radios" :key="r.id">
            <div class="head">
              <div class="identity">
                <span class="tile"><Radio /></span>
                <div>
                  <h2>
                    {{ band(r) }} <small>{{ r.id }}</small>
                  </h2>
                  <small>{{ [r.hardware, r.htmode, r.country].filter(Boolean).join(' · ') }}</small>
                </div>
              </div>
              <div class="row-tools">
                <span class="badge"
                  >{{ t('信道', 'Channel') }} {{ r.channel || '—' }}
                  {{ r.frequency ? '· ' + r.frequency / 1000 + ' GHz' : '' }}</span
                >
                <span v-if="r.up != null" class="pill" :class="{ good: r.up }">{{
                  r.up ? t('运行中', 'Up') : t('停用', 'Down')
                }}</span>
              </div>
            </div>
            <div v-for="w in wifiFor(r.id)" class="wifi-row" :key="w.id">
              <button class="flat title-link" @click="show('wifi', w.id)">
                <span class="led" :class="{ green: w.up }"></span>
                <span
                  ><b>{{ w.ssid || w.id }}</b
                  ><small>{{ w.mode?.toUpperCase() }} · {{ security(w) }}</small></span
                >
              </button>
              <div>
                <small>{{ t('信号 / 噪声', 'Signal / noise') }}</small>{{ w.signal ?? '—' }} /
                {{ unit(w.noise, 'dBm') }}
              </div>
              <div>
                <small>{{ t('链路速率', 'PHY rate') }}</small>{{ rate(w.bitrate * 1000) }}
              </div>
              <div class="row-tools">
                <button
                  v-if="
                    w.mode === 'ap' &&
                    ['psk', 'psk2', 'psk-mixed', 'sae', 'sae-mixed', 'none'].includes(
                      w.encryption?.split('+')[0],
                    )
                  "
                  class="icon"
                  :aria-label="t('分享二维码', 'Share QR code')"
                  @click="show('share', w.id)"
                >
                  <QrCode />
                </button>
                <button v-if="w.mode === 'ap' && d.writes" :disabled="!editable" @click="edit('wifi', w)">
                  <Pencil />{{ t('编辑', 'Edit') }}
                </button>
                <button v-else class="icon" :aria-label="t('详情', 'Details')" @click="show('wifi', w.id)">
                  <ChevronRight />
                </button>
              </div>
            </div>
          </article>
          <article>
            <div class="head">
              <h2>{{ t('已关联站点', 'Associated stations') }}</h2>
              <span class="badge">{{ d.stations?.length ?? '—' }}</span>
            </div>
            <button
              v-for="s in d.stations"
              :key="s.wifi + s.mac"
              class="list item"
              @click="show('client', s.mac.toLowerCase())"
            >
              <span
                ><b>{{ s.host || s.mac }}</b
                ><small>{{ d.wifi?.find((w) => w.id === s.wifi)?.ssid }} · {{ s.mac }}</small></span
              >
              <span>{{ s.signal ?? '—' }} / {{ unit(s.noise, 'dBm') }}</span
              ><span
                >RX {{ rate(s.rx?.rate * 1000) }}<small>TX {{ rate(s.tx?.rate * 1000) }}</small></span
              ><ChevronRight />
            </button>
            <p class="empty" v-if="!d.stations?.length">
              {{
                d.stations
                  ? t('暂无站点', 'No stations')
                  : t('设备未提供站点统计', 'Station metrics unavailable')
              }}
            </p>
          </article>
        </template>
        <template v-else>
          <article v-for="[resource, pkg, types, title] in resources" :key="resource">
            <div class="head">
              <h2>{{ title }}</h2>
              <button
                class="accent"
                v-if="createAllowed(resource) && enabled(resource) && d.configs[pkg]"
                @click="edit(resource, {}, true)"
              >
                <Plus />{{ t('添加', 'Add') }}
              </button>
            </div>
            <component
              :is="enabled(resource) ? 'button' : 'div'"
              class="list item"
              v-for="r in configRows(resource, pkg, types)"
              :key="r.id"
              @click="enabled(resource) && edit(resource, r)"
            >
              <span v-for="(v, i) in summary(resource, r)" :key="i">{{ v }}</span><Pencil
                v-if="enabled(resource)"
              />
            </component>
            <p v-if="!configRows(resource, pkg, types)?.length" class="empty">
              {{ d.configs[pkg] ? t('暂无条目', 'No entries') : t('当前设备不支持', 'Unavailable') }}
            </p>
          </article>
          <article v-if="tab === 'firewall'">
            <div class="head">
              <h2>{{ t('区域与规则', 'Zones & rules') }}</h2>
            </div>
            <div
              class="list item"
              v-for="r in d.configs.firewall?.filter((r) => ['zone', 'rule', 'forwarding'].includes(r.type))"
              :key="r.id"
            >
              <b>{{ r.name || r.id }}</b><span>{{
                r.type === 'zone' ? str(r.network) : [r.src, r.dest].filter(Boolean).join(' → ')
              }}</span>
              <span>{{
                r.type === 'zone'
                  ? ['IN ' + r.input, 'OUT ' + r.output, 'FWD ' + r.forward].join(' · ')
                  : [str(r.proto), r.dest_port, r.target].filter(Boolean).join(' · ')
              }}</span>
            </div>
          </article>
          <article v-if="tab === 'routes'">
            <div class="head">
              <h2>{{ t('路由表', 'Routing table') }}</h2>
              <div class="seg">
                <button v-for="v in ['4', '6']" :key="v" :aria-pressed="family === v" @click="family = v">
                  IPv{{ v }}
                </button>
              </div>
            </div>
            <code class="list" v-for="line in d.routes[family]" :key="line">{{ line }}</code>
            <p v-if="!d.routes[family]?.length" class="empty">{{ t('暂无路由', 'No routes') }}</p>
          </article>
        </template>
      </div></Transition
    >
  </div>
</template>
