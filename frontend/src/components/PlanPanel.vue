<script setup>
import { computed, ref } from 'vue'
import RuleSummary from './RuleSummary.vue'
import { defaultPlanName, generatePlan, memberMap, persistPlan, recompute, saveSettings, store, toast, weeklyTarget, submitted } from '../store'

const day = ref(0) // 0..4 or 'all'
const generationError = ref('')
const openPairs = ref(false)
const picker = ref(null)
const savingName = ref(false)
const nameDraft = ref('')
const genning = ref(false)

const s = computed(() => store.settings)
const days = computed(() => s.value.days || [0, 1, 2, 3, 4])
const dayLabels = computed(() => s.value.dayLabels || [])
const slots = computed(() => (s.value.slots || []).filter((x) => x.enabled !== false))
const depts = computed(() => s.value.depts || [])
const plan = computed(() => store.plan)
const map = computed(() => memberMap())
const pairList = computed(() => s.value.pairs || [])
const filled = computed(() => Object.values(plan.value.assignments).reduce((n, a) => n + a.length, 0))
const missing = computed(() => store.members.filter(m => weeklyTarget(m) && !submitted(m)))

function keyOf(d, slotId, deptId) {
  return `${d}|${slotId}|${deptId}`
}

function people(d, slotId, deptId) {
  return plan.value?.assignments?.[keyOf(d, slotId, deptId)] || []
}

function isLocked(d, slotId, deptId) {
  return !!plan.value?.locked?.[keyOf(d, slotId, deptId)]
}

function slotStatus(d, slotId) {
  return plan.value.slotStatus?.[`${d}|${slotId}`] || { issue: '待复核' }
}

function toggleLock(d, slotId, deptId) {
  const k = keyOf(d, slotId, deptId)
  const p = plan.value
  if (!p) return
  if (p.locked[k]) delete p.locked[k]
  else p.locked[k] = people(d, slotId, deptId).map((x) => x.sid)
}

function removePerson(d, slotId, deptId, sid) {
  const k = keyOf(d, slotId, deptId)
  const arr = plan.value.assignments[k]
  const i = arr.findIndex((x) => x.sid === sid)
  if (i >= 0) arr.splice(i, 1)
  if (plan.value.locked[k]) {
    plan.value.locked[k] = plan.value.locked[k].filter((x) => x !== sid)
  }
  recompute()
}

function dayShort(d) {
  const p = plan.value
  if (!p) return 0
  let n = 0
  for (const v of p.violations || []) {
    if (v.type === 'slot' && v.key.split('|')[0] === String(d)) n++
  }
  return n
}

const candidates = computed(() => {
  if (!picker.value || !plan.value) return []
  const { d, slotId, deptId } = picker.value
  const tag = `${d}|${slotId}`
  const counts = {}
  for (const k of Object.keys(plan.value.assignments)) {
    for (const e of plan.value.assignments[k]) counts[e.sid] = (counts[e.sid] || 0) + 1
  }
  const takenElsewhere = new Set()
  for (const k of Object.keys(plan.value.assignments)) {
    const [kd, ks] = k.split('|')
    if (Number(kd) === Number(d) && ks === slotId && !k.endsWith('|' + deptId)) {
      for (const e of plan.value.assignments[k]) takenElsewhere.add(e.sid)
    }
  }
  const mine = new Set(people(d, slotId, deptId).map((x) => x.sid))
  return store.members
    .filter((m) => submitted(m) && m.dept === deptId && !mine.has(m.sid))
    .map((m) => {
      const busy = (m.busy || []).includes(tag)
      const used = counts[m.sid] || 0
      return { m, busy, used, other: takenElsewhere.has(m.sid), full: used >= weeklyTarget(m) }
    })
    .filter((x) => !x.busy && !x.other && !x.full)
    .sort((a, b) => a.used - b.used || String(a.m.name).localeCompare(String(b.m.name)))
})

function openPicker(d, slotId, deptId) {
  if (!plan.value) {
    toast('先生成一次排班', 'err')
    return
  }
  picker.value = { d, slotId, deptId }
}

function addPerson(m) {
  const { d, slotId, deptId } = picker.value
  const k = keyOf(d, slotId, deptId)
  plan.value.assignments[k] ??= []
  if (plan.value.assignments[k].some((x) => x.sid === m.sid)) return
  plan.value.assignments[k].push({ sid: m.sid, name: m.name, grade: m.grade })
  if (plan.value.locked[k]) plan.value.locked[k].push(m.sid)
  recompute()
  picker.value = null
}

async function doGenerate() {
  if (!store.members.length) {
    toast('名单是空的，先导入成员', 'err')
    return
  }
  genning.value = true
  generationError.value = ''
  try {
    await generatePlan()
    const n = plan.value.violations.length
    toast(n ? `已生成，${n} 处待调整` : '已生成，所有时段和周次数均达标')
  } catch (e) {
    generationError.value = e.message
    toast('未生成新方案，请查看排班提示', 'err')
  } finally {
    genning.value = false
  }
}

function askSave() {
  if (!plan.value) return
  nameDraft.value = plan.value.name || defaultPlanName()
  savingName.value = true
}

async function doSave() {
  try {
    await persistPlan(nameDraft.value.trim() || defaultPlanName())
    savingName.value = false
    toast('方案已保存')
  } catch (e) {
    toast(e.message, 'err')
  }
}

/* ---------------- 搭档偏好 ---------------- */
const pairForm = ref({ a: '', b: '', type: 'together' })
const pairErr = ref('')

async function addPair() {
  pairErr.value = ''
  const { a, b, type } = pairForm.value
  if (!a || !b) {
    pairErr.value = '请选择两位成员'
    return
  }
  if (a === b) {
    pairErr.value = '不能选同一个人'
    return
  }
  const list = [...(s.value.pairs || [])]
  if (list.some((p) => p.a === a && p.b === b && p.type === type)) {
    pairErr.value = '这条规则已存在'
    return
  }
  list.push({ a, b, type })
  await saveSettings({ pairs: list })
  pairForm.value.a = ''
  pairForm.value.b = ''
}

async function removePair(i) {
  const list = [...(s.value.pairs || [])]
  list.splice(i, 1)
  await saveSettings({ pairs: list })
}

function nameOf(sid) {
  return map.value[sid]?.name || sid
}

function fmtTime(slot) {
  if (!slot.start || !slot.end) return ''
  return `${slot.start}-${slot.end}`
}
</script>

<template>
  <div class="card">
    <div class="card-head">
      <div>
        <div class="card-title">排班调整</div>
        <div class="card-sub" v-if="plan">
          {{ plan.name || '未命名方案' }} · 已排 {{ filled }} 人次
        </div>
        <div class="card-sub" v-else>还没有排班结果，点下方“一键生成”</div>
      </div>
    </div>

    <div class="card-sub" style="margin-bottom: 10px">
      大三每周 1 次，大二、大一每周各 2 次。每个时段必须有人值班，四部门合计至少 1 名大二或大三。人数不限，单个部门可空。
    </div>
    <div v-if="missing.length" class="alert alert-warn">
      {{ missing.length }} 人未交课表：{{ missing.map(m => m.name).join('、') }}。请先补交，或在名单中设为“不排”。
    </div>
    <div v-if="generationError" role="alert" class="alert alert-err" style="white-space: pre-wrap">未生成新方案：{{ generationError }}</div>
    <RuleSummary v-if="plan" />
    <div v-if="plan" class="muted" style="font-size: 12px; margin-bottom: 8px">
      锁定后重新生成会保留该岗位。换班时，请先移除原班次再加人。
    </div>

    <!-- 搭档偏好 -->
    <div class="fold">
      <div class="fold-head" @click="openPairs = !openPairs">
        <span>搭档偏好</span>
        <span class="muted" style="font-size: 12px">{{ pairList.length }} 条 {{ openPairs ? '▴' : '▾' }}</span>
      </div>
      <div v-if="openPairs" class="fold-body">
        <div v-if="pairList.length" style="margin-bottom: 10px">
          <div v-for="(p, i) in pairList" :key="i" class="row" style="justify-content: space-between; padding: 5px 0">
            <span style="font-size: 13px">
              <span class="tag" :class="p.type === 'together' ? 'tag-ok' : 'tag-warn'">
                {{ p.type === 'together' ? '一起' : '分开' }}
              </span>
              {{ nameOf(p.a) }} · {{ nameOf(p.b) }}
            </span>
            <button class="btn btn-sm btn-ghost btn-danger" @click="removePair(i)">删除</button>
          </div>
        </div>
        <div v-if="pairErr" class="alert alert-err" style="margin-bottom: 8px">{{ pairErr }}</div>
        <div class="grid-2">
          <select v-model="pairForm.a">
            <option value="">成员 A</option>
            <option v-for="m in store.members" :key="m.sid" :value="m.sid">{{ m.name }}（{{ m.dept || '未分配' }}）</option>
          </select>
          <select v-model="pairForm.b">
            <option value="">成员 B</option>
            <option v-for="m in store.members" :key="m.sid" :value="m.sid">{{ m.name }}（{{ m.dept || '未分配' }}）</option>
          </select>
          <select v-model="pairForm.type">
            <option value="together">希望一起值班</option>
            <option value="apart">不要一起值班</option>
          </select>
          <button class="btn" @click="addPair">添加规则</button>
        </div>
        <div class="muted" style="font-size: 11.5px; margin-top: 8px">
          优先满足值班时段和周次数要求，再尽量安排搭档偏好。
        </div>
      </div>
    </div>

    <div v-if="!plan" class="empty" style="margin-top: 12px">
      还没有排班结果。<br />
      确认名单已导入（{{ store.members.length }} 人），然后点底部「一键生成排班」。
    </div>

    <template v-if="plan">
      <div class="hr"></div>

      <div class="seg" style="margin-bottom: 10px">
        <button :class="{ active: day === 'all' }" @click="day = 'all'">整周</button>
        <button v-for="(d, i) in days" :key="d" :class="{ active: day === i }" @click="day = i">
          {{ (dayLabels[i] || '').replace('星期', '周') }}
          <span class="cnt" v-if="dayShort(d)">{{ dayShort(d) }} 异常</span>
        </button>
      </div>

      <template v-for="(d, di) in days" :key="d">
        <div v-if="day === 'all' || day === di">
          <div v-if="day === 'all'" class="row" style="margin: 6px 0 8px; gap: 6px">
            <span class="dot"></span>
            <b style="font-size: 13.5px; color: var(--brown)">{{ dayLabels[di] }}</b>
            <span class="muted" style="font-size: 11.5px" v-if="dayShort(d)">{{ dayShort(d) }} 个时段不合格</span>
          </div>

          <div v-for="slot in slots" :key="slot.id" class="slot-card">
            <div class="slot-head">
              <b>{{ slot.label }}</b>
              <span class="t" v-if="fmtTime(slot)">{{ fmtTime(slot) }}</span>
              <span class="spacer"></span>
              <span class="tag tag-warn" v-if="slotStatus(d, slot.id).issue">{{ slotStatus(d, slot.id).issue }}</span>
              <span class="tag tag-ok" v-else>{{ slotStatus(d, slot.id).count }} 人 · 有大二或大三</span>
            </div>
            <div
              v-for="dp in depts"
              :key="dp.id"
              class="dept-row"
              :class="{ 'dept-off': !people(d, slot.id, dp.id).length }"
            >
              <div class="dept-name">
                {{ dp.name }}
              </div>
              <div class="dept-people">
                <span v-for="p in people(d, slot.id, dp.id)" :key="p.sid" class="person">
                  {{ p.name }}<span class="g">{{ p.grade }}</span>
                  <button class="x" @click="removePerson(d, slot.id, dp.id, p.sid)">×</button>
                </span>
                <button class="mini-add" @click="openPicker(d, slot.id, dp.id)">
                  ＋ 加人
                </button>
              </div>
              <button
                class="lockbtn"
                :class="{ on: isLocked(d, slot.id, dp.id) }"
                :title="isLocked(d, slot.id, dp.id) ? '已锁定：重新生成时保留' : '锁定这个岗位'"
                @click="toggleLock(d, slot.id, dp.id)"
              >
                🔒
              </button>
            </div>
          </div>
        </div>
      </template>
    </template>
  </div>

  <div class="sticky-bar">
    <button class="btn" @click="doGenerate" :disabled="genning">
      <span v-if="genning" class="spin dark"></span>{{ genning ? '排班中…' : plan ? '重新生成' : '一键生成' }}
    </button>
    <button class="btn btn-primary" @click="askSave" :disabled="!plan">保存方案</button>
  </div>

  <!-- 选人 -->
  <div v-if="picker" class="mask" @click.self="picker = null">
    <div class="modal">
      <div class="modal-head">
        <span>{{ dayLabels[picker.d] }} · {{ slots.find((x) => x.id === picker.slotId)?.label }} · {{ picker.deptId }}</span>
        <button class="btn btn-sm btn-ghost" @click="picker = null">关闭</button>
      </div>
      <div class="modal-body">
        <div v-if="!candidates.length" class="empty" style="padding: 24px 10px">
          这个时段没有符合条件的{{ picker.deptId }}成员<br />
          <span style="font-size: 12px">（可能都有课、都排满了，或已在别的部门）</span>
        </div>
        <div v-for="c in candidates" :key="c.m.sid" class="pick-row" @click="addPerson(c.m)">
          <div>
            <div style="font-size: 14px; font-weight: 600">
              {{ c.m.name }}
              <span class="tag" style="margin-left: 4px">{{ c.m.grade }} 级</span>
            </div>
            <div class="muted" style="font-size: 11.5px">
              {{ c.m.sid }} · 本周已排 {{ c.used }}/{{ weeklyTarget(c.m) }} 班
            </div>
          </div>
          <span class="tag tag-gold">加入</span>
        </div>
      </div>
    </div>
  </div>

  <!-- 保存 -->
  <div v-if="savingName" class="mask" @click.self="savingName = false">
    <div class="modal" style="max-width: 420px">
      <div class="modal-head"><span>保存方案</span></div>
      <div class="modal-body">
        <div class="field">
          <label>方案名称</label>
          <input v-model="nameDraft" type="text" placeholder="例如 12月第一周" />
        </div>
        <div class="muted" style="font-size: 12px; margin-top: 8px">
          保存后可在“统计与导出”里导出 Excel / 图片。
        </div>
      </div>
      <div class="modal-foot">
        <button class="btn" @click="savingName = false">取消</button>
        <button class="btn btn-primary" @click="doSave">保存</button>
      </div>
    </div>
  </div>
</template>
