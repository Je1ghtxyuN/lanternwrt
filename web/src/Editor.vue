<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { ArrowRight, KeyRound, Trash2, Undo2 } from '@lucide/vue'
import { data, t, modify, busy, editable, errorText, str, back } from './state'
import type { Editor, Row } from './model'
const props = defineProps<{ editor: Editor }>()
const { resource: r, row, create } = props.editor
const values = reactive<Record<string, string>>({})
const error = ref(''),
  preview = ref(false),
  remove = ref(false)
const masked = ['key', 'password', 'username']
function cidr(ip: string) {
  if (!ip || ip.includes('/') || !row.netmask) return ip
  const mask = row.netmask
    .split('.')
    .map((s: string) => Number(s).toString(2).padStart(8, '0'))
    .join('')
  return /^1*0*$/.test(mask) ? ip + '/' + mask.replace(/0/g, '').length : ip
}
const defaults: Record<string, string> = {
  disabled: row.disabled === true || row.disabled === '1' ? '1' : '0',
  ignore: '0',
  enabled: '1',
  proto: 'tcp',
}
const initial = (k: string) => {
  if (masked.includes(k)) return ''
  if (['target', 'ipaddr'].includes(k)) return cidr(str(row[k]))
  if (k === 'disabled') return defaults.disabled
  return str(row[k] ?? defaults[k])
}
type Field = {
  key: string
  label: string
  items?: string[][]
  required?: boolean
  secret?: boolean
  hint?: string
}
const fields = computed<Field[]>(() => {
  const pick = (list: string[]) => list.map((i) => [i, i])
  const on = t('启用', 'Enabled'),
    off = t('停用', 'Disabled')
  const current = data.value!.configs
  const nets = pick(
    current.network?.filter((i) => i.type === 'interface' && i.device !== 'lo').map((i) => i.id) || [],
  )
  const zones = pick(current.firewall?.filter((i) => i.type === 'zone' && i.name).map((i) => i.name) || [])
  const name = { key: 'name', label: t('名称', 'Name') }
  const protocol = t('协议', 'Protocol')
  const gateway = { key: 'gateway', label: t('网关', 'Gateway') }
  const pass = t('新密码', 'New password')
  if (r === 'wifi') {
    const result: Field[] = [
      { key: 'ssid', label: 'SSID', required: true },
      {
        key: 'disabled',
        label: t('状态', 'Status'),
        items: [
          ['0', on],
          ['1', off],
        ],
      },
    ]
    if (['psk', 'psk2', 'psk-mixed', 'sae', 'sae-mixed'].includes(row.encryption?.split('+')[0]))
      result.splice(1, 0, {
        key: 'key',
        label: pass,
        secret: true,
        hint: t('留空则保持不变', 'Leave blank to keep'),
      })
    return result
  }
  if (r === 'reservation')
    return [name, { key: 'mac', label: 'MAC', required: true }, { key: 'ip', label: 'IPv4', required: true }]
  if (r === 'interface') {
    const list: Field[] = [
      {
        key: 'proto',
        label: protocol,
        items: [
          ['dhcp', 'DHCP'],
          ['dhcpv6', 'DHCPv6'],
          ['static', t('静态地址', 'Static')],
          ['pppoe', 'PPPoE'],
        ],
      },
      { key: 'device', label: t('网络设备', 'Device') },
      { key: 'dns', label: 'DNS', hint: '192.0.2.53 2001:db8::53' },
    ]
    const proto = values.proto ?? row.proto
    if (proto === 'static')
      list.push(
        { key: 'ipaddr', label: 'IPv4 / CIDR' },
        gateway,
        { key: 'ip6addr', label: 'IPv6 / CIDR' },
        { key: 'ip6gw', label: t('IPv6 网关', 'IPv6 gateway') },
      )
    if (proto === 'pppoe')
      list.push(
        { key: 'username', label: t('用户名', 'Username'), required: row.proto !== proto },
        { key: 'password', label: pass, secret: true, required: row.proto !== proto },
      )
    return list
  }
  if (r === 'route')
    return [
      { key: 'interface', label: t('接口', 'Interface'), items: nets, required: true },
      {
        key: 'target',
        label: t('目的网络', 'Destination') + ' · CIDR',
        required: true,
        hint: '192.0.2.0/24',
      },
      gateway,
      { key: 'metric', label: 'Metric' },
    ]
  if (r === 'forward')
    return [
      { ...name, required: true },
      { key: 'src', label: t('源区域', 'Source zone'), items: zones, required: true },
      { key: 'dest', label: t('目标区域', 'Destination zone'), items: zones, required: true },
      {
        key: 'proto',
        label: protocol,
        items: [
          ['tcp', 'TCP'],
          ['udp', 'UDP'],
          ['tcp udp', 'TCP + UDP'],
        ],
      },
      { key: 'src_dport', label: t('外部端口', 'External port'), required: true },
      { key: 'dest_ip', label: t('内部 IPv4', 'Internal IPv4'), required: true },
      { key: 'dest_port', label: t('内部端口', 'Internal port'), required: true },
      {
        key: 'enabled',
        label: t('状态', 'Status'),
        items: [
          ['1', on],
          ['0', off],
        ],
      },
    ]
  if (r === 'dhcp')
    return [
      { key: 'start', label: t('起始偏移', 'Start offset') },
      { key: 'limit', label: t('地址数量', 'Limit') },
      { key: 'leasetime', label: t('租期', 'Lease time'), hint: '12h' },
      {
        key: 'ignore',
        label: 'DHCP',
        items: [
          ['0', on],
          ['1', off],
        ],
      },
    ]
  return [{ key: 'server', label: t('上游 DNS', 'Upstream DNS'), hint: '192.0.2.53 2001:db8::53' }]
})
for (const f of fields.value) values[f.key] = initial(f.key)
const changes = computed(() =>
  fields.value.filter((f) => {
    const v = values[f.key]
    return v !== undefined && (create ? !!v : v !== initial(f.key))
  }),
)
function stage(deleting = false) {
  error.value = ''
  if (!deleting && r === 'wifi') {
    const len = (v: string) => new TextEncoder().encode(v).length
    if (!values.ssid || len(values.ssid) > 32) {
      error.value = t('SSID 需要 1–32 字节', 'SSID must be 1–32 bytes')
      return
    }
    if (values.key && (len(values.key) < 8 || len(values.key) > 63) && !/^[a-f0-9]{64}$/i.test(values.key)) {
      error.value = t('需要 8–63 字节的密码或 64 位十六进制密钥', 'Use 8–63 bytes or a 64-digit hex key')
      return
    }
  }
  remove.value = deleting
  preview.value = true
}
async function save() {
  error.value = ''
  const payload: Row = {
    id: create ? null : row.id,
    values: remove.value ? {} : Object.fromEntries(changes.value.map((f) => [f.key, values[f.key]])),
  }
  if (r !== 'wifi') Object.assign(payload, { resource: r, remove: remove.value })
  try {
    await modify('apply', payload, r === 'wifi')
  } catch (e) {
    error.value = errorText(e)
  }
}
function revise() {
  preview.value = false
  error.value = ''
}
</script>
<template>
  <form v-if="!preview" @submit.prevent="stage()">
    <label v-for="f in fields" :key="f.key"
      >{{ f.label }}
      <select v-if="f.items" :required="!!f.required" v-model="values[f.key]">
        <option v-if="!values[f.key]" value="">—</option>
        <option v-for="[id, label] in f.items" :value="id" :key="id">{{ label }}</option>
      </select>
      <input
        v-else
        v-model="values[f.key]"
        :name="f.key"
        :type="f.secret ? 'password' : 'text'"
        :required="!!f.required"
        :autocomplete="f.secret ? 'new-password' : 'off'"
        :placeholder="f.hint"
        spellcheck="false"
      />
    </label>
    <p class="error" role="alert" v-if="error">{{ error }}</p>
    <div class="form-actions">
      <button
        v-if="!create && ['reservation', 'route', 'forward'].includes(r)"
        type="button"
        class="danger"
        @click="stage(true)"
      >
        <Trash2 />{{ t('删除', 'Delete') }}
      </button>
      <button type="button" @click="back">{{ t('取消', 'Cancel') }}</button>
      <button class="primary" :disabled="!changes.length || !editable">
        {{ t('预览更改', 'Review changes') }}<ArrowRight />
      </button>
    </div>
  </form>
  <div v-else class="stack">
    <h3>{{ remove ? t('确认删除', 'Confirm removal') : t('变更预览', 'Review changes') }}</h3>
    <div v-if="remove" class="notice warning">{{ row.name || row.target || row.ip || row.id }}</div>
    <template v-else>
      <div v-for="f in changes" :key="f.key" class="diff">
        <small>{{ f.label }}</small>
        <span v-if="masked.includes(f.key)"><KeyRound /> ••••••••</span>
        <span v-else
          ><del v-if="!create">{{ initial(f.key) || '—' }}</del> → <b>{{ values[f.key] || '—' }}</b></span
        >
      </div>
    </template>
    <div class="notice warning">
      <Undo2 />{{
        data?.demo
          ? t('仅在此演示中模拟更改。', 'Simulates this change in the demo only.')
          : t(
              '连接可能中断。60 秒内未确认，路由器将自动回退。',
              'You may disconnect. The router reverts after 60 seconds without confirmation.',
            )
      }}
    </div>
    <p class="error" role="alert" v-if="error">{{ error }}</p>
    <div class="form-actions">
      <button :disabled="busy" @click="revise">
        {{ t('返回', 'Back') }}
      </button>
      <button class="primary" :disabled="!editable" @click="save">
        {{
          busy
            ? t('应用中…', 'Applying…')
            : data?.demo
              ? t('仅应用到演示', 'Apply to demo')
              : t('应用', 'Apply')
        }}
      </button>
    </div>
  </div>
</template>
