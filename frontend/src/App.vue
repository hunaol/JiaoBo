<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import StudentView from './views/StudentView.vue'
import AdminView from './views/AdminView.vue'

const route = ref(location.hash.replace(/^#\/?/, '') || 'student')

function syncRoute() {
  const r = location.hash.replace(/^#\/?/, '') || 'student'
  route.value = r.startsWith('admin') ? 'admin' : 'student'
  window.scrollTo({ top: 0 })
}

onMounted(() => {
  window.addEventListener('hashchange', syncRoute)
  syncRoute()
})
onUnmounted(() => window.removeEventListener('hashchange', syncRoute))

function go(name) {
  location.hash = `#/${name}`
}

const isAdmin = computed(() => route.value === 'admin')
</script>

<template>
  <header class="banner">
    <div class="banner-inner">
      <img class="logo" src="/museum/logo.png" alt="中国教师博物馆" />
      <div class="banner-titles">
        <div class="banner-kicker">中国教师博物馆</div>
        <h1 class="banner-title">值班排班系统</h1>
        <div class="banner-meta">{{ isAdmin ? '管理员端 · 名单 / 排班 / 导出' : '上传课表，自动排班' }}</div>
      </div>
      <div class="banner-side">
        <button class="banner-link" @click="go(isAdmin ? 'student' : 'admin')">
          {{ isAdmin ? '学生入口' : '管理员入口' }}
        </button>
      </div>
    </div>
  </header>

  <StudentView v-if="!isAdmin" />
  <AdminView v-else />

  <footer class="site-foot">
    <img class="foot-mark" src="/museum/wordmark.jpg" alt="中国教师博物馆 China Teachers Museum" />
    <div class="foot-line">值班排班系统</div>
    <div class="foot-line">中国曲阜市静轩路 57 号　曲阜师范大学</div>
  </footer>
</template>
