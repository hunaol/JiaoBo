<script setup>
import { computed, ref } from 'vue'
import { post, upload } from '../api'
import { loadState, recompute, store, toast, weeklyTarget, submitted } from '../store'

const q = ref('')
const deptFilter = ref('')
const gradeFilter = ref('')
const uploading = ref(false)
const over = ref(false)
const fileInput = ref(null)
const err = ref('')
const mod = ref(null)
const modDept = ref('')
const saving = ref(false)
const showSearch = ref(false)
const limit = ref(30)

const depts = computed(() => store.settings.depts || [])
const grades = computed(() => [...new Set(store.members.map((m) => m.grade).filter(Boolean))].sort())

const counts = computed(() => {
  const c = {}
  for (const s of store.plan?.stats || []) c[s.sid] = s.count
  return c
})

const filtered = computed(() => {
  const kw = q.value.trim()
  return store.members.filter((m) => {
    if (deptFilter.value === '__none' && m.dept) return false
    if (deptFilter.value && deptFilter.value !== '__none' && (m.dept || '') !== deptFilter.value) return false
    if (gradeFilter.value && String(m.grade) !== gradeFilter.value) return false
    if (kw && !`${m.name}${m.sid}${m.className || ''}`.includes(kw)) return false
    return true
  })
})

const shown = computed(() => filtered.value.slice(0, limit.value))
const uploadedCount = computed(() => store.members.filter(submitted).length)

function patchMember(m, patch) {
  post('/admin/member', { sid: m.sid, ...patch })
    .then((d) => {
      Object.assign(m, d.member)
      recompute()
      toast('已保存')
    })
    .catch(async (e) => {
      toast(e.message, 'err')
      await loadState()
    })
}

function removeMember(m) {
  if (!window.confirm(`确认把 ${m.name}（${m.sid}）从名单里删除？`)) return
  post('/admin/member/delete', { sid: m.sid })
    .then(() => {
      store.members = store.members.filter((x) => x.sid !== m.sid)
      recompute()
      toast('已删除')
    })
    .catch((e) => toast(e.message, 'err'))
}

function pickFile() {
  fileInput.value?.click()
}

async function onFile(e) {
  const f = e.target.files?.[0]
  e.target.value = ''
  if (f) await handleFile(f)
}

async function onDrop(e) {
  over.value = false
  const f = e.dataTransfer?.files?.[0]
  if (f) await handleFile(f)
}

async function handleFile(file) {
  err.value = ''
  uploading.value = true
  try {
    const data = await upload('/schedule/parse', file)
    if (!data.ok) throw new Error(data.error || '解析失败')
    mod.value = data
    modDept.value = data.registered?.dept || depts.value[0]?.id || ''
  } catch (e) {
    err.value = e.message
    toast(e.message, 'err')
  } finally {
    uploading.value = false
  }
}

async function confirmUpload() {
  if (!mod.value?.sid) {
    err.value = '缺少学号，请把文件名改成“学生个人课表_学号.xls”'
    return
  }
  if (!mod.value.name) {
    err.value = '没识别到姓名，请检查课表表头'
    return
  }
  saving.value = true
  try {
    await post('/schedule/submit', {
      sid: mod.value.sid,
      name: mod.value.name,
      grade: mod.value.grade,
      className: mod.value.className,
      major: mod.value.major,
      college: mod.value.college,
      semester: mod.value.semester,
      busy: mod.value.busy,
    })
    if (modDept.value) await post('/admin/member', { sid: mod.value.sid, dept: modDept.value })
    mod.value = null
    await loadState()
    toast('已导入')
  } catch (e) {
    err.value = e.message
  } finally {
    saving.value = false
  }
}

async function makeMock() {
  if (store.members.length && !window.confirm('将用演示名单替换现有名单，继续？')) return
  try {
    await post('/admin/mock', { count: 96, replace: true })
    await loadState()
    toast('已生成 96 名演示成员')
  } catch (e) {
    toast(e.message, 'err')
  }
}

async function clearMembers() {
  if (!window.confirm('确认清空全部成员？此操作不可恢复。')) return
  try {
    await post('/admin/reset', { what: 'members' })
    await loadState()
    toast('已清空')
  } catch (e) {
    toast(e.message, 'err')
  }
}

const enabledSlotIds = computed(() =>
  (store.settings.slots || []).filter((s) => s.enabled !== false).map((s) => s.id),
)

function freeCount(m) {
  const total = enabledSlotIds.value.length * 5
  const busy = new Set((m.busy || []).filter((b) => enabledSlotIds.value.includes(b.split('|')[1])))
  return Math.max(total - busy.size, 0)
}

const previewRows = computed(() => {
  if (!mod.value?.preview) return []
  return mod.value.preview.filter((r) => enabledSlotIds.value.includes(r.slot))
})
</script>

<template>
  <div class="card">
    <div class="card-head">
      <div>
        <div class="card-title">导入与名单</div>
        <div class="card-sub">
          {{ store.members.length }} 名成员 · 已传课表 {{ uploadedCount }} 人 · {{ store.plans.length }} 套方案
        </div>
      </div>
    </div>

    <div class="drop" :class="{ over }" @click="pickFile" @dragover.prevent="over = true" @dragleave.prevent="over = false" @drop.prevent="onDrop">
      <div class="drop-icon">📥</div>
      <div class="drop-main">
        <template v-if="uploading"><span class="spin dark"></span> 正在解析课表…</template>
        <template v-else>上传课表（.xls / .xlsx）</template>
      </div>
      <div class="drop-hint">点这里选文件，解析后核对姓名与部门即可入库</div>
    </div>
    <input ref="fileInput" type="file" accept=".xls,.xlsx,.xlsm" hidden @change="onFile" />

    <div class="row" style="margin-top: 10px; justify-content: space-between">
      <button class="btn btn-sm" @click="showSearch = !showSearch">
        {{ showSearch ? '收起筛选' : '筛选 / 搜索' }}
      </button>
      <div class="row" style="gap: 6px">
        <button class="btn btn-sm" @click="makeMock">演示名单</button>
        <button class="btn btn-sm btn-danger" @click="clearMembers">清空</button>
      </div>
    </div>

    <div v-if="showSearch" class="fold" style="margin-top: 8px">
      <div class="fold-body">
        <div class="field" style="margin-bottom: 8px">
          <input v-model="q" type="text" placeholder="搜索姓名 / 学号 / 班级" />
        </div>
        <div class="grid-2">
          <select v-model="deptFilter">
            <option value="">全部部门</option>
            <option v-for="d in depts" :key="d.id" :value="d.id">{{ d.name }}</option>
            <option value="__none">未分配</option>
          </select>
          <select v-model="gradeFilter">
            <option value="">全部年级</option>
            <option v-for="g in grades" :key="g" :value="String(g)">{{ g }} 级</option>
          </select>
        </div>
      </div>
    </div>

    <div class="hr"></div>

    <div v-if="!store.members.length" class="empty">
      还没有成员。<br />上传同学课表，或点“演示名单”先看效果。
    </div>
    <template v-else>
      <div class="row" style="justify-content: space-between; margin-bottom: 2px">
        <span class="muted" style="font-size: 12px">共 {{ filtered.length }} 人</span>
        <span class="muted" style="font-size: 12px">点“保存”生效 · 改动即时保存</span>
      </div>
      <div v-for="m in shown" :key="m.sid" class="m-item">
        <div class="m-top">
          <div class="avatar">{{ (m.name || '?').slice(0, 1) }}</div>
          <div class="m-main">
            <div class="m-name">
              {{ m.name || '未命名' }}
              <span class="tag" v-if="m.grade">{{ m.grade }} 级</span>
              <span class="tag tag-gold" v-if="m.dept">{{ m.dept }}</span>
              <span class="tag tag-warn" v-if="!submitted(m)">未传课表</span>
              <span class="tag tag-warn" v-if="m.priority === 'must'">必排</span>
              <span class="tag" v-if="m.priority === 'skip'">不排</span>
            </div>
            <div class="m-sub">
              <span style="font-family: ui-monospace, monospace">{{ m.sid }}</span>
              <span>空闲 {{ freeCount(m) }} 段</span>
            </div>
          </div>
          <div class="m-count">
            {{ counts[m.sid] || 0 }}/{{ weeklyTarget(m) }}
            <span>已排/应排</span>
          </div>
        </div>
        <div class="m-actions">
          <select :value="m.dept || ''" @change="(e) => patchMember(m, { dept: e.target.value })">
            <option value="">未分配部门</option>
            <option v-for="d in depts" :key="d.id" :value="d.id">{{ d.name }}</option>
          </select>
          <select :value="m.priority || 'normal'" @change="(e) => patchMember(m, { priority: e.target.value })">
            <option value="normal">正常</option>
            <option value="must">必排</option>
            <option value="skip">不排</option>
          </select>
          <button class="btn btn-sm btn-ghost btn-danger" @click="removeMember(m)">删除</button>
        </div>
      </div>
      <button v-if="filtered.length > shown.length" class="btn btn-lg" style="margin-top: 12px" @click="limit += 40">
        加载更多（还有 {{ filtered.length - shown.length }} 人）
      </button>
    </template>
  </div>

  <!-- 代传核对 -->
  <div v-if="mod" class="mask" @click.self="mod = null">
    <div class="modal">
      <div class="modal-head">
        <span>核对课表</span>
        <button class="btn btn-sm btn-ghost" @click="mod = null">关闭</button>
      </div>
      <div class="modal-body">
        <div v-if="err" class="alert alert-err" style="margin-bottom: 10px">⚠️ {{ err }}</div>
        <div class="alert alert-ok" style="margin-bottom: 12px">
          {{ mod.name || '未识别姓名' }} · {{ mod.sid || '无学号' }}
          <span v-if="mod.grade"> · {{ mod.grade }} 级</span>
          <span v-if="mod.className"> · {{ mod.className }}</span>
        </div>
        <div class="plan-scroll" style="padding: 8px">
          <div class="pv" style="min-width: 320px">
            <div></div>
            <div v-for="d in (store.settings.dayLabels || []).slice(0, 5)" :key="d" class="pv-head">
              {{ d.replace('星期', '周') }}
            </div>
            <template v-for="row in previewRows" :key="row.slot">
              <div class="pv-slot">{{ row.label.replace('节', '') }}</div>
              <div v-for="c in row.cells.slice(0, 5)" :key="c.day" class="pv-cell" :class="{ busy: c.busy }">
                {{ c.busy ? '课' : '空' }}
              </div>
            </template>
          </div>
        </div>
        <div class="field" style="margin-top: 12px">
          <label>分配部门</label>
          <select v-model="modDept">
            <option value="">暂不分配</option>
            <option v-for="d in depts" :key="d.id" :value="d.id">{{ d.name }}</option>
          </select>
        </div>
        <div v-if="mod.warnings?.length" class="alert alert-warn" style="margin-top: 10px">
          <div>
            <div v-for="w in mod.warnings" :key="w">· {{ w }}</div>
          </div>
        </div>
      </div>
      <div class="modal-foot">
        <button class="btn" @click="mod = null">取消</button>
        <button class="btn btn-primary" :disabled="saving" @click="confirmUpload">
          <span v-if="saving" class="spin"></span>{{ saving ? '导入中…' : '确认导入' }}
        </button>
      </div>
    </div>
  </div>
</template>
