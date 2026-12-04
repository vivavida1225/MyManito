<template>
  <div class="min-h-dvh bg-slate-100">
    <main class="mx-auto min-h-dvh w-full max-w-md bg-gray-50 shadow-sm sm:shadow-xl">
      <header
        v-if="showNavbar"
        class="sticky top-0 z-10 flex min-h-16 flex-wrap items-center gap-x-1 border-b border-amber-100 bg-white/95 px-[12px] backdrop-blur"
      >
        <RouterLink
          :to="{ name: 'dashboard' }"
          class="inline-flex min-h-[44px] min-w-0 max-w-[124px] flex-[1_1_88px] items-center rounded-lg focus:outline-none focus:ring-2 focus:ring-amber-500"
          aria-label="MyManito 대시보드로 이동"
        >
          <img :src="navbarLogo" alt="MyManito" class="h-auto w-full" />
        </RouterLink>

        <nav class="flex max-w-full flex-[1_0_max-content] items-center justify-evenly gap-[4px]" aria-label="주요 메뉴">
          <RouterLink
            :to="{ name: 'notification-settings' }"
            class="flex min-h-[44px] min-w-[44px] shrink-0 flex-col items-center justify-center rounded-lg px-[2px] text-slate-600 hover:bg-amber-50 focus-visible:ring-2 focus-visible:ring-amber-600"
            aria-label="알림 설정"
          >
            <svg class="h-5 w-5" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path d="M19.43 12.98c.04-.32.07-.65.07-.98s-.03-.66-.08-.98l2.11-1.65a.5.5 0 0 0 .12-.64l-2-3.46a.5.5 0 0 0-.61-.22l-2.49 1a7.3 7.3 0 0 0-1.69-.98L14.5 2.42A.5.5 0 0 0 14 2h-4a.5.5 0 0 0-.49.42l-.38 2.65a7.3 7.3 0 0 0-1.69.98l-2.49-1a.5.5 0 0 0-.61.22l-2 3.46a.5.5 0 0 0 .12.64l2.11 1.65c-.05.32-.08.65-.08.98s.03.66.08.98l-2.11 1.65a.5.5 0 0 0-.12.64l2 3.46a.5.5 0 0 0 .61.22l2.49-1c.52.4 1.09.73 1.69.98l.38 2.65c.04.24.25.42.49.42h4c.24 0 .45-.18.49-.42l.38-2.65c.6-.25 1.17-.58 1.69-.98l2.49 1a.5.5 0 0 0 .61-.22l2-3.46a.5.5 0 0 0-.12-.64l-2.11-1.65ZM12 15.5A3.5 3.5 0 1 1 12 8a3.5 3.5 0 0 1 0 7.5Z" />
            </svg>
            <span class="whitespace-nowrap text-xs font-bold">알림 설정</span>
          </RouterLink>
          <RouterLink
            :to="{ name: 'help' }"
            class="flex min-h-[44px] min-w-[44px] shrink-0 flex-col items-center justify-center rounded-lg px-[2px] text-slate-600 hover:bg-amber-50 focus-visible:ring-2 focus-visible:ring-amber-600"
            aria-label="서비스 이용 가이드"
          >
            <svg class="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
              <circle cx="12" cy="12" r="9" />
              <path d="M9.7 9a2.4 2.4 0 1 1 4.1 1.7c-.9.8-1.8 1.3-1.8 2.8" />
              <circle cx="12" cy="17" r="1" fill="currentColor" stroke="none" />
            </svg>
            <span class="whitespace-nowrap text-xs font-bold">도움말</span>
          </RouterLink>
          <RouterLink
            :to="{ name: 'notifications' }"
            class="relative flex min-h-[44px] min-w-[44px] shrink-0 flex-col items-center justify-center rounded-lg px-[2px] text-slate-600 hover:bg-amber-50 focus-visible:ring-2 focus-visible:ring-amber-600"
            :aria-label="`알림함, 읽지 않은 알림 ${unreadNotificationCount}개`"
          >
            <svg class="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
              <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" />
              <path d="M10 21h4" />
            </svg>
            <span
              v-if="unreadNotificationCount"
              class="absolute -right-1 top-0 flex min-h-4 min-w-4 items-center justify-center rounded-full bg-rose-700 px-1 text-[10px] font-extrabold text-white ring-2 ring-white"
            >
              {{ unreadNotificationCount > 99 ? "99+" : unreadNotificationCount }}
            </span>
            <span class="whitespace-nowrap text-xs font-bold">알림함</span>
          </RouterLink>
          <RouterLink
            :to="{ name: 'chat-list' }"
            class="flex min-h-[44px] min-w-[44px] shrink-0 flex-col items-center justify-center rounded-lg px-[2px] text-slate-600 hover:bg-amber-50 focus-visible:ring-2 focus-visible:ring-amber-600"
            aria-label="채팅 목록"
          >
            <svg class="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
              <path d="M21 11.5a8.4 8.4 0 0 1-9 8.5 9.7 9.7 0 0 1-4.8-1.3L3 20l1.4-3.7A8.4 8.4 0 0 1 3 11.5 8.4 8.4 0 0 1 12 3a8.4 8.4 0 0 1 9 8.5Z" />
            </svg>
            <span class="whitespace-nowrap text-xs font-bold">채팅</span>
          </RouterLink>
        </nav>
      </header>
      <RouterView :key="['chat-room', 'feedback-room', 'team-home', 'team-quiz'].includes(route.name) ? route.path : undefined" />
    </main>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { useRoute } from "vue-router";

import api from "./api";
import navbarLogo from "./assets/MyManito_navbar.webp";
import { useAuthStore } from "./stores/auth";
import { useRealtimeStore } from "./stores/realtime";

const route = useRoute();
const auth = useAuthStore();
const realtime = useRealtimeStore();
const showNavbar = computed(() => route.meta.requiresAuth);
const unreadNotificationCount = ref(0);
let countRequest = 0;

async function loadUnreadNotificationCount() {
  const request = ++countRequest;
  if (!auth.isAuthenticated) {
    unreadNotificationCount.value = 0;
    return;
  }

  try {
    const response = await api.get("/notifications/");
    if (request !== countRequest) return;
    unreadNotificationCount.value = response.data.unread_count || 0;
  } catch {
    // 알림 조회 실패가 현재 화면 사용을 막지는 않는다.
  }
}

onMounted(() => {
  loadUnreadNotificationCount();
  realtime.start();
  window.addEventListener("notifications-updated", loadUnreadNotificationCount);
  window.addEventListener("realtime-notifications-changed", loadUnreadNotificationCount);
  window.addEventListener("realtime-quiz-changed", loadUnreadNotificationCount);
});

onUnmounted(() => {
  realtime.stop();
  window.removeEventListener("notifications-updated", loadUnreadNotificationCount);
  window.removeEventListener("realtime-notifications-changed", loadUnreadNotificationCount);
  window.removeEventListener("realtime-quiz-changed", loadUnreadNotificationCount);
});

watch(() => route.fullPath, loadUnreadNotificationCount);
</script>
