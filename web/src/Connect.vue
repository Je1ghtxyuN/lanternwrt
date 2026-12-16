<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowRight, LoaderCircle, Languages } from '@lucide/vue'
import { auth, t, lang, zh, request, init, errorText, mode } from './state'
import type { Row } from './model'
const pass = ref(''),
  confirmPass = ref(''),
  host = ref(''),
  port = ref(22)
const candidate = ref<Row>(),
  verified = ref(false),
  writes = ref(false),
  restricted = ref(false)
const authorization = computed(
  () =>
    (restricted.value
      ? 'command="/bin/sh /etc/dropbear/lanternwrt-gateway",no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty '
      : '') + candidate.value?.publicKey,
)
const loading = ref(false),
  error = ref('')
const step = computed(() =>
  auth.value?.enroll ? 'enroll' : !auth.value?.loggedIn ? 'login' : candidate.value ? 'connect' : 'discover',
)
const label = computed(
  () =>
    ({
      enroll: t('创建管理员', 'Create administrator'),
      login: t('登录', 'Sign in'),
      discover: t('连接路由器', 'Connect router'),
      connect: t('验证并连接', 'Verify & connect'),
    })[step.value],
)
async function submit() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    if (step.value === 'enroll' || step.value === 'login') {
      if (step.value === 'enroll' && pass.value !== confirmPass.value) {
        error.value = t('两次输入的密码不一致', 'Passwords do not match')
        return
      }
      await request(step.value, { password: pass.value })
      pass.value = ''
      confirmPass.value = ''
      await init()
    } else if (step.value === 'discover') {
      candidate.value = await request('discover', { host: host.value, port: port.value })
    } else if (verified.value) {
      await request('connect', {
        host: host.value,
        port: port.value,
        fingerprint: candidate.value?.fingerprint,
        writes: writes.value,
        restricted: restricted.value,
      })
      await init()
    }
  } catch (e) {
    error.value = errorText(e)
  } finally {
    loading.value = false
  }
}
function changeAddress() {
  candidate.value = undefined
  verified.value = false
}
</script>
<template>
  <div class="center">
    <article class="auth pad">
      <div class="line">
        <span class="brand"><img src="./lantern.svg" alt="" />LanternWrt</span>
        <button class="icon" @click="lang = zh ? 'en' : 'zh-CN'" aria-label="Language"><Languages /></button>
      </div>
      <h1>{{ label }}</h1>
      <form @submit.prevent="submit">
        <template v-if="step === 'login' || step === 'enroll'">
          <label
            >{{
              mode === 'native'
                ? t('路由器 root 密码', 'Router root password')
                : t('面板管理员密码', 'Dashboard password')
            }}
            <input
              type="password"
              :autocomplete="step === 'login' ? 'current-password' : 'new-password'"
              :minlength="step === 'enroll' ? 12 : 1"
              v-model="pass"
              required
              :placeholder="step === 'enroll' ? t('至少 12 个字符', '12 characters minimum') : ''"
            />
          </label>
          <label v-if="step === 'enroll'"
            >{{ t('确认密码', 'Confirm password')
            }}<input type="password" autocomplete="new-password" v-model="confirmPass" required
          /></label>
        </template>
        <template v-else-if="step === 'discover'">
          <label
            >{{ t('路由器地址', 'Router address')
            }}<input v-model.trim="host" placeholder="192.168.1.1" required
          /></label>
          <label
            >{{ t('SSH 端口', 'SSH port')
            }}<input type="number" min="1" max="65535" v-model.number="port" required
          /></label>
        </template>
        <template v-else-if="candidate">
          <label
            >{{ host }} · {{ candidate.kind }}<code>{{ candidate.fingerprint }}</code></label
          >
          <label class="checkbox"
            ><input type="checkbox" required v-model="verified" />{{
              t('已通过可信渠道核对主机指纹', 'I verified the host fingerprint independently')
            }}</label
          >
          <div class="notice warning">
            {{
              t(
                '直接授权给 root 会授予完整 SSH 权限。受限模式需预装 LanternWrt 网关。',
                'A plain root key grants full SSH access. Restricted mode requires the LanternWrt gateway.',
              )
            }}
          </div>
          <label class="checkbox"
            ><input type="checkbox" v-model="restricted" />{{
              t('使用已安装的受限 RPC 网关', 'Use installed restricted RPC gateway')
            }}</label
          >
          <label
            >{{ t('将此行添加到路由器的 SSH 授权密钥', 'Add this line to the router’s SSH authorized keys')
            }}<textarea
              readonly
              rows="4"
              :value="authorization"
              @focus="($event.target as HTMLTextAreaElement).select()"
            ></textarea>
          </label>
          <label class="checkbox"
            ><input type="checkbox" v-model="writes" />{{
              t('允许修改网络配置', 'Enable configuration changes')
            }}</label
          >
          <button type="button" @click="changeAddress">
            {{ t('更换地址', 'Change address') }}
          </button>
        </template>
        <p class="error" v-if="error" role="alert">{{ error }}</p>
        <button class="primary" :disabled="loading">
          {{ label }}<LoaderCircle v-if="loading" class="spin" /><ArrowRight v-else />
        </button>
      </form>
    </article>
  </div>
</template>
