<script setup>
import { computed } from 'vue'
import { store } from '../store'

const slots = computed(() => Object.values(store.plan.slotStatus || {}))
const failed = computed(() => slots.value.filter(x => x.issue).length)
const weekly = computed(() => store.plan.stats.filter(x => x.count !== x.target).length)
</script>

<template>
  <div class="row" style="gap: 6px; margin-bottom: 10px">
    <span class="tag" :class="failed ? 'tag-warn' : 'tag-ok'">时段合格 {{ slots.length - failed }}/{{ slots.length }}</span>
    <span class="tag" :class="weekly ? 'tag-warn' : 'tag-ok'">周次数达标 {{ store.plan.stats.length - weekly }}/{{ store.plan.stats.length }} 人</span>
  </div>
  <details v-if="store.plan.violations.length" class="alert alert-warn" style="margin-bottom: 10px; display: block" open>
    <summary style="cursor: pointer">待调整 {{ store.plan.violations.length }} 项（{{ failed }} 个时段不合格，{{ weekly }} 人次数不符）</summary>
    <div style="max-height: 11rem; overflow: auto">
      <div v-for="(v, i) in store.plan.violations" :key="i">{{ v.message }}</div>
    </div>
  </details>
</template>
