<script setup>
import { onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import api from "../api";
import { clearLoginPath, consumeKakaoState, startKakaoLogin, storedLoginPath } from "../kakaoLogin";
import { useAuthStore } from "../stores/auth";

const route = useRoute();
const router = useRouter();
const auth = useAuthStore();
const errorMessage = ref("");
const redirect = storedLoginPath();
const returningToSettings = auth.isAuthenticated && redirect && router.resolve(redirect).name === "notification-settings";

function queryValue(value) {
  return Array.isArray(value) ? value[0] : value;
}

function retryLogin() {
  errorMessage.value = startKakaoLogin(redirect, returningToSettings);
}

async function returnToSettings(message) {
  clearLoginPath();
  await router.replace({ path: "/settings/notifications", state: { kakaoConsentMessage: message } });
}

onMounted(async () => {
  const code = queryValue(route.query.code);
  const returnedState = queryValue(route.query.state);
  const validState = consumeKakaoState(returnedState);
  const kakaoError = queryValue(route.query.error);

  if (kakaoError) {
    if (returningToSettings && validState) {
      await returnToSettings("메시지 전송 동의를 취소했어요. 카카오톡 알림이 꺼져 있어요.");
      return;
    }
    errorMessage.value = "카카오 로그인이 취소되었거나 승인되지 않았습니다.";
    return;
  }

  if (!code || !validState) {
    errorMessage.value = "유효하지 않은 카카오 로그인 요청입니다. 다시 시도해 주세요.";
    return;
  }

  try {
    const response = await api.post("/accounts/kakao/login/", {
      authorization_code: code,
    }, { skipAuthRefresh: true });

    if (returningToSettings && auth.kakaoProfile?.kakao_id != null
        && String(response.data.user.kakao_id) !== String(auth.kakaoProfile.kakao_id)) {
      await returnToSettings("현재 사용 중인 카카오 계정으로 메시지 전송에 동의해 주세요.");
      return;
    }
    auth.setAuthenticatedUser({
      accessToken: response.data.access,
      refreshToken: response.data.refresh,
      kakaoProfile: response.data.user,
    });
    if (returningToSettings) {
      if (!response.data.user.kakao_scopes?.includes("talk_message")) {
        await returnToSettings("메시지 전송에 동의하면 카카오톡 알림을 켤 수 있어요.");
        return;
      }
      try {
        await api.patch("/accounts/notification-settings/", { kakao_notification_enabled: true });
      } catch {
        await returnToSettings("메시지 전송 동의가 완료됐어요. 카카오톡 알림 설정을 확인해 주세요.");
        return;
      }
      await returnToSettings("카카오톡 알림을 켰어요.");
      return;
    }
    clearLoginPath();
    await router.replace(redirect || { name: "dashboard" });
  } catch (error) {
    errorMessage.value =
      error.response?.data?.detail ||
      "로그인 처리 중 오류가 발생했습니다. 다시 시도해 주세요.";
  }
});
</script>

<template>
  <section class="flex min-h-dvh items-center justify-center bg-gradient-to-b from-amber-50 via-white to-orange-50 px-6 py-10">
    <div class="w-full max-w-sm rounded-3xl border border-amber-100 bg-white px-6 py-8 text-center shadow-sm">
      <template v-if="!errorMessage">
        <span class="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-amber-100 text-amber-600" aria-hidden="true">
          <svg class="h-6 w-6 animate-spin" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
            <path d="M20 12a8 8 0 1 1-2.34-5.66" stroke-linecap="round" />
          </svg>
        </span>
        <p class="mt-5 text-lg font-extrabold text-slate-800">로그인 정보를 확인하고 있어요</p>
        <p class="mt-2 text-sm leading-6 text-slate-500" role="status">
          잠시만 기다리면 마이마니또로 안내할게요.
        </p>
      </template>
      <template v-else>
        <span class="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-rose-50 text-rose-500" aria-hidden="true">!</span>
        <p class="mt-5 text-lg font-extrabold text-slate-800">로그인을 완료하지 못했어요</p>
        <p class="mt-2 text-sm leading-6 text-rose-600" role="alert">{{ errorMessage }}</p>
        <button type="button" class="mt-5 min-h-12 w-full rounded-xl bg-[#FEE500] px-4 font-bold text-[#191919]" @click="retryLogin">
          {{ returningToSettings ? "메시지 전송 동의 다시 시도" : "카카오 로그인 다시 시도" }}
        </button>
        <button v-if="returningToSettings" type="button" class="mt-2 min-h-11 font-bold text-slate-700" @click="returnToSettings('')">
          알림 설정으로 돌아가기
        </button>
      </template>
    </div>
  </section>
</template>
