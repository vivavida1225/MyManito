<script setup>
import { ref } from "vue";
import { useRoute } from "vue-router";

import { startKakaoLogin, storedLoginPath } from "../kakaoLogin";
import introducingImage from "../assets/mani_introducing.webp";

const route = useRoute();
const loginError = ref("");

function loginWithKakao() {
  loginError.value = startKakaoLogin(route.query.redirect ?? storedLoginPath());
}
</script>

<template>
  <section class="flex min-h-dvh flex-col overflow-hidden bg-gradient-to-b from-amber-50 via-white to-orange-50 px-6 py-10">
    <div class="mx-auto w-full max-w-sm text-center">
      <p class="text-sm font-bold tracking-widest text-amber-500">MY MANITO</p>
      <h1 class="mt-3 text-3xl font-extrabold tracking-tight text-slate-800">
        마음을 전하는<br />
        <span class="text-amber-500">익명 마니또</span>
      </h1>
      <p class="mt-4 text-sm leading-6 text-slate-500">
        설렘은 지키고, 마음은 더 가까이.<br />
        친구들과 특별한 마니또를 시작해 보세요.
      </p>
    </div>

    <div class="flex flex-1 items-center justify-center py-6">
      <img
        :src="introducingImage"
        alt="마니또를 소개하는 다람쥐 마니"
        class="w-full max-w-xs drop-shadow-sm"
      />
    </div>

    <div class="mx-auto w-full max-w-sm">
      <button
        type="button"
        class="flex min-h-14 w-full items-center justify-center gap-2 rounded-2xl bg-[#FEE500] px-4 py-3 font-bold text-[#191919] shadow-sm transition hover:bg-[#f6dc00] focus:outline-none focus:ring-4 focus:ring-[#FEE500]/50 active:scale-[0.98]"
        @click="loginWithKakao"
      >
        <svg class="h-5 w-5" viewBox="0 0 24 24" aria-hidden="true">
          <path fill="currentColor" d="M12 3C6.48 3 2 6.5 2 10.82c0 2.8 1.82 5.26 4.55 6.65l-.92 3.4c-.08.3.26.54.52.37l4.06-2.68c.58.08 1.18.12 1.79.12 5.52 0 10-3.5 10-7.82S17.52 3 12 3Z" />
        </svg>
        카카오 로그인으로 시작하기
      </button>
      <p v-if="loginError" class="mt-3 text-center text-sm text-red-600" role="alert">
        {{ loginError }}
      </p>
    </div>

  </section>
</template>
