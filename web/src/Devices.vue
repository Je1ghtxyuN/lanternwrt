<script setup lang="ts">
import { computed, ref } from 'vue'
import { ChevronRight, Search, Wifi, Monitor } from '@lucide/vue'
import { hosts, t, show, unit } from './state'
const q = ref(''),
  filter = ref('all')
const filters = computed(() => [
  ['all', t('全部', 'All')],
  ['active', t('在线', 'Online')],
  ['wireless', 'Wi-Fi'],
  ['reserved', t('静态租约', 'Reservations')],
])
const rows = computed(() =>
  hosts.value.filter(
    (c) =>
      (filter.value === 'all' ||
        (filter.value === 'active' ? c.active : filter.value === 'wireless' ? c.station : c.reserved)) &&
      [c.alias, c.name, c.mac, c.ssid, ...c.ips]
        .join(' ')
        .toLowerCase()
        .includes(q.value.toLowerCase().trim()),
  ),
)
</script>
<template>
  <div class="stack">
    <div class="line wrap">
      <div class="seg">
        <button v-for="[id, n] in filters" :key="id" :aria-pressed="filter === id" @click="filter = id">
          {{ n }}
        </button>
      </div>
      <label class="search"
        ><Search /><input type="search" :placeholder="t('设备 / IP / MAC', 'Device / IP / MAC')" v-model="q"
      /></label>
    </div>
    <article>
      <div class="head">
        <h2>{{ t('设备列表', 'Clients') }}</h2>
        <span class="badge">{{ rows.length }}</span>
      </div>
      <div class="net-row table-head">
        <span>{{ t('设备', 'Device') }}</span><span>{{ t('连接', 'Connection') }}</span
        ><span>IP</span><span>{{ t('状态', 'Status') }}</span>
      </div>
      <button class="net-row list" v-for="c in rows" :key="c.mac" @click="show('client', c.mac)">
        <span class="identity"
          ><span class="tile"><Wifi v-if="c.station" /><Monitor v-else /></span
          ><span
            ><b>{{ c.alias || c.name || c.mac }}</b
            ><small v-if="c.alias || c.name">{{ c.mac }}</small></span
          ></span
        >
        <span
          >{{ c.ssid || c.medium || '—'
          }}<small v-if="c.station">{{ unit(c.station.signal, 'dBm') }}</small></span
        >
        <span
          >{{ c.ips[0] || '—' }} <small v-if="c.ips.length > 1">+{{ c.ips.length - 1 }}</small></span
        >
        <span class="pill" :class="{ good: c.active }">{{
          c.active ? t('在线', 'Online') : c.seen ? t('近期活动', 'Seen') : t('未知', 'Unknown')
        }}</span><ChevronRight />
      </button>
      <p class="empty" v-if="!rows.length">{{ t('没有匹配的设备', 'No matching devices') }}</p>
    </article>
  </div>
</template>
