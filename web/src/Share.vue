<script setup lang="ts">
import { ref, watch } from 'vue'
import { t } from './state'
import type { Row } from './model'
const props = defineProps<{ wifi: Row }>()
const pass = ref(''),
  qr = ref(''),
  error = ref(false)
const escape = (v: string) => v.replace(/[\\;,:"]/g, (match) => '\\' + match)
watch(pass, () => (qr.value = ''))
async function create() {
  const { wifi: w } = props,
    key = pass.value
  const type = w.encryption === 'none' ? 'nopass' : w.encryption === 'sae' ? 'SAE' : 'WPA'
  const raw =
    'WIFI:T:' +
    type +
    ';S:' +
    escape(w.ssid) +
    ';' +
    (type === 'nopass' ? '' : 'P:' + escape(key) + ';') +
    ';'
  try {
    const code = await (await import('qrcode')).toDataURL(raw, { width: 300, margin: 3 })
    if (pass.value === key) qr.value = code
  } catch {
    error.value = true
  }
}
</script>
<template>
  <form @submit.prevent="create">
    <h3>{{ wifi.ssid }}</h3>
    <label v-if="wifi.encryption !== 'none'"
      >{{ t('输入当前密码，仅本地生成', 'Enter current password · generated locally')
      }}<input autocomplete="off" type="password" required v-model="pass"
    /></label>
    <button class="primary">{{ t('生成二维码', 'Generate QR code') }}</button>
    <img class="qr" v-if="qr" :src="qr" alt="Wi-Fi QR" />
    <p class="error" v-if="error">{{ t('生成失败', 'Could not generate QR code') }}</p>
  </form>
</template>
