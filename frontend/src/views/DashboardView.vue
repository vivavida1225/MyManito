<script setup>
import { computed, onMounted, ref } from "vue";

import api from "../api";
import introducingImage from "../assets/mani_introducing_only.webp";
import thinkingImage from "../assets/mani_thinking.webp";
import waitingImage from "../assets/mani_waiting.webp";
import TeamDashboardCard from "../components/TeamDashboardCard.vue";
import { useAuthStore } from "../stores/auth";

const auth = useAuthStore();
const teams = ref([]);
const isLoading = ref(false);
const hasLoaded = ref(false);
const errorMessage = ref("");

const activeTeams = computed(() => teams.value.filter((team) => team.status === "ACTIVE"));
const endedTeams = computed(() => teams.value.filter((team) => team.status === "ENDED"));

async function loadTeams() {
  errorMessage.value = "";
  isLoading.value = true;

  try {
    const response = await api.get("/teams/mine/");
    teams.value = response.data.teams || [];
  } catch (error) {
    errorMessage.value = error.response?.data?.detail || "팀 목록을 불러오지 못했습니다.";
  } finally {
    isLoading.value = false;
    hasLoaded.value = true;
  }
}

onMounted(loadTeams);
</script>

<template>
  <section class="p-5 pb-10">
    <p class="text-sm font-semibold text-amber-500">안녕하세요{{ auth.kakaoProfile?.nickname ? `, ${auth.kakaoProfile.nickname}님` : "" }}!</p>
    <h1 class="mt-1 text-2xl font-extrabold tracking-tight text-slate-800">오늘의 마니또</h1>
    <p class="mt-2 text-sm leading-6 text-slate-500">새 팀을 만들거나 초대 코드로 친구들의 게임에 참여해 보세요.</p>

    <div class="mt-6 grid grid-cols-2 gap-3">
      <RouterLink
        :to="{ name: 'team-create' }"
        class="flex min-h-44 flex-col items-center justify-center rounded-2xl bg-amber-400 px-3 py-4 text-center text-sm font-bold text-amber-950 shadow-sm transition hover:bg-amber-300 focus:outline-none focus:ring-4 focus:ring-amber-200"
      >
        <img :src="introducingImage" alt="마니또를 소개하는 마니" class="h-24 w-full object-contain" />
        <span class="mt-2 block">새 팀 만들기</span>
      </RouterLink>
      <RouterLink
        :to="{ name: 'team-join' }"
        class="flex min-h-44 flex-col items-center justify-center rounded-2xl border border-amber-200 bg-white px-3 py-4 text-center text-sm font-bold text-slate-700 shadow-sm transition hover:bg-amber-50 focus:outline-none focus:ring-4 focus:ring-amber-100"
      >
        <img :src="thinkingImage" alt="생각하는 마니" class="h-24 w-full object-contain" />
        <span class="mt-2 block">기존 팀 참여하기</span>
      </RouterLink>
    </div>

    <div v-if="isLoading && !hasLoaded" class="py-16 text-center text-sm text-slate-500">
      팀 목록을 불러오고 있어요...
    </div>

    <div v-else-if="errorMessage" class="mt-8 rounded-2xl border border-red-100 bg-red-50 p-4 text-center">
      <p class="text-sm text-red-700">{{ errorMessage }}</p>
      <button type="button" class="mt-3 text-sm font-bold text-red-700 underline" @click="loadTeams">다시 시도</button>
    </div>

    <div v-else-if="hasLoaded && teams.length === 0" class="mt-10 text-center">
      <img :src="waitingImage" alt="기다리고 있는 다람쥐 마니" class="mx-auto w-48" />
      <h2 class="mt-2 text-lg font-bold text-slate-800">아직 참여 중인 마니또 팀이 없어요!</h2>
      <p class="mt-2 text-sm leading-6 text-slate-500">새 팀을 만들거나 친구에게 받은 팀 코드로 참여해 보세요.</p>
    </div>

    <template v-else>
      <div v-if="activeTeams.length" class="mt-8">
        <div class="flex items-center justify-between">
          <h2 class="text-base font-bold text-slate-800">진행 중인 팀</h2>
          <span class="text-xs font-medium text-slate-400">{{ activeTeams.length }}개</span>
        </div>
        <div class="mt-3 space-y-3">
          <TeamDashboardCard
            v-for="team in activeTeams"
            :key="team.code"
            :team="team"
          />
        </div>
      </div>

      <div v-if="endedTeams.length" class="mt-8">
        <div class="flex items-center justify-between">
          <h2 class="text-base font-bold text-slate-800">종료된 팀</h2>
          <span class="text-xs font-medium text-slate-400">{{ endedTeams[0]?.ended_team_auto_delete_enabled === true ? "결과와 채팅은 종료 후 7일간 보관돼요" : "결과와 채팅은 기한 없이 보관돼요" }}</span>
        </div>
        <div class="mt-3 space-y-3">
          <TeamDashboardCard
            v-for="team in endedTeams"
            :key="team.code"
            :team="team"
          />
        </div>
      </div>
    </template>
  </section>
</template>
