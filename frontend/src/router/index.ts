import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: () => import('@/features/home/views/HomeView.vue') },
    { path: '/login', name: 'login', component: () => import('@/features/account/views/LoginView.vue') },
    { path: '/register', name: 'register', component: () => import('@/features/account/views/RegisterView.vue') },
    { path: '/forgot-password', name: 'forgot-password', component: () => import('@/features/account/views/ForgotPasswordView.vue') },
    { path: '/terms', name: 'terms', component: () => import('@/features/content/views/TermsView.vue') },
    { path: '/self-coaching', name: 'self-coaching', component: () => import('@/features/ai-call/views/VideoCallView.vue'), meta: { auth: true } },
    { path: '/self-coaching/history', name: 'self-coaching-history', component: () => import('@/features/growth/views/SelfCoachingHistoryView.vue'), meta: { auth: true } },
    { path: '/self-coaching/history/:id', name: 'self-coaching-history-detail', component: () => import('@/features/growth/views/SelfCoachingHistoryDetailView.vue'), meta: { auth: true } },
    { path: '/self-coaching/records/:id', name: 'self-coaching-record', component: () => import('@/features/growth/views/SelfCoachingRecordDetailView.vue'), meta: { auth: true } },
    { path: '/emotion-journal', name: 'emotion-journal', component: () => import('@/features/growth/views/EmotionJournalView.vue'), meta: { auth: true } },
    { path: '/coaches', name: 'coaches', component: () => import('@/features/coaching/views/CoachesView.vue') },
    { path: '/coaches/:id', name: 'coach-detail', component: () => import('@/features/coaching/views/CoachDetailView.vue') },
    { path: '/coaches/:id/book', name: 'booking', component: () => import('@/features/coaching/views/BookingView.vue'), meta: { auth: true } },
    { path: '/articles', name: 'articles', component: () => import('@/features/content/views/ArticlesView.vue') },
    { path: '/articles/:id', name: 'article-detail', component: () => import('@/features/content/views/ArticleDetailView.vue') },
    { path: '/my', name: 'my', component: () => import('@/features/growth/views/MyGrowthView.vue'), meta: { auth: true } },
    { path: '/profile', name: 'profile', component: () => import('@/features/account/views/ProfileView.vue'), meta: { auth: true } },
    { path: '/notifications', name: 'notifications', component: () => import('@/features/account/views/NotificationsView.vue'), meta: { auth: true } },
    { path: '/wallet', name: 'wallet', component: () => import('@/features/billing/views/WalletView.vue'), meta: { auth: true } },
    { path: '/messages', name: 'messages', component: () => import('@/features/ai-coach/views/ChatView.vue'), meta: { auth: true } },
    { path: '/coach/messages', name: 'coach-messages', component: () => import('@/features/ai-coach/views/ChatView.vue'), meta: { auth: true } },
    { path: '/growth-assessment', name: 'growth-assessment', component: () => import('@/features/growth/views/GrowthAssessmentView.vue'), meta: { auth: true } },
    { path: '/communities', name: 'communities', component: () => import('@/features/community/views/CommunitiesView.vue') },
    { path: '/communities/:id', name: 'community-detail', component: () => import('@/features/community/views/CommunityDetailView.vue') },
    { path: '/communities/:communityId/posts/:postId', name: 'community-post-detail', component: () => import('@/features/community/views/CommunityPostDetailView.vue'), meta: { auth: true } },
    { path: '/coach', name: 'coach-workbench', component: () => import('@/features/ai-coach/views/CoachWorkbenchView.vue'), meta: { auth: true } },
    { path: '/video-call', redirect: '/self-coaching' },
    { path: '/admin', name: 'admin', component: () => import('@/features/admin/views/AdminConsoleView.vue'), meta: { auth: true, admin: true } },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
  scrollBehavior() {
    return { top: 0 }
  },
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (!auth.initialized) {
    await auth.fetchMe()
    auth.initialized = true
  }
  if (to.meta.auth && !auth.isLoggedIn) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (to.meta.admin && auth.user?.role !== 'ADMIN') {
    return { name: 'home' }
  }
  return true
})
