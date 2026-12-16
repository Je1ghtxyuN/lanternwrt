<script setup lang="ts">
import { computed, ref, onMounted, onBeforeUnmount, defineAsyncComponent, watch } from 'vue'
import { X, ChevronRight, ChevronLeft, Pencil, EthernetPort, Wifi, Network, BookmarkPlus } from '@lucide/vue'
import {
  data,
  hosts,
  t,
  show,
  back,
  close,
  panes,
  pane,
  edit,
  editable,
  protocol,
  speed,
  unit,
  bytes,
  rate,
  duration,
  security,
  dateTime,
  uplinks,
  num,
} from './state'
import { linked } from './model'
import Station from './Station.vue'
import EventDetails from './EventDetails.vue'
const Editor = defineAsyncComponent(() => import('./Editor.vue')),
  Share = defineAsyncComponent(() => import('./Share.vue'))
const d = computed(() => data.value!)
const name = computed(() => pane.value?.name || '')
const net = computed(() => d.value.interfaces.find((i) => i.name === name.value))
const config = computed(() =>
  d.value.configs.network?.find((i) => i.type === 'interface' && i.id === name.value),
)
const port = computed(() =>
  d.value.ports?.find((p) => p.name === (pane.value?.type === 'net' ? net.value?.device : name.value)),
)
const wifi = computed(() => d.value.wifi?.find((w) => w.id === name.value))
const client = computed(() => hosts.value.find((h) => h.mac === name.value))
const title = computed(() =>
  pane.value?.type === 'edit'
    ? (pane.value.edit?.create ? t('添加', 'Add') : t('编辑', 'Edit')) + ' · ' + name.value
    : pane.value?.type === 'client'
      ? client.value?.alias || client.value?.name || name.value
      : pane.value?.type === 'event'
        ? t('事件详情', 'Event details')
        : pane.value?.type === 'share'
          ? 'Wi-Fi'
          : wifi.value?.ssid || name.value,
)
const fields = computed(() => {
  const n = net.value,
    p = port.value,
    s = p?.statistics,
    c = client.value,
    w = wifi.value,
    type = pane.value?.type
  const base = [
    ['MAC', p?.mac],
    ['MTU', p?.mtu],
    ['RX', bytes(s?.rx_bytes) + ' · ' + num(s?.rx_packets) + ' pkt'],
    ['TX', bytes(s?.tx_bytes) + ' · ' + num(s?.tx_packets) + ' pkt'],
  ]
  if (type === 'net' && n)
    return [
      [t('网络设备', 'Device'), n.device],
      [t('协议', 'Protocol'), protocol(n.protocol)],
      [t('运行时间', 'Uptime'), duration(n.uptime)],
      ['IPv4', n.addresses.filter((ip) => !ip.includes(':'))],
      ['IPv6', n.addresses.filter((ip) => ip.includes(':'))],
      [t('网关', 'Gateway'), n.gateways],
      ['DNS', n.dns],
      ...base,
    ]
  if (type === 'port' && p)
    return [
      [
        t('载波', 'Carrier'),
        p.carrier == null ? '—' : p.carrier ? t('已连接', 'Linked') : t('未连接', 'No link'),
      ],
      [t('协商速率', 'Negotiated speed'), p.carrier ? speed(p.speed) : '—'],
      [
        t('双工', 'Duplex'),
        p.carrier && p.speed?.endsWith('F')
          ? t('全双工', 'Full')
          : p.carrier && p.speed?.endsWith('H')
            ? t('半双工', 'Half')
            : '—',
      ],
      ...base,
    ]
  if (type === 'wifi' && w)
    return [
      ['SSID', w.ssid],
      ['BSSID', w.bssid],
      [t('模式', 'Mode'), w.mode?.toUpperCase()],
      [t('加密', 'Security'), security(w)],
      [t('密码套件', 'Ciphers'), w.security?.ciphers?.join(', ').toUpperCase()],
      [t('逻辑接口', 'Logical interfaces'), w.network],
      [t('设备', 'Device'), w.ifname],
      [t('频率', 'Frequency'), unit(w.frequency, 'MHz')],
      [t('信道', 'Channel'), w.channel],
      ['RSSI', unit(w.signal, 'dBm')],
      [t('噪声', 'Noise'), unit(w.noise, 'dBm')],
      ['SNR', unit(w.signal != null && w.noise != null ? w.signal - w.noise : null, 'dB')],
      [t('链路速率', 'PHY rate'), rate(w.bitrate * 1000)],
    ]
  if (type === 'client' && c) {
    const station = c.station
    const result = [
      [t('主机名', 'Hostname'), c.name || '—'],
      ['MAC', c.mac],
      ['IP', c.ips],
      [t('连接', 'Connection'), c.ssid || c.medium],
      ['DHCP', c.lease?.expires === 0 ? t('无限', 'Infinite') : dateTime(c.lease?.expires, true)],
    ]
    if (station) {
      result.push(
        [t('连接时长', 'Connected'), duration(station.connected_time)],
        ['RSSI', unit(station.signal, 'dBm')],
        [t('噪声', 'Noise'), unit(station.noise, 'dBm')],
      )
      for (const k of ['rx', 'tx']) {
        const m = station[k] || {}
        result.push([
          k.toUpperCase() + ' PHY',
          [
            rate(m.rate * 1000),
            m.mhz ? m.mhz + ' MHz' : '',
            m.mcs != null ? 'MCS ' + m.mcs : '',
            m.nss ? 'NSS ' + m.nss : '',
          ]
            .filter(Boolean)
            .join(' · '),
        ])
      }
    }
    return result
  }
  return []
})
const dialog = ref<HTMLDialogElement>(),
  open = ref(false)
const before = document.activeElement as HTMLElement
onMounted(() => {
  dialog.value!.showModal()
  dialog.value!.getBoundingClientRect()
  open.value = true
})
onBeforeUnmount(() => {
  dialog.value?.close()
  before?.focus({ preventScroll: true })
})
watch(pane, () => {
  if (dialog.value) dialog.value.scrollTop = 0
})
function dismiss(all = false) {
  if (!all && panes.value.length > 1) {
    back()
    return
  }
  open.value = false
  window.setTimeout(close, matchMedia('(prefers-reduced-motion:reduce)').matches ? 0 : 200)
}
function inspectMember(m: string) {
  const w = d.value.wifi?.find((w) => w.ifname === m)
  if (w) show('wifi', w.id)
  else show('port', m)
}
</script>
<template>
  <dialog
    ref="dialog"
    :class="{ open }"
    @cancel.prevent="dismiss()"
    @click.self="
      $event.clientX < ($event.currentTarget as HTMLElement).getBoundingClientRect().left && dismiss(true)
    "
  >
    <div class="head">
      <button v-if="panes.length > 1" @click="dismiss()" class="icon" :aria-label="t('返回', 'Back')">
        <ChevronLeft />
      </button>
      <h2>{{ title }}</h2>
      <button class="icon" @click="dismiss(true)" :aria-label="t('关闭', 'Close')"><X /></button>
    </div>
    <div class="drawer-content stack" v-if="pane" :key="pane.type + name">
      <Editor v-if="pane.edit" :editor="pane.edit" />
      <Share v-else-if="pane.type === 'share' && wifi" :wifi="wifi" />
      <EventDetails v-else-if="pane.event" :event="pane.event" />
      <template v-else>
        <template v-if="pane.type === 'net' && net">
          <div class="line">
            <span class="pill" :class="{ good: net.up }">{{
              net.up ? t('运行中', 'Up') : t('未连接', 'Down')
            }}</span>
            <span v-if="net.device && net.up && uplinks.has(net.device)" class="badge">{{
              t('默认路由', 'Default route')
            }}</span>
            <button
              v-if="
                data?.writes &&
                config &&
                net.device !== 'lo' &&
                ['dhcp', 'dhcpv6', 'pppoe', 'static'].includes(config.proto)
              "
              :disabled="!editable"
              @click="edit('interface', config)"
            >
              <Pencil />{{ t('编辑', 'Edit') }}
            </button>
          </div>
          <div class="notice" v-if="net.device === 'lo'">{{ t('本机回环接口', 'Local loopback') }}</div>
          <div class="notice" v-if="port?.kind === 'wireless'">
            {{ t('无线接口', 'Wireless interface') }} ·
            {{ d.wifi?.find((w) => w.ifname === port?.name)?.ssid }}
          </div>
          <div v-if="port?.members?.length">
            <h3>{{ t('网桥成员', 'Bridge members') }} · {{ port.name }}</h3>
            <button v-for="m in port.members" :key="m" class="list" @click="inspectMember(m)">
              <Wifi v-if="d.wifi?.some((w) => w.ifname === m)" /><EthernetPort v-else />{{ m }}
              <span class="grow"></span>{{ d.wifi?.find((w) => w.ifname === m)?.ssid }}<ChevronRight />
            </button>
          </div>
          <button
            v-if="
              net.lowerDevice && d.ports?.some((p) => p.name === net?.lowerDevice && p.kind === 'ethernet')
            "
            class="list"
            @click="show('port', net.lowerDevice)"
          >
            <EthernetPort />{{ net.lowerDevice }} <span class="grow"></span><ChevronRight />
          </button>
        </template>
        <div v-if="pane.type === 'port'">
          <h3>{{ t('关联逻辑接口', 'Linked interfaces') }}</h3>
          <button class="list" v-for="n in linked(d, name)" :key="n.name" @click="show('net', n.name)">
            <Network />{{ n.name }} <span class="grow"></span>{{ protocol(n.protocol) }}<ChevronRight />
          </button>
          <p v-if="!linked(d, name).length" class="sub">{{ t('未发现关联接口', 'No known links') }}</p>
        </div>
        <dl v-if="fields.length">
          <div v-for="[k, v] in fields" :key="String(k)">
            <dt>{{ k }}</dt>
            <dd>{{ Array.isArray(v) ? v.join(' · ') || '—' : (v ?? '—') }}</dd>
          </div>
        </dl>
        <p v-else class="empty">{{ t('数据不可用', 'Unavailable') }}</p>
        <Station v-if="pane.type === 'client' && client" :client="client" />
        <button
          v-if="pane.type === 'client' && client && editable && d.reservations && d.configs.dhcp"
          @click="
            edit(
              'reservation',
              client.reserved || { mac: client.mac, ip: client.ips.find((ip) => !ip.includes(':')) },
              !client.reserved,
            )
          "
        >
          <BookmarkPlus />{{ t('静态租约', 'DHCP reservation') }}
        </button>
        <button v-if="pane.type === 'wifi' && wifi?.mode === 'ap' && editable" @click="edit('wifi', wifi)">
          <Pencil />{{ t('编辑', 'Edit') }}
        </button>
      </template>
    </div>
  </dialog>
</template>
