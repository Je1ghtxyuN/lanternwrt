<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref, watch, nextTick } from 'vue'
const props = defineProps<{ items: string[][]; current: string; section: string }>()
const bar = ref<HTMLDivElement>()
const marker = ref<HTMLElement>()
let watcher: ResizeObserver | undefined
function measure() {
  const parent = bar.value,
    line = marker.value
  const active = parent?.querySelector<HTMLElement>('[aria-current]')
  if (!parent || !active || !line) return
  const left = active.offsetLeft,
    width = active.offsetWidth
  line.style.width = width + 'px'
  line.style.transform = 'translate3d(' + left + 'px,0,0)'
  if (left < parent.scrollLeft || left + width > parent.scrollLeft + parent.clientWidth) {
    parent.scrollTo({
      left: left - (parent.clientWidth - width) / 2,
      behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'instant' : 'smooth',
    })
  }
}
function observe() {
  watcher?.disconnect()
  if (bar.value) {
    watcher?.observe(bar.value)
    bar.value.querySelectorAll('a').forEach((a) => watcher?.observe(a))
  }
  measure()
}
onMounted(() => {
  watcher = new ResizeObserver(measure)
  observe()
  requestAnimationFrame(() => marker.value?.classList.add('ready'))
})
onBeforeUnmount(() => watcher?.disconnect())
watch(
  () => props.current,
  () => nextTick(measure),
)
watch(
  () => JSON.stringify(props.items),
  () => nextTick(observe),
)
function move(e: KeyboardEvent) {
  const idx = props.items.findIndex(([key]) => key === props.current)
  let i = idx
  if (e.key === 'ArrowLeft') i--
  else if (e.key === 'ArrowRight') i++
  else if (e.key === 'Home') i = 0
  else if (e.key === 'End') i = props.items.length - 1
  else return
  e.preventDefault()
  const a = bar.value?.querySelectorAll('a')[(i + props.items.length) % props.items.length]
  a?.focus({ preventScroll: true })
  a?.click()
}
</script>
<template>
  <div class="tabs" ref="bar" @keydown="move">
    <a
      v-for="[id, label] in items"
      :key="id"
      :href="'#' + section + '/' + id"
      :aria-current="current === id ? 'page' : undefined"
      >{{ label }}</a
    >
    <i aria-hidden="true" ref="marker"></i>
  </div>
</template>
