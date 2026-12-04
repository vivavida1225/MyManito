<script setup>
import { computed } from "vue";

const props = defineProps({
  team: {
    type: Object,
    required: true,
  },
});

const isActive = computed(() => props.team.status === "ACTIVE");
const isPlayer = computed(() => props.team.claim_status === "CLAIMED");
const isPending = computed(() => props.team.result_status === "MANUAL_PENDING");
</script>

<template>
  <article :aria-label="team.code" class="rounded-2xl border border-amber-100 bg-white p-4 shadow-sm">
    <div class="flex items-start justify-between gap-3">
      <h3 class="min-w-0 break-words font-bold text-slate-800">{{ team.code }}</h3>
      <span class="shrink-0 rounded-full bg-amber-100 px-2 py-1 text-xs font-bold text-amber-800">
        {{ isActive ? (team.countdown?.remaining || "종료일 미설정") : isPending ? "공개 대기" : "공개 완료" }}
      </span>
    </div>
    <p class="mt-1 text-xs text-slate-600">
      {{ team.is_owner ? (isPlayer ? "운영자 · 참가자" : "운영자") : "참가자" }}
      <span v-if="team.unread_count">· 새 메시지 {{ team.unread_count }}</span>
    </p>
    <div class="mt-3 flex flex-wrap gap-2">
      <RouterLink
        v-if="isPlayer"
        :to="{ name: isActive ? 'team-home' : 'team-reveal', params: { teamCode: team.code } }"
        class="inline-flex min-h-11 flex-1 items-center justify-center rounded-xl bg-amber-100 px-3 py-2 text-sm font-bold text-amber-950"
      >{{ isActive ? "플레이" : isPending ? "공개 대기 확인" : "내 결과 보기" }}</RouterLink>
      <RouterLink
        v-if="team.is_owner"
        :to="{ name: 'team-admin-dashboard', params: { teamCode: team.code } }"
        class="inline-flex min-h-11 flex-1 items-center justify-center rounded-xl bg-violet-50 px-3 py-2 text-sm font-bold text-violet-800"
      >{{ isPending ? "팀 관리 · 결과 공개" : "팀 관리" }}</RouterLink>
      <RouterLink
        v-if="team.is_owner && !isPlayer && !isActive && !isPending"
        :to="{ name: 'team-leaderboard', params: { teamCode: team.code } }"
        class="inline-flex min-h-11 flex-1 items-center justify-center rounded-xl bg-slate-100 px-3 py-2 text-sm font-bold text-slate-800"
      >최종 순위 보기</RouterLink>
    </div>
  </article>
</template>
