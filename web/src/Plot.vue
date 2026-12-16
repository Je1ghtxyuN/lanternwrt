<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import type { Point } from './model'
import { dateTime, t, num, rate } from './state'
import { mean } from './history'
const props = defineProps<{
  points: Point[]
  lines: { key: string; name: string; color: string }[]
  step: number
  unit?: string
  peak?: boolean
  focus?: number
}>()
const id = useId()
const sel = ref<number | null>(null)
const series = computed(() =>
  props.lines.map((l) => ({
    ...l,
    values: props.points.map(([, v]) => (props.peak ? (v[l.key]?.[3] ?? null) : mean(v[l.key]))),
  })),
)
const all = computed(() => series.value.flatMap((s) => s.values).filter((v): v is number => v !== null))
const low = computed(() => (Math.min(0, ...all.value) < 0 ? Math.floor(Math.min(...all.value) / 10) * 10 : 0))
const high = computed(() =>
  Math.max(...all.value) < 0
    ? Math.ceil(Math.max(...all.value) / 10) * 10 + 5
    : Math.max(1, Math.max(...all.value) * 1.16),
)
const first = computed(() => props.points[0]?.[0] || 0)
const span = computed(() => Math.max(1, (props.points.at(-1)?.[0] || 0) - first.value))
const x = (ts: number) => (1000 * (ts - first.value)) / span.value
const y = (v: number) => 170 - ((v - low.value) / (high.value - low.value)) * 164
function paths(values: (number | null)[]) {
  const segments: string[][] = []
  let prev = 0
  values.forEach((v, i) => {
    if (v == null) {
      prev = 0
      return
    }
    const ts = props.points[i][0]
    if (!prev || ts - prev > props.step * 1.6) segments.push([])
    segments.at(-1)!.push(x(ts).toFixed(1) + ',' + y(v).toFixed(1))
    prev = ts
  })
  return segments.map((a) => ({
    line: 'M' + a.join(' L') + (a.length === 1 ? 'h1' : ''),
    fill: 'M' + a.join(' L') + ' L' + a.at(-1)!.split(',')[0] + ',174 L' + a[0].split(',')[0] + ',174Z',
  }))
}
const curves = computed(() => series.value.map((s) => ({ ...s, paths: paths(s.values) })))
function hover(e: PointerEvent) {
  const rect = (e.currentTarget as HTMLElement).getBoundingClientRect()
  const n = (1000 * (e.clientX - rect.left)) / rect.width
  let nearest = Infinity
  props.points.forEach(([ts], i) => {
    const dist = Math.abs(x(ts) - n)
    if (dist < nearest) {
      nearest = dist
      sel.value = i
    }
  })
}
const selected = computed(() => (sel.value == null ? null : props.points[sel.value]))
const fmt = (v: number | null) => (v == null ? '—' : props.unit ? num(v, 2) + ' ' + props.unit : rate(v))
const stamp = (n: number) =>
  new Date(n * 1000).toLocaleString(undefined, {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    ...(span.value > 86400 ? { month: 'numeric', day: 'numeric' } : {}),
  })
function scrub(delta: number) {
  sel.value = Math.max(0, Math.min(props.points.length - 1, (sel.value ?? props.points.length - 1) + delta))
}
</script>
<template>
  <div
    class="plot"
    v-if="points.length > 1 && all.length"
    @pointermove="hover"
    @pointerleave="sel = null"
    @blur="sel = null"
    tabindex="0"
    @keydown.left.prevent="scrub(-1)"
    @keydown.right.prevent="scrub(1)"
    :aria-label="lines.map((l) => l.name).join(' / ')"
  >
    <div class="y-label">{{ fmt(high) }}</div>
    <svg role="img" viewBox="0 0 1000 176" preserveAspectRatio="none" class="graph">
      <defs>
        <linearGradient v-for="(s, j) in curves" :id="id + 'g' + j" :key="j" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" :stop-color="s.color" stop-opacity=".26" />
          <stop offset="1" :stop-color="s.color" stop-opacity=".02" />
        </linearGradient>
      </defs>
      <path
        v-for="i in [8, 62, 116, 174]"
        :key="i"
        :d="'M0 ' + i + 'H1000'"
        stroke="var(--line)"
        stroke-dasharray="5 6"
      />
      <g v-for="(s, j) in curves" :key="s.key">
        <g v-for="(p, index) in s.paths" :key="index">
          <path :d="p.fill" :fill="'url(#' + id + 'g' + j + ')'" />
          <path
            :d="p.line"
            :stroke="s.color"
            fill="none"
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-width="2"
            vector-effect="non-scaling-stroke"
          />
        </g>
      </g>
      <path
        v-if="focus"
        :d="'M' + x(focus) + ' 0 V174'"
        stroke="var(--warn)"
        stroke-width="2"
        vector-effect="non-scaling-stroke"
      />
      <path
        v-if="selected"
        :d="'M' + x(selected[0]) + ' 0 V174'"
        stroke="var(--muted)"
        stroke-dasharray="4 3"
        vector-effect="non-scaling-stroke"
      />
    </svg>
    <div class="axis">
      <span v-for="f in [0, 0.5, 1]" :key="f">{{ stamp(first + span * f) }}</span>
    </div>
    <div
      class="tip"
      v-if="selected && sel != null"
      :style="{ left: 'clamp(76px,' + x(selected[0]) / 10 + '%,100% - 76px)' }"
    >
      <small>{{ dateTime(selected[0], span > 86400) }}</small>
      <div v-for="s in series" :key="s.key" class="line">
        <span :style="{ color: s.color }">{{ s.name }}</span>{{ fmt(s.values[sel]) }}
      </div>
    </div>
  </div>
  <div v-else class="plot empty">
    {{ points.length < 2 ? t('等待采样…', 'Waiting for samples…') : t('没有可用测量值', 'No measurements') }}
  </div>
</template>
