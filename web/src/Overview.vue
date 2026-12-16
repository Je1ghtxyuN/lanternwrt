<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowDown, ArrowUp, ArrowUpRight, Monitor, Wifi, ChevronRight, Network } from '@lucide/vue'
import {
  data,
  t,
  defaultDev,
  netDevices,
  device,
  rate,
  unit,
  duration,
  hosts,
  show,
  cpu,
  uplinks,
} from './state'
import { useHistory, sourceFor, stats, mean, preferredTarget as target } from './history'
import Plot from './Plot.vue'
import Ports from './Ports.vue'
const d = computed(() => data.value!)
const keys = computed(() => [
  'rx:' + defaultDev.value,
  'tx:' + defaultDev.value,
  'probe:' + target.value?.id,
  'cpu',
])
const { result, failure } = useHistory(ref(900), keys)
const lines = computed(() => [
  { key: keys.value[0], name: 'RX', color: 'var(--blue)' },
  { key: keys.value[1], name: 'TX', color: 'var(--aqua)' },
])
const latest = (k: string) => mean(result.value.points.at(-1)?.[1][k])
const resources = computed(() => {
  const m = d.value.memory
  const avail = m?.available ?? m?.free
  return [
    ['CPU', cpu.value ?? latest('cpu')],
    [t('内存', 'Memory'), m?.total && avail != null ? 100 * (1 - avail / m.total) : null],
    [t('存储', 'Storage'), d.value.storage],
  ] as const
})
const quality = computed(() => stats(result.value.points, keys.value[2]))
const active = computed(() => hosts.value.filter((c) => c.active))
</script>
<template>
  <div class="stack">
    <div class="sub error" v-if="failure">{{ failure }}</div>
    <div class="dash">
      <article class="pad flow">
        <div class="line">
          <h2>{{ t('实时流量', 'Live traffic') }}</h2>
          <select
            class="compact"
            v-if="defaultDev"
            :aria-label="t('流量接口', 'Traffic device')"
            :value="defaultDev"
            @change="device = ($event.target as HTMLSelectElement).value"
          >
            <option v-for="dv in netDevices" :key="dv">{{ dv }}</option>
          </select>
        </div>
        <div class="figures">
          <div v-for="(l, i) in lines" :key="l.key">
            <small :style="{ color: l.color }"><ArrowUp v-if="i" /><ArrowDown v-else />{{ l.name }}</small>
            <strong>{{ rate(latest(l.key)) }}</strong>
          </div>
        </div>
        <Plot :points="result.points" :lines="lines" :step="result.step" />
      </article>
      <article class="pad">
        <div class="line">
          <h2>{{ t('网络质量', 'Network quality') }}</h2>
          <a class="icon" href="#quality" :aria-label="t('查看网络质量', 'Open quality')"><ArrowUpRight /></a>
        </div>
        <template v-if="target">
          <div class="figures">
            <div>
              <small>{{ sourceFor(target) }} → {{ target.label }} · {{ target.kind.toUpperCase() }}</small>
              <strong>{{ unit(d.monitor?.results[target.id]?.ms, 'ms') }}</strong>
            </div>
            <div>
              <small>{{
                target.kind === 'icmp' ? t('丢包率', 'Loss') : t('失败率', 'Failure')
              }}</small><strong>{{ unit(quality.loss, '%') }}</strong>
            </div>
          </div>
          <Plot
            :points="result.points"
            :lines="[{ key: keys[2], name: target.kind.toUpperCase(), color: 'var(--aqua)' }]"
            :step="result.step"
            unit="ms"
          />
        </template>
        <p v-else class="empty">
          {{ t('暂无监测目标', 'No monitoring targets') }} ·
          <a href="#quality/targets">{{ t('管理', 'Manage') }}</a>
        </p>
      </article>
    </div>
    <article v-if="uplinks.size" class="topology">
      <a class="path-node" href="#network/interfaces"
        ><span class="tile"><Network /></span
        ><span
          ><small>{{ t('默认路由', 'Default route') }}</small
          ><b>{{ [...uplinks].join(' · ') }}</b></span
        ></a
      >
      <span class="wire"></span>
      <a class="path-node" href="#network"
        ><img src="./lantern.svg" alt="" /><span
          ><small>{{ d.board.release?.distribution || 'OpenWrt' }} {{ d.board.release?.version }}</small
          ><b>{{ d.board.model || d.board.hostname }}</b></span
        ></a
      >
      <span class="wire"></span>
      <a class="path-node" href="#devices"
        ><span class="tile"><Monitor /></span
        ><span
          ><small>{{ t('在线设备', 'Online devices') }}</small
          ><b>{{ active.length }}</b></span
        ></a
      >
    </article>
    <Ports />
    <div class="dash">
      <article>
        <div class="head">
          <h2>{{ t('在线设备', 'Online devices') }}</h2>
          <a class="icon" href="#devices" :aria-label="t('全部设备', 'View devices')"><ArrowUpRight /></a>
        </div>
        <button class="list" v-for="c in active.slice(0, 5)" :key="c.mac" @click="show('client', c.mac)">
          <Wifi v-if="c.station" /><Monitor v-else /><b>{{ c.alias || c.name || c.mac }}</b
          ><span class="grow"></span><small>{{ c.ssid || c.medium }}</small
          ><ChevronRight />
        </button>
        <p v-if="!active.length" class="empty">
          {{ t('暂无已确认在线的设备', 'No confirmed active devices') }}
        </p>
      </article>
      <article class="pad stack">
        <div class="line">
          <h2>{{ t('系统资源', 'System resources') }}</h2>
          <span class="badge">{{ duration(d.uptime) }}</span>
        </div>
        <div v-for="[k, v] in resources" :key="k">
          <div class="line">
            <span>{{ k }}</span><b>{{ unit(v, '%') }}</b>
          </div>
          <div class="bar">
            <span
              :class="{ hot: (v || 0) >= 90 }"
              :style="{ width: Math.max(0, Math.min(100, v || 0)) + '%' }"
            ></span>
          </div>
        </div>
      </article>
    </div>
  </div>
</template>
