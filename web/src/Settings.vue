<script setup lang="ts">
import { ref } from 'vue'
import {
  notify,
  errorText,
  refresh,
  lang,
  theme,
  t,
  data,
  refreshRate,
  request,
  auth,
  init,
  mode,
  remaining,
} from './state'
import { LogOut, ExternalLink } from '@lucide/vue'
const visible = ref(false),
  password = ref(''),
  saving = ref(false),
  error = ref('')
async function logout() {
  try {
    await request('logout', {})
    await init()
  } catch (e) {
    notify(errorText(e))
  }
}
async function permissions() {
  if (!data.value || saving.value) return
  saving.value = true
  try {
    const result = await request('permissions', { password: password.value, writes: !data.value.writes })
    await refresh(true)
    visible.value = false
    notify(result.writes ? t('已开启编辑', 'Editing enabled') : t('已切换至只读', 'Read only'))
  } catch (e) {
    error.value = errorText(e)
  } finally {
    saving.value = false
    password.value = ''
  }
}
function cancelPermissions() {
  visible.value = false
  password.value = ''
}
function showPermissions() {
  visible.value = true
  error.value = ''
}
</script>
<template>
  <div class="stack">
    <article class="pad">
      <h2>{{ t('偏好', 'Preferences') }}</h2>
      <dl>
        <div>
          <dt>{{ t('语言', 'Language') }}</dt>
          <dd>
            <select aria-label="Language" v-model="lang">
              <option value="en">English</option>
              <option value="zh-CN">简体中文</option>
            </select>
          </dd>
        </div>
        <div>
          <dt>{{ t('外观', 'Appearance') }}</dt>
          <dd>
            <select aria-label="Appearance" v-model="theme">
              <option value="system">{{ t('跟随系统', 'System') }}</option>
              <option value="light">{{ t('浅色', 'Light') }}</option>
              <option value="dark">{{ t('深色', 'Dark') }}</option>
            </select>
          </dd>
        </div>
        <div>
          <dt>{{ t('状态刷新', 'Refresh status') }}</dt>
          <dd>
            <select aria-label="Refresh" v-model.number="refreshRate">
              <option v-for="v in [2, 5, 10, 30]" :key="v" :value="v">{{ v }} s</option>
            </select>
          </dd>
        </div>
      </dl>
    </article>
    <article class="pad">
      <h2>{{ t('连接', 'Connection') }}</h2>
      <dl>
        <div>
          <dt>{{ t('部署', 'Deployment') }}</dt>
          <dd>
            {{
              mode === 'demo'
                ? t('演示', 'Demo')
                : mode === 'native'
                  ? t('路由器本机', 'On router')
                  : t('独立主机', 'Self-hosted')
            }}
          </dd>
        </div>
        <div>
          <dt>{{ t('设备', 'Device') }}</dt>
          <dd>{{ data?.board.model }}</dd>
        </div>
        <div>
          <dt>{{ t('固件', 'Firmware') }}</dt>
          <dd>{{ data?.board.release?.distribution }} {{ data?.board.release?.version }}</dd>
        </div>
        <div>
          <dt>{{ t('内核', 'Kernel') }}</dt>
          <dd>{{ data?.board.kernel }}</dd>
        </div>
        <div>
          <dt>{{ t('权限', 'Permissions') }}</dt>
          <dd>
            {{
              data?.demo
                ? t('模拟修改', 'Simulated changes')
                : data?.writes
                  ? t('管理', 'Manage')
                  : t('只读', 'Read only')
            }}
          </dd>
        </div>
        <div>
          <dt>{{ t('监测间隔', 'Monitoring interval') }}</dt>
          <dd>{{ data?.monitor?.period }} s</dd>
        </div>
        <div>
          <dt>{{ t('监测记录', 'History') }}</dt>
          <dd>
            {{
              data?.monitor?.persistent
                ? t('持久化 · 30 天', 'Persistent · 30 days')
                : t('内存 · 最近一小时', 'Memory · last hour')
            }}
          </dd>
        </div>
      </dl>
      <form v-if="visible" @submit.prevent="permissions">
        <label
          >{{ t('面板管理员密码', 'Dashboard password')
          }}<input type="password" v-model="password" autocomplete="current-password" required
        /></label>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <div class="form-actions">
          <button type="button" :disabled="saving" @click="cancelPermissions">
            {{ t('取消', 'Cancel') }}
          </button>
          <button class="primary" :disabled="saving || !!remaining">
            {{ data?.writes ? t('切换至只读', 'Switch to read only') : t('开启编辑', 'Enable editing') }}
          </button>
        </div>
      </form>
      <div class="line wrap" v-else>
        <button
          v-if="auth?.auth && mode === 'server' && !data?.stale"
          :disabled="!!remaining"
          @click="showPermissions"
        >
          {{ t('更改权限', 'Change permissions') }}
        </button>
        <a v-if="mode === 'native'" href="/cgi-bin/luci" rel="noreferrer" target="_blank"
          >LuCI <ExternalLink
        /></a>
        <button v-if="auth?.auth" :disabled="!!remaining" @click="logout">
          <LogOut />{{ t('退出登录', 'Sign out') }}
        </button>
      </div>
    </article>
  </div>
</template>
