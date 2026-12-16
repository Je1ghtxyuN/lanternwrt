<script setup lang="ts">
import { computed, ref } from 'vue'
import { Check } from '@lucide/vue'
import { saveName, t, notify } from './state'
import type { Client } from './model'
import { useHistory } from './history'
import Plot from './Plot.vue'
const props = defineProps<{ client: Client }>()
const alias = ref(props.client.alias || '')
const fields = computed(() => ['rssi', 'phy-rx', 'phy-tx'].map((k) => k + ':' + props.client.mac))
const { result, failure } = useHistory(ref(900), fields)
const has = (key: string) => result.value.points.some((row) => row[1][key])
function save() {
  try {
    saveName(props.client.mac, alias.value)
    alias.value = alias.value.trim()
    notify(t('已保存到此浏览器', 'Saved in this browser'))
  } catch {
    notify(t('无法保存，请检查浏览器存储', 'Browser storage unavailable'))
  }
}
</script>
<template>
  <form @submit.prevent="save">
    <label
      >{{ t('设备别名 · 此浏览器', 'Device alias · this browser') }}
      <span class="line"
        ><input v-model="alias" maxlength="48" :placeholder="client.name || client.mac" />
        <button :disabled="alias.trim() === (client.alias || '')" :aria-label="t('保存别名', 'Save alias')">
          <Check /></button
      ></span>
    </label>
  </form>
  <p v-if="failure" class="error">{{ failure }}</p>
  <div v-if="has(fields[0]) || client.station" class="stack">
    <div class="line">
      <h3>RSSI</h3>
      <span class="badge">{{ t('15 分钟', '15 min') }}</span>
    </div>
    <Plot
      :points="result.points"
      :step="result.step"
      :lines="[{ key: fields[0], name: 'RSSI', color: 'var(--blue)' }]"
      unit="dBm"
    />
    <template v-if="has(fields[1]) || has(fields[2])">
      <div class="line">
        <h3>{{ t('链路速率', 'PHY rate') }}</h3>
        <span class="identity"
          ><span style="color: var(--blue)">● RX</span><span style="color: var(--aqua)">● TX</span></span
        >
      </div>
      <Plot
        :points="result.points"
        :step="result.step"
        :lines="[
          { key: fields[1], name: 'RX', color: 'var(--blue)' },
          { key: fields[2], name: 'TX', color: 'var(--aqua)' },
        ]"
      />
    </template>
  </div>
</template>
