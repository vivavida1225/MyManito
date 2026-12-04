<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref } from "vue";
import { useRouter } from "vue-router";
import imageCompression from "browser-image-compression";

import api from "../api";
import celebratingImage from "../assets/mani_celebrating.webp";
import introducingOnlyImage from "../assets/mani_introducing_only.webp";
import messagingImage from "../assets/mani_messaging.webp";
import runningCardImage from "../assets/mani_running_card.webp";
import thinkingImage from "../assets/mani_thinking.webp";
import waitingImage from "../assets/mani_waiting.webp";
import { DEFAULT_PROFILE_OPTIONS } from "../assets/profiles";
import { counterpartDisplayName, showParticipantNameNotice } from "../chatRoomDisplay";
import ProfileSetupModal from "../components/ProfileSetupModal.vue";
import { useRealtimeStore } from "../stores/realtime";

const props = defineProps({
  roomId: {
    type: String,
    required: true,
  },
  isFeedback: {
    type: Boolean,
    default: false,
  },
});

const router = useRouter();
const realtime = useRealtimeStore();
const messages = ref([]);
const since = ref(null);
const content = ref("");
const imageFile = ref(null);
const fileInput = ref(null);
const messageList = ref(null);
const errorMessage = ref("");
const isFetching = ref(false);
const isSending = ref(false);
const isCompressing = ref(false);
const roomInfo = ref(null);
const chatProfile = ref(null);
const showProfileSetup = ref(false);
const profileError = ref("");
const isSavingProfile = ref(false);
const isEmoticonPickerOpen = ref(false);
const isLiking = ref(false);
const likeNextAvailableAt = ref(null);
const isProfileRequired = computed(
  () => !props.isFeedback && Boolean(chatProfile.value) && !chatProfile.value.my_profile?.nickname,
);
const canCompose = computed(() => Boolean(roomInfo.value && (props.isFeedback ||
  (roomInfo.value.counterpart_claimed && chatProfile.value?.my_profile?.nickname))));
const previousPath = router.options.history.state.back;
const hasAppBack = typeof previousPath === "string" && previousPath.startsWith("/") &&
  !previousPath.startsWith("//") && router.resolve(previousPath).meta.requiresAuth === true;

function leaveRoom() {
  if (hasAppBack) router.back();
  else router.replace({ name: "chat-list" });
}
let previousBodyOverflow = "";
const emoticons = [
  ...DEFAULT_PROFILE_OPTIONS,
  { key: "mani-celebrating", label: "축하하는 마니", image: celebratingImage },
  { key: "mani-introducing-only", label: "소개하는 마니", image: introducingOnlyImage },
  { key: "mani-messaging", label: "메시지 보내는 마니", image: messagingImage },
  { key: "mani-running-card", label: "선물 든 마니", image: runningCardImage },
  { key: "mani-thinking", label: "생각하는 마니", image: thinkingImage },
  { key: "mani-waiting", label: "기다리는 마니", image: waitingImage },
];
const emoticonImages = new Map(emoticons.map((emoticon) => [emoticon.key, emoticon.image]));

const IMAGE_COMPRESSION_OPTIONS = {
  maxSizeMB: 1,
  maxWidthOrHeight: 1024,
  initialQuality: 0.9,
  useWebWorker: true,
};

function messageEndpoint() {
  return props.isFeedback
    ? `/chat/feedback/${props.roomId}/messages/`
    : `/chat/${props.roomId}/messages/`;
}

function readEndpoint() {
  return props.isFeedback
    ? `/chat/feedback/${props.roomId}/read/`
    : `/chat/${props.roomId}/read/`;
}

async function markCurrentRoomAsRead() {
  try {
    await api.post(readEndpoint());
  } catch {
    // 읽음 처리 실패가 실시간 메시지 표시를 막지 않게 하고 다음 조회에서 재시도한다.
  }
}

function normalizeMessage(message) {
  return {
    ...message,
    sender: message.sender || (message.is_mine ? "me" : "other"),
    isPending: Boolean(message.isPending),
    isFailed: Boolean(message.isFailed),
    createdAt: message.createdAt || message.created_at,
  };
}

function sortMessages(messageItems) {
  return messageItems.sort((left, right) => {
    const createdAtDifference = new Date(left.createdAt).getTime() - new Date(right.createdAt).getTime();
    if (createdAtDifference !== 0) {
      return createdAtDifference;
    }
    return String(left.id).localeCompare(String(right.id), undefined, { numeric: true });
  });
}

function appendMessages(newMessages) {
  const existingIds = new Set(messages.value.map((message) => message.id));
  const additions = newMessages
    .filter((message) => !existingIds.has(message.id))
    .map(normalizeMessage);
  messages.value = sortMessages([...messages.value, ...additions]);
}

function updateSince(createdAt) {
  if (createdAt && (!since.value || new Date(createdAt) > new Date(since.value))) {
    since.value = createdAt;
  }
}

async function scrollToLatest() {
  await nextTick();
  if (messageList.value) {
    messageList.value.scrollTop = messageList.value.scrollHeight;
  }
}

async function loadMessages() {
  if (isFetching.value) {
    return;
  }

  isFetching.value = true;
  try {
    const response = await api.get(messageEndpoint(), {
      params: since.value ? { since: since.value } : undefined,
    });
    roomInfo.value = response.data.room;
    appendMessages(response.data.messages);
    updateSince(response.data.next_since);
    if (response.data.messages.length) {
      await scrollToLatest();
    }
  } catch (error) {
    errorMessage.value =
      error.response?.data?.detail || "메시지를 불러오지 못했습니다.";
  } finally {
    isFetching.value = false;
  }
}

async function loadProfile() {
  if (props.isFeedback) {
    return;
  }
  try {
    const response = await api.get(`/chat/${props.roomId}/profile/`);
    chatProfile.value = response.data;
    if (!response.data.my_profile?.nickname) {
      showProfileSetup.value = true;
    }
  } catch (error) {
    errorMessage.value = error.response?.data?.detail || "프로필 정보를 불러오지 못했습니다.";
  }
}

function openSettings() {
  profileError.value = "";
  showProfileSetup.value = true;
}

function retryRoomLoad() {
  errorMessage.value = "";
  if (!roomInfo.value) loadMessages();
  if (!chatProfile.value && !props.isFeedback) loadProfile();
}

function likeCooldownLabel() {
  if (!likeNextAvailableAt.value) {
    return "";
  }
  const remainingHours = Math.max(1, Math.ceil((new Date(likeNextAvailableAt.value).getTime() - Date.now()) / 3_600_000));
  return `다음 좋아요는 ${remainingHours}시간 뒤에 가능해요`;
}

async function likeRoom() {
  if (props.isFeedback || isLiking.value || roomInfo.value?.team_status !== "ACTIVE") {
    return;
  }
  errorMessage.value = "";
  isLiking.value = true;
  try {
    const response = await api.post(`/chat/${props.roomId}/like/`);
    likeNextAvailableAt.value = response.data.next_available_at;
  } catch (error) {
    errorMessage.value = error.response?.data?.detail || "좋아요를 반영하지 못했습니다.";
  } finally {
    isLiking.value = false;
  }
}

async function saveProfile({ nickname, avatarKey }) {
  if (!nickname) {
    profileError.value = "익명 닉네임을 입력해 주세요.";
    return;
  }

  profileError.value = "";
  isSavingProfile.value = true;
  try {
    const response = await api.patch(`/chat/${props.roomId}/profile/`, {
      nickname,
      avatar_key: avatarKey,
    });
    chatProfile.value = {
      ...chatProfile.value,
      my_profile: response.data.my_profile,
    };
    showProfileSetup.value = false;
  } catch (error) {
    profileError.value = error.response?.data?.detail || "프로필을 저장하지 못했습니다.";
  } finally {
    isSavingProfile.value = false;
  }
}

async function selectImage(event) {
  const originalImage = event.target.files?.[0];
  if (!originalImage) {
    return;
  }

  errorMessage.value = "";
  isCompressing.value = true;
  try {
    imageFile.value = await imageCompression(originalImage, IMAGE_COMPRESSION_OPTIONS);
  } catch {
    imageFile.value = null;
    if (fileInput.value) {
      fileInput.value.value = "";
    }
    errorMessage.value = "이미지를 압축하지 못했습니다. 다른 이미지를 선택해 주세요.";
  } finally {
    isCompressing.value = false;
  }
}

function getEmoticonImage(emoticonKey) {
  return emoticonImages.get(emoticonKey) || "";
}

function isSameMinute(leftCreatedAt, rightCreatedAt) {
  return Math.floor(new Date(leftCreatedAt).getTime() / 60_000)
    === Math.floor(new Date(rightCreatedAt).getTime() / 60_000);
}

function shouldShowMessageTime(messageIndex) {
  const message = messages.value[messageIndex];
  const nextMessage = messages.value[messageIndex + 1];

  return !nextMessage
    || message.sender !== nextMessage.sender
    || !isSameMinute(message.createdAt, nextMessage.createdAt);
}

function formatMessageTime(createdAt) {
  return new Intl.DateTimeFormat("ko-KR", {
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
  }).format(new Date(createdAt));
}

async function postMessage({ messageContent = "", image = null, imageName = "", emoticonKey = "" }) {
  errorMessage.value = "";
  isSending.value = true;
  try {
    const formData = new FormData();
    if (messageContent) {
      formData.append("content", messageContent);
    }
    if (image) {
      formData.append("image", image, imageName || image.name || "manito-emoticon.webp");
    }
    if (emoticonKey) {
      formData.append("emoticon_key", emoticonKey);
    }
    const response = await api.post(messageEndpoint(), formData, { headers: { "Content-Type": "multipart/form-data" } });
    appendMessages([response.data]);
    updateSince(response.data.created_at);
    await scrollToLatest();
    return true;
  } catch (error) {
    errorMessage.value =
      error.response?.data?.detail || "메시지를 보내지 못했습니다.";
    return false;
  } finally {
    isSending.value = false;
  }
}

async function sendMessage() {
  if (!canCompose.value || isSending.value || isCompressing.value) {
    return;
  }

  const messageContent = content.value.trim();
  if (!messageContent && !imageFile.value) {
    return;
  }

  if (!imageFile.value) {
    content.value = "";
    optimisticSend(messageContent);
    return;
  }

  const isSent = await postMessage({
    messageContent,
    image: imageFile.value,
    imageName: imageFile.value?.name,
  });
  if (!isSent) {
    return;
  }

  content.value = "";
  imageFile.value = null;
  if (fileInput.value) {
    fileInput.value.value = "";
  }
}

function handleContentKeydown(event) {
  const isTouchKeyboard = window.matchMedia("(pointer: coarse)").matches;
  if (
    event.key !== "Enter"
    || event.shiftKey
    || event.isComposing
    || isTouchKeyboard
  ) {
    return;
  }

  event.preventDefault();
  sendMessage();
}

function nextTempId() {
  let timestamp = Date.now();
  while (messages.value.some((message) => message.id === `temp-${timestamp}`)) {
    timestamp += 1;
  }
  return `temp-${timestamp}`;
}

function optimisticSend(messageContent) {
  const tempId = nextTempId();
  const optimisticMessage = {
    id: tempId,
    content: messageContent,
    sender: "me",
    isPending: true,
    isFailed: false,
    createdAt: new Date().toISOString(),
  };
  messages.value.push(optimisticMessage);
  scrollToLatest();

  try {
    realtime.sendChatMessage({
      tempId,
      content: messageContent,
      ...(props.isFeedback
        ? { feedbackThreadId: props.roomId }
        : { roomId: props.roomId }),
    });
  } catch (error) {
    markMessageFailed(tempId, error.message);
  }
}

function markMessageFailed(tempId, detail = "") {
  const message = messages.value.find((item) => item.id === tempId);
  if (!message) {
    return;
  }
  message.isPending = false;
  message.isFailed = true;
  if (detail) {
    errorMessage.value = detail;
  }
}

function retrySend(message) {
  if (!message.isFailed) {
    return;
  }
  errorMessage.value = "";
  messages.value = messages.value.filter((item) => item.id !== message.id);
  optimisticSend(message.content);
}

async function sendEmoticon(emoticon) {
  if (isSending.value || isCompressing.value) {
    return;
  }

  if (await postMessage({ emoticonKey: emoticon.key })) {
    isEmoticonPickerOpen.value = false;
  }
}

async function handleRealtimeMessage(event) {
  const {
    room_id: roomId,
    feedback_thread_id: feedbackThreadId,
    tempId,
    message,
  } = event.detail;
  const isCurrentRoom = (!props.isFeedback && roomId === props.roomId)
    || (props.isFeedback && String(feedbackThreadId) === props.roomId);
  if (!isCurrentRoom) {
    return;
  }
  if (!message) {
    await loadMessages();
    return;
  }

  const normalizedMessage = normalizeMessage(message);
  const tempMessageIndex = message.is_mine && tempId
    ? messages.value.findIndex((item) => item.id === tempId)
    : -1;
  if (tempMessageIndex >= 0) {
    const existingServerMessageIndex = messages.value.findIndex(
      (item, index) => index !== tempMessageIndex && item.id === normalizedMessage.id,
    );
    if (existingServerMessageIndex >= 0) {
      messages.value.splice(tempMessageIndex, 1);
      Object.assign(messages.value[existingServerMessageIndex], normalizedMessage);
    } else {
      Object.assign(messages.value[tempMessageIndex], normalizedMessage, {
        isPending: false,
        isFailed: false,
      });
    }
    messages.value = sortMessages([...messages.value]);
  } else {
    appendMessages([normalizedMessage]);
  }
  updateSince(normalizedMessage.createdAt);
  await scrollToLatest();
  if (!normalizedMessage.is_mine) {
    await markCurrentRoomAsRead();
  }
}

function handleRealtimeFailure(event) {
  markMessageFailed(
    event.detail.tempId,
    event.detail.detail || "메시지를 보내지 못했습니다.",
  );
}

function handleConnectionClosed() {
  messages.value
    .filter((message) => message.isPending)
    .forEach((message) => markMessageFailed(message.id));
}

onMounted(() => {
  previousBodyOverflow = document.body.style.overflow;
  document.body.style.overflow = "hidden";
  window.addEventListener("realtime-chat-message", handleRealtimeMessage);
  window.addEventListener("realtime-chat-message-failed", handleRealtimeFailure);
  window.addEventListener("realtime-connection-closed", handleConnectionClosed);
  loadMessages();
  if (!props.isFeedback) loadProfile();
});

onUnmounted(() => {
  document.body.style.overflow = previousBodyOverflow;
  window.removeEventListener("realtime-chat-message", handleRealtimeMessage);
  window.removeEventListener("realtime-chat-message-failed", handleRealtimeFailure);
  window.removeEventListener("realtime-connection-closed", handleConnectionClosed);
});
</script>

<template>
  <section class="flex h-[calc(100dvh-4rem)] flex-col overflow-hidden bg-[#f5f1ea]">
    <header class="shrink-0 flex items-center gap-3 border-b border-amber-100 bg-white px-4 py-3">
      <button type="button" class="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-slate-600" :aria-label="hasAppBack ? '뒤로' : '채팅 목록으로 돌아가기'" :title="hasAppBack ? '뒤로' : '채팅 목록으로 돌아가기'" @click="leaveRoom">
        <svg class="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="m15 18-6-6 6-6" /></svg>
      </button>
      <div class="min-w-0 flex-1 break-words">
        <h1 class="font-bold text-slate-800">{{ isFeedback ? (roomInfo?.title || "개발자에게 피드백") : (roomInfo?.relationship_label || "채팅방") }}</h1>
        <p v-if="isFeedback && roomInfo" class="text-xs text-slate-600">{{ roomInfo.subtitle }}</p>
        <template v-else-if="roomInfo">
          <p v-if="counterpartDisplayName(roomInfo)" class="text-sm font-semibold text-slate-700">{{ counterpartDisplayName(roomInfo) }}</p>
          <p class="text-xs text-slate-600">팀 {{ roomInfo.team_code }}</p>
        </template>
      </div>
      <div v-if="!isFeedback" class="ml-auto flex items-center gap-2">
        <button
          type="button"
          class="rounded-full p-2 transition disabled:opacity-40"
          :class="likeNextAvailableAt ? 'bg-rose-100 text-rose-500' : 'bg-amber-50 text-slate-600 hover:bg-rose-50 hover:text-rose-500'"
          :aria-label="likeNextAvailableAt ? '좋아요를 눌렀습니다' : '좋아요 보내기'"
          :title="likeCooldownLabel() || '좋아요 보내기'"
          :disabled="isLiking || roomInfo?.team_status !== 'ACTIVE'"
          @click="likeRoom"
        >
          <svg class="h-4 w-4" viewBox="0 0 24 24" :fill="likeNextAvailableAt ? 'currentColor' : 'none'" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M20.8 4.6a5.4 5.4 0 0 0-7.6 0L12 5.8l-1.2-1.2a5.4 5.4 0 0 0-7.6 7.6L12 21l8.8-8.8a5.4 5.4 0 0 0 0-7.6Z" /></svg>
        </button>
        <button
          type="button"
          class="rounded-full bg-amber-50 p-2 text-slate-600 hover:bg-amber-100 disabled:opacity-40"
          aria-label="내 익명 프로필 설정"
          :disabled="!chatProfile"
          @click="openSettings"
        >
          <svg class="h-4 w-4" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M19.43 12.98c.04-.32.07-.65.07-.98s-.03-.66-.08-.98l2.11-1.65a.5.5 0 0 0 .12-.64l-2-3.46a.5.5 0 0 0-.61-.22l-2.49 1a7.3 7.3 0 0 0-1.69-.98L14.5 2.42A.5.5 0 0 0 14 2h-4a.5.5 0 0 0-.49.42l-.38 2.65a7.3 7.3 0 0 0-1.69.98l-2.49-1a.5.5 0 0 0-.61.22l-2 3.46a.5.5 0 0 0 .12.64l2.11 1.65c-.05.32-.08.65-.08.98s.03.66.08.98l-2.11 1.65a.5.5 0 0 0-.12.64l2 3.46a.5.5 0 0 0 .61.22l2.49-1c.52.4 1.09.73 1.69.98l.38 2.65c.04.24.25.42.49.42h4c.24 0 .45-.18.49-.42l.38-2.65c.6-.25 1.17-.58 1.69-.98l2.49 1a.5.5 0 0 0 .61-.22l2-3.46a.5.5 0 0 0-.12-.64l-2.11-1.65ZM12 15.5A3.5 3.5 0 1 1 12 8a3.5 3.5 0 0 1 0 7.5Z" /></svg>
        </button>
      </div>
    </header>
    <p v-if="!isFeedback && likeNextAvailableAt" class="shrink-0 bg-rose-50 px-4 py-2 text-center text-xs font-medium text-rose-600">{{ likeCooldownLabel() }}</p>

    <div ref="messageList" class="min-h-0 flex-1 space-y-3 overflow-y-auto overscroll-contain p-4">
      <p
        v-if="!isFeedback && roomInfo?.team_status === 'ENDED'"
        class="rounded-xl bg-amber-100 px-3 py-2 text-center text-xs leading-5 text-amber-900"
      >
        <template v-if="roomInfo.ended_team_auto_delete_enabled === true">게임은 종료되었지만, 이 채팅방은 종료 후 7일간 유지돼요. 7일 뒤 채팅 내역과 함께 사라집니다.</template>
        <template v-else>게임은 종료되었지만, 채팅방과 대화는 기한 없이 보관돼요. 사진은 종료 7일 후 삭제됩니다.</template>
      </p>
      <p v-if="!isFeedback && roomInfo && !roomInfo.counterpart_claimed" class="pt-8 text-center text-sm text-slate-600">
        상대방이 이름을 확인하면 메시지를 보낼 수 있어요.
        <button type="button" class="font-bold underline" :disabled="isFetching" @click="loadMessages">상태 다시 확인</button>
      </p>
      <p v-else-if="!messages.length && roomInfo && !isFetching" class="pt-8 text-center text-sm text-slate-500">
        첫 메시지를 보내 보세요.
      </p>
      <div
        v-for="(message, messageIndex) in messages"
        :key="message.id"
        class="flex"
        :class="message.sender === 'me' ? 'justify-end' : 'justify-start'"
      >
        <div class="max-w-[78%]">
          <p v-if="message.sender !== 'me'" class="mb-1 text-xs font-medium text-slate-500">{{ message.sender_nickname }}</p>
          <div class="flex items-end gap-1" :class="message.sender === 'me' ? 'justify-end' : 'justify-start'">
            <time
              v-if="shouldShowMessageTime(messageIndex)"
              class="shrink-0 pb-0.5 text-[11px] leading-4 text-slate-400"
              :class="message.sender === 'me' ? 'order-first' : 'order-last'"
              :datetime="message.createdAt"
            >
              {{ formatMessageTime(message.createdAt) }}
            </time>
            <div
              class="rounded-2xl px-3 py-2 text-sm leading-5"
              :class="[
                message.sender === 'me'
                  ? 'rounded-tr-sm bg-amber-300 text-slate-900'
                  : 'rounded-tl-sm bg-white text-slate-800 shadow-sm',
                { 'message-pending': message.isPending, 'message-failed': message.isFailed },
              ]"
            >
              <img
                v-if="message.image_url"
                :src="message.image_url"
                alt="첨부 이미지"
                class="mb-2 max-h-64 max-w-full rounded-lg object-contain"
              />
              <img
                v-else-if="message.emoticon_key"
                :src="getEmoticonImage(message.emoticon_key)"
                alt="이모티콘"
                class="mb-1 max-h-40 max-w-full object-contain"
              />
              <p v-if="message.content" class="whitespace-pre-wrap">{{ message.content }}</p>
            </div>
          </div>
          <button
            v-if="message.isFailed"
            type="button"
            class="mt-1 block text-xs font-bold text-red-600 underline"
            @click="retrySend(message)"
          >
            재전송
          </button>
        </div>
      </div>
    </div>

    <form class="shrink-0 border-t border-slate-200 bg-white p-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]" @submit.prevent="sendMessage">
      <p v-if="!isFeedback && chatProfile?.my_profile?.nickname" class="mb-2 break-words text-xs text-slate-600">
        이 방의 내 별명 · {{ chatProfile.my_profile.nickname }}
        <span v-if="showParticipantNameNotice(roomInfo)" class="block">상대의 채팅 목록에는 내 참가 이름도 함께 보여요.</span>
      </p>
      <p v-if="errorMessage" class="mb-2 text-xs text-red-600" role="alert">
        {{ errorMessage }}
        <button v-if="!isFetching && (!roomInfo || (!isFeedback && !chatProfile))" type="button" class="font-bold underline" @click="retryRoomLoad">다시 시도</button>
      </p>
      <p v-if="isCompressing" class="mb-2 text-xs text-slate-500">이미지를 압축하고 있어요...</p>
      <div id="chat-emoticon-picker" v-if="isEmoticonPickerOpen" class="mb-3 rounded-2xl border border-amber-100 bg-amber-50 p-3 shadow-sm">
        <p class="mb-2 text-xs font-bold text-amber-900">이모티콘을 누르면 바로 전송돼요.</p>
        <div class="grid max-h-52 grid-cols-6 gap-2 overflow-y-auto pr-1">
          <button
            v-for="emoticon in emoticons"
            :key="emoticon.key"
            type="button"
            class="aspect-square rounded-xl bg-white p-1 shadow-sm transition hover:bg-amber-100 disabled:opacity-50"
            :aria-label="`${emoticon.label} 이모티콘 보내기`"
            :disabled="!canCompose || isSending || isCompressing"
            @click="sendEmoticon(emoticon)"
          >
            <img :src="emoticon.image" :alt="emoticon.label" class="h-full w-full object-contain" />
          </button>
        </div>
      </div>
      <div class="flex gap-2">
        <input
          ref="fileInput"
          accept="image/*"
          class="sr-only"
          id="chat-image-input"
          type="file"
          :disabled="!canCompose || isSending || isCompressing"
          @change="selectImage"
        />
        <label
          for="chat-image-input"
          class="flex h-11 w-11 shrink-0 cursor-pointer items-center justify-center rounded-xl border border-slate-200 text-slate-600 hover:bg-amber-50"
          :class="!canCompose || isSending || isCompressing ? 'pointer-events-none opacity-50' : ''"
          aria-label="이미지 첨부"
          title="이미지 첨부"
        >
          <svg class="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="2" /><circle cx="8.5" cy="8.5" r="1.5" /><path d="m21 15-5-5L5 21" /></svg>
        </label>
        <button
          type="button"
          class="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-slate-200 text-slate-600 hover:bg-amber-50"
          :aria-expanded="isEmoticonPickerOpen"
          aria-controls="chat-emoticon-picker"
          aria-label="이모티콘 선택"
          title="이모티콘 선택"
          :disabled="!canCompose || isSending || isCompressing"
          @click="isEmoticonPickerOpen = !isEmoticonPickerOpen"
        >
          <svg class="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="9" /><path d="M8 14s1.2 2 4 2 4-2 4-2" /><path d="M9 9h.01M15 9h.01" stroke-linecap="round" /></svg>
        </button>
        <textarea
          v-model="content"
          rows="1"
          enterkeyhint="enter"
          class="max-h-32 min-h-11 min-w-0 flex-1 resize-none overflow-y-auto rounded-xl border border-slate-200 px-3 py-2 text-sm outline-none focus:border-amber-400 focus:ring-2 focus:ring-amber-100"
          style="field-sizing: content"
          :disabled="!canCompose"
          aria-label="메시지"
          :placeholder="isFeedback ? '개발자에게 의견을 남겨 주세요.' : '메시지 입력'"
          @keydown="handleContentKeydown"
        />
        <button
          type="submit"
          class="rounded-xl bg-amber-400 px-4 py-2 text-sm font-bold text-amber-950 disabled:opacity-50"
          :disabled="!canCompose || isSending || isCompressing"
        >
          {{ isCompressing ? "압축 중..." : isSending ? "전송 중..." : "전송" }}
        </button>
      </div>
      <p v-if="imageFile" class="mt-1 text-xs text-slate-500">{{ imageFile.name }}</p>
    </form>

    <ProfileSetupModal
      v-if="!isFeedback && roomInfo && showProfileSetup"
      :room="roomInfo"
      :initial-profile="chatProfile?.my_profile"
      :is-saving="isSavingProfile"
      :error-message="profileError"
      :is-required="isProfileRequired"
      @cancel="showProfileSetup = false"
      @save="saveProfile"
    />
  </section>
</template>

<style scoped>
.message-pending {
  opacity: 0.7;
}

.message-failed {
  border: 1px solid #ef4444;
  background-color: #fee2e2 !important;
  color: #991b1b !important;
}
</style>
