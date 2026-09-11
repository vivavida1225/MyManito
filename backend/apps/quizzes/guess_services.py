import unicodedata

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.chat.models import Notification
from apps.teams.leaderboard_services import results_released
from apps.teams.models import Participant, ScoreEvent, Team

from .models import ManitoGuessAnswer, ManitoGuessQuiz
from .services import _mark_notification_keys_read, create_quiz_notification, publish_quiz_changed


QUESTION = "당신이 생각하는 마니또는?"


class ManitoGuessConflict(Exception):
    pass


def is_correct_manito_guess(name, answer):
    name = unicodedata.normalize("NFC", name)
    if len(name) < 2:
        return False
    name = name.casefold()
    answer = unicodedata.normalize("NFC", answer).casefold()
    return any(name[index:index + 2] in answer for index in range(len(name) - 1))


def admin_manito_guess_payload(team):
    quiz = ManitoGuessQuiz.objects.filter(team=team).first()
    answers = quiz.answers.select_related("participant").order_by("participant_id") if quiz else []
    pending_names = [answer.participant.display_name for answer in answers if answer.submitted_at is None]
    return {
        "created": quiz is not None,
        "created_at": quiz.created_at if quiz else None,
        "can_create": team.status == Team.Status.ACTIVE and quiz is None,
        "total_count": len(answers) if quiz else team.participants.count(),
        "submitted_count": len(answers) - len(pending_names),
        "pending_names": pending_names,
    }


def participant_manito_guess_payload(team, user):
    answer = ManitoGuessAnswer.objects.filter(quiz__team=team, participant__claimed_by=user).first()
    return {
        "created": answer is not None,
        "question": QUESTION,
        "answer": answer.answer if answer else "",
        "submitted_at": answer.submitted_at if answer else None,
        "can_submit": bool(answer and answer.submitted_at is None and team.status == Team.Status.ACTIVE),
    }


def notify_manito_guess_participant(team, participant):
    if team.status != Team.Status.ACTIVE or participant.claimed_by_id is None:
        return
    answer = ManitoGuessAnswer.objects.filter(quiz__team=team, participant=participant, submitted_at__isnull=True).first()
    if answer is None:
        return
    create_quiz_notification(
        recipient_id=participant.claimed_by_id,
        team=team,
        kind=Notification.Kind.MANITO_GUESS_OPEN,
        title="마니또 맞추기 퀴즈가 열렸어요",
        body="당신이 생각하는 마니또는? 게임 종료 전까지 한 번만 제출할 수 있어요.",
        dedupe_key=f"manito-guess:{answer.quiz_id}:{participant.id}:{participant.claimed_by_id}",
        path=f"/teams/{team.code}/quiz#manito-guess",
    )


def _read_guess_notifications(quiz, participant_id=None):
    prefix = f"manito-guess:{quiz.id}:"
    if participant_id is not None:
        prefix += f"{participant_id}:"
    keys = Notification.objects.filter(team=quiz.team, dedupe_key__startswith=prefix).values_list("dedupe_key", flat=True)
    _mark_notification_keys_read(keys)


@transaction.atomic
def create_manito_guess_quiz(team):
    team = Team.objects.select_for_update().get(pk=team.pk)
    if team.status != Team.Status.ACTIVE:
        raise ManitoGuessConflict("게임 진행 중에만 퀴즈를 생성할 수 있습니다.")
    if ManitoGuessQuiz.objects.filter(team=team).exists():
        raise ManitoGuessConflict("마니또 맞추기 퀴즈는 게임 중 한 번만 생성할 수 있습니다.")
    participants = list(team.participants.order_by("id"))
    # assigned_to is the person I care for; invert it to find the person caring for me.
    manitos = {person.assigned_to_id: person for person in participants}
    if len(manitos) != len(participants) or any(person.id not in manitos for person in participants):
        raise ManitoGuessConflict("모든 참가자의 마니또 배정이 완료되어야 합니다.")
    quiz = ManitoGuessQuiz.objects.create(team=team)
    ManitoGuessAnswer.objects.bulk_create([
        ManitoGuessAnswer(quiz=quiz, participant=person, manito=manitos[person.id])
        for person in participants
    ])
    for person in participants:
        notify_manito_guess_participant(team, person)
    publish_quiz_changed(team)
    return quiz


@transaction.atomic
def submit_manito_guess(team, user, answer):
    team = Team.objects.select_for_update().get(pk=team.pk)
    participant = Participant.objects.filter(team=team, claimed_by=user).first()
    if participant is None:
        raise PermissionDenied("이 팀의 참가자만 답안을 제출할 수 있습니다.")
    if team.status != Team.Status.ACTIVE:
        raise ManitoGuessConflict("게임이 종료되어 답안을 제출할 수 없습니다.")
    item = ManitoGuessAnswer.objects.select_related("quiz").filter(quiz__team=team, participant=participant).first()
    if item is None:
        raise ManitoGuessConflict("아직 마니또 맞추기 퀴즈가 생성되지 않았습니다.")
    if item.submitted_at is not None:
        raise ManitoGuessConflict("이미 제출한 답안은 수정할 수 없습니다.")
    item.answer = answer
    item.submitted_at = timezone.now()
    item.save(update_fields=["answer", "submitted_at"])
    _read_guess_notifications(item.quiz, participant.id)
    publish_quiz_changed(team)


@transaction.atomic
def grade_manito_guesses(team, now=None):
    team = Team.objects.select_for_update().get(pk=team.pk)
    quiz = ManitoGuessQuiz.objects.filter(team=team).first()
    if quiz is None or quiz.graded_at is not None:
        return
    answers = list(quiz.answers.select_related("manito").order_by("participant_id"))
    for answer in answers:
        answer.is_correct = bool(answer.submitted_at and is_correct_manito_guess(answer.manito.display_name, answer.answer))
    ManitoGuessAnswer.objects.bulk_update(answers, ["is_correct"])
    quiz.graded_at = now or timezone.now()
    quiz.save(update_fields=["graded_at"])
    _read_guess_notifications(quiz)
    publish_quiz_changed(team)


@transaction.atomic
def award_manito_guess_rewards(team):
    team = Team.objects.select_for_update().get(pk=team.pk)
    if not results_released(team):
        return
    quiz = ManitoGuessQuiz.objects.filter(team=team).first()
    if quiz is None or quiz.graded_at is None or quiz.rewarded_at is not None:
        return
    points = 25 * settings.QUIZ_SCORE_MULTIPLIER
    for answer in quiz.answers.filter(is_correct=True).order_by("participant_id"):
        _, created = ScoreEvent.objects.get_or_create(
            manito_guess_answer=answer,
            defaults={
                "team": team,
                "participant_id": answer.participant_id,
                "event_type": ScoreEvent.Type.MANITO_GUESS_RESULT,
                "points": points,
                "requested_points": points,
                "reason": "MANITO_GUESS_CORRECT",
            },
        )
        if created:
            Participant.objects.filter(pk=answer.participant_id).update(leaderboard_score=F("leaderboard_score") + points)
    quiz.rewarded_at = timezone.now()
    quiz.save(update_fields=["rewarded_at"])


def manito_guess_results(team):
    if not results_released(team):
        return None
    quiz = ManitoGuessQuiz.objects.filter(team=team).first()
    if quiz is None:
        return None
    return [
        {
            "participant_id": answer.participant_id,
            "participant_name": answer.participant.display_name,
            "prediction": answer.answer if answer.submitted_at else None,
            "is_correct": answer.is_correct if answer.submitted_at else None,
            "manito_name": answer.manito.display_name,
        }
        for answer in quiz.answers.select_related("participant", "manito").order_by("participant_id")
    ]
