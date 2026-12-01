<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { get } from '@/shared/api/client'
import {
  PhUserCircle as UserCircle,
  PhBell as Bell,
} from '@phosphor-icons/vue'

// ================================================================
//  AppHeader — 全站顶栏
//  · 桌面端：品牌标识 + 主导航 + 主题切换 + 登录态入口
//  · 移动端：页面标题 + 主题切换 + 通知 / 头像
//  · 未读角标 = 站内通知未读数 + 对话未读数，随路由变化刷新
// ================================================================

const route = useRoute()
const auth = useAuthStore()
const unread = ref(0)

const navLinks = [
  { to: '/', label: '首页' },
  { to: '/self-coaching', label: '自我教练' },
  { to: '/emotion-journal', label: '情绪日记' },
  { to: '/coaches', label: '找教练' },
  { to: '/articles', label: '科普' },
  { to: '/communities', label: '社群' },
]

const isActive = (to: string) => route.path === to || (to !== '/' && route.path.startsWith(to))

async function refreshUnread() {
  if (!auth.isLoggedIn) {
    unread.value = 0
    return
  }
  try {
    const [notif, chat] = await Promise.all([
      get<{ count: number }>('/notifications/unread-count'),
      get<{ count: number }>('/chat/unread-count'),
    ])
    unread.value = (notif?.count ?? 0) + (chat?.count ?? 0)
  } catch {
    unread.value = 0
  }
}

onMounted(refreshUnread)
watch(() => route.fullPath, refreshUnread)

const pageTitle = computed(() => {
  const map: Record<string, string> = {
    home: 'Faith',
    login: '登录',
    register: '注册',
    'forgot-password': '找回密码',
    'self-coaching': '自我教练',
    'emotion-journal': '情绪日记',
    coaches: '找教练',
    'coach-detail': '教练详情',
    booking: '预约教练',
    articles: '科普中心',
    'article-detail': '文章',
    my: '我的成长',
    profile: '个人资料',
  }
  return map[String(route.name)] ?? 'Faith'
})

/* ===== 日 / 夜 主题切换（静谧紫夜模式）===== */
const theme = ref<'light' | 'dark'>('light')
function applyTheme() {
  const t = theme.value
  document.documentElement.setAttribute('data-theme', t)
  const meta = document.querySelector('meta[name="theme-color"]')
  if (meta) meta.setAttribute('content', t === 'dark' ? '#1a1722' : '#ebe9e2')
  try {
    localStorage.setItem('mb-theme', t)
  } catch {
    /* ignore */
  }
}
function toggleTheme() {
  theme.value = theme.value === 'dark' ? 'light' : 'dark'
  applyTheme()
}
onMounted(() => {
  // 与 index.html 防闪烁脚本保持一致：以 DOM 上的 data-theme 为准
  const current = document.documentElement.getAttribute('data-theme')
  if (current === 'dark' || current === 'light') theme.value = current
  applyTheme()
})
</script>

<template>
  <header class="hidden md:block border-b border-hairline bg-paper/90 backdrop-blur sticky top-0 z-40">
    <div class="max-w-[1080px] mx-auto px-6 h-16 flex items-center justify-between">
      <RouterLink to="/" class="flex items-center gap-2.5">
        <img src="/faith-icon.png" alt="" class="w-[62px] h-[62px] object-contain flex-none" />
        <span class="font-semibold tracking-tight">Faith</span>
      </RouterLink>
      <nav class="flex items-center gap-6" aria-label="主导航">
        <RouterLink
          v-for="item in navLinks"
          :key="item.to"
          :to="item.to"
          class="text-sm transition-colors"
          :class="isActive(item.to) ? 'text-pine font-medium' : 'text-ink-soft hover:text-ink'"
        >
          {{ item.label }}
        </RouterLink>
      </nav>
      <button
        class="theme-toggle"
        type="button"
        @click="toggleTheme"
        :aria-label="theme === 'dark' ? '切换到日间模式' : '切换到夜间模式'"
      >
        <span class="dot" aria-hidden="true"></span>
        <span class="label">{{ theme === 'dark' ? '日间' : '夜间' }}</span>
      </button>
      <div class="flex items-center gap-3">
        <template v-if="auth.isLoggedIn">
          <RouterLink to="/my" class="text-sm text-ink-soft hover:text-ink">我的成长</RouterLink>
          <RouterLink v-if="auth.user?.role === 'ADMIN'" to="/admin" class="text-sm text-ink-soft hover:text-ink">
            管理后台
          </RouterLink>
          <RouterLink to="/notifications" class="relative text-ink-soft hover:text-ink" aria-label="通知">
            <Bell :size="20" weight="duotone" />
            <span
              v-if="unread > 0"
              class="absolute -top-1.5 -right-1.5 min-w-[18px] h-[18px] px-1 rounded-full bg-pine text-card text-[10px] flex items-center justify-center"
            >
              {{ unread > 99 ? '99+' : unread }}
            </span>
          </RouterLink>
          <RouterLink
            to="/profile"
            class="w-8 h-8 rounded-full bg-pine-soft text-pine flex items-center justify-center"
            :aria-label="`个人资料：${auth.user?.nickname ?? ''}`"
          >
            <UserCircle :size="20" weight="duotone" />
          </RouterLink>
        </template>
        <template v-else>
          <RouterLink to="/login" class="text-sm text-ink-soft hover:text-ink">登录</RouterLink>
          <RouterLink
            to="/register"
            class="cta-gold text-sm font-medium text-card bg-pine hover:bg-pine-deep rounded-full px-4 py-2 transition-colors"
          >
            免费注册
          </RouterLink>
        </template>
      </div>
    </div>
  </header>

  <header class="md:hidden sticky top-0 z-40 bg-paper/90 backdrop-blur border-b border-hairline">
    <div class="h-14 px-4 flex items-center justify-between">
      <RouterLink to="/" class="flex items-center gap-2 font-semibold tracking-tight">
        <img src="/faith-icon.png" alt="" class="w-8 h-8 object-contain flex-none" />
        {{ pageTitle }}
      </RouterLink>
      <button
        class="theme-toggle !h-8 !px-3 !text-xs"
        type="button"
        @click="toggleTheme"
        :aria-label="theme === 'dark' ? '切换到日间模式' : '切换到夜间模式'"
      >
        <span class="dot" aria-hidden="true"></span>
        <span class="label">{{ theme === 'dark' ? '日间' : '夜间' }}</span>
      </button>
      <RouterLink
        v-if="auth.isLoggedIn"
        to="/notifications"
        class="relative w-8 h-8 rounded-full flex items-center justify-center text-ink-soft"
        aria-label="通知"
      >
        <Bell :size="20" weight="duotone" />
        <span
          v-if="unread > 0"
          class="absolute -top-0.5 -right-0.5 min-w-[16px] h-[16px] px-1 rounded-full bg-pine text-card text-[10px] flex items-center justify-center"
        >
          {{ unread > 99 ? '99+' : unread }}
        </span>
      </RouterLink>
      <RouterLink
        v-if="auth.isLoggedIn"
        to="/profile"
        class="w-8 h-8 rounded-full bg-pine-soft text-pine flex items-center justify-center"
        aria-label="个人资料"
      >
        <UserCircle :size="20" weight="duotone" />
      </RouterLink>
      <RouterLink v-else to="/login" class="text-sm text-pine font-medium">登录</RouterLink>
    </div>
  </header>
</template>
