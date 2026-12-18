<script setup>
import { computed, ref } from 'vue'
import { download, post } from '../api'
import { deletePlan, recompute, persistPlan, store, toast } from '../store'
import RuleSummary from './RuleSummary.vue'

const openPeople = ref(false)
const openPwd = ref(false)
const pwd = ref({ a: '', b: '' })
const pwdErr = ref('')
const exporting = ref('')

const plan = computed(() => store.plan)
const s = computed(() => store.settings)

const kpi = computed(() => {
  const p = plan.value
  if (!p) return null
  const filled = Object.values(p.assignments).reduce((n, a) => n + a.length, 0)
  const need = p.stats.reduce((n, x) => n + x.target, 0)
  const assigned = (p.stats || []).filter((x) => x.count > 0).length
  return { filled, need, assigned, total: store.members.length }
})

const deptStat = computed(() => {
  const p = plan.value
  const out = (s.value.depts || []).map((d) => ({ id: d.id, name: d.name, people: 0, shifts: 0 }))
  const idx = Object.fromEntries(out.map((o) => [o.id, o]))
  for (const m of store.members) if (idx[m.dept]) idx[m.dept].people += 1
  if (p) {
    for (const k of Object.keys(p.assignments)) {
      const dept = k.split('|')[2]
      if (idx[dept]) idx[dept].shifts += p.assignments[k].length
    }
  }
  return out
})

const people = computed(() => (plan.value?.stats || []).slice().sort((a, b) => b.count - a.count))
const maxCount = computed(() => Math.max(1, ...people.value.map((p) => p.count)))

async function ensureSaved() {
  if (plan.value?.id) return plan.value.id
  const p = await persistPlan(plan.value?.name || `方案${store.plans.length + 1}`)
  toast('已自动保存方案')
  return p.id
}

async function doExport(kind) {
  if (!plan.value) {
    toast('还没有排班结果', 'err')
    return
  }
  exporting.value = kind
  try {
    const id = await ensureSaved()
    const name = (plan.value?.name || '值班表').replace(/[\\/:*?"<>|\s]/g, '')
    if (kind === 'xlsx') await download(`/admin/plan/${id}/xlsx`, `值班表_${name}.xlsx`)
    else if (kind === 'png') await download(`/admin/plan/${id}/png`, `值班表_${name}.png`)
    else await download('/admin/export/json', `排班备份_${Date.now()}.json`)
    toast('已开始下载')
  } catch (e) {
    toast(e.message, 'err')
  } finally {
    exporting.value = ''
  }
}

async function loadPlan(p) {
  store.plan = JSON.parse(JSON.stringify(p))
  recompute()
  toast(`已载入「${p.name}」`)
}

async function removePlan(p) {
  if (!window.confirm(`删除方案「${p.name}」？`)) return
  try {
    await deletePlan(p.id)
    toast('已删除')
  } catch (e) {
    toast(e.message, 'err')
  }
}

async function changePwd() {
  pwdErr.value = ''
  if ((pwd.value.a || '').length < 6) {
    pwdErr.value = '新密码至少 6 位'
    return
  }
  if (pwd.value.a !== pwd.value.b) {
    pwdErr.value = '两次输入的密码不一致'
    return
  }
  try {
    await post('/admin/password', { password: pwd.value.a })
    pwd.value = { a: '', b: '' }
    openPwd.value = false
    toast('密码已修改')
  } catch (e) {
    pwdErr.value = e.message
  }
}

function fmtDate(t) {
  return (t || '').slice(5, 16)
}
</script>

<template>
  <div class="card">
    <div class="card-head">
      <div>
        <div class="card-title">统计与导出</div>
        <div class="card-sub">{{ plan ? (plan.name || '当前方案') : '暂无方案' }}</div>
      </div>
    </div>

    <template v-if="!plan">
      <div class="empty">
        还没有排班结果。<br />去「排班调整」点“一键生成”，再回来导出。
      </div>
    </template>

    <template v-else>
      <RuleSummary />
      <div class="kpi" style="grid-template-columns: repeat(2, 1fr)">
        <div class="kpi-item">
          <div class="kpi-num">{{ kpi.filled }}<span style="font-size: 13px; color: var(--muted)" v-if="kpi.need">/{{ kpi.need }}</span></div>
          <div class="kpi-label">已排 / 应排人次</div>
        </div>
        <div class="kpi-item">
          <div class="kpi-num">{{ kpi.assigned }}<span style="font-size: 13px; color: var(--muted)">/{{ kpi.total }}</span></div>
          <div class="kpi-label">本周有班的人</div>
        </div>
      </div>

      <div class="hr"></div>

      <div style="font-weight: 700; color: var(--brown); font-size: 14px; margin-bottom: 8px">导出</div>
      <div class="row" style="gap: 8px">
        <button class="btn btn-primary" style="flex: 1" :disabled="!!exporting" @click="doExport('png')">
          <span v-if="exporting === 'png'" class="spin"></span>导出图片
        </button>
        <button class="btn" style="flex: 1" :disabled="!!exporting" @click="doExport('xlsx')">
          <span v-if="exporting === 'xlsx'" class="spin dark"></span>Excel
        </button>
      </div>
      <button class="btn btn-lg" style="margin-top: 8px" :disabled="!!exporting" @click="doExport('json')">
        备份数据（JSON）
      </button>
      <div class="muted" style="font-size: 11.5px; margin-top: 8px">
        图片适合直接发群；Excel 适合打印存档；JSON 用于备份和换设备迁移。
      </div>

      <div class="hr"></div>

      <div style="font-weight: 700; color: var(--brown); font-size: 14px; margin-bottom: 8px">
        部门分布
      </div>
      <div v-for="d in deptStat" :key="d.id" class="row" style="justify-content: space-between; padding: 5px 0; font-size: 13px">
        <span>{{ d.name }}</span>
        <span class="muted">{{ d.people }} 人 · {{ d.shifts }} 班次</span>
      </div>

      <div class="hr"></div>

      <div class="fold-head" style="padding-left: 0; background: transparent" @click="openPeople = !openPeople">
        <span>每周班次（已排 / 应排）</span>
        <span class="muted" style="font-size: 12px">{{ openPeople ? '▴' : '▾' }}</span>
      </div>
      <div v-if="openPeople">
        <div v-for="p in people" :key="p.sid" class="bar-row">
          <span style="overflow: hidden; text-overflow: ellipsis; white-space: nowrap">
            {{ p.name }}<span class="muted" style="font-size: 11px"> {{ p.grade }}</span>
          </span>
          <span class="bar-track">
            <span class="bar-fill" style="display:block" :style="{ width: (p.count / maxCount) * 100 + '%' }"></span>
          </span>
          <span style="text-align: right" :style="{ color: p.count !== p.target ? 'var(--danger)' : '' }">{{ p.count }}/{{ p.target }}</span>
        </div>
      </div>
    </template>
  </div>

  <div class="card" v-if="store.plans.length">
    <div class="card-head">
      <div class="card-title">历史方案</div>
      <span class="muted" style="font-size: 12px">{{ store.plans.length }} 套</span>
    </div>
    <div v-for="p in store.plans" :key="p.id" class="pc" :class="{ active: plan && plan.id === p.id }">
      <div class="pc-name">
        {{ p.name }}
        <span class="tag tag-gold" v-if="plan && plan.id === p.id">当前</span>
      </div>
      <div class="pc-meta">{{ fmtDate(p.createdAt) }} · {{ Object.keys(p.assignments || {}).length }} 个岗位</div>
      <div class="pc-actions">
        <button class="btn btn-sm" @click="loadPlan(p)">载入</button>
        <button class="btn btn-sm" @click="download(`/admin/plan/${p.id}/png`, `值班表_${p.name}.png`).catch((e) => toast(e.message, 'err'))">
          图片
        </button>
        <button class="btn btn-sm btn-ghost btn-danger" @click="removePlan(p)">删除</button>
      </div>
    </div>
  </div>

  <div class="card">
    <div class="fold-head" style="padding-left: 0; background: transparent" @click="openPwd = !openPwd">
      <span>管理员密码</span>
      <span class="muted" style="font-size: 12px">{{ openPwd ? '▴' : '▾' }}</span>
    </div>
    <div v-if="openPwd" style="margin-top: 8px">
      <div v-if="pwdErr" class="alert alert-err" style="margin-bottom: 8px">{{ pwdErr }}</div>
      <div class="grid-2">
        <div class="field">
          <label>新密码</label>
          <input v-model="pwd.a" type="password" placeholder="至少 6 位" />
        </div>
        <div class="field">
          <label>确认新密码</label>
          <input v-model="pwd.b" type="password" placeholder="再输一次" />
        </div>
      </div>
      <button class="btn btn-primary" style="margin-top: 10px" @click="changePwd">保存密码</button>
    </div>
  </div>
</template>
