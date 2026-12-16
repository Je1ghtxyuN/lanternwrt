<script setup lang="ts">
import Paths from './Paths.vue'
import Tabs from './Tabs.vue'
import { computed, ref, watch } from 'vue'
import { ChevronRight, Trash2, Play, Plus, Pause, Activity, LoaderCircle } from '@lucide/vue'
import {
  data,
  page,
  route,
  device,
  defaultDev,
  netDevices,
  t,
  rate,
  unit,
  bytes,
  show,
  keyName,
  dateTime,
  editable,
  request,
  refresh,
  errorText,
  num,
  measure,
  latency,
} from './state'
import { useHistory, stats, eventName, sourceName, sourceFor, preferredTarget } from './history'
import { diagnostic } from './api'
import type { Row } from './model'
import Plot from './Plot.vue'
const traffic = computed(() => page.value === 'traffic')
const tabs = computed(() => [
  ['summary', t('概况', 'Summary')],
  ...(data.value?.wifi?.length ? [['wireless', t('无线质量', 'Wireless')]] : []),
  ['targets', t('监测目标', 'Targets')],
  ['events', t('事件', 'Events')],
  ['diagnostics', t('诊断', 'Diagnostics')],
])
const tab = computed(() =>
  traffic.value ? 'traffic' : tabs.value.find((r) => r[0] === route.value.split('/')[1])?.[0] || 'summary',
)
const mon = computed(() => data.value?.monitor)
const seconds = ref(900),
  selected = ref(''),
  radio = ref('')
const target = computed(
  () => mon.value?.targets.find((i) => i.id === selected.value) || preferredTarget.value,
)
const wifi = computed(
  () =>
    data.value?.wifi?.find((i) => i.id === radio.value) ||
    data.value?.wifi?.find((w) => w.mode === 'sta' && w.up) ||
    data.value?.wifi?.[0],
)
const fields = computed(() => {
  if (traffic.value) return ['rx', 'tx', 'rxBytes', 'txBytes'].map((k) => k + ':' + defaultDev.value)
  if (tab.value === 'wireless')
    return ['signal', 'noise', 'bitrate', 'busy', 'retries', 'failed'].map((k) => k + ':' + wifi.value?.id)
  return ['probe:' + target.value?.id]
})
const paths = computed(() => mon.value?.targets.filter((t) => !t.disabled || t.id === target.value?.id) || [])
const historyKeys = computed(() =>
  tab.value === 'summary' && paths.value.length ? paths.value.map((t) => 'probe:' + t.id) : fields.value,
)
const { result, loading, failure } = useHistory(seconds, historyKeys)
const summary = (i: number) => stats(result.value.points, fields.value[i])
const s = computed(() => summary(0))
const timeOptions = computed(
  () =>
    [
      [900, t('15 分钟', '15 min')],
      [3600, t('1 小时', '1 hr')],
      ...(mon.value?.persistent
        ? [
            [86400, t('24 小时', '24 hr')],
            [604800, t('7 天', '7 days')],
            [2592000, t('30 天', '30 days')],
          ]
        : []),
    ] as [number, string][],
)
const lossName = computed(() =>
  target.value?.kind === 'icmp' ? t('丢包率', 'Packet loss') : t('失败率', 'Failure rate'),
)
const metrics = computed(() => {
  if (traffic.value)
    return [
      ['RX', bytes(summary(2).sum)],
      ['TX', bytes(summary(3).sum)],
      [t('峰值', 'Peak') + ' RX', rate(s.value.max)],
      [t('峰值', 'Peak') + ' TX', rate(summary(1).max)],
    ]
  if (tab.value === 'wireless')
    return [
      ['RSSI', unit(wifi.value?.signal, 'dBm')],
      [t('噪声', 'Noise'), unit(wifi.value?.noise, 'dBm')],
      [
        'SNR',
        unit(
          wifi.value?.signal != null && wifi.value?.noise != null
            ? wifi.value.signal - wifi.value.noise
            : null,
          'dB',
        ),
      ],
      [t('链路速率', 'PHY rate'), rate(wifi.value?.bitrate * 1000)],
    ]
  return [
    [t('平均延迟', 'Mean'), unit(s.value.avg, 'ms')],
    [t('峰值', 'Peak'), unit(s.value.max, 'ms')],
    [lossName.value, unit(s.value.loss, '%')],
    [t('成功 / 总计', 'Success / Total'), s.value.n + ' / ' + (s.value.n + s.value.lost)],
  ]
})
const radioCounters = computed(() => mon.value?.wireless?.[wifi.value?.id])
const line = (k: number, name: string, color = 'var(--blue)') => ({ key: fields.value[k], name, color })
const lines = computed(() =>
  traffic.value
    ? [line(0, 'RX'), line(1, 'TX', 'var(--aqua)')]
    : tab.value === 'wireless'
      ? [line(0, 'RSSI'), line(1, t('噪声', 'Noise'), 'var(--aqua)')]
      : [line(0, target.value?.kind.toUpperCase() || 'RTT')],
)
const chartTitle = computed(() =>
  traffic.value
    ? t('接口速率', 'Throughput')
    : tab.value === 'wireless'
      ? t('信号 / 噪声', 'Signal / noise')
      : t('峰值延迟', 'Peak latency'),
)
const form = ref({ label: '', kind: 'icmp', address: '', port: 443 })
const saving = ref(false),
  error = ref(''),
  output = ref<Row>()
const kinds = computed(() => mon.value?.kinds || ['icmp', 'tcp', 'dns', 'http', 'https'])
watch(tab, () => {
  error.value = ''
  output.value = undefined
  form.value = { label: '', kind: 'icmp', address: '', port: 443 }
})
async function submit(action: string, id?: string) {
  saving.value = true
  error.value = ''
  output.value = undefined
  try {
    if (action === 'test') output.value = await diagnostic({ ...form.value, label: 'Test' })
    else if (action === 'browser') await measure()
    else {
      await request('targets', { action, id, target: form.value })
      await refresh(true)
      form.value.label = ''
      form.value.address = ''
    }
  } catch (e) {
    error.value = errorText(e)
  } finally {
    saving.value = false
  }
}
</script>
<template>
  <div class="stack">
    <Tabs :items="tabs" :current="tab" section="quality" v-if="!traffic" />
    <div class="stack enter" :key="tab">
      <template v-if="tab === 'targets' || tab === 'diagnostics'">
        <article v-if="tab === 'targets'">
          <div class="head">
            <h2>{{ t('监测目标', 'Targets') }}</h2>
            <span class="badge">{{ mon?.period }} s</span>
          </div>
          <div v-for="item in mon?.targets" class="list item" :key="item.id">
            <a href="#quality" @click="selected = item.id"
              ><b>{{ item.label }}</b
              ><small
                >{{ sourceFor(item) }} → {{ item.address
                }}{{ item.kind === 'tcp' ? ':' + item.port : '' }}</small
              ></a
            >
            <span>{{ item.kind.toUpperCase() }}</span>
            <span>{{
              item.disabled
                ? t('暂停', 'Paused')
                : mon?.results[item.id]?.unsupported
                  ? t('不支持', 'Unavailable')
                  : mon?.results[item.id]?.ms === null
                    ? t('失败', 'Failed')
                    : unit(mon?.results[item.id]?.ms, 'ms')
            }}</span>
            <div class="row-tools" v-if="editable">
              <button
                class="icon"
                :disabled="saving"
                :aria-label="t('切换状态', 'Toggle')"
                @click="submit('toggle', item.id)"
              >
                <Play v-if="item.disabled" /><Pause v-else />
              </button>
              <button
                class="icon danger"
                v-if="!item.auto"
                :disabled="saving"
                :aria-label="t('移除', 'Remove')"
                @click="submit('remove', item.id)"
              >
                <Trash2 />
              </button>
            </div>
          </div>
          <p v-if="!mon?.targets.length" class="empty">{{ t('暂无监测目标', 'No monitoring targets') }}</p>
        </article>
        <article class="pad line wrap" v-else>
          <div>
            <h2>{{ t('浏览器 → 面板', 'Browser → Dashboard') }}</h2>
            <small>HTTP · {{ unit(latency, 'ms', 2) }}</small>
          </div>
          <button :disabled="saving" @click="submit('browser')">
            <Activity />{{ t('测量', 'Measure') }}
          </button>
        </article>
        <article class="pad" v-if="editable">
          <div class="line">
            <h2>
              {{ tab === 'targets' ? t('添加目标', 'Add target') : t('网络诊断', 'Network diagnostics') }}
            </h2>
            <span class="badge">{{ sourceName }}</span>
          </div>
          <form @submit.prevent="submit(tab === 'targets' ? 'add' : 'test')">
            <div class="grid">
              <label v-if="tab === 'targets'"
                >{{ t('名称', 'Name') }}<input required maxlength="48" v-model="form.label"
              /></label>
              <label
                >{{ t('协议', 'Protocol')
                }}<select v-model="form.kind">
                  <option v-for="k in kinds" :value="k" :key="k">{{ k.toUpperCase() }}</option>
                  <option v-if="mon?.trace && tab === 'diagnostics'" value="trace">Traceroute</option>
                </select></label
              >
              <label
                >{{ t('目标 IP', 'Target IP')
                }}<input v-model.trim="form.address" required list="targets" placeholder="IPv4 / IPv6" />
                <datalist id="targets">
                  <option v-for="a in mon?.targets" :key="a.id" :value="a.address">{{ a.label }}</option>
                </datalist>
              </label>
              <label v-if="form.kind === 'tcp'"
                >{{ t('端口', 'Port')
                }}<input type="number" min="1" max="65535" v-model.number="form.port" required
              /></label>
            </div>
            <button class="primary" :disabled="saving">
              <LoaderCircle v-if="saving" class="spin" /><Plus v-else-if="tab === 'targets'" /><Play
                v-else
              />{{ tab === 'targets' ? t('添加', 'Add') : t('执行', 'Run') }}
            </button>
          </form>
          <div class="notice" v-if="output">
            <pre v-if="output.trace">{{ output.trace }}</pre>
            <strong v-else>{{
              output.failed ? t('探测失败', 'Check failed') : unit(output.ms, 'ms', 2)
            }}</strong>
          </div>
        </article>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
      </template>
      <template v-else>
        <div class="line wrap">
          <select
            v-if="traffic"
            class="compact"
            :value="defaultDev"
            aria-label="Interface"
            @change="device = ($event.target as HTMLSelectElement).value"
          >
            <option v-for="i in netDevices" :key="i">{{ i }}</option>
          </select>
          <select
            v-else-if="tab === 'wireless'"
            aria-label="Wi-Fi"
            :value="wifi?.id"
            @change="radio = ($event.target as HTMLSelectElement).value"
          >
            <option v-for="w in data?.wifi" :key="w.id" :value="w.id">
              {{ w.ssid }} · {{ w.mode?.toUpperCase() }}
            </option>
          </select>
          <select
            v-else-if="tab === 'summary' && target"
            :value="target.id"
            aria-label="Target"
            @change="selected = ($event.target as HTMLSelectElement).value"
          >
            <option v-for="i in mon?.targets" :key="i.id" :value="i.id">
              {{ sourceFor(i) }} → {{ i.label }} · {{ i.address }} · {{ i.kind.toUpperCase() }}
            </option>
          </select>
          <div class="seg">
            <button v-for="[v, l] in timeOptions" :key="v" :aria-pressed="seconds === v" @click="seconds = v">
              {{ l }}
            </button>
          </div>
        </div>
        <div class="notice warning" v-if="failure">{{ failure }}</div>
        <p class="empty" v-if="loading"><LoaderCircle class="spin" /></p>
        <div class="notice" v-else-if="tab === 'summary' && !target">
          {{ t('暂无监测目标', 'No monitoring targets')
          }}<a href="#quality/targets">{{ t('管理', 'Manage') }}</a>
        </div>
        <template v-else-if="tab !== 'events'">
          <div class="stats">
            <article class="pad" v-for="[name, value] in metrics" :key="name">
              <small>{{ name }}</small><strong>{{ value }}</strong>
            </article>
          </div>
          <article class="pad">
            <div class="line wrap">
              <h2>{{ chartTitle }}</h2>
              <div class="identity">
                <span v-for="l in lines" :key="l.key" :style="{ color: l.color }">● {{ l.name }}</span>
              </div>
            </div>
            <Plot
              :points="result.points"
              :lines="lines"
              :step="result.step"
              :peak="tab === 'summary'"
              :unit="traffic ? '' : tab === 'wireless' ? 'dBm' : 'ms'"
            />
            <div class="line wrap sub" v-if="tab === 'summary' && s.raw">
              <span v-for="v in [50, 95, 99]" :key="v"
                >P{{ v }} · {{ unit(s.percentile(v / 100), 'ms') }}</span
              >
              <span>{{ t('抖动', 'Jitter') }} · {{ unit(s.jitter, 'ms') }}</span>
            </div>
          </article>
          <Paths
            v-if="tab === 'summary'"
            :targets="paths"
            :history="result"
            :current="target?.id"
            @select="selected = $event"
          />
          <article
            v-if="tab === 'wireless' && radioCounters && Object.keys(radioCounters).length"
            class="pad stack"
          >
            <div class="line">
              <h2>{{ t('信道与发送统计', 'Channel & TX counters') }}</h2>
              <span class="badge">Δ {{ mon?.period }} s</span>
            </div>
            <div class="line wrap">
              <span>{{ t('信道占用', 'Channel busy') }} · {{ unit(radioCounters.busy, '%') }}</span>
              <span>TX · {{ num(radioCounters.packets) }}</span
              ><span>{{ t('重试', 'Retries') }} · {{ num(radioCounters.retries) }}</span>
              <span>{{ t('发送失败', 'TX failed') }} · {{ num(radioCounters.failed) }}</span>
            </div>
            <Plot
              v-if="radioCounters.busy != null"
              :step="result.step"
              :points="result.points"
              :lines="[line(3, t('占用', 'Busy'))]"
              unit="%"
            />
          </article>
          <article v-if="tab === 'wireless'" class="pad">
            <h2>{{ t('链路速率', 'PHY rate') }}</h2>
            <Plot
              :step="result.step"
              :points="result.points"
              :lines="[line(2, 'PHY', 'var(--aqua)')]"
              unit="Kbps"
            />
          </article>
        </template>
        <article v-if="tab === 'events' || tab === 'summary'">
          <div class="head">
            <h2>{{ t('网络事件', 'Network events') }}</h2>
            <span class="badge">{{ result.events.length }}</span>
          </div>
          <button
            v-for="ev in result.events"
            :key="ev.slice(0, 3).join('-')"
            class="list item"
            @click="show('event', ev[2], { event: ev })"
          >
            <b>{{ eventName(ev[1]) }}</b><span>{{ keyName(ev[2]) }}</span
            ><small>{{ dateTime(ev[0], true) }}</small
            ><ChevronRight />
          </button>
          <p class="empty" v-if="!result.events.length">
            {{ t('此时段暂无事件', 'No events in this period') }}
          </p>
        </article>
      </template>
    </div>
  </div>
</template>
