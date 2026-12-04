<script setup>
import { computed, onMounted, onUnmounted, ref } from "vue";

import api from "../api";
import { getDefaultProfileImage } from "../assets/profiles/index.js";
import waitingImage from "../assets/mani_waiting.webp";
import { counterpartDisplayName } from "../chatRoomDisplay";

const rooms = ref([]);
const feedbackRooms = ref([]);
const errorMessage = ref("");
const isLoading = ref(true);
const hasRooms = computed(() => rooms.value.length > 0 || feedbackRooms.value.length > 0);
const groups = computed(() => ["내가 챙겨줄 사람", "나를 챙겨주는 마니또"].map((title) => ({
  title, rooms: rooms.value.filter((room) => room.relationship_label === title),
})).filter((group) => group.rooms.length));
let requestNumber = 0;

async function loadRooms() {
  const request = ++requestNumber;
  errorMessage.value = "";
  isLoading.value = true;
  try {
    const response = await api.get("/chat/rooms/");
    if (request !== requestNumber) return;
    rooms.value = response.data.rooms;
    feedbackRooms.value = response.data.feedback_rooms || [];
  } catch (error) {
    if (request !== requestNumber) return;
    errorMessage.value =
      error.response?.data?.detail || "채팅방 목록을 불러오지 못했습니다.";
  } finally {
    if (request === requestNumber) isLoading.value = false;
  }
}

onMounted(() => {
  loadRooms();
  window.addEventListener("realtime-chat-rooms-changed", loadRooms);
});

onUnmounted(() => {
  window.removeEventListener("realtime-chat-rooms-changed", loadRooms);
});
</script>

<template>
  <section class="p-5 pb-10">
    <div class="flex items-start justify-between gap-3">
      <div>
        <p class="text-sm font-bold text-amber-500">두근두근 익명 대화</p>
        <h1 class="mt-1 text-2xl font-extrabold text-slate-800">마니또 채팅</h1>
      </div>
      <button
        type="button"
        class="rounded-xl bg-white px-3 py-2 text-sm font-bold text-slate-600 shadow-sm ring-1 ring-slate-100 disabled:opacity-50"
        :disabled="isLoading"
        @click="loadRooms"
      >
        {{ errorMessage ? "다시 시도" : "새로고침" }}
      </button>
    </div>

    <p v-if="errorMessage" class="mt-4 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-800" role="alert">
      {{ errorMessage }} {{ hasRooms ? "마지막으로 불러온 목록을 표시하고 있어요." : "" }}
    </p>
    <p v-if="isLoading && !hasRooms" role="status" class="py-16 text-center text-sm text-slate-500">채팅방을 불러오고 있어요...</p>

    <div v-else-if="hasRooms" class="mt-7 space-y-7">
      <div v-for="group in groups" :key="group.title">
        <h2 class="text-base font-bold text-slate-800">{{ group.title }}</h2>
        <div class="mt-3 space-y-3">
          <RouterLink
            v-for="room in group.rooms"
            :key="room.room_id"
            :to="{ name: 'chat-room', params: { roomId: room.room_id } }"
            class="block rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-100 transition hover:ring-amber-200"
          >
            <div class="flex items-center gap-3">
              <img
                v-if="!room.counterpart_claimed"
                :src="waitingImage"
                alt="기다리고 있는 마니"
                class="h-12 w-12 rounded-full object-cover object-top"
              />
              <img
                v-else-if="room.counterpart_profile_image_url"
                :src="room.counterpart_profile_image_url"
                alt="상대방 익명 프로필"
                class="h-12 w-12 rounded-full object-cover"
              />
              <img
                v-else
                :src="getDefaultProfileImage(room.counterpart_avatar_key)"
                alt="상대방 익명 프로필"
                class="h-12 w-12 rounded-full object-contain"
              />

              <div class="min-w-0 flex-1">
                <p class="font-bold text-slate-800">{{ counterpartDisplayName(room) || room.relationship_label }}</p>
                <p v-if="room.counterpart_claimed" class="mt-1 truncate text-sm text-slate-500">{{ room.latest_message_preview }}</p>
                <p v-else class="mt-1 text-sm font-medium text-amber-600">상대방이 아직 확인하지 않았어요</p>
              </div>

              <div class="flex shrink-0 flex-col items-end gap-2">
                <span class="text-xs font-semibold text-slate-400">{{ room.team_code }}</span>
                <span v-if="room.unread_count" class="min-w-5 rounded-full bg-rose-500 px-1.5 py-0.5 text-center text-xs font-bold text-white">{{ room.unread_count }}</span>
              </div>
            </div>
          </RouterLink>
        </div>
      </div>

      <div v-if="feedbackRooms.length">
        <h2 class="text-base font-bold text-slate-800">개발자 피드백</h2>
        <div class="mt-3 space-y-3">
          <RouterLink
            v-for="room in feedbackRooms"
            :key="room.thread_id"
            :to="{ name: 'feedback-room', params: { threadId: room.thread_id } }"
            class="block rounded-2xl bg-sky-50 p-4 shadow-sm ring-1 ring-sky-100 transition hover:ring-sky-300"
          >
            <div class="flex items-center gap-3">
              <span class="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-white text-xl shadow-sm" aria-hidden="true">💬</span>
              <div class="min-w-0 flex-1">
                <p class="font-bold text-slate-800">{{ room.title }}</p>
                <p class="mt-1 truncate text-sm text-slate-500">{{ room.latest_message_preview }}</p>
              </div>
              <span v-if="room.unread_count" class="min-w-5 rounded-full bg-rose-500 px-1.5 py-0.5 text-center text-xs font-bold text-white">{{ room.unread_count }}</span>
            </div>
          </RouterLink>
        </div>
      </div>
    </div>

    <div v-else-if="!errorMessage" class="mt-10 text-center">
      <img :src="waitingImage" alt="기다리고 있는 마니" class="mx-auto w-40" />
      <p class="mt-2 text-sm leading-6 text-slate-500">참여 중인 채팅방이 없어요.<br />팀에서 본인 확인을 마치면 대화를 시작할 수 있어요.</p>
    </div>
  </section>
</template>
