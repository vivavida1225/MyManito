<script setup>
import { computed, onMounted, onUnmounted, ref } from "vue";
import { useRouter } from "vue-router";

import api from "../api";
import messagingImage from "../assets/mani_messaging.webp";
import waitingImage from "../assets/mani_waiting.webp";
import { counterpartDisplayName } from "../chatRoomDisplay";

const props = defineProps({
  teamCode: {
    type: String,
    required: true,
  },
});

const router = useRouter();
const team = ref(null);
const assignment = ref(null);
const countdown = ref(null);
const rooms = ref([]);
const roomError = ref("");
let roomRequestNumber = 0;
const leaderboard = ref(null);
const errorMessage = ref("");
const isLoading = ref(false);
const now = ref(Date.now());
let countdownTimer;

const isClaimed = computed(() => assignment.value?.is_claimed === true);
const hasPersonalRank = computed(() => leaderboard.value?.entries?.some((entry) => entry.is_me));
const orderedRooms = computed(() => [...rooms.value].sort((left, right) => {
  if (Boolean(left.unread_count) !== Boolean(right.unread_count)) return left.unread_count ? -1 : 1;
  if (left.unread_count || left.relationship_label === right.relationship_label) return 0;
  return left.relationship_label === "내가 챙겨줄 사람" ? -1 : 1;
}));
const teamRules = computed(() => (team.value?.rules || "").split(/\r?\n/).map((rule) => rule.trim()).filter(Boolean));

function getTeamMidnightTimestamp(dateString, timeZone) {
  const [year, month, day] = dateString.split("-").map(Number);
  const utcGuess = Date.UTC(year, month - 1, day);
  const formatParts = new Intl.DateTimeFormat("en-CA", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date(utcGuess));
  const parts = Object.fromEntries(formatParts.map(({ type, value }) => [type, value]));
  const offset = Date.UTC(
    Number(parts.year),
    Number(parts.month) - 1,
    Number(parts.day),
    Number(parts.hour),
    Number(parts.minute),
    Number(parts.second),
  ) - utcGuess;

  return utcGuess - offset;
}

const endTimestamp = computed(() => {
  if (!countdown.value?.planned_end_date) {
    return null;
  }

  return getTeamMidnightTimestamp(
    countdown.value.planned_end_date,
    countdown.value.planned_end_timezone || "Asia/Seoul",
  );
});

const remainingTime = computed(() => {
  if (!endTimestamp.value) {
    return "종료일 미설정";
  }

  const difference = endTimestamp.value - now.value;
  if (difference <= 0) {
    return "D-Day!";
  }

  const minutes = Math.floor(difference / 60_000);
  const days = Math.floor(minutes / (60 * 24));
  const hours = Math.floor((minutes % (60 * 24)) / 60);
  const remainingMinutes = minutes % 60;
  return `${days ? `${days}일 ` : ""}${hours}시간 ${remainingMinutes}분`;
});

const endDateLabel = computed(() => {
  if (!endTimestamp.value) {
    return "관리자가 아직 종료일을 정하지 않았어요.";
  }

  return new Intl.DateTimeFormat("ko-KR", {
    dateStyle: "long",
    timeZone: countdown.value.planned_end_timezone || "Asia/Seoul",
  }).format(new Date(endTimestamp.value));
});

async function loadRooms() {
  const request = ++roomRequestNumber;
  try {
    const response = await api.get("/chat/rooms/");
    if (request !== roomRequestNumber) return;
    rooms.value = response.data.rooms.filter((room) => room.team_code === props.teamCode);
    roomError.value = "";
  } catch {
    if (request === roomRequestNumber) roomError.value = "이 팀의 채팅방을 불러오지 못했어요.";
  }
}

async function loadTeamHome() {
  isLoading.value = true;
  errorMessage.value = "";

  try {
    const response = await api.get(`/teams/${props.teamCode}/`);
    if (response.data.status === "ENDED") {
      const mine = await api.get("/teams/mine/");
      const membership = mine.data.teams.find((item) => item.code === props.teamCode);
      if (!membership) {
        errorMessage.value = "이 팀에 참여한 계정에서 결과를 확인해 주세요.";
        return;
      }
      let destination = "team-reveal";
      if (membership.is_owner && membership.claim_status !== "CLAIMED") {
        destination = membership.result_status === "MANUAL_PENDING" ? "team-admin-dashboard" : "team-leaderboard";
      }
      await router.replace({ name: destination, params: { teamCode: props.teamCode } });
      return;
    }
    team.value = response.data;

    const [assignmentResult, countdownResult, myTeamsResult, leaderboardResult] = await Promise.allSettled([
      api.get(`/teams/${props.teamCode}/my-assignment/`),
      api.get(`/teams/${props.teamCode}/countdown/`),
      api.get("/teams/mine/"),
      api.get(`/teams/${props.teamCode}/leaderboard/`),
      loadRooms(),
    ]);

    if (assignmentResult.status === "fulfilled") {
      assignment.value = assignmentResult.value.data;
    }
    if (countdownResult.status === "fulfilled") {
      countdown.value = countdownResult.value.data;
    } else if (myTeamsResult.status === "fulfilled") {
      countdown.value = (myTeamsResult.value.data.teams || []).find((item) => item.code === props.teamCode)?.countdown || null;
    }
    if (leaderboardResult.status === "fulfilled") {
      leaderboard.value = leaderboardResult.value.data;
    }
  } catch (error) {
    errorMessage.value = error.response?.data?.detail || "팀 정보를 불러오지 못했습니다.";
  } finally {
    isLoading.value = false;
  }
}

onMounted(() => {
  loadTeamHome();
  window.addEventListener("realtime-chat-rooms-changed", loadRooms);
  countdownTimer = window.setInterval(() => {
    now.value = Date.now();
  }, 60_000);
});

onUnmounted(() => {
  window.clearInterval(countdownTimer);
  window.removeEventListener("realtime-chat-rooms-changed", loadRooms);
});
</script>

<template>
  <section class="p-5 pb-10">
    <div>
      <p class="text-sm font-bold text-amber-500">{{ teamCode }}</p>
      <h1 class="mt-1 text-2xl font-extrabold text-slate-800">팀 대시보드</h1>
    </div>

    <p v-if="isLoading && !assignment" class="py-16 text-center text-sm text-slate-500">팀 정보를 불러오고 있어요...</p>

    <div v-else-if="team" class="mt-6 space-y-4">
      <div v-if="assignment?.is_claimed === false" class="rounded-3xl bg-white p-5 text-center shadow-sm ring-1 ring-slate-100">
        <img :src="waitingImage" alt="기다리는 마니" class="mx-auto w-28" />
        <h2 class="mt-1 text-lg font-extrabold text-slate-800">아직 본인 확인 전이에요</h2>
        <p class="mt-2 text-sm leading-6 text-slate-500">이름을 확인하면 내가 챙겨줄 사람과 채팅방이 열려요.</p>
        <RouterLink
          :to="{ name: 'participant-claim', params: { teamCode } }"
          class="mt-4 inline-flex min-h-11 items-center justify-center rounded-xl bg-amber-400 px-4 py-2.5 text-sm font-bold text-amber-950"
        >
          내 이름 확인하기
        </RouterLink>
      </div>

      <section v-else-if="isClaimed" aria-labelledby="team-chat-title" class="rounded-3xl bg-white p-4 shadow-sm ring-1 ring-slate-100">
        <div class="mb-3 flex items-center justify-between gap-2">
          <h2 id="team-chat-title" class="text-lg font-extrabold text-slate-800">이 팀의 익명 채팅</h2>
          <img :src="messagingImage" alt="" class="h-10 w-10 object-contain" />
        </div>
        <p v-if="roomError" class="mb-2 text-sm text-rose-800" role="alert">
          {{ roomError }} <button type="button" class="font-bold underline" @click="loadRooms">다시 시도</button>
        </p>
        <div v-if="orderedRooms.length" class="grid gap-2">
          <RouterLink
            v-for="room in orderedRooms"
            :key="room.room_id"
            :to="{ name: 'chat-room', params: { roomId: room.room_id } }"
            class="flex min-h-14 items-center justify-between gap-3 rounded-2xl px-4 py-3"
            :class="room.relationship_label === '내가 챙겨줄 사람' ? 'bg-amber-50 hover:bg-amber-100' : 'bg-sky-50 hover:bg-sky-100'"
          >
            <span class="min-w-0 break-words">
              <span class="block text-sm font-extrabold text-slate-800">{{ room.relationship_label }}</span>
              <span v-if="counterpartDisplayName(room)" class="block text-sm text-slate-700">{{ counterpartDisplayName(room) }}</span>
              <span v-if="!room.counterpart_claimed" class="block text-xs text-slate-600">상대방의 본인 확인을 기다리고 있어요</span>
            </span>
            <span v-if="room.unread_count" class="shrink-0 rounded-full bg-rose-700 px-2 py-1 text-xs font-bold text-white">안 읽음 {{ room.unread_count }}</span>
            <span v-else class="shrink-0 text-slate-600" aria-hidden="true">→</span>
          </RouterLink>
        </div>
        <p v-else-if="!roomError" class="text-sm text-slate-600">연결된 채팅방이 없어요.</p>
      </section>
      <p v-else class="rounded-2xl bg-rose-50 px-4 py-3 text-sm text-rose-800" role="alert">
        본인 확인 상태를 불러오지 못했어요. <button type="button" class="font-bold underline" @click="loadTeamHome">다시 시도</button>
      </p>

      <div class="overflow-hidden rounded-3xl bg-gradient-to-br from-amber-400 to-orange-400 p-5 text-amber-950 shadow-sm">
        <div class="flex items-center justify-between gap-3">
          <div>
            <p class="text-sm font-bold text-amber-950/70">D-Day까지</p>
            <p class="mt-1 text-2xl font-extrabold">{{ remainingTime }}</p>
            <p class="mt-2 text-xs font-medium text-amber-950/70">{{ endDateLabel }}</p>
          </div>
        </div>
      </div>

      <RouterLink
        :to="{ name: 'team-leaderboard', params: { teamCode } }"
        class="flex items-center justify-between rounded-3xl bg-violet-50 p-5 shadow-sm ring-1 ring-violet-100 transition hover:bg-violet-100"
      >
        <span>
          <span class="block text-xl font-extrabold text-slate-800">팀 랭킹 보기</span>
          <span v-if="hasPersonalRank" class="mt-1 block text-sm font-bold text-violet-700">최근 집계 {{ leaderboard.my_rank }}위 · 현재 {{ leaderboard.my_score }}점</span>
        </span>
        <span class="text-xl text-violet-600" aria-hidden="true">→</span>
      </RouterLink>

      <RouterLink
        v-if="isClaimed"
        :to="{ name: 'team-quiz', params: { teamCode } }"
        class="flex items-center justify-between rounded-3xl bg-amber-50 p-5 shadow-sm ring-1 ring-amber-100 transition hover:bg-amber-100"
      >
        <span><span class="block text-xl font-extrabold text-slate-800">비밀 퀴즈</span><span class="mt-1 block text-sm font-bold text-amber-700">내 할 일과 회차별 결과 보기</span></span>
        <span class="text-xl text-amber-600" aria-hidden="true">→</span>
      </RouterLink>

      <div v-if="teamRules.length" class="rounded-2xl border border-slate-200 px-4 py-4">
        <p class="font-bold text-slate-700">📣우리 팀 규칙</p>
        <ol class="mt-3 space-y-1 text-sm font-medium leading-6 text-slate-600">
          <li v-for="(rule, index) in teamRules" :key="index" class="rounded-xl bg-slate-50 px-3 py-1">
            {{ rule }}
          </li>
        </ol>
      </div>
    </div>

    <div v-else-if="errorMessage" class="mt-10 rounded-2xl border border-red-100 bg-red-50 p-5 text-center">
      <p class="text-sm text-red-700">{{ errorMessage }}</p>
      <button type="button" class="mt-3 text-sm font-bold text-red-700 underline" @click="loadTeamHome">다시 시도</button>
    </div>
  </section>
</template>
