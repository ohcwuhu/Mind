<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { get } from '@/shared/api/client'
import type { PublicPlatformConfig } from '@/shared/api/types'
import {
  PhHouse as House,
  PhCardsThree as CardsThree,
  PhChartLineUp as ChartLineUp,
  PhBookOpenText as BookOpenText,
} from '@phosphor-icons/vue'
import AppHeader from '@/shared/layout/AppHeader.vue'
import AppFooter from '@/shared/layout/AppFooter.vue'
import CompanionDock from '@/shared/ui/CompanionDock.vue'

// ================================================================
//  App — 布局骨架与全局初始化
//  · 顶栏 / 页脚由 shared/layout 负责，这里只保留页面骨架
//  · 全局初始化：登出事件、平台公共配置
//  · 登录态恢复与路由守卫在 router/index.ts 的 beforeEach 中完成
// ================================================================

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const platform = ref<PublicPlatformConfig | null>(null)

const tabItems = [
  { to: '/', label: '首页', icon: House },
  { to: '/coaches', label: '教练', icon: CardsThree },
  { to: '/my', label: '我的成长', icon: ChartLineUp },
  { to: '/articles', label: '科普', icon: BookOpenText },
]

const isActive = (to: string) => route.path === to || (to !== '/' && route.path.startsWith(to))

function onLogoutEvent() {
  auth.logout()
  router.push({ name: 'login' })
}

onMounted(() => {
  window.addEventListener('mb:logout', onLogoutEvent)
  get<PublicPlatformConfig>('/platform/config')
    .then((data) => (platform.value = data))
    .catch(() => (platform.value = null))
})
onUnmounted(() => window.removeEventListener('mb:logout', onLogoutEvent))

/* 全屏沉浸式页面：不显示 Footer 和底部导航 */
const isFullScreenPage = computed(() => {
  return ['/self-coaching'].some(p => route.path.startsWith(p)) ||
         route.path.startsWith('/chat/')
})
</script>

<template>
  <div class="min-h-[100dvh] flex flex-col overflow-x-clip">
    <!-- 全局氛围：呼吸涟漪（签名符号）+ 缓慢呼吸的暖光球，给页面一层被环抱的安定感（纯装饰） -->
    <div class="pointer-events-none fixed inset-0 -z-10 overflow-hidden" aria-hidden="true">
      <svg class="ripple-mark absolute -left-10 -bottom-10 w-[34rem] h-[34rem]" viewBox="0 0 200 200" fill="none">
        <circle cx="100" cy="100" r="42" stroke="currentColor" stroke-width="1.2" />
        <circle cx="100" cy="100" r="66" stroke="currentColor" stroke-width="1" opacity="0.7" />
        <circle cx="100" cy="100" r="90" stroke="currentColor" stroke-width="0.9" opacity="0.5" />
      </svg>
      <div class="breath-orb w-[42rem] h-[42rem] -left-24 -top-32 opacity-40"></div>
      <div class="breath-orb slow w-[30rem] h-[30rem] right-[-7rem] top-1/3 opacity-30"></div>
    </div>

    <AppHeader />

    <main class="flex-1 pb-20 md:pb-0">
      <RouterView />
    </main>

    <AppFooter :platform="platform" />

    <nav
      v-if="!isFullScreenPage"
      class="md:hidden fixed bottom-0 inset-x-0 z-40 bg-card border-t border-hairline"
      aria-label="底部导航"
    >
      <div class="grid grid-cols-4 h-16">
        <RouterLink
          v-for="item in tabItems"
          :key="item.to"
          :to="item.to"
          class="flex flex-col items-center justify-center gap-1"
          :class="isActive(item.to) ? 'text-pine' : 'text-ink-faint'"
        >
          <component :is="item.icon" :size="22" weight="duotone" />
          <span class="text-[11px]">{{ item.label }}</span>
        </RouterLink>
      </div>
    </nav>

    <!-- 右下角陪伴坞（全局悬浮交互区，沉浸页面由页面内角色接管） -->
    <CompanionDock v-if="!isFullScreenPage" />
  </div>
</template>
