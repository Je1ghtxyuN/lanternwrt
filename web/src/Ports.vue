<script setup lang="ts">
import { ChevronRight } from '@lucide/vue'
import { computed } from 'vue'
import { ports, data, t, show, speed } from './state'
import { linked } from './model'
const links = computed(() =>
  ports.value.map((p) => ({ port: p, nets: linked(data.value!, p.name).map((n) => n.name) })),
)
</script>
<template>
  <article v-if="links.length" class="port-section">
    <div class="head">
      <h2>{{ t('物理网口', 'Ethernet ports') }}</h2>
      <span class="pill" :class="{ good: ports.some((p) => p.carrier) }"
        >{{ ports.filter((p) => p.carrier).length }} / {{ ports.length }} {{ t('已连接', 'linked') }}</span
      >
    </div>
    <div class="ports">
      <button
        class="port"
        v-for="{ port: p, nets } in links"
        :key="p.name"
        :class="{ live: p.carrier }"
        @click="show('port', p.name)"
      >
        <span class="line"
          ><b>{{ p.name.toUpperCase() }}</b
          ><ChevronRight
        /></span>
        <span class="line"
          ><svg class="socket" viewBox="0 0 58 46" aria-hidden="true">
            <rect width="58" height="46" rx="8" fill="currentColor" />
            <path d="M6 7H52V31H42V36H37V41H21V36H16V31H6Z" fill="#0e1735" opacity=".64" />
            <path
              d="M13 8v9m4.5-9v9M22 8v9m4.5-9v9M31 8v9m4.5-9v9M40 8v9m4.5-9v9"
              stroke="#ffe3ad"
              stroke-width="2.5"
            />
            <path d="M6 38h7m32 0h7" :stroke="p.carrier ? '#a1ffcc' : '#dce4ef'" stroke-width="3" />
          </svg>
          <strong>{{
            p.carrier === true
              ? p.speed
                ? speed(p.speed)
                : t('已连接', 'Linked')
              : p.carrier === false
                ? t('未连接', 'No link')
                : t('未知', 'Unknown')
          }}</strong></span
        >
        <span class="sub">{{ nets.join(' · ') || '—' }}</span>
      </button>
    </div>
  </article>
</template>
