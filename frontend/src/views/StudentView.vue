<script setup>
import { computed, ref } from 'vue'
import { get, upload, post } from '../api'

const meta = ref({ days: [0, 1, 2, 3, 4], dayLabels: ['星期一', '星期二', '星期三', '星期四', '星期五'], slots: [] })
const step = ref('idle') // idle | parsing | preview | done
const error = ref('')
const result = ref(null)
const form = ref({ name: '', dept: '' })
const over = ref(false)
const fileInput = ref(null)
const submitting = ref(false)

get('/bootstrap')
  .then((d) => (meta.value = d))
  .catch(() => {})

const enabledSlots = computed(() => (meta.value.slots || []).filter((s) => s.enabled !== false))
const depts = computed(() => meta.value.depts || [])

function deptName(id) {
  const d = depts.value.find((x) => x.id === id)
  return d ? d.name : ''
}

const previewRows = computed(() => {
  if (!result.value?.preview) return []
  return result.value.preview.filter((r) => enabledSlots.value.some((s) => s.id === r.slot))
})

const totalCells = computed(() => enabledSlots.value.length * 5)
const busyCount = computed(() => {
  let n = 0
  for (const r of previewRows.value) for (const c of r.cells) if (c.busy) n += 1
  return n
})
const freeCount = computed(() => Math.max(totalCells.value - busyCount.value, 0))

function pick() {
  error.value = ''
  if (!form.value.dept) {
    error.value = '请先选择你所在的部门，再上传课表'
    return
  }
  fileInput.value?.click()
}

async function onFile(e) {
  const file = e.target.files?.[0]
  e.target.value = ''
  if (file) await handleFile(file)
}

async function onDrop(e) {
  over.value = false
  if (!form.value.dept) {
    error.value = '请先选择你所在的部门，再上传课表'
    return
  }
  const file = e.dataTransfer?.files?.[0]
  if (file) await handleFile(file)
}

async function handleFile(file) {
  error.value = ''
  if (!/\.(xls|xlsx|xlsm)$/i.test(file.name)) {
    error.value = '请上传教务系统导出的 .xls 或 .xlsx 课表文件'
    return
  }
  step.value = 'parsing'
  try {
    const data = await upload('/schedule/parse', file)
    if (!data.ok) {
      error.value = data.error || '解析失败，请确认是教务系统导出的个人课表'
      step.value = 'idle'
      return
    }
    result.value = data
    form.value.name = data.name || data.registered?.name || ''
    form.value.dept = data.registered?.dept || ''
    if (!data.sid) error.value = '没能从文件名识别学号，请把文件名改成“学生个人课表_学号.xls”后重试'
    step.value = 'preview'
  } catch (e) {
    error.value = e.message
    step.value = 'idle'
  }
}

async function submit() {
  error.value = ''
  const name = (form.value.name || '').trim()
  if (!form.value.dept) {
    error.value = '请选择你所在的部门'
    return
  }
  if (!name) {
    error.value = '请填写姓名'
    return
  }
  if (!result.value?.sid) {
    error.value = '缺少学号，请把文件名改成“学生个人课表_学号.xls”后重新上传'
    return
  }
  submitting.value = true
  try {
    await post('/schedule/submit', {
      sid: result.value.sid,
      name,
      dept: form.value.dept,
      grade: result.value.grade,
      className: result.value.className,
      major: result.value.major,
      college: result.value.college,
      semester: result.value.semester,
      busy: result.value.busy,
    })
    step.value = 'done'
  } catch (e) {
    error.value = e.message
  } finally {
    submitting.value = false
  }
}

function reset() {
  step.value = 'idle'
  result.value = null
  error.value = ''
}
</script>

<template>
  <main class="wrap wrap-narrow">
    <section class="card">
      <div class="card-head">
        <div>
          <div class="card-title">上传我的课表</div>
          <div class="card-sub">在教务系统导出个人课表后上传，系统据此安排空闲时段值班</div>
        </div>
      </div>

      <div v-if="error" class="alert alert-err" style="margin-bottom: 12px">⚠️ {{ error }}</div>

      <!-- 1. 上传 -->
      <template v-if="step === 'idle' || step === 'parsing'">
        <div class="field" style="margin-bottom: 12px">
          <label>我是哪个部门的？<span style="color: var(--danger)"> *</span></label>
          <div class="seg">
            <button
              v-for="d in depts"
              :key="d.id"
              :class="{ active: form.dept === d.id }"
              :disabled="step === 'parsing'"
              @click="form.dept = d.id"
            >
              {{ d.name }}
            </button>
          </div>
          <div class="muted" style="font-size: 11.5px; margin-top: 2px">排班按部门分开，选错会排到别的部门去</div>
        </div>

        <div
          class="drop"
          :class="{ over }"
          @click="pick"
          @dragover.prevent="over = true"
          @dragleave.prevent="over = false"
          @drop.prevent="onDrop"
        >
          <div class="drop-icon">📄</div>
          <div class="drop-main">
            <template v-if="step === 'parsing'"><span class="spin dark"></span> 正在解析课表…</template>
            <template v-else>点击选择课表文件，或拖到这里</template>
          </div>
          <div class="drop-hint">支持 .xls / .xlsx，文件名建议保留学号（如 学生个人课表_2024000000.xls）</div>
        </div>
        <input ref="fileInput" type="file" accept=".xls,.xlsx,.xlsm" hidden @change="onFile" />

        <div class="hr"></div>
        <div class="grid-2">
          <div>
            <div style="font-weight: 700; color: var(--brown); font-size: 13.5px; margin-bottom: 4px">怎么导出课表？</div>
            <div class="muted" style="font-size: 12.5px; line-height: 1.7">
              教务系统 → 我的课表 → 导出 / 打印 → 保存为 Excel（.xls）。<br />
              如果是 WPS 打开的，直接"另存为 Excel 97-2003"即可。
            </div>
          </div>
          <div>
            <div style="font-weight: 700; color: var(--brown); font-size: 13.5px; margin-bottom: 4px">为什么要传课表？</div>
            <div class="muted" style="font-size: 12.5px; line-height: 1.7">
              系统只会把有课的时间排除，其余时段才可能被排到班。<br />
              课表只用于排班，不会公开。
            </div>
          </div>
        </div>
      </template>

      <!-- 2. 预览确认 -->
      <template v-else-if="step === 'preview'">
        <div class="alert alert-ok" style="margin-bottom: 14px">
          ✅ 解析成功：{{ result.name || '未识别姓名' }} · {{ result.sid }} ·
          {{ result.grade ? result.grade + ' 级' : '年级未知' }}
          <span v-if="result.className"> · {{ result.className }}</span>
        </div>

        <div class="row" style="margin-bottom: 12px">
          <span class="tag" :class="freeCount >= 8 ? 'tag-ok' : 'tag-warn'">
            空闲 {{ freeCount }} / {{ totalCells }} 个时段
          </span>
          <span class="tag tag-gold" v-if="result.semester">{{ result.semester }}</span>
        </div>

        <div class="plan-scroll" style="padding: 12px">
          <div class="pv" style="min-width: 460px">
            <div></div>
            <div v-for="d in meta.dayLabels.slice(0, 5)" :key="d" class="pv-head">{{ d.replace('星期', '周') }}</div>
            <template v-for="row in previewRows" :key="row.slot">
              <div class="pv-slot">{{ row.label }}</div>
              <div
                v-for="c in row.cells.slice(0, 5)"
                :key="c.day"
                class="pv-cell"
                :class="{ busy: c.busy }"
                :title="c.text"
              >
                {{ c.busy ? '有课' : '空闲' }}
              </div>
            </template>
          </div>
        </div>
        <div class="muted" style="font-size: 12px; margin-top: 8px">
          红色为上课时段，绿色为空闲时段（可值班）。空白格如与实际情况不符，请以教务系统为准并联系管理员。
        </div>

        <div class="hr"></div>

        <div class="field" style="margin-bottom: 12px">
          <label>所属部门<span style="color: var(--danger)"> *</span></label>
          <div class="seg">
            <button
              v-for="d in depts"
              :key="d.id"
              :class="{ active: form.dept === d.id }"
              @click="form.dept = d.id"
            >
              {{ d.name }}
            </button>
          </div>
        </div>

        <div class="grid-2">
          <div class="field">
            <label>姓名</label>
            <input v-model="form.name" type="text" placeholder="请输入真实姓名" />
          </div>
          <div class="field">
            <label>学号</label>
            <input :value="result.sid" type="text" readonly style="background: #f8f4ea; color: var(--muted)" />
          </div>
        </div>

        <div v-if="result.warnings?.length" class="alert alert-warn" style="margin-top: 12px">
          <div>
            <div v-for="w in result.warnings" :key="w">· {{ w }}</div>
          </div>
        </div>

        <div class="row" style="margin-top: 16px">
          <button class="btn btn-primary" :disabled="submitting" @click="submit">
            <span v-if="submitting" class="spin"></span>{{ submitting ? '提交中…' : '确认提交' }}
          </button>
          <button class="btn" :disabled="submitting" @click="reset">重新上传</button>
        </div>
      </template>

      <!-- 3. 完成 -->
      <template v-else-if="step === 'done'">
        <div class="empty" style="padding: 26px 10px">
          <div style="font-size: 38px">🎉</div>
          <div style="font-size: 16px; font-weight: 700; color: var(--brown); margin-top: 6px">提交成功</div>
          <div style="margin-top: 6px">
            {{ result.name }}（{{ result.sid }}）的课表已记录。<br />
            部门：{{ deptName(form.dept) || '未选择' }} · 空闲 {{ freeCount }} 个时段。<br />
            具体班次由管理员排定后统一发布。
          </div>
          <div class="row" style="justify-content: center; margin-top: 16px">
            <button class="btn" @click="reset">再传一份</button>
          </div>
        </div>
      </template>
    </section>

    <section v-if="step === 'idle'" class="card museum-card" style="padding: 0">
      <img class="mc-img" src="/museum/cover.jpg" alt="中国教师博物馆" />
      <div class="mc-body">
        <div class="mc-name">中国教师博物馆</div>
        <div class="mc-en">CHINA TEACHERS MUSEUM</div>
        <div class="mc-tags">
          <span>民族文化记忆</span>
          <span>教育历史遗产</span>
          <span>教师精神家园</span>
        </div>
        <div class="mc-text">
          全国唯一教师文化主题、师德教育特色的博物馆，由曲阜师范大学首倡创建。社会各界公认"孔子家乡师范大学打造中国教师博物馆，文化象征意义独一无二，教育启示作用无可替代"。
        </div>
        <div class="mc-addr">中国曲阜市静轩路 57 号　曲阜师范大学</div>
      </div>
    </section>
  </main>
</template>
