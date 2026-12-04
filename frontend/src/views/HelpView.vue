<script setup>
import { ref } from "vue";

import introducingImage from "../assets/mani_introducing.webp";

const activeGuide = ref("participant");

const participantSteps = [
  {
    title: "카카오톡으로 로그인하기",
    description: "로그인 과정에서 ‘카카오톡 메시지 전송’ 에 동의하면 카카오톡의 '나와의 채팅' 내에서 마이마니또의 알림을 받아볼 수 있어요.",
  },
  {
    title: "팀 코드와 규칙 확인하기",
    description: "초대받은 팀 코드를 입력하고, 게임 규칙을 읽은 뒤 동의하고 입장해요.",
  },
  {
    title: "내 이름을 정확히 확인하기",
    description: "카카오 닉네임과 같은 이름은 추천 카드로 먼저 보여요. 그래도 반드시 한 번 더 확인해 주세요. 다른 사람의 이름을 선택하면 게임 진행이 꼬일 수 있어요.",
  },
  {
    title: "내가 챙겨줄 사람과 익명 프로필 설정하기",
    description: "배정 결과에서는 내가 챙겨줄 사람만 확인할 수 있어요. 채팅 전에는 실명, 이니셜, 소속처럼 나를 유추할 수 있는 표현을 피해 익명 닉네임과 프로필을 정해 주세요.",
  },
  {
    title: "두 개의 익명 채팅방 이용하기",
    description: "‘내가 챙겨줄 사람’과 ‘나를 챙겨주는 마니또’ 방에서 각각 대화할 수 있어요. 채팅 목록의 팀 코드와 최근 메시지를 확인해 원하는 방으로 들어가세요.",
  },
  {
    title: "게임 종료 후 결과 확인하기",
    description: "관리자가 게임을 종료하면 결과 공개 방식에 따라 내 마니또와 내가 챙겨준 사람이 공개돼요. 종료된 팀 자동 삭제 정책이 켜져 있으면 팀과 채팅은 종료 후 7일간 보관되고, 꺼져 있으면 기한 없이 보관돼요. 사진은 이 정책과 관계없이 종료 7일 후 삭제됩니다.",
  },
  {
    title: "익명 리더보드 즐기기",
    description: "채팅, 채팅 내 좋아요, 서비스 접속으로 개인 점수를 올릴 수 있어요. 내 점수는 팀 대시보드에서 확인할 수 있고, 다른 참가자의 정확한 점수는 결과 공개 뒤에만 보여요. 오늘 마니또에게 고마운 일이 있었다면 좋아요를 ",
    emphasis: "꼭!",
    descriptionAfter: " 눌러봐요.",
  },
];

const participantQuizGuides = [
  {
    title: "마니또 맞추기는 어떻게 참여하나요?",
    description: "관리자가 별도로 생성하면 비밀 퀴즈 화면 맨 위에서 나를 챙겨준 사람을 예상해요. 게임 종료 전 한 번만 제출할 수 있으며, 제출 후 수정할 수 없어요. 결과 공개 후 모든 참가자의 답안과 실제 마니또가 표로 공개됩니다.",
  },
  {
    title: "마니또 맞추기의 정답과 보상",
    description: "답안에 실제 마니또 이름의 연속된 2글자 이상이 포함되면 자동으로 정답 처리해요. 예를 들어 ‘김나경’에게 ‘나경님...?’이라고 답하면 정답이에요. 한 글자만 등록된 이름은 정답 처리되지 않아요. 결과 공개 때 퀴즈 평가 5점을 5번 받은 것과 같은 점수를 받고, 미제출이나 오답에는 감점이 없어요.",
  },
  {
    title: "비밀 퀴즈는 언제 시작하나요?",
    description: "내 차례가 열리면 알림과 비밀 퀴즈 메뉴에서 해야 할 일과 마감 시각을 확인할 수 있어요.",
  },
  {
    title: "나에 관한 기준 답안 확정하기",
    description: "첫 단계에서는 나에 관한 질문에 기준 답안을 입력해요. 답안을 확정하지 않으면 해당 문제는 풀이로 이어지지 않으니 꼭 확정해 주세요!",
  },
  {
    title: "내가 챙겨줄 사람의 문제 풀기",
    description: "풀이기간에는 내가 챙겨줄 사람의 질문에 답하고 저장할 수 있어요. 마감 시 마지막으로 저장한 답안이 자동 제출돼요.",
  },
  {
    title: "마니또의 답안 평가하기",
    description: "풀이가 제출되면 내 기준 답안과 마니또의 풀이를 비교해 1~5점을 저장해요.",
  },
  {
    title: "결과와 익명성 확인하기",
    description: "정산된 뒤에는 내가 풀었던 문제의 기준 답안과 회차 결과를 볼 수 있어요.",
  },
];

const adminSteps = [
  {
    title: "팀 만들기",
    description: "공백 없는 팀 코드와 참가자 명단을 입력해요. 팀 코드는 단체명이나 구호 등 여러분 모두를 표현할 수 있는 단어로 해 주세요. 동명이인은 ‘김민수A’, ‘김민수B’처럼 구분해 등록해 주세요.",
  },
  {
    title: "규칙·종료 예정일·공개 방식 정하기",
    description: "팀 규칙과 종료 예정일을 정하고, 종료 뒤 자동 공개할지 외부 행사 후 관리자가 공개할지 선택해요. 진행 중인 팀에서는 종료 예정일과 공개 방식을 변경할 수 있어요.",
  },
  {
    title: "팀 코드 공유하기",
    description: "팀 생성 뒤 표시되는 팀 코드를 카카오톡, 디스코드, 단체 채팅방 등으로 팀원에게 전달해 주세요.",
  },
  {
    title: "참여 확인 현황 살피기",
    description: "관리자 대시보드에서 참여 진행률과 아직 입장하지 않은 참가자를 보고 참여를 독려할 수 있어요. 진행 중에는 관리자도 다른 사람의 배정 결과를 볼 수 없어요.",
  },
  {
    title: "잘못된 본인 확인 바로잡기",
    description: "참가자가 다른 사람의 이름으로 입장했다면, 확인 완료 참여자 목록에서 연결 해제를 눌러 다시 본인 확인하도록 안내해 주세요.",
  },
  {
    title: "게임 종료와 결과 공개",
    description: "게임 종료는 팀 코드를 다시 입력해야 실행돼요. 자동 공개 방식은 바로 모든 참가자에게 결과를 공개하고, 외부 공개 방식은 관리자만 전체 배정표를 확인한 뒤 이후에 ‘참가자에게 공개하기’를 눌러요.",
  },
];

const adminQuizGuides = [
  {
    title: "마니또 맞추기 퀴즈 생성하기",
    description: "관리자 대시보드의 결과 공개 방식 아래에서 게임 중 한 번만 생성할 수 있어요. 비밀 퀴즈 모드나 주기와 독립적이며, 아직 입장하지 않은 사람도 나중에 참여해 답안을 제출할 수 있어요. 게임 후반부에 신중하게 생성해 주세요.",
  },
  {
    title: "마니또 맞추기 제출 현황과 결과",
    description: "생성 후 제출 인원과 미제출자 이름을 확인할 수 있고 답안과 정답 여부는 진행 현황에 표시되지 않아요. 미제출자가 있어도 게임을 종료할 수 있어요. 종료 시 자동 채점하고, 참가자에게 결과를 공개할 때 정답 보상과 최종 순위가 반영돼요. 참가자가 직접 평가할 필요는 없어요.",
  },
  {
    title: "퀴즈 모드 켜기",
    description: "모든 참가자가 본인 확인을 마치면 관리자 퀴즈 설정에서 모드를 켤 수 있어요.",
  },
  {
    title: "기간과 다음 질문 설정하기",
    description: "다음 공통 질문을 입력하면 다음 회차에 한 번 사용되고, 비워 두면 참가자별로 이전에 받지 않은 시스템 질문이 무작위 배정돼요.",
  },
  {
    title: "익명 진행 현황과 재알림",
    description: "‘미완료자에게 재알림’을 누르면 현재 단계의 대상자에게 퀴즈 관련 알림을 보낼 수 있어요.",
  },
  {
    title: "종료 예정일 충돌 처리하기",
    description: "종료 예정일이 퀴즈 일정과 겹치면 입력기간 중에는 해당 회차를 진행하거나 취소하도록 안내돼요.",
  },
  {
    title: "퀴즈 OFF와 팀 조기 종료",
    description: "퀴즈 모드를 꺼도 이미 시작한 회차는 마감에 따라 정산되고 다음 회차 예약만 사라져요. 사용할 시스템 질문이 부족해지면 모드가 자동으로 꺼지고 관리자에게 알려 드려요.",
  },
];
</script>

<template>
  <section class="p-5 pb-10">
    <img :src="introducingImage" alt="마이마니또 이용 가이드" class="mx-auto w-72 max-w-full object-contain" />

    <div class="mt-6 grid grid-cols-2 gap-2 rounded-2xl bg-slate-100 p-1.5" role="tablist" aria-label="이용자 유형 선택">
      <button
        type="button"
        class="rounded-xl px-3 py-3 text-sm font-bold transition"
        :class="activeGuide === 'participant' ? 'bg-white text-amber-700 shadow-sm' : 'text-slate-500'"
        role="tab"
        :aria-selected="activeGuide === 'participant'"
        @click="activeGuide = 'participant'"
      >
        참여자 가이드
      </button>
      <button
        type="button"
        class="rounded-xl px-3 py-3 text-sm font-bold transition"
        :class="activeGuide === 'admin' ? 'bg-white text-amber-700 shadow-sm' : 'text-slate-500'"
        role="tab"
        :aria-selected="activeGuide === 'admin'"
        @click="activeGuide = 'admin'"
      >
        팀 관리자 가이드
      </button>
    </div>

    <div class="mt-6">
      <div v-if="activeGuide === 'participant'">
        <p class="text-sm font-bold text-sky-600">참여자 흐름</p>
        <h2 class="mt-1 text-xl font-extrabold text-slate-800">초대받은 팀에서 설렘을 시작해요</h2>
        <ol class="mt-4 space-y-3">
          <li v-for="(step, index) in participantSteps" :key="step.title" class="flex gap-3 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-100">
            <span class="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-amber-100 text-sm font-extrabold text-amber-800">{{ index + 1 }}</span>
            <div>
              <h3 class="font-bold text-slate-800">{{ step.title }}</h3>
              <p class="mt-1 text-sm leading-6 text-slate-600">
                {{ step.description }}<span v-if="step.emphasis" class="inline-flex -translate-y-px rounded-full bg-rose-100 px-1.5 py-0.5 text-xs font-extrabold text-rose-600 ring-1 ring-rose-200">{{ step.emphasis }}</span>{{ step.descriptionAfter }}
              </p>
            </div>
          </li>
        </ol>

        <section class="mt-8 rounded-3xl bg-amber-50 p-5 ring-1 ring-amber-100">
          <p class="text-sm font-bold text-amber-700">비밀 퀴즈 이용법</p>
          <h3 class="mt-1 text-lg font-extrabold text-slate-800">저장과 마감 규칙을 확인해요</h3>
          <div class="mt-4 space-y-3">
            <article v-for="guide in participantQuizGuides" :key="guide.title" class="rounded-2xl bg-white p-4 shadow-sm">
              <h4 class="font-bold text-slate-800">{{ guide.title }}</h4>
              <p class="mt-1 text-sm leading-6 text-slate-600">{{ guide.description }}</p>
            </article>
          </div>
        </section>
      </div>

      <div v-else>
        <p class="text-sm font-bold text-violet-600">팀 관리자 흐름</p>
        <h2 class="mt-1 text-xl font-extrabold text-slate-800">공정한 게임을 안전하게 운영해요</h2>
        <ol class="mt-4 space-y-3">
          <li v-for="(step, index) in adminSteps" :key="step.title" class="flex gap-3 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-100">
            <span class="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-violet-100 text-sm font-extrabold text-violet-700">{{ index + 1 }}</span>
            <div>
              <h3 class="font-bold text-slate-800">{{ step.title }}</h3>
              <p class="mt-1 text-sm leading-6 text-slate-600">{{ step.description }}</p>
            </div>
          </li>
        </ol>

        <section class="mt-8 rounded-3xl bg-violet-50 p-5 ring-1 ring-violet-100">
          <p class="text-sm font-bold text-violet-700">관리자 비밀 퀴즈 운영법</p>
          <h3 class="mt-1 text-lg font-extrabold text-slate-800">익명성을 지키며 회차를 관리해요</h3>
          <div class="mt-4 space-y-3">
            <article v-for="guide in adminQuizGuides" :key="guide.title" class="rounded-2xl bg-white p-4 shadow-sm">
              <h4 class="font-bold text-slate-800">{{ guide.title }}</h4>
              <p class="mt-1 text-sm leading-6 text-slate-600">{{ guide.description }}</p>
            </article>
          </div>
        </section>
      </div>
    </div>
  </section>
</template>
