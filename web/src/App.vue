<script setup lang="ts">
import { computed, defineAsyncComponent, watch } from 'vue'
import {
  LayoutDashboard,
  MonitorSmartphone,
  Activity,
  ChartNoAxesColumn,
  Network,
  Settings2,
  Sun,
  Moon,
  Languages,
  RotateCw,
  Check,
  Undo2,
  LoaderCircle,
  ShieldCheck,
  Eye,
  WifiOff,
} from '@lucide/vue'
import {
  page,
  theme,
  dark,
  lang,
  t,
  zh,
  auth,
  refresh,
  data,
  message,
  error,
  init,
  stale,
  panes,
  remaining,
  modify,
  busy,
  notify,
  errorText,
  request,
  dateTime,
} from './state'
import Overview from './Overview.vue'
const Devices = defineAsyncComponent(() => import('./Devices.vue'))
const NetworkView = defineAsyncComponent(() => import('./Network.vue'))
const Metrics = defineAsyncComponent(() => import('./Metrics.vue'))
const Settings = defineAsyncComponent(() => import('./Settings.vue'))
const Connect = defineAsyncComponent(() => import('./Connect.vue'))
const Drawer = defineAsyncComponent(() => import('./Drawer.vue'))
const nav = computed(() => [
  { id: 'overview', label: t('总览', 'Overview'), icon: LayoutDashboard, component: Overview },
  { id: 'devices', label: t('设备', 'Devices'), icon: MonitorSmartphone, component: Devices },
  { id: 'quality', label: t('网络质量', 'Quality'), icon: Activity, component: Metrics },
  { id: 'traffic', label: t('流量', 'Traffic'), icon: ChartNoAxesColumn, component: Metrics },
  { id: 'network', label: t('网络', 'Network'), icon: Network, component: NetworkView },
  { id: 'settings', label: t('设置', 'Settings'), icon: Settings2, component: Settings },
])
const current = computed(() => nav.value.find((r) => r.id === page.value) || nav.value[0])
watch(current, (n) => (document.title = n.label + ' · LanternWrt'), { immediate: true })
async function topology(e: Event) {
  await request('demo', { wired: (e.target as HTMLSelectElement).value === 'wired' })
  await init()
}
</script>
<template>
  <div v-if="data" class="app-shell">
    <aside>
      <a href="#overview" class="brand"><img src="./lantern.svg" alt="" /><span>LanternWrt</span></a>
      <nav>
        <a
          v-for="item in nav"
          :key="item.id"
          :title="item.label"
          :href="'#' + item.id"
          :aria-current="item.id === current.id ? 'page' : undefined"
        >
          <component :is="item.icon" /><span>{{ item.label }}</span>
        </a>
      </nav>
    </aside>
    <main>
      <header>
        <div class="identity">
          <span class="led" :class="{ green: !stale }"></span>
          <strong>{{ data.board.hostname || data.board.model || 'OpenWrt' }}</strong>
          <template v-if="data.demo"
            ><span class="badge">{{ t('演示', 'Demo') }}</span>
            <select
              class="bare"
              :aria-label="t('演示拓扑', 'Demo topology')"
              :disabled="!!remaining"
              :value="data.radios.length ? 'relay' : 'wired'"
              @change="topology"
            >
              <option value="relay">{{ t('无线中继', 'Wireless relay') }}</option>
              <option value="wired">{{ t('有线路由', 'Wired router') }}</option>
            </select>
          </template>
          <span v-else-if="!data.writes" class="badge"><Eye />{{ t('只读', 'Read only') }}</span>
        </div>
        <div class="tools">
          <span class="clock" :title="t('最近采样', 'Last sample')">{{ dateTime(data.sampledAt) }}</span>
          <button class="icon" :aria-label="t('刷新', 'Refresh')" @click="refresh(true)"><RotateCw /></button>
          <button class="icon" :aria-label="t('English', '简体中文')" @click="lang = zh ? 'en' : 'zh-CN'">
            <Languages />
          </button>
          <button
            class="icon"
            :aria-label="t('切换外观', 'Toggle theme')"
            @click="theme = dark ? 'light' : 'dark'"
          >
            <Sun v-if="dark" /><Moon v-else />
          </button>
        </div>
      </header>
      <div class="content">
        <div v-if="stale" class="notice warning" role="alert">
          <WifiOff />{{ error }} · {{ t('保留上次数据', 'Last known sample') }}
        </div>
        <div v-if="remaining" class="notice pending" role="status">
          <ShieldCheck /><strong>{{ t('自动回退', 'Auto rollback') }} · {{ remaining }} s</strong>
          <button
            v-for="action in ['rollback', 'confirm']"
            :key="action"
            :disabled="busy"
            :class="{ primary: action === 'confirm' }"
            @click="modify(action).catch((e) => notify(errorText(e)))"
          >
            <Undo2 v-if="action === 'rollback'" /><Check v-else />{{
              action === 'rollback' ? t('回退', 'Revert') : t('保留更改', 'Keep changes')
            }}
          </button>
        </div>
        <div class="heading">
          <h1>{{ current.label }}</h1>
          <div id="actions"></div>
        </div>
        <Transition name="fade" mode="out-in"
          ><component :is="current.component" :key="current.id"
        /></Transition>
      </div>
    </main>
    <Drawer v-if="panes.length" />
  </div>
  <Connect v-else-if="auth && !auth.connected" />
  <div v-else class="center">
    <img class="splash" src="./lantern.svg" alt="LanternWrt" />
    <p v-if="error">{{ error }}</p>
    <button v-if="error" @click="init()"><RotateCw />{{ t('重试', 'Retry') }}</button>
    <LoaderCircle v-else class="spin" />
  </div>
  <Transition name="fade"
    ><div class="toast" role="status" v-if="message">{{ message }}</div></Transition
  >
</template>
