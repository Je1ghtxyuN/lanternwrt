<script setup lang="ts">
import { computed } from 'vue'
import { data, t, dateTime, keyName, defaultDev, duration } from './state'
import { useHistory, eventName } from './history'
import Plot from './Plot.vue'
import type { EventRow } from './model'
const props = defineProps<{ event: EventRow }>()
const ts = props.event[0]
const period = computed(
  () => [900, 3600, 86400, 604800, 2592000].find((p) => Date.now() / 1000 - ts < p) ?? 2592000,
)
const keys = computed(() => [
  'probe:' + props.event[2],
  'rx:' + defaultDev.value,
  'tx:' + defaultDev.value,
  'cpu',
  ...(data.value?.wifi || []).slice(0, 8).map((w) => 'signal:' + w.id),
])
const { result, failure, loading } = useHistory(period, keys)
const points = computed(() =>
  result.value.points.filter(([time]) => Math.abs(time - ts) <= Math.max(result.value.step * 8, 180)),
)
</script>
<template>
  <div>
    <h3>{{ eventName(event[1]) }}</h3>
    <dl>
      <div>
        <dt>{{ t('时间', 'Time') }}</dt>
        <dd>{{ dateTime(ts, true) }}</dd>
      </div>
      <div>
        <dt>{{ t('对象', 'Target') }}</dt>
        <dd>{{ keyName(event[2]) }}</dd>
      </div>
      <div v-if="event[3] != null">
        <dt>{{ t('持续时间', 'Duration') }}</dt>
        <dd>{{ duration(event[3]) }}</dd>
      </div>
    </dl>
    <p class="error" v-if="failure">{{ failure }}</p>
    <template v-if="points.length">
      <template v-for="(k, i) in keys" :key="k">
        <template v-if="points.some((p) => p[1][k])"
          ><h3>{{ k }}</h3>
          <Plot
            :points="points"
            :focus="ts"
            :step="result.step"
            :peak="i === 0"
            :lines="[{ key: k, name: k.split(':')[0], color: i % 2 ? 'var(--aqua)' : 'var(--blue)' }]"
            :unit="i === 0 ? 'ms' : i === 3 ? '%' : i >= 4 ? 'dBm' : ''"
          />
        </template>
      </template>
    </template>
    <p class="empty" v-else>
      {{ loading ? t('正在加载', 'Loading') : t('此时段没有样本', 'No samples for this period') }}
    </p>
  </div>
</template>
