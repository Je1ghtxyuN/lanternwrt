<script setup lang="ts">
import { computed, ref } from 'vue'
import { Check, Clock3, X, Minus } from '@lucide/vue'
import { dateTime, unit, t } from './state'
import { stats, sourceFor } from './history'
import type { Metric, History, Target } from './model'
const props = defineProps<{ history: History; targets: Target[]; current?: string }>()
const emit = defineEmits<{ select: [id: string] }>()
const pos = ref<number>()
const timestamps = computed(() => {
  const { points, step } = props.history
  if (!points.length) return []
  const last = points.at(-1)![0],
    first = points[0][0]
  return Array.from({ length: 1 + Math.round((last - first) / step) }, (_, i) => first + i * step)
})
const buckets = computed(() => new Map(props.history.points))
function color(v?: Metric) {
  return !v
    ? 'var(--line)'
    : v[4]
      ? 'var(--red)'
      : v[3] != null && v[3] >= 150
        ? 'var(--warn)'
        : 'var(--green)'
}
const checks = computed(() =>
  props.targets.map((target) => {
    const key = 'probe:' + target.id
    const cells = timestamps.value.map((ts) => buckets.value.get(ts)?.[key])
    const summary = stats(props.history.points, key)
    const runs: { x: number; width: number; fill: string }[] = []
    cells.forEach((value, x) => {
      const fill = color(value)
      const last = runs.at(-1)
      if (last && last.fill === fill) last.width++
      else runs.push({ x, width: 1, fill })
    })
    return { target, cells, runs, summary }
  }),
)
const selected = computed(() =>
  Math.max(0, Math.min(timestamps.value.length - 1, pos.value ?? timestamps.value.length - 1)),
)
function move(e: PointerEvent) {
  const box = (e.currentTarget as HTMLElement).getBoundingClientRect()
  pos.value = Math.floor(((e.clientX - box.left) * timestamps.value.length) / box.width)
}
function describe(m?: Metric) {
  if (!m) return '—'
  if (m[4]) return t('失败', 'Failed') + ' ' + m[4] + '/' + (m[1] + m[4])
  return unit(m[3], 'ms', 2)
}
</script>
<template>
  <article class="paths pad" v-if="timestamps.length && checks.length">
    <div class="line wrap">
      <h2>{{ t('路径对比', 'Path comparison') }}</h2>
      <div class="identity wrap categories">
        <span><Check style="color: var(--green)" />{{ t('成功', 'OK') }}</span>
        <span><Clock3 style="color: var(--warn)" />≥ 150 ms</span>
        <span><X style="color: var(--red)" />{{ t('失败', 'Failure') }}</span>
        <span><Minus />{{ t('无样本', 'No sample') }}</span>
      </div>
    </div>
    <div class="path-grid sub">
      <span>{{ t('来源 → 目标', 'Source → Target') }}</span>
      <span>{{ dateTime(timestamps[selected], true) }}</span>
      <span>{{ t('峰值', 'Peak') }}</span>
      <span>{{ t('失败率', 'Failure') }}</span>
    </div>
    <button
      class="path-grid check-path"
      v-for="c in checks"
      :key="c.target.id"
      :aria-pressed="current === c.target.id"
      @click="emit('select', c.target.id)"
      @keydown.left.prevent="pos = selected - 1"
      @keydown.right.prevent="pos = selected + 1"
    >
      <span
        ><b>{{ sourceFor(c.target) }} → {{ c.target.label }}</b
        ><small
          >{{ c.target.kind.toUpperCase() }} · {{ c.target.address
          }}{{ c.target.kind === 'tcp' ? ':' + c.target.port : '' }}</small
        ></span
      >
      <svg
        class="timeline"
        :viewBox="'0 0 ' + timestamps.length + ' 10'"
        preserveAspectRatio="none"
        @pointermove="move"
        @pointerdown="move"
        @pointerleave="pos = undefined"
      >
        <rect v-for="r in c.runs" :key="r.x" :x="r.x" y="0" :width="r.width" height="10" :fill="r.fill" />
        <path
          :d="'M' + (selected + 0.5) + ' 0v10'"
          stroke="var(--ink)"
          stroke-width="2"
          vector-effect="non-scaling-stroke"
        />
      </svg>
      <span>{{ describe(c.cells[selected]) }}</span>
      <span>{{ unit(c.summary.loss, '%', 2) }}</span>
    </button>
  </article>
</template>
