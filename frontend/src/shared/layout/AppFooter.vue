<script setup lang="ts">
import { useRoute } from 'vue-router'
import type { PublicPlatformConfig } from '@/shared/api/types'

// ================================================================
//  AppFooter — 全站页脚
//  · 只在首页且平台配置加载成功后展示
//  · 内容来自 GET /platform/config（平台名、援助热线、免责声明）
// ================================================================

defineProps<{ platform: PublicPlatformConfig | null }>()

const route = useRoute()
</script>

<template>
  <footer
    v-if="platform && route.path === '/'"
    class="bg-card border-t border-hairline"
  >
    <div class="max-w-[1080px] mx-auto px-4 md:px-6 py-8 md:py-10 pb-24 md:pb-10">
      <div class="flex items-start gap-6 flex-wrap">
        <div class="flex items-center gap-3">
          <img src="/faith-icon.png" alt="" class="w-[62px] h-[62px] object-contain flex-none" />
          <div>
            <p class="font-semibold tracking-tight">{{ platform.platformName }}</p>
            <p class="mt-0.5 text-[12px] text-ink-faint font-serif tracking-wide">
              心理教练成长服务平台
            </p>
          </div>
        </div>
        <div class="flex-1 min-w-[240px]">
          <p class="text-xs text-ink-faint leading-relaxed">
            <span class="font-medium text-ink-soft">心理援助热线</span>：{{ platform.hotline }}
          </p>
          <p class="mt-1 text-xs text-ink-faint leading-relaxed">{{ platform.emergencyHint }}</p>
          <p class="mt-2 text-[11.5px] text-ink-faint leading-relaxed opacity-80">
            {{ platform.disclaimer }}
          </p>
        </div>
      </div>
    </div>
  </footer>
</template>
