import { computed, onScopeDispose, ref, shallowRef, watch, type Ref } from 'vue'
import { history } from './api'
import { data, errorText, t } from './state'
import type { History, Metric, Point, Target } from './model'

export function useHistory(seconds: Ref<number>, keys: Ref<string[]>) {
  const result = shallowRef<History>({ step: 5, points: [], events: [], persistent: false })
  const loading = ref(true),
    failure = ref('')
  let gen = 0
  let timer = 0
  async function load() {
    const id = ++gen
    clearTimeout(timer)
    if (!keys.value.length) {
      loading.value = false
      return
    }
    try {
      const h = await history(seconds.value, keys.value)
      if (id === gen) {
        result.value = h
        failure.value = ''
      }
    } catch (e) {
      if (id === gen) failure.value = errorText(e)
    } finally {
      if (id === gen) {
        loading.value = false
        timer = window.setTimeout(
          () => (document.hidden ? resume() : load()),
          Math.max(5000, Math.min(seconds.value * 5, 60000)),
        )
      }
    }
  }
  function resume() {
    if (document.hidden) return
    void load()
  }
  document.addEventListener('visibilitychange', resume)
  watch(
    () => JSON.stringify([keys.value, seconds.value]),
    () => {
      result.value = { step: 5, points: [], events: [], persistent: false }
      loading.value = true
      void load()
    },
    { immediate: true },
  )
  onScopeDispose(() => {
    gen++
    clearTimeout(timer)
    document.removeEventListener('visibilitychange', resume)
  })
  return { result, loading, failure, load }
}
export const mean = (m?: Metric) => (m?.[1] ? m[0] / m[1] : null)
export function stats(points: Point[], key: string) {
  let total = 0,
    n = 0,
    lost = 0,
    max: number | null = null,
    previous: number | null = null,
    jitter = 0,
    diffs = 0
  const a: number[] = []
  for (const [, bucket] of points) {
    const m = bucket[key]
    if (m) {
      total += m[0]
      n += m[1]
      lost += m[4]
      if (m[3] != null) max = Math.max(max ?? m[3], m[3])
    }
    const v = mean(m)
    if (v !== null) {
      a.push(v)
      if (previous !== null) {
        jitter += Math.abs(v - previous)
        diffs++
      }
    }
    previous = v
  }
  a.sort((a, b) => a - b)
  return {
    n,
    avg: n ? total / n : null,
    sum: n ? total : null,
    max,
    lost,
    loss: n + lost ? (100 * lost) / (n + lost) : null,
    jitter: diffs ? jitter / diffs : null,
    percentile: (p: number) => a[Math.ceil(a.length * p) - 1] ?? null,
    raw: a.length === n,
  }
}
export function eventName(kind: string): string {
  const names: Record<string, string> = {
    link: t('接口断开', 'Interface down'),
    collector: t('采集连接中断', 'Collector unreachable'),
    timeout: t('连续探测失败', 'Repeated check failures'),
    latency: t('延迟升高', 'High latency'),
    signal: t('信号较弱', 'Low signal'),
  }
  if (kind.startsWith('recovered:')) return t('已恢复', 'Recovered') + ' · ' + eventName(kind.slice(10))
  return names[kind] || kind
}
export const preferredTarget = computed(() => {
  const mon = data.value?.monitor
  const available = mon?.targets.filter((t) => !t.disabled && !mon.results[t.id]?.unsupported) || []
  return (
    available.find((t) => t.kind === 'icmp' && t.id !== 'router-lan') ||
    available[0] ||
    mon?.targets.find((t) => !t.disabled)
  )
})
export const sourceName = computed(() =>
  data.value?.monitor?.source === 'router' ? t('路由器', 'Router') : t('部署主机', 'Server'),
)

export function sourceFor(target?: Target) {
  return target?.source === 'router' ? t('路由器', 'Router') : sourceName.value
}
