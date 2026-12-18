import { reactive } from 'vue'
import { get, post } from './api'

export const store = reactive({
  ready: false,
  loading: false,
  members: [],
  settings: {},
  plans: [],
  summary: {},
  plan: null,
  busy: false,
  toast: null,
})

let toastTimer = null

export function toast(msg, kind = 'ok') {
  store.toast = { msg, kind }
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => (store.toast = null), 2600)
}

export const memberMap = () => Object.fromEntries(store.members.map((m) => [m.sid, m]))

export function emptyPlan() {
  const s = store.settings
  const assignments = {}
  for (const d of s.days || []) {
    for (const slot of (s.slots || []).filter((x) => x.enabled !== false)) {
      for (const dept of s.depts || []) assignments[`${d}|${slot.id}|${dept.id}`] = []
    }
  }
  return { id: '', name: '', assignments, locked: {}, stats: [], violations: [], score: null }
}

export const submitted = m => !!(m.uploaded || m.busy?.length)
const inGrade = (m, key, fallback) => (store.settings.gradeMix?.[key] || [fallback]).some(g => Number(g) === Number(m.grade))
export function weeklyTarget(m) {
  return m.priority === 'skip' ? 0 : inGrade(m, 'leadGrade', 24) ? 1 : 2
}

export function recompute() {
  const p = store.plan
  if (!p) return
  const s = store.settings
  const map = memberMap()
  const v = []
  const slots = {}
  p.locked ??= {}
  for (const [i, d] of (s.days || []).entries()) {
    for (const slot of (s.slots || []).filter(x => x.enabled !== false)) {
      const key = `${d}|${slot.id}`
      const label = `${s.dayLabels?.[i] || `周${i + 1}`} ${slot.label || slot.id}`
      const seen = new Set()
      let senior = false
      for (const dept of s.depts || []) {
        const cell = `${key}|${dept.id}`
        for (const e of p.assignments[cell] || []) {
          const m = map[e.sid]
          const issue = !m ? '已移出名单' : !weeklyTarget(m) ? '已设为不排' : !submitted(m) ? '未交课表'
            : m.dept !== dept.id ? '部门不符' : (m.busy || []).includes(key) ? '有课' : seen.has(e.sid) ? '重复值班' : ''
          if (issue) {
            v.push({ type: 'conflict', key: cell, message: `${label} ${dept.name}：${e.name}（${issue}）` })
            continue
          }
          seen.add(e.sid)
          if (inGrade(m, 'leadGrade', 24) || inGrade(m, 'grade2', 25)) senior = true
        }
      }
      const issue = !seen.size ? '无人值班' : !senior ? '缺大二或大三' : ''
      slots[key] = { key, label, issue, count: seen.size }
      if (issue) v.push({ type: 'slot', key, message: `${label}：${issue}` })
    }
  }
  p.slotStatus = slots
  const counts = {}
  for (const m of store.members) counts[m.sid] = 0
  for (const k of Object.keys(p.assignments)) {
    for (const e of p.assignments[k]) counts[e.sid] = (counts[e.sid] || 0) + 1
  }
  p.stats = store.members
    .map((m) => ({
      sid: m.sid,
      name: m.name,
      dept: m.dept,
      grade: m.grade,
      count: counts[m.sid] || 0,
      target: weeklyTarget(m),
    }))
    .sort((a, b) => b.count - a.count || String(a.dept).localeCompare(String(b.dept)))

  for (const m of p.stats) {
    if (m.count !== m.target) v.push({ type: 'weekly', sid: m.sid,
      message: `${m.name}（${m.grade}级，${m.dept || '未分部门'}）：已排 ${m.count} 次，应排 ${m.target} 次` })
  }
  p.violations = v
  p.score = null
}

export async function loadState() {
  store.loading = true
  try {
    const d = await get('/admin/state')
    store.members = d.members || []
    store.settings = d.settings || {}
    store.plans = d.plans || []
    store.summary = d.summary || {}
    store.ready = true
    if (!store.plan && store.plans.length) store.plan = JSON.parse(JSON.stringify(store.plans[0]))
    recompute()
    return d
  } finally {
    store.loading = false
  }
}

export async function saveSettings(patch) {
  const d = await post('/admin/settings', patch)
  store.settings = d.settings
}

export async function generatePlan(opts = {}) {
  const payload = { locked: store.plan?.locked || {}, ...opts }
  const res = await post('/admin/generate', payload)
  const p = emptyPlan()
  p.assignments = res.assignments
  p.locked = res.locked ?? payload.locked
  p.name = opts.name || defaultPlanName()
  store.plan = p
  recompute()
  p.score = res.score
  return res
}

export function defaultPlanName() {
  const d = new Date()
  const n = store.plans.length + 1
  return `${d.getMonth() + 1}月${d.getDate()}日 方案${n}`
}

export async function persistPlan(name) {
  const p = store.plan
  if (!p) throw new Error('还没有排班结果')
  const payload = {
    id: p.id || '',
    name: name || p.name || defaultPlanName(),
    assignments: p.assignments,
    locked: p.locked,
    stats: p.stats,
    violations: p.violations,
    score: p.score,
  }
  const d = await post('/admin/plans', payload)
  store.plan = JSON.parse(JSON.stringify(d.plan))
  recompute()
  const idx = store.plans.findIndex((x) => x.id === d.plan.id)
  if (idx >= 0) store.plans[idx] = d.plan
  else store.plans.unshift(d.plan)
  return d.plan
}

export async function deletePlan(id) {
  await post('/admin/plans/delete', { id })
  store.plans = store.plans.filter((p) => p.id !== id)
  if (store.plan?.id === id) store.plan = null
}
