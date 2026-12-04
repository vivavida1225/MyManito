<script setup>
import { onMounted, onBeforeUnmount, ref } from "vue";
import thinkingImage from "../assets/mani_thinking.webp";

const props = defineProps({
  isLoading: {
    type: Boolean,
    default: false,
  },
  name: {
    type: String,
    required: true,
  },
});

const emit = defineEmits(["cancel", "confirm"]);
const dialog = ref(null);
const cancelButton = ref(null);
const confirmButton = ref(null);

onMounted(() => {
  dialog.value.showModal();
  cancelButton.value.focus();
});
onBeforeUnmount(() => dialog.value?.close());
</script>

<template>
  <dialog
    ref="dialog"
    class="m-auto w-[calc(100%-2.5rem)] max-w-sm rounded-3xl bg-white p-0 text-center shadow-2xl backdrop:bg-slate-950/45"
    aria-labelledby="claim-confirm-title"
    @cancel.prevent="!props.isLoading && emit('cancel')"
  >
    <div class="p-6">
      <img :src="thinkingImage" alt="생각에 잠긴 다람쥐 마니" class="mx-auto w-36" />
      <p class="mt-2 text-sm font-bold text-amber-500">잠깐만요!</p>
      <h2 id="claim-confirm-title" class="mt-1 text-xl font-extrabold text-slate-800">이름을 다시 확인해 주세요</h2>
      <p class="mt-4 text-sm leading-6 text-slate-600">
        정말 <strong class="font-extrabold text-slate-900">{{ name }}</strong> 님이 맞으신가요?<br />
        확정한 이름을 바꾸려면 팀 운영자에게 연결 해제를 요청해 주세요.
      </p>
      <div class="mt-6 grid grid-cols-2 gap-3">
        <button
          ref="cancelButton"
          type="button"
          class="min-h-12 rounded-xl border border-slate-200 px-4 py-3 text-sm font-bold text-slate-600 transition hover:bg-slate-50 disabled:opacity-50"
          :disabled="isLoading"
          @keydown.shift.tab.prevent="confirmButton.focus()"
          @click="$emit('cancel')"
        >
          다시 선택할게요
        </button>
        <button
          ref="confirmButton"
          type="button"
          class="min-h-12 rounded-xl bg-rose-600 px-4 py-3 text-sm font-bold text-white transition hover:bg-rose-700 disabled:opacity-50"
          :disabled="isLoading"
          @keydown.tab.exact.prevent="cancelButton.focus()"
          @click="$emit('confirm')"
        >
          네, 맞아요
        </button>
      </div>
    </div>
  </dialog>
</template>
