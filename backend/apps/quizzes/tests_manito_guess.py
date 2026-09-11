import unicodedata
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django.db import close_old_connections, connections
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.chat.models import Notification
from apps.teams.models import Participant, ScoreEvent, Team
from apps.teams.services import claim_participant, reset_participant_claim


@override_settings(QUIZ_SCORE_MULTIPLIER=3)
class ManitoGuessTests(TestCase):
    def setUp(self):
        self.users = [User.objects.create(username=f"guess-{i}", kakao_id=8000 + i) for i in range(4)]
        self.team = Team.objects.create(code="guess-team", owner=self.users[0], status=Team.Status.ACTIVE)
        self.people = [
            Participant.objects.create(team=self.team, display_name=name, claimed_by=self.users[i])
            for i, name in enumerate(["김나경", "이민수", "박지은"])
        ]
        for i, person in enumerate(self.people):
            person.assigned_to = self.people[(i + 1) % 3]
            person.save(update_fields=["assigned_to"])
        self.client = APIClient()
        self.client.force_authenticate(self.users[0])
        self.base = f"/api/teams/{self.team.code}"

    def create_quiz(self):
        response = self.client.post(f"{self.base}/admin/manito-guess/", {}, format="json")
        self.assertEqual(response.status_code, 201, response.data if hasattr(response, "data") else response.status_code)
        return response

    def submit(self, user_index, answer):
        client = APIClient()
        client.force_authenticate(self.users[user_index])
        return client.post(f"{self.base}/manito-guess/answer/", {"answer": answer}, format="json")

    def end_game(self):
        response = self.client.post(f"{self.base}/admin/end/", {"confirmation_code": self.team.code}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        return response

    def test_create_once_without_cycle_and_list_only_pending_names(self):
        response = self.create_quiz()
        self.assertEqual(response.data["pending_names"], ["김나경", "이민수", "박지은"])
        self.assertEqual(response.data["total_count"], 3)
        self.assertFalse(response.data["can_create"])
        self.assertEqual(self.client.post(f"{self.base}/admin/manito-guess/", {}).status_code, 409)
        self.assertEqual(self.submit(1, "나경님...?").status_code, 200)
        status = self.client.get(f"{self.base}/admin/manito-guess/").data
        self.assertEqual(status["submitted_count"], 1)
        self.assertEqual(status["pending_names"], ["김나경", "박지은"])
        self.assertNotIn("나경님...?", str(status))
        self.assertNotIn("is_correct", str(status))
        self.assertNotIn("manito_name", str(status))

    def test_uncreated_quiz_and_no_creation_after_end(self):
        response = self.client.get(f"{self.base}/manito-guess/")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["created"])
        self.assertEqual(self.submit(0, "지은").status_code, 409)
        self.end_game()
        self.assertEqual(self.client.post(f"{self.base}/admin/manito-guess/", {}).status_code, 409)
        self.assertIsNone(self.client.get(f"{self.base}/result/").data["manito_guesses"])

    def test_submit_once_preserves_original_and_rejects_blank(self):
        self.create_quiz()
        self.assertEqual(self.submit(1, "  \n  ").status_code, 400)
        self.assertEqual(self.submit(1, "  나경님...?\n").status_code, 200)
        self.assertEqual(self.submit(1, "지은").status_code, 409)
        self.client.force_authenticate(self.users[1])
        data = self.client.get(f"{self.base}/manito-guess/").data
        self.assertEqual(data["answer"], "  나경님...?\n")
        self.assertIsNotNone(data["submitted_at"])
        self.assertFalse(data["can_submit"])
        self.assertNotIn("is_correct", data)
        self.assertNotIn("manito_name", data)

    def test_permissions_for_admin_participant_and_other_team(self):
        self.create_quiz()
        for user_index in [1, 3]:
            self.client.force_authenticate(self.users[user_index])
            self.assertEqual(self.client.get(f"{self.base}/admin/manito-guess/").status_code, 403)
            self.assertEqual(self.client.post(f"{self.base}/admin/manito-guess/", {}).status_code, 403)
        self.assertEqual(self.client.get(f"{self.base}/manito-guess/").status_code, 403)
        self.assertEqual(self.submit(3, "나경").status_code, 403)
        other = Team.objects.create(code="other-guess", owner=self.users[3], status=Team.Status.ACTIVE)
        self.client.force_authenticate(self.users[0])
        self.assertEqual(self.client.get(f"/api/teams/{other.code}/manito-guess/").status_code, 403)
        self.client.force_authenticate(user=None)
        self.assertIn(self.client.get(f"{self.base}/manito-guess/").status_code, [401, 403])

    def test_unclaimed_participant_can_submit_later_and_reset_keeps_answer(self):
        person = self.people[2]
        person.claimed_by = None
        person.save(update_fields=["claimed_by"])
        self.create_quiz()
        self.assertEqual(Notification.objects.filter(kind="MANITO_GUESS_OPEN").count(), 2)
        claim_participant(team=self.team, user=self.users[2], participant_id=person.id)
        self.assertEqual(Notification.objects.filter(kind="MANITO_GUESS_OPEN", recipient=self.users[2]).count(), 1)
        self.assertEqual(self.submit(2, "민수님").status_code, 200)
        reset_participant_claim(team=self.team, participant_id=person.id)
        claim_participant(team=self.team, user=self.users[3], participant_id=person.id)
        self.assertEqual(self.submit(3, "나경").status_code, 409)
        self.client.force_authenticate(self.users[3])
        self.assertEqual(self.client.get(f"{self.base}/manito-guess/").data["answer"], "민수님")


    def test_claim_with_stale_active_team_after_end_does_not_notify_closed_quiz(self):
        person = self.people[2]
        person.claimed_by = None
        person.save(update_fields=["claimed_by"])
        self.create_quiz()
        self.end_game()
        # Simulate a claim whose team was read before waiting behind the end transaction.
        self.assertEqual(self.team.status, Team.Status.ACTIVE)
        claim_participant(team=self.team, user=self.users[2], participant_id=person.id)
        self.assertFalse(Notification.objects.filter(kind="MANITO_GUESS_OPEN", recipient=self.users[2]).exists())

    def test_notifications_have_no_answers_or_identity_and_submission_reads_them(self):
        self.create_quiz()
        notice = Notification.objects.get(kind="MANITO_GUESS_OPEN", recipient=self.users[1])
        self.assertFalse(notice.is_read)
        self.assertEqual(notice.data, {})
        self.assertFalse(any(name in notice.body for name in ["김나경", "이민수", "박지은"]))
        self.submit(1, "나경")
        notice.refresh_from_db()
        self.assertTrue(notice.is_read)

    def test_auto_release_awards_only_correct_reverse_match_and_refreshes_rank(self):
        self.create_quiz()
        self.people[0].leaderboard_score = 20
        self.people[0].save(update_fields=["leaderboard_score"])
        self.assertEqual(self.submit(1, "나경님...?").status_code, 200)
        self.assertEqual(self.submit(0, "민수").status_code, 200)  # outgoing target is not my manito
        self.assertFalse(ScoreEvent.objects.exists())
        self.assertEqual(self.client.get(f"{self.base}/result/").status_code, 403)
        self.end_game()
        self.people[1].refresh_from_db()
        self.assertEqual(self.people[1].leaderboard_score, 75)
        events = ScoreEvent.objects.filter(event_type="MANITO_GUESS_RESULT")
        self.assertEqual(events.count(), 1)
        self.assertEqual(events.get().points, 75)
        result = self.client.get(f"{self.base}/result/").data["manito_guesses"]
        self.assertEqual([(row["participant_name"], row["prediction"], row["manito_name"]) for row in result], [
            ("김나경", "민수", "박지은"), ("이민수", "나경님...?", "김나경"), ("박지은", None, "이민수"),
        ])
        self.assertEqual([row["is_correct"] for row in result], [False, True, None])
        leaderboard = self.client.get(f"{self.base}/leaderboard/").data
        self.assertEqual(leaderboard["entries"][0]["name"], "이민수")
        self.assertIsNone(leaderboard["entries"][0]["quiz_score_rate"])
        self.assertEqual(self.submit(2, "민수").status_code, 409)
        self.assertEqual(self.client.post(f"{self.base}/admin/end/", {"confirmation_code": self.team.code}).status_code, 400)
        self.assertEqual(events.count(), 1)

    def test_manual_release_defers_award_and_is_idempotent(self):
        self.team.reveal_mode = Team.RevealMode.ADMIN
        self.team.reveal_status = Team.RevealStatus.MANUAL_PENDING
        self.team.save(update_fields=["reveal_mode", "reveal_status"])
        self.create_quiz()
        self.submit(1, "나경")
        self.end_game()
        self.people[1].refresh_from_db()
        self.assertEqual(self.people[1].leaderboard_score, 0)
        self.assertFalse(ScoreEvent.objects.filter(event_type="MANITO_GUESS_RESULT").exists())
        self.assertEqual(self.client.get(f"{self.base}/result/").status_code, 403)
        self.client.force_authenticate(self.users[1])
        self.assertEqual(self.client.get(f"{self.base}/leaderboard/").data["my_score"], 0)
        self.assertNotIn("is_correct", self.client.get(f"{self.base}/manito-guess/").data)
        self.client.force_authenticate(self.users[0])
        self.assertEqual(self.client.post(f"{self.base}/admin/release-results/", {}).status_code, 200)
        self.people[1].refresh_from_db()
        self.assertEqual(self.people[1].leaderboard_score, 75)
        self.assertEqual(self.client.get(f"{self.base}/leaderboard/").data["entries"][0]["name"], "이민수")
        from apps.quizzes.guess_services import award_manito_guess_rewards
        award_manito_guess_rewards(self.team)
        self.assertEqual(self.client.post(f"{self.base}/admin/release-results/", {}).status_code, 400)
        self.assertEqual(ScoreEvent.objects.filter(event_type="MANITO_GUESS_RESULT").count(), 1)
        self.people[1].refresh_from_db()
        self.assertEqual(self.people[1].leaderboard_score, 75)

    @override_settings(QUIZ_SCORE_MULTIPLIER=7)
    def test_reward_uses_configured_multiplier(self):
        self.create_quiz()
        self.submit(1, "나경")
        self.end_game()
        self.people[1].refresh_from_db()
        self.assertEqual(self.people[1].leaderboard_score, 175)

    def test_matching_uses_contiguous_two_characters_and_normalized_unicode(self):
        from apps.quizzes.guess_services import is_correct_manito_guess
        for name, answer, expected in [
            ("김나경", "나경님...?", True), ("김나경", "김나님", True),
            ("김나경", "나님", False), ("김나경", "ㄴㄱ", False),
            ("김나경", "나 경", False), ("김나경", "나경님은 아닌 것 같아요", True),
            ("김나경", "민수 또는 나경", True), ("김", "김", False),
            ("ß", "ss", False), ("Alice", "ALICE?", True), ("김나경", unicodedata.normalize("NFD", "나경"), True),
            (unicodedata.normalize("NFD", "김나경"), "나경", True), ("김나경", "", False),
        ]:
            with self.subTest(name=name, answer=answer):
                self.assertEqual(is_correct_manito_guess(name, answer), expected)

    def test_reward_failure_rolls_back_release_and_partial_scores(self):
        self.team.reveal_mode = Team.RevealMode.ADMIN
        self.team.reveal_status = Team.RevealStatus.MANUAL_PENDING
        self.team.save(update_fields=["reveal_mode", "reveal_status"])
        self.create_quiz()
        self.submit(1, "나경")
        self.end_game()
        with patch("apps.quizzes.guess_services.ScoreEvent.objects.get_or_create", side_effect=RuntimeError("score failure")):
            with self.assertRaises(RuntimeError):
                self.client.post(f"{self.base}/admin/release-results/", {})
        self.team.refresh_from_db()
        self.people[1].refresh_from_db()
        self.assertEqual(self.team.reveal_status, Team.RevealStatus.MANUAL_PENDING)
        self.assertEqual(self.people[1].leaderboard_score, 0)
        self.assertFalse(ScoreEvent.objects.filter(event_type="MANITO_GUESS_RESULT").exists())

@override_settings(QUIZ_SCORE_MULTIPLIER=3)
class ManitoGuessConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.users = [User.objects.create(username=f"guess-race-{i}", kakao_id=9000 + i) for i in range(2)]
        self.team = Team.objects.create(code="guess-race", owner=self.users[0], status=Team.Status.ACTIVE)
        self.people = [
            Participant.objects.create(team=self.team, claimed_by=user, display_name=name)
            for user, name in zip(self.users, ["김나경", "이민수"])
        ]
        self.people[0].assigned_to = self.people[1]
        self.people[1].assigned_to = self.people[0]
        Participant.objects.bulk_update(self.people, ["assigned_to"])
        for target in ["apps.quizzes.services.send_web_push_async", "apps.teams.services.send_web_push_async",
                       "apps.realtime.events.publish_user_event"]:
            patcher = patch(target)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.base = f"/api/teams/{self.team.code}"

    def request(self, path, body, user_index=0):
        client = APIClient()
        client.force_authenticate(self.users[user_index])
        return client.post(self.base + path, body, format="json").status_code

    def race(self, *operations):
        barrier = Barrier(len(operations))

        def run(operation):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return operation()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(operations)) as executor:
            futures = [executor.submit(run, operation) for operation in operations]
            return [future.result(timeout=20) for future in futures]

    def test_concurrent_creation_creates_exactly_one_quiz(self):
        from apps.quizzes.models import ManitoGuessQuiz, ManitoGuessAnswer
        statuses = self.race(
            lambda: self.request("/admin/manito-guess/", {}),
            lambda: self.request("/admin/manito-guess/", {}),
        )
        self.assertEqual(sorted(statuses), [201, 409])
        self.assertEqual(ManitoGuessQuiz.objects.filter(team=self.team).count(), 1)
        self.assertEqual(ManitoGuessAnswer.objects.filter(quiz__team=self.team).count(), 2)
        self.assertEqual(Notification.objects.filter(kind="MANITO_GUESS_OPEN").count(), 2)

    def test_concurrent_submission_never_overwrites_the_winning_answer(self):
        from apps.quizzes.models import ManitoGuessAnswer
        self.assertEqual(self.request("/admin/manito-guess/", {}), 201)
        statuses = self.race(
            lambda: self.request("/manito-guess/answer/", {"answer": "나경"}, 1),
            lambda: self.request("/manito-guess/answer/", {"answer": "아무개"}, 1),
        )
        self.assertEqual(sorted(statuses), [200, 409])
        item = ManitoGuessAnswer.objects.get(participant=self.people[1])
        self.assertEqual(item.answer, "나경" if statuses[0] == 200 else "아무개")

    def test_submission_and_end_are_serialized_with_consistent_awards(self):
        from apps.quizzes.models import ManitoGuessAnswer
        self.assertEqual(self.request("/admin/manito-guess/", {}), 201)
        submitted, ended = self.race(
            lambda: self.request("/manito-guess/answer/", {"answer": "나경"}, 1),
            lambda: self.request("/admin/end/", {"confirmation_code": self.team.code}),
        )
        self.assertEqual(ended, 200)
        self.assertIn(submitted, [200, 409])
        item = ManitoGuessAnswer.objects.get(participant=self.people[1])
        self.people[1].refresh_from_db()
        self.assertEqual(item.is_correct, submitted == 200)
        self.assertEqual(self.people[1].leaderboard_score, 75 if submitted == 200 else 0)
        self.assertEqual(ScoreEvent.objects.filter(event_type="MANITO_GUESS_RESULT").count(), 1 if submitted == 200 else 0)
        self.assertEqual(self.request("/manito-guess/answer/", {"answer": "나경"}, 1), 409)

    def test_creation_and_end_do_not_leave_an_open_ungraded_quiz(self):
        from apps.quizzes.models import ManitoGuessQuiz
        created, ended = self.race(
            lambda: self.request("/admin/manito-guess/", {}),
            lambda: self.request("/admin/end/", {"confirmation_code": self.team.code}),
        )
        self.assertEqual(ended, 200)
        self.assertIn(created, [201, 409])
        quiz = ManitoGuessQuiz.objects.filter(team=self.team).first()
        if created == 201:
            self.assertIsNotNone(quiz.graded_at)
            self.assertIsNotNone(quiz.rewarded_at)
        else:
            self.assertIsNone(quiz)
