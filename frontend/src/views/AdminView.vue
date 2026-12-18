<script setup>
import { computed, onMounted, ref } from 'vue'
import { auth, post } from '../api'
import { loadState, store, toast } from '../store'
import MemberPanel from '../components/MemberPanel.vue'
import PlanPanel from '../components/PlanPanel.vue'
import StatsPanel from '../components/StatsPanel.vue'

const logged = ref(!!auth.token)
const password = ref('')
const err = ref('')
const busy = ref(false)
const tab = ref('members')

const tabs = computed(() => [
  { id: 'members', label: '导入与名单', badge: store.members.length || '' },
  { id: 'plan', label: '排班调整', badge: store.plan ? '有' : '' },
  { id: 'stats', label: '统计与导出', badge: store.plans.length || '' },
])

onMounted(async () => {
  if (!logged.value) return
  try {
    await loadState()
  } catch (e) {
    if (e.status === 401) {
      auth.clear()
      logged.value = false
    } else {
      err.value = e.message
    }
  }
})

async function login() {
  err.value = ''
  if (!password.value) {
    err.value = '请输入管理员密码'
    return
  }
  busy.value = true
  try {
    const d = await post('/admin/login', { password: password.value })
    auth.token = d.token
    logged.value = true
    password.value = ''
    await loadState()
  } catch (e) {
    err.value = e.message
  } finally {
    busy.value = false
  }
}

function logout() {
  auth.clear()
  logged.value = false
  store.ready = false
  store.plan = null
}

async function refresh() {
  try {
    await loadState()
    toast('已刷新')
  } catch (e) {
    toast(e.message, 'err')
  }
}
</script>

<template>
  <div class="tabs" v-if="logged">
    <div class="tabs-inner">
      <button v-for="t in tabs" :key="t.id" class="tab" :class="{ active: tab === t.id }" @click="tab = t.id">
        {{ t.label }}
        <span v-if="t.badge" class="tag" style="margin-left: 6px; padding: 0 6px; font-size: 10.5px">{{ t.badge }}</span>
      </button>
      <span class="spacer"></span>
      <button class="tab" style="color: var(--muted)" @click="refresh">刷新</button>
      <button class="tab" style="color: var(--muted)" @click="logout">退出</button>
    </div>
  </div>

  <main class="wrap">
    <!-- 登录 -->
    <section v-if="!logged" class="card" style="max-width: 420px; margin: 40px auto 0">
      <div class="card-title">管理员登录</div>
      <div class="card-sub" style="margin-bottom: 16px">首次使用请用初始密码登录，登录后可在导出页修改</div>
      <div v-if="err" class="alert alert-err" style="margin-bottom: 12px">⚠️ {{ err }}</div>
      <form @submit.prevent="login">
        <div class="field">
          <label>密码</label>
          <input v-model="password" type="password" placeholder="请输入管理员密码" autocomplete="current-password" />
        </div>
        <button class="btn btn-primary btn-lg" style="margin-top: 16px" :disabled="busy" type="submit">
          <span v-if="busy" class="spin"></span>{{ busy ? '登录中…' : '登录' }}
        </button>
      </form>
    </section>

    <!-- 主体 -->
    <template v-else>
      <div v-if="!store.ready && store.loading" class="empty"><span class="spin dark"></span> 载入中…</div>
      <template v-else>
        <MemberPanel v-if="tab === 'members'" />
        <PlanPanel v-else-if="tab === 'plan'" />
        <StatsPanel v-else />
      </template>
    </template>
  </main>

  <transition name="fade">
    <div v-if="store.toast" class="toast" :class="store.toast.kind === 'err' ? 'toast-err' : ''">
      {{ store.toast.msg }}
    </div>
  </transition>
</template>

<style scoped>
.toast {
  position: fixed;
  left: 50%;
  bottom: 40px;
  transform: translateX(-50%);
  background: rgba(51, 37, 26, 0.92);
  color: #fff;
  padding: 10px 20px;
  border-radius: 999px;
  font-size: 13.5px;
  z-index: 90;
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.2);
}

.toast-err {
  background: rgba(180, 71, 47, 0.95);
}

.fade-enter-active,
.fade-leave-active {
  transition: 0.25s;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
  transform: translate(-50%, 8px);
}
</style>
