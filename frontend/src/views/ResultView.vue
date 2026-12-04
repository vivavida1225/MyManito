<script setup>
import { onMounted, onUnmounted, ref } from "vue";
import confetti from "canvas-confetti";

import api from "../api";
import celebratingImage from "../assets/mani_celebrating.webp";
import waitingImage from "../assets/mani_waiting.webp";

const props = defineProps({
  teamCode: {
    type: String,
    required: true,
  },
});

const result = ref(null);
const errorMessage = ref("");
const isExternalReveal = ref(false);
let secondConfettiTimer;

function celebrate() {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    return;
  }

  const options = {
    particleCount: 90,
    spread: 80,
    startVelocity: 32,
    scalar: 0.85,
    origin: { y: 0.58 },
  };
  confetti({ ...options, origin: { x: 0.25, y: 0.58 } });
  secondConfettiTimer = window.setTimeout(() => {
    confetti({ ...options, origin: { x: 0.75, y: 0.58 } });
  }, 240);
}

onMounted(async () => {
  try {
    const response = await api.get(`/teams/${props.teamCode}/result/`);
    result.value = response.data;
    celebrate();
  } catch (error) {
    isExternalReveal.value = error.response?.data?.reveal_mode === "ADMIN";
    errorMessage.value = error.response?.data?.detail || "결과를 불러오지 못했습니다.";
  }
});

onUnmounted(() => window.clearTimeout(secondConfettiTimer));
</script>

<template>
  <section class="result-screen flex min-h-[calc(100dvh-4rem)] items-center bg-gradient-to-b from-amber-100 via-rose-50 to-sky-100 p-[min(5vw,1.25rem)] text-center">
    <div v-if="result" class="w-full rounded-3xl bg-white/95 p-[min(5vw,1.5rem)] shadow-xl ring-1 ring-white sm:p-7">
      <p class="text-3xl" aria-hidden="true">🎉</p>
      <h1 class="mt-2 text-2xl font-extrabold text-slate-900">마니또 결과 공개</h1>
      <img :src="celebratingImage" alt="축하하는 마니" class="mx-auto mt-3 w-52" />

      <div class="mt-3 rounded-2xl bg-rose-50 px-4 py-5">
        <p class="text-sm font-semibold text-rose-700">나를 챙겨준 마니또는</p>
        <p class="mt-2 text-2xl font-extrabold text-rose-600"><span class="text-3xl">{{ result.cared_for_me }}</span> 님이었습니다!</p>
      </div>
      <section v-if="result.manito_guesses" class="mt-6 text-left" aria-labelledby="manito-guesses-title">
        <h2 id="manito-guesses-title" class="text-lg font-extrabold text-slate-900">마니또 맞추기 결과</h2>
        <div class="guess-results mt-3 overflow-hidden rounded-xl border border-rose-100">
          <table role="table" aria-labelledby="manito-guesses-title" class="w-full table-fixed text-sm">
            <thead role="rowgroup" class="bg-rose-50 text-slate-700">
              <tr role="row">
                <th role="columnheader" scope="col" class="w-[30%] break-words px-2 py-3">참가자</th>
                <th role="columnheader" scope="col" class="w-2/5 break-words px-2 py-3">예측과 판정</th>
                <th role="columnheader" scope="col" class="w-[30%] break-words px-2 py-3">실제 마니또</th>
              </tr>
            </thead>
            <tbody role="rowgroup" class="divide-y divide-rose-100 text-slate-700">
              <tr
                role="row"
                v-for="guess in result.manito_guesses"
                :key="guess.participant_id"
                :class="guess.is_correct === true ? 'bg-green-50' : guess.is_correct === false ? 'bg-red-50' : 'bg-white'"
              >
                <th role="rowheader" scope="row" class="break-words px-2 py-3 align-top font-semibold">
                  <span class="field-label" aria-hidden="true">참가자</span>{{ guess.participant_name }}
                </th>
                <td role="cell" class="break-words px-2 py-3 align-top">
                  <span class="field-label" aria-hidden="true">예측과 판정</span>
                  <span v-if="guess.prediction" class="block whitespace-pre-wrap">{{ guess.prediction }}</span>
                  <strong>{{ guess.is_correct === true ? "정답" : guess.is_correct === false ? "오답" : "미제출" }}</strong>
                </td>
                <td role="cell" class="break-words px-2 py-3 align-top">
                  <span class="field-label" aria-hidden="true">실제 마니또</span>{{ guess.manito_name }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
      <p class="mt-8 text-sm leading-6 text-slate-600">
        함께해 주셔서 고마워요!
      </p>
      <RouterLink
        :to="{ name: 'team-leaderboard', params: { teamCode } }"
        class="mt-5 inline-flex min-h-12 w-full items-center justify-center rounded-xl border-2 border-violet-200 bg-violet-50 px-4 py-3 text-sm font-bold text-violet-700 transition hover:bg-violet-100"
      >
        최종 리더보드 보기
      </RouterLink>
      <RouterLink
        :to="{ name: 'team-quiz', params: { teamCode } }"
        class="mt-3 inline-flex min-h-12 w-full items-center justify-center rounded-xl border-2 border-amber-200 bg-amber-50 px-4 py-3 text-sm font-bold text-amber-800 transition hover:bg-amber-100"
      >
        내 비밀 퀴즈 결과 보기
      </RouterLink>
      <RouterLink
        :to="{ name: 'dashboard' }"
        class="mt-3 inline-flex min-h-12 w-full items-center justify-center rounded-xl bg-slate-900 px-4 py-3 text-sm font-bold text-white transition hover:bg-slate-800"
      >
        메인으로 돌아가기
      </RouterLink>
    </div>
    <div v-else-if="isExternalReveal" class="w-full rounded-3xl bg-white/90 p-7 shadow-xl">
      <img :src="waitingImage" alt="기다리는 마니" class="mx-auto w-24 object-contain" />
      <h1 class="mt-4 text-2xl font-bold text-slate-900">결과 공개를 기다려 주세요</h1>
      <p class="mt-4 text-sm leading-6 text-slate-600">{{ errorMessage }}</p>
      <RouterLink
        :to="{ name: 'team-leaderboard', params: { teamCode } }"
        class="mt-5 inline-flex min-h-12 w-full items-center justify-center rounded-xl border-2 border-violet-200 bg-violet-50 px-4 py-3 text-sm font-bold text-violet-700 transition hover:bg-violet-100"
      >
        익명 리더보드 보기
      </RouterLink>
    </div>
    <p v-else-if="errorMessage" class="w-full text-sm text-red-700">{{ errorMessage }}</p>
    <p v-else class="w-full text-sm text-slate-600">결과를 준비하고 있습니다.</p>
  </section>
</template>

<style scoped>
.guess-results {
  container-type: inline-size;
}

.field-label {
  display: none;
}

@container (max-width: 19rem) {
  .guess-results thead {
    @apply sr-only;
  }

  .guess-results table,
  .guess-results tbody {
    display: block;
  }

  .guess-results tbody tr {
    display: grid;
    gap: 0.5rem;
    padding: 0.75rem;
  }

  .guess-results tbody :is(th, td) {
    min-width: 0;
    padding: 0;
    text-align: start;
  }

  .field-label {
    @apply block text-xs font-medium text-slate-600;
  }
}

@media (max-height: 700px) {
  .result-screen {
    align-items: flex-start;
    overflow-y: auto;
  }
}
</style>
