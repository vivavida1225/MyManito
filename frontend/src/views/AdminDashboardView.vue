<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { useRouter } from "vue-router";

import api from "../api";

const props = defineProps({
  teamCode: {
    type: String,
    required: true,
  },
});

const router = useRouter();
const dashboard = ref(null);
const errorMessage = ref("");
const isLoading = ref(false);
const endDialog = ref(null);
const releaseDialog = ref(null);
const showEndModal = ref(false);
const confirmationCode = ref("");
const confirmationError = ref("");
const showReleaseModal = ref(false);
const releaseError = ref("");
const plannedEndDate = ref("");
const plannedEndError = ref("");
const isSavingPlannedEnd = ref(false);
const manitoGuess = ref(null);
const manitoGuessError = ref("");
const isCreatingManitoGuess = ref(false);
const revealMode = ref("AUTO");
const revealModeError = ref("");
const isSavingRevealMode = ref(false);
const lowScoreRevealEnabled = ref(false);
const lowScoreRevealIntervalDays = ref(7);
const lowScoreRevealPercentage = ref(30);
const lowScoreRevealError = ref("");
const lowScoreRevealStatus = ref("");
const isSavingLowScoreReveal = ref(false);
const hasAppliedLowScoreRevealDefaults = ref(false);
const showParticipantModal = ref(false);
const showRulesModal = ref(false);
const rulesDraft = ref("");
const rulesError = ref("");
const isSavingRules = ref(false);
const showAnnouncementModal = ref(false);
const announcementMessage = ref("");
const announcementError = ref("");
const announcementStatus = ref("");
const isSendingAnnouncement = ref(false);
const browserTimeZone = Intl.DateTimeFormat().resolvedOptions().timeZone || "Asia/Seoul";

function syncLowScoreRevealSettings(data) {
  lowScoreRevealEnabled.value = data.low_score_reveal_enabled;
  lowScoreRevealIntervalDays.value = data.low_score_reveal_interval_days;
  lowScoreRevealPercentage.value = data.low_score_reveal_percentage;
}

function applyInitialLowScoreRevealDefaults() {
  if (
    !lowScoreRevealEnabled.value
    || hasAppliedLowScoreRevealDefaults.value
    || dashboard.value?.low_score_reveal_timezone
  ) {
    return;
  }
  lowScoreRevealIntervalDays.value = 5;
  lowScoreRevealPercentage.value = 20;
  hasAppliedLowScoreRevealDefaults.value = true;
}

const progressPercent = computed(() => {
  if (!dashboard.value?.total_count) {
    return 0;
  }
  return Math.round((dashboard.value.claimed_count / dashboard.value.total_count) * 100);
});
const lowScoreRevealCount = computed(() => {
  const totalCount = dashboard.value?.total_count || 0;
  const percentage = Number(lowScoreRevealPercentage.value) || 0;
  if (!totalCount || !percentage) return 0;
  return Math.max(1, Math.ceil((totalCount * percentage) / 100));
});
const isConfirmationCodeMatched = computed(() => confirmationCode.value === props.teamCode);
const canReleaseManualResults = computed(() => (
  dashboard.value?.status === "ENDED"
  && dashboard.value?.reveal_mode === "ADMIN"
  && dashboard.value?.reveal_status === "MANUAL_PENDING"
));
const isAnyModalOpen = computed(() => (
  showEndModal.value || showReleaseModal.value || showParticipantModal.value || showRulesModal.value
  || showAnnouncementModal.value
));
let previousBodyOverflow = "";

watch(isAnyModalOpen, (isOpen) => {
  if (isOpen) {
    previousBodyOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return;
  }
  document.body.style.overflow = previousBodyOverflow;
});

async function loadDashboard() {
  errorMessage.value = "";
  isLoading.value = true;
  try {
    const response = await api.get(`/teams/${props.teamCode}/admin/dashboard/`);
    dashboard.value = response.data;
    plannedEndDate.value = dashboard.value.planned_end_date || "";
    revealMode.value = dashboard.value.reveal_mode;
    syncLowScoreRevealSettings(dashboard.value);
  } catch (error) {
    errorMessage.value = error.response?.data?.detail || "대시보드를 불러오지 못했습니다.";
  } finally {
    isLoading.value = false;
  }
}

async function loadManitoGuess() {
  try {
    const response = await api.get(`/teams/${props.teamCode}/admin/manito-guess/`);
    manitoGuess.value = response.data;
    manitoGuessError.value = "";
  } catch (error) {
    manitoGuessError.value = error.response?.data?.detail || "마니또 맞추기 현황을 불러오지 못했습니다.";
  }
}

async function createManitoGuess() {
  if (!manitoGuess.value?.can_create || isCreatingManitoGuess.value) return;
  if (!window.confirm("마니또 맞추기 퀴즈는 게임 중 한 번만 생성할 수 있습니다. 지금 모든 참가자에게 퀴즈를 생성할까요?")) return;
  isCreatingManitoGuess.value = true;
  manitoGuessError.value = "";
  try {
    const response = await api.post(`/teams/${props.teamCode}/admin/manito-guess/`);
    manitoGuess.value = response.data;
  } catch (error) {
    if (error.response?.status === 409) await loadManitoGuess();
    manitoGuessError.value = error.response?.data?.detail || "마니또 맞추기 퀴즈를 생성하지 못했습니다.";
  } finally {
    isCreatingManitoGuess.value = false;
  }
}

function handleQuizChanged(event) {
  if (!event.detail?.team_code || event.detail.team_code === props.teamCode) loadManitoGuess();
}

async function updatePlannedEnd(confirmQuizCollision = false) {
  if (!plannedEndDate.value) {
    plannedEndError.value = "종료 예정일을 입력해 주세요.";
    return;
  }

  plannedEndError.value = "";
  isSavingPlannedEnd.value = true;
  try {
    const response = await api.patch(
      `/teams/${props.teamCode}/admin/planned-end/`,
      {
        planned_end_date: plannedEndDate.value,
        planned_end_timezone: browserTimeZone,
        confirm_quiz_collision: confirmQuizCollision,
      },
    );
    dashboard.value.planned_end_date = response.data.planned_end_date;
    dashboard.value.planned_end_timezone = response.data.planned_end_timezone;
    plannedEndDate.value = response.data.planned_end_date;
  } catch (error) {
    if (
      error.response?.status === 409
      && error.response?.data?.code === "QUIZ_COLLISION_CONFIRMATION_REQUIRED"
      && !confirmQuizCollision
      && window.confirm("변경한 종료 예정일이 이미 풀이 중인 비밀 퀴즈 회차와 겹칩니다. 그래도 저장할까요?")
    ) {
      await updatePlannedEnd(true);
      return;
    }
    plannedEndError.value =
      error.response?.data?.detail ||
      error.response?.data?.planned_end_timezone?.[0] ||
      "종료 예정일을 저장하지 못했습니다.";
  } finally {
    isSavingPlannedEnd.value = false;
  }
}

async function updateRevealMode() {
  revealModeError.value = "";
  isSavingRevealMode.value = true;
  try {
    const response = await api.patch(
      `/teams/${props.teamCode}/admin/reveal-mode/`,
      { reveal_mode: revealMode.value },
    );
    dashboard.value.reveal_mode = response.data.reveal_mode;
    dashboard.value.reveal_status = response.data.reveal_status;
  } catch (error) {
    revealModeError.value = error.response?.data?.detail || "결과 공개 방식을 저장하지 못했습니다.";
  } finally {
    isSavingRevealMode.value = false;
  }
}

async function updateLowScoreReveal() {
  if (!Number.isInteger(lowScoreRevealIntervalDays.value) || lowScoreRevealIntervalDays.value < 1) {
    lowScoreRevealError.value = "공개 주기는 1일 이상이어야 합니다.";
    return;
  }
  if (
    !Number.isInteger(lowScoreRevealPercentage.value)
    || lowScoreRevealPercentage.value < 1
    || lowScoreRevealPercentage.value > 50
  ) {
    lowScoreRevealError.value = "하위 비율은 1% 이상 50% 이하여야 합니다.";
    return;
  }

  lowScoreRevealError.value = "";
  lowScoreRevealStatus.value = "";
  isSavingLowScoreReveal.value = true;
  try {
    const response = await api.patch(
      `/teams/${props.teamCode}/admin/low-score-reveal/`,
      {
        enabled: lowScoreRevealEnabled.value,
        interval_days: lowScoreRevealIntervalDays.value,
        percentage: lowScoreRevealPercentage.value,
        timezone: browserTimeZone,
      },
    );
    Object.assign(dashboard.value, response.data);
    syncLowScoreRevealSettings(response.data);
    lowScoreRevealStatus.value = lowScoreRevealEnabled.value
      ? "하위 활동 참여자 공개 일정을 저장했어요."
      : "하위 활동 참여자 공개를 껐어요.";
  } catch (error) {
    lowScoreRevealError.value =
      error.response?.data?.detail
      || error.response?.data?.interval_days?.[0]
      || error.response?.data?.percentage?.[0]
      || error.response?.data?.timezone?.[0]
      || "하위 활동 참여자 공개 설정을 저장하지 못했습니다.";
  } finally {
    isSavingLowScoreReveal.value = false;
  }
}

function openRulesEditor() {
  rulesDraft.value = dashboard.value?.rules || "";
  rulesError.value = "";
  showRulesModal.value = true;
}

async function updateTeamRules() {
  rulesError.value = "";
  isSavingRules.value = true;
  try {
    const response = await api.patch(
      `/teams/${props.teamCode}/admin/rules/`,
      { rules: rulesDraft.value },
    );
    dashboard.value.rules = response.data.rules;
    showRulesModal.value = false;
  } catch (error) {
    rulesError.value = error.response?.data?.detail || error.response?.data?.rules?.[0] || "팀 규칙을 저장하지 못했습니다.";
  } finally {
    isSavingRules.value = false;
  }
}

function openAnnouncementModal() {
  announcementMessage.value = "";
  announcementError.value = "";
  showAnnouncementModal.value = true;
}

async function sendAnnouncement() {
  if (!announcementMessage.value.trim()) {
    announcementError.value = "알림 내용을 입력해 주세요.";
    return;
  }

  announcementError.value = "";
  isSendingAnnouncement.value = true;
  try {
    const response = await api.post(
      `/teams/${props.teamCode}/admin/announcement/`,
      { message: announcementMessage.value.trim() },
    );
    announcementStatus.value = `${response.data.sent_count}명에게 팀 알림을 보냈어요.`;
    showAnnouncementModal.value = false;
  } catch (error) {
    announcementError.value = error.response?.data?.detail || error.response?.data?.message?.[0] || "팀 알림을 보내지 못했습니다.";
  } finally {
    isSendingAnnouncement.value = false;
  }
}

async function resetClaim(participant) {
  if (!window.confirm(`${participant.display_name} 님의 연결을 해제할까요?`)) {
    return;
  }

  errorMessage.value = "";
  try {
    await api.post(
      `/teams/${props.teamCode}/admin/reset-claim/`,
      { participant_id: participant.id },
    );
    await loadDashboard();
  } catch (error) {
    errorMessage.value = error.response?.data?.detail || "연결을 해제하지 못했습니다.";
  }
}

function keepConfirmationFocus(event) {
  const controls = event.currentTarget.querySelectorAll("input:enabled, button:enabled");
  const first = controls[0];
  const last = controls[controls.length - 1];
  if (event.shiftKey && event.target === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && event.target === last) {
    event.preventDefault();
    first.focus();
  }
}

async function endGame() {
  if (!isConfirmationCodeMatched.value) {
    confirmationError.value = "팀 코드를 대소문자까지 정확히 입력해 주세요.";
    return;
  }

  errorMessage.value = "";
  confirmationError.value = "";
  isLoading.value = true;
  try {
    const { data } = await api.post(
      `/teams/${props.teamCode}/admin/end/`,
      { confirmation_code: confirmationCode.value },
    );
    endDialog.value.close();
    if (data.reveal_mode === "ADMIN") {
      await loadDashboard();
      return;
    }
    const name = data.claim_status === "CLAIMED" ? "team-reveal" : "team-leaderboard";
    await router.replace({ name, params: { teamCode: props.teamCode } });
  } catch (error) {
    confirmationError.value = error.response?.data?.detail || error.response?.data?.confirmation_code?.[0] || "게임을 종료하지 못했습니다.";
  } finally {
    isLoading.value = false;
  }
}

async function releaseManualResults() {
  releaseError.value = "";
  isLoading.value = true;
  try {
    await api.post(`/teams/${props.teamCode}/admin/release-results/`);
    releaseDialog.value.close();
    await loadDashboard();
  } catch (error) {
    releaseError.value = error.response?.data?.detail || error.response?.data?.confirmation_code?.[0] || "결과를 공개하지 못했습니다.";
  } finally {
    isLoading.value = false;
  }
}

onMounted(() => {
  loadDashboard();
  loadManitoGuess();
  window.addEventListener("realtime-quiz-changed", handleQuizChanged);
});
onUnmounted(() => {
  window.removeEventListener("realtime-quiz-changed", handleQuizChanged);
  document.body.style.overflow = previousBodyOverflow;
});
</script>

<template>
  <section class="p-5">
    <div class="flex items-start justify-between gap-3">
      <div>
        <h1 class="text-xl font-bold text-slate-900">팀 관리자 대시보드</h1>
        <p class="mt-1 text-sm text-slate-600">{{ teamCode }}</p>
      </div>
      <button
        type="button"
        class="rounded-xl bg-amber-100 p-3 text-amber-800 transition hover:bg-amber-200 disabled:opacity-50"
        :disabled="!dashboard || dashboard.status !== 'ACTIVE'"
        aria-label="참여자에게 팀 알림 보내기"
        title="팀 알림 보내기"
        @click="openAnnouncementModal"
      >
        <svg class="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
          <path d="M4 11v2a2 2 0 0 0 2 2h1l2 4h2l-1.5-4H15l4 3V6l-4 3H6a2 2 0 0 0-2 2Z" stroke-linejoin="round" />
          <path d="M19 9.5a3.5 3.5 0 0 1 0 5" stroke-linecap="round" />
        </svg>
      </button>
    </div>
    <p v-if="announcementStatus" class="mt-3 text-sm font-medium text-emerald-700" role="status">{{ announcementStatus }}</p>

    <div v-if="dashboard" class="mt-6 space-y-6">
      <RouterLink
        :to="{ name: 'admin-team-quiz', params: { teamCode } }"
        class="flex items-center justify-between rounded-2xl bg-amber-50 p-5 ring-1 ring-amber-200 transition hover:bg-amber-100"
      >
        <span><span class="block font-extrabold text-slate-900">비밀 퀴즈 설정</span><span class="mt-1 block text-xs leading-5 text-slate-600">퀴즈 모드, 일정, 공통 질문과 진행 현황을 관리합니다.</span></span>
        <span class="text-xl text-amber-700" aria-hidden="true">→</span>
      </RouterLink>
      <div class="rounded-2xl bg-gradient-to-br from-amber-50 to-orange-50 p-5 ring-1 ring-amber-100">
        <div class="flex items-end justify-between">
          <p class="font-semibold text-slate-900">참여 확인 현황</p>
          <p class="text-sm text-slate-700">
            {{ dashboard.claimed_count }} / {{ dashboard.total_count }}명
          </p>
        </div>
        <div class="mt-3 h-3 overflow-hidden rounded-full bg-white shadow-inner">
          <div class="h-full rounded-full bg-gradient-to-r from-amber-400 to-orange-500 transition-all duration-500" :style="{ width: `${progressPercent}%` }" />
        </div>
        <p class="mt-2 text-right text-xs text-slate-500">{{ progressPercent }}% 완료</p>
        <div class="mt-4 grid grid-cols-2 gap-2">
          <button
            type="button"
            class="rounded-xl border border-amber-200 bg-white px-3 py-2.5 text-sm font-bold text-slate-700"
            @click="showParticipantModal = true"
          >
            참여자 관리
          </button>
          <button
            type="button"
            class="rounded-xl border border-amber-200 bg-white px-3 py-2.5 text-sm font-bold text-slate-700 disabled:opacity-50"
            :disabled="dashboard.status !== 'ACTIVE'"
            @click="openRulesEditor"
          >
            팀 규칙 수정
          </button>
        </div>
      </div>

      <form class="rounded-xl border border-slate-200 p-4" @submit.prevent="updatePlannedEnd()">
        <div class="flex items-center justify-between gap-3">
          <h2 class="font-semibold text-slate-900">게임 종료 예정일</h2>
          <span class="text-xs text-slate-400">{{ browserTimeZone }}</span>
        </div>
        <input
          v-model="plannedEndDate"
          type="date"
          class="mt-3 w-full rounded-xl border border-slate-300 px-3 py-2.5"
          :disabled="dashboard.status !== 'ACTIVE' || isSavingPlannedEnd"
        />
        <p class="mt-2 text-xs leading-5 text-slate-500">
          해당 날짜의 자정부터 D-Day!로 표시됩니다. 실제 게임 종료는 아래 종료 버튼으로만 진행됩니다.
        </p>
        <p v-if="plannedEndError" class="mt-2 text-sm text-red-600">{{ plannedEndError }}</p>
        <button
          type="submit"
          class="mt-3 w-full rounded-xl border border-slate-900 px-4 py-2.5 text-sm font-semibold text-slate-900 disabled:opacity-50"
          :disabled="dashboard.status !== 'ACTIVE' || isSavingPlannedEnd"
        >
          {{ isSavingPlannedEnd ? "저장 중..." : "종료 예정일 저장" }}
        </button>
      </form>

      <form class="rounded-xl border border-slate-200 p-4" @submit.prevent="updateLowScoreReveal">
        <div class="flex items-start justify-between gap-4">
          <div>
            <h2 class="font-semibold text-slate-900">하위 활동 참여자 정기 공개</h2>
            <p class="mt-2 text-xs leading-5 text-slate-500">
              설정한 비율만큼 점수가 낮은 참여자의 실제 이름을 모든 참여자에게 알립니다.
            </p>
          </div>
          <label class="relative mt-0.5 inline-flex cursor-pointer items-center">
            <input
              v-model="lowScoreRevealEnabled"
              type="checkbox"
              class="peer sr-only"
              :disabled="dashboard.status !== 'ACTIVE' || isSavingLowScoreReveal"
              @change="applyInitialLowScoreRevealDefaults"
            />
            <span class="h-6 w-11 rounded-full bg-slate-300 transition peer-checked:bg-rose-500 peer-disabled:opacity-50 after:absolute after:left-0.5 after:top-0.5 after:h-5 after:w-5 after:rounded-full after:bg-white after:transition peer-checked:after:translate-x-5" />
            <span class="sr-only">하위 활동 참여자 정기 공개 사용</span>
          </label>
        </div>

        <div class="mt-4 grid grid-cols-2 gap-3">
          <label class="text-sm font-semibold text-slate-700">
            공개 주기
            <span class="mt-2 flex items-center gap-2">
              <input
                v-model.number="lowScoreRevealIntervalDays"
                type="number"
                min="1"
                class="min-w-0 flex-1 rounded-xl border border-slate-300 px-3 py-2.5"
                :disabled="!lowScoreRevealEnabled || dashboard.status !== 'ACTIVE' || isSavingLowScoreReveal"
              />
              <span class="shrink-0 text-sm text-slate-500">일</span>
            </span>
          </label>
          <label class="text-sm font-semibold text-slate-700">
            하위 비율
            <span class="mt-2 flex items-center gap-2">
              <input
                v-model.number="lowScoreRevealPercentage"
                type="number"
                min="1"
                max="50"
                class="min-w-0 flex-1 rounded-xl border border-slate-300 px-3 py-2.5"
                :disabled="!lowScoreRevealEnabled || dashboard.status !== 'ACTIVE' || isSavingLowScoreReveal"
              />
              <span class="shrink-0 text-sm text-slate-500">%</span>
            </span>
          </label>
        </div>

        <p v-if="lowScoreRevealEnabled" class="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-xs leading-5 text-rose-700">
          매번 {{ lowScoreRevealCount }}명의 명단이 공개됩니다💀
        </p>
        <p v-if="lowScoreRevealError" class="mt-2 text-sm text-red-600">{{ lowScoreRevealError }}</p>
        <p v-if="lowScoreRevealStatus" class="mt-2 text-sm text-emerald-700" role="status">{{ lowScoreRevealStatus }}</p>
        <button
          type="submit"
          class="mt-3 w-full rounded-xl border border-slate-900 px-4 py-2.5 text-sm font-semibold text-slate-900 disabled:opacity-50"
          :disabled="dashboard.status !== 'ACTIVE' || isSavingLowScoreReveal"
        >
          {{ isSavingLowScoreReveal ? "저장 중..." : "정기 공개 설정 저장" }}
        </button>
      </form>

      <form class="rounded-xl border border-slate-200 p-4" @submit.prevent="updateRevealMode">
        <h2 class="font-semibold text-slate-900">게임 종료 후 결과 공개 방식</h2>
        <p class="mt-2 text-xs leading-5 text-slate-500">진행 중인 팀에서만 변경할 수 있으며, 게임 종료 후에는 잠깁니다.</p>
        <label class="mt-3 flex cursor-pointer gap-3 rounded-lg p-2 hover:bg-slate-50">
          <input v-model="revealMode" value="AUTO" type="radio" :disabled="dashboard.status !== 'ACTIVE' || isSavingRevealMode" />
          <span>
            <span class="block text-sm font-semibold text-slate-800">참가자에게 자동 공개</span>
            <span class="mt-1 block text-xs leading-5 text-slate-500">게임 종료 후 모든 참가자가 앱에서 자신의 결과를 확인합니다.</span>
          </span>
        </label>
        <label class="mt-2 flex cursor-pointer gap-3 rounded-lg p-2 hover:bg-slate-50">
          <input v-model="revealMode" value="ADMIN" type="radio" :disabled="dashboard.status !== 'ACTIVE' || isSavingRevealMode" />
          <span>
            <span class="block text-sm font-semibold text-slate-800">관리자가 외부에서 공개</span>
            <span class="mt-1 block text-xs leading-5 text-slate-500">종료 후 관리자만 전체 배정표를 확인하고, 외부 행사 뒤 결과를 열 수 있습니다.</span>
          </span>
        </label>
        <p v-if="revealModeError" class="mt-2 text-sm text-red-600">{{ revealModeError }}</p>
        <button
          type="submit"
          class="mt-3 w-full rounded-xl border border-slate-900 px-4 py-2.5 text-sm font-semibold text-slate-900 disabled:opacity-50"
          :disabled="dashboard.status !== 'ACTIVE' || isSavingRevealMode || revealMode === dashboard.reveal_mode"
        >
          {{ isSavingRevealMode ? "저장 중..." : "결과 공개 방식 저장" }}
        </button>
      </form>

      <section class="rounded-xl border border-amber-200 bg-amber-50 p-4" aria-labelledby="manito-guess-title">
        <h2 id="manito-guess-title" class="font-semibold text-slate-900">마니또 맞추기 퀴즈 생성</h2>
        <p class="mt-2 text-xs leading-5 text-slate-600">이 버튼을 클릭하면, 모든 참여자들에게 '당신이 생각하는 마니또는? ' 내용의 퀴즈가 생성됩니다. 이 버튼은 게임 중 단 한번만 클릭할 수 있으니, 게임 후반부에 신중하게 클릭해 주세요!</p>
        <div v-if="manitoGuess?.created" class="mt-4 text-sm" role="status">
          <p class="font-bold text-emerald-700">생성 완료 · {{ manitoGuess.submitted_count }} / {{ manitoGuess.total_count }}명 제출</p>
          <p class="mt-3 font-semibold text-slate-700">미제출 참가자</p>
          <ul v-if="manitoGuess.pending_names.length" class="mt-2 flex flex-wrap gap-2">
            <li v-for="(name, index) in manitoGuess.pending_names" :key="index" class="rounded-lg bg-white px-3 py-1.5 text-slate-700">{{ name }}</li>
          </ul>
          <p v-else class="mt-2 text-slate-600">모든 참가자가 답안을 제출했습니다.</p>
        </div>
        <button
          v-else
          type="button"
          class="mt-3 w-full rounded-xl bg-amber-400 px-4 py-2.5 text-sm font-semibold text-amber-950 disabled:opacity-50"
          :disabled="dashboard.status !== 'ACTIVE' || !manitoGuess?.can_create || isCreatingManitoGuess"
          @click="createManitoGuess"
        >
          {{ isCreatingManitoGuess ? "생성 중..." : "마니또 맞추기 퀴즈 생성" }}
        </button>
        <p v-if="manitoGuessError" class="mt-2 text-sm text-red-600" role="alert">{{ manitoGuessError }}</p>
        <button v-if="manitoGuessError" type="button" class="mt-2 text-sm font-bold text-amber-800 underline" @click="loadManitoGuess">현황 다시 불러오기</button>
      </section>

      <button
        type="button"
        class="w-full rounded-xl bg-red-600 px-4 py-3 font-semibold text-white disabled:opacity-50"
        :disabled="dashboard.status !== 'ACTIVE'"
        @click="confirmationCode = ''; confirmationError = ''; endDialog.showModal(); showEndModal = true"
      >
        게임 종료하기
      </button>

      <div
        v-if="dashboard.reveal_assignments"
        class="rounded-xl border border-amber-200 bg-amber-50 p-4"
      >
        <h2 class="font-semibold text-slate-900">외부 공개용 전체 배정표</h2>
        <p class="mt-1 text-xs leading-5 text-slate-600">
          관리자만 볼 수 있습니다. 이 정보를 바탕으로 플랫폼 외부에서 결과를 공개해 주세요.
        </p>
        <div class="mt-3 grid grid-cols-[1fr_auto_1fr] items-center gap-3 rounded-t-lg border border-b-0 border-amber-200 bg-amber-100 px-3 py-2 text-xs font-bold text-amber-900">
          <span>마니또</span>
          <span aria-hidden="true">→</span>
          <span class="text-right">마니또가 챙겨준 사람</span>
        </div>
        <ul class="divide-y divide-amber-200 rounded-b-lg border border-amber-200 bg-white">
          <li
            v-for="assignment in dashboard.reveal_assignments"
            :key="assignment.from_name"
            class="grid grid-cols-[1fr_auto_1fr] items-center gap-3 px-3 py-2 text-sm"
          >
            <span class="font-medium text-slate-800">{{ assignment.from_name }}</span>
            <span class="text-slate-400">→</span>
            <span class="text-right font-medium text-slate-800">{{ assignment.to_name }}</span>
          </li>
        </ul>
        <button
          v-if="canReleaseManualResults"
          type="button"
          class="mt-4 w-full rounded-xl bg-violet-600 px-4 py-3 text-sm font-bold text-white disabled:opacity-50"
          :disabled="isLoading"
          @click="releaseError = ''; releaseDialog.showModal(); showReleaseModal = true"
        >
          모든 결과 확인 완료 · 참가자에게 공개하기
        </button>
        <p v-else-if="dashboard.reveal_status === 'MANUAL_RELEASED'" class="mt-4 text-center text-sm font-bold text-emerald-700">
          참가자에게 결과를 공개했습니다.
        </p>
      </div>
    </div>

    <p v-if="errorMessage" class="mt-4 text-sm text-red-600">{{ errorMessage }}</p>

    <div
      v-if="showParticipantModal"
      class="fixed inset-0 z-50 flex items-end bg-slate-950/45 p-4 sm:items-center"
      role="dialog"
      aria-modal="true"
      aria-labelledby="participant-management-title"
    >
      <div class="mx-auto max-h-[85dvh] w-full max-w-md overflow-y-auto overscroll-contain rounded-2xl bg-white p-5 shadow-xl">
        <div class="flex items-start justify-between gap-3">
          <div>
            <p class="text-sm font-bold text-amber-600">{{ dashboard.claimed_count }} / {{ dashboard.total_count }}명 확인 완료</p>
            <h2 id="participant-management-title" class="mt-1 text-lg font-bold text-slate-900">참여자 관리</h2>
          </div>
          <button
            type="button"
            class="rounded-lg p-2 text-slate-500 hover:bg-slate-100"
            aria-label="참여자 관리 닫기"
            @click="showParticipantModal = false"
          >
            ✕
          </button>
        </div>

        <div class="mt-5">
          <h3 class="font-semibold text-slate-900">아직 입장하지 않은 참여자</h3>
          <p v-if="!dashboard.unclaimed_names.length" class="mt-2 rounded-xl bg-slate-50 px-4 py-3 text-sm text-slate-500">모두 확인했습니다.</p>
          <ul v-else class="mt-2 divide-y divide-slate-200 rounded-xl border border-slate-200">
            <li v-for="name in dashboard.unclaimed_names" :key="name" class="px-4 py-3 text-sm text-slate-700">{{ name }}</li>
          </ul>
        </div>

        <div class="mt-5">
          <h3 class="font-semibold text-slate-900">확인 완료 참여자</h3>
          <ul class="mt-2 divide-y divide-slate-200 rounded-xl border border-slate-200">
            <li
              v-for="participant in dashboard.claimed_participants"
              :key="participant.id"
              class="flex items-center justify-between gap-3 px-4 py-3"
            >
              <div>
                <p class="text-sm font-medium text-slate-800">{{ participant.display_name }}</p>
                <p class="text-xs text-slate-500">카카오: {{ participant.claimed_by_nickname }}</p>
              </div>
              <button
                type="button"
                class="rounded-lg border border-red-300 px-3 py-1.5 text-xs font-semibold text-red-700 disabled:opacity-50"
                :disabled="dashboard.status !== 'ACTIVE'"
                @click="resetClaim(participant)"
              >
                연결 해제
              </button>
            </li>
          </ul>
        </div>
      </div>
    </div>

    <div
      v-if="showAnnouncementModal"
      class="fixed inset-0 z-50 flex items-end bg-slate-950/45 p-4 sm:items-center"
      role="dialog"
      aria-modal="true"
      aria-labelledby="announcement-title"
    >
      <form class="mx-auto max-h-[85dvh] w-full max-w-md overflow-y-auto overscroll-contain rounded-2xl bg-white p-5 shadow-xl" @submit.prevent="sendAnnouncement">
        <p class="text-sm font-bold text-amber-600">팀 공지</p>
        <h2 id="announcement-title" class="mt-1 text-lg font-bold text-slate-900">참여자에게 알림 보내기</h2>
        <p class="mt-2 text-sm leading-6 text-slate-600">본인 확인을 마친 참여자의 앱 내 알림함에 전달됩니다.</p>
        <textarea
          v-model="announcementMessage"
          rows="4"
          maxlength="255"
          class="mt-4 w-full rounded-xl border border-slate-300 px-3 py-3 text-sm leading-6 outline-none focus:border-amber-400 focus:ring-4 focus:ring-amber-100"
          placeholder="예: 오늘은 마니또에게 따뜻한 한마디를 건네 주세요!"
        />
        <p class="mt-1 text-right text-xs text-slate-400">{{ announcementMessage.length }} / 255</p>
        <p v-if="announcementError" class="mt-2 text-sm text-red-600" role="alert">{{ announcementError }}</p>
        <div class="mt-5 grid grid-cols-2 gap-3">
          <button
            type="button"
            class="rounded-xl border border-slate-300 px-4 py-3 text-sm font-semibold text-slate-700"
            @click="showAnnouncementModal = false; announcementError = ''"
          >
            취소
          </button>
          <button
            type="submit"
            class="rounded-xl bg-amber-400 px-4 py-3 text-sm font-bold text-amber-950 disabled:opacity-50"
            :disabled="isSendingAnnouncement"
          >
            {{ isSendingAnnouncement ? "보내는 중..." : "알림 보내기" }}
          </button>
        </div>
      </form>
    </div>

    <div
      v-if="showRulesModal"
      class="fixed inset-0 z-50 flex items-end bg-slate-950/45 p-4 sm:items-center"
      role="dialog"
      aria-modal="true"
      aria-labelledby="rules-editor-title"
    >
      <form class="mx-auto max-h-[85dvh] w-full max-w-md overflow-y-auto overscroll-contain rounded-2xl bg-white p-5 shadow-xl" @submit.prevent="updateTeamRules">
        <p class="text-sm font-bold text-amber-600">진행 중인 팀 설정</p>
        <h2 id="rules-editor-title" class="mt-1 text-lg font-bold text-slate-900">팀 규칙 수정</h2>
        <p class="mt-2 text-sm leading-6 text-slate-600">수정한 규칙은 팀 참여 화면과 팀 홈에 바로 표시됩니다.</p>
        <textarea
          v-model="rulesDraft"
          rows="10"
          maxlength="10000"
          class="mt-4 w-full rounded-xl border border-slate-300 px-3 py-3 text-sm leading-6 outline-none focus:border-amber-400 focus:ring-4 focus:ring-amber-100"
          placeholder="참여자에게 보여줄 팀 규칙을 작성해 주세요."
        />
        <p v-if="rulesError" class="mt-2 text-sm text-red-600" role="alert">{{ rulesError }}</p>
        <div class="mt-5 grid grid-cols-2 gap-3">
          <button
            type="button"
            class="rounded-xl border border-slate-300 px-4 py-3 text-sm font-semibold text-slate-700"
            @click="showRulesModal = false; rulesError = ''"
          >
            취소
          </button>
          <button
            type="submit"
            class="rounded-xl bg-amber-400 px-4 py-3 text-sm font-bold text-amber-950 disabled:opacity-50"
            :disabled="isSavingRules"
          >
            {{ isSavingRules ? "저장 중..." : "규칙 저장" }}
          </button>
        </div>
      </form>
    </div>

    <dialog
      ref="endDialog"
      class="fixed inset-x-0 bottom-4 top-auto mx-auto max-h-[85dvh] w-[calc(100%-2rem)] max-w-md overflow-y-auto rounded-2xl bg-white p-5 shadow-xl backdrop:bg-slate-950/45 sm:inset-y-0 sm:my-auto"
      aria-labelledby="end-game-title"
      @keydown.tab="keepConfirmationFocus"
      @cancel="isLoading && $event.preventDefault()"
      @close="showEndModal = false"
    >
      <form @submit.prevent="endGame">
        <p class="text-sm font-bold text-red-500">되돌릴 수 없는 작업</p>
        <h2 id="end-game-title" class="mt-1 text-lg font-bold text-slate-900">정말 게임을 종료할까요?</h2>
        <p v-if="dashboard?.reveal_mode === 'ADMIN'" class="mt-3 text-sm font-semibold leading-6 text-slate-800">
          종료하면 운영자만 전체 배정표를 봅니다. 참가자는 공개 대기 화면과 익명 순위표를 보며, 운영자가 공개하면 자신의 마니또와 실명·점수가 담긴 최종 순위를 확인합니다.
        </p>
        <p v-else class="mt-3 text-sm font-semibold leading-6 text-slate-800">
          종료 즉시 참가자들은 자신을 챙겨준 마니또와 모두의 실명·점수가 담긴 최종 순위를 확인합니다.
        </p>
        <p v-if="manitoGuess?.created !== false" class="mt-1 text-sm leading-6 text-slate-700">
          {{ manitoGuess?.created ? "참가자 결과가 공개되면" : "맞추기 퀴즈가 있다면 결과 공개 후" }} 모두가 맞추기 예측과 실제 마니또를 볼 수 있습니다.
        </p>
        <p class="mt-3 text-sm leading-6 text-slate-700">
          <template v-if="dashboard?.ended_team_auto_delete_enabled === true">종료 후 채팅 내역과 이미지는 7일간 보관된 뒤 삭제됩니다.</template>
          <template v-else>종료 후에도 팀과 채팅 내역은 기한 없이 보관됩니다. 사진은 종료 7일 후 삭제됩니다.</template>
        </p>
        <label for="end-team-code" class="mt-4 block text-sm font-semibold text-slate-800">팀 코드 <strong>{{ teamCode }}</strong>를 똑같이 입력하세요.</label>
        <input
          id="end-team-code"
          v-model="confirmationCode"
          autocomplete="off"
          class="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2.5"
          :aria-invalid="Boolean(confirmationCode && !isConfirmationCodeMatched)"
          :aria-describedby="confirmationCode && !isConfirmationCodeMatched ? 'end-code-error' : undefined"
          :placeholder="teamCode"
        />
        <p v-if="confirmationCode && !isConfirmationCodeMatched" id="end-code-error" class="mt-2 text-xs font-medium text-red-600">
          팀 코드가 일치하지 않습니다.
        </p>
        <p v-if="confirmationError" class="mt-2 text-sm text-red-600" role="alert">{{ confirmationError }}</p>
        <div class="mt-5 grid grid-cols-2 gap-3">
          <button
            type="button"
            class="rounded-xl border border-slate-300 px-4 py-3 font-semibold text-slate-700"
            :disabled="isLoading"
            @click="endDialog.close()"
          >
            취소
          </button>
          <button
            type="submit"
            class="rounded-xl bg-red-600 px-4 py-3 font-semibold text-white disabled:opacity-50"
            :disabled="!isConfirmationCodeMatched || isLoading"
          >
            종료하기
          </button>
        </div>
      </form>
    </dialog>

    <dialog
      ref="releaseDialog"
      class="fixed inset-x-0 bottom-4 top-auto mx-auto max-h-[85dvh] w-[calc(100%-2rem)] max-w-md overflow-y-auto rounded-2xl bg-white p-5 shadow-xl backdrop:bg-slate-950/45 sm:inset-y-0 sm:my-auto"
      aria-labelledby="release-results-title"
      @keydown.tab="keepConfirmationFocus"
      @cancel="isLoading && $event.preventDefault()"
      @close="showReleaseModal = false"
    >
      <form @submit.prevent="releaseManualResults">
        <p class="text-sm font-bold text-violet-600">전체 배정표 확인 완료</p>
        <h2 id="release-results-title" class="mt-1 text-lg font-bold text-slate-900">참가자에게 결과를 공개할까요?</h2>
        <p class="mt-3 text-sm leading-6 text-slate-700">
          공개하면 참가자들은 자신을 챙겨준 마니또와 모두의 실명·점수가 담긴 최종 순위를 확인합니다.
          <template v-if="manitoGuess?.created !== false">{{ manitoGuess?.created ? "맞추기 결과도 공개되어" : "맞추기 퀴즈가 있다면" }} 모두가 서로의 예측과 실제 마니또를 볼 수 있습니다.</template>
        </p>
        <p v-if="releaseError" class="mt-2 text-sm text-red-600" role="alert">{{ releaseError }}</p>
        <div class="mt-5 grid grid-cols-2 gap-3">
          <button
            type="button"
            class="rounded-xl border border-slate-300 px-4 py-3 font-semibold text-slate-700"
            :disabled="isLoading"
            @click="releaseDialog.close()"
          >
            아직 확인 중
          </button>
          <button
            type="submit"
            class="rounded-xl bg-violet-600 px-4 py-3 font-semibold text-white disabled:opacity-50"
            :disabled="isLoading"
          >
            결과 공개하기
          </button>
        </div>
      </form>
    </dialog>
  </section>
</template>
