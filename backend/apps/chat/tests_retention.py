from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.quizzes.models import ManitoGuessAnswer, ManitoGuessQuiz
from apps.teams.models import LeaderboardSnapshot, Participant, ScoreEvent, Team

from .models import Message, MessageAttachment, Notification
from .scheduler import cleanup_expired_attachments, cleanup_expired_ended_teams, cleanup_expired_notifications
from .services import make_room_id


@override_settings(ENDED_TEAM_AUTO_DELETE_ENABLED=False)
class EndedTeamRetentionTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create(username="retention-owner", kakao_id=71001)
        self.member = User.objects.create(username="retention-member", kakao_id=71002)
        self.team = Team.objects.create(code="keep-ended-team", owner=self.owner, status=Team.Status.ENDED,
                                        ended_at=timezone.now() - timedelta(days=8))
        self.first = Participant.objects.create(team=self.team, display_name="참가자 하나", claimed_by=self.owner)
        self.second = Participant.objects.create(team=self.team, display_name="참가자 둘", claimed_by=self.member, assigned_to=self.first)
        self.first.assigned_to = self.second
        self.first.save(update_fields=["assigned_to"])
        self.message = Message.objects.create(team=self.team, sender=self.first, recipient=self.second,
                                               content="계속 보관할 대화", read_at=timezone.now() - timedelta(hours=25))
        self.client = APIClient()
        self.client.force_authenticate(self.owner)
        self.room_id = make_room_id(self.first.id, self.second.id)

    def test_disabled_keeps_team_results_scores_and_messages(self):
        quiz = ManitoGuessQuiz.objects.create(team=self.team)
        answer = ManitoGuessAnswer.objects.create(quiz=quiz, participant=self.first, manito=self.second, answer="예측")
        event = ScoreEvent.objects.create(team=self.team, participant=self.first, points=75,
                                          event_type=ScoreEvent.Type.MANITO_GUESS_RESULT, manito_guess_answer=answer)
        snapshot = LeaderboardSnapshot.objects.create(team=self.team, rankings=[], generated_at=timezone.now())
        self.assertEqual(cleanup_expired_ended_teams(), 0)
        for obj in [self.team, self.first, self.second, self.message, quiz, answer, event, snapshot]:
            self.assertTrue(type(obj).objects.filter(pk=obj.pk).exists())
        self.assertEqual(self.client.get(f"/api/teams/{self.team.code}/result/").status_code, 200)

    def test_disabled_keeps_room_visible_and_accessible_after_seven_days(self):
        rooms = self.client.get("/api/chat/rooms/").data["rooms"]
        self.assertIn(self.room_id, [room["room_id"] for room in rooms])
        response = self.client.get(f"/api/chat/{self.room_id}/messages/")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["room"]["ended_team_auto_delete_enabled"])
        self.assertIn(self.message.id, [message["id"] for message in response.data["messages"]])

    def test_expired_photos_deleted_without_deleting_unread_or_read_message_text(self):
        with TemporaryDirectory() as directory, self.settings(MEDIA_ROOT=directory):
            self.message.read_at = None
            self.message.save(update_fields=["read_at"])
            photo = MessageAttachment.objects.create(message=self.message,
                image=SimpleUploadedFile("retained.gif", b"GIF89a", content_type="image/gif"))
            image_path = Path(photo.image.path)
            self.assertEqual(cleanup_expired_attachments(), 1)
            self.assertFalse(image_path.exists())
            self.assertFalse(MessageAttachment.objects.filter(pk=photo.pk).exists())
            self.assertTrue(Message.objects.filter(pk=self.message.pk).exists())
            self.assertTrue(Team.objects.filter(pk=self.team.pk).exists())

    def test_ended_photo_kept_until_seven_days_even_if_read_long_ago(self):
        with TemporaryDirectory() as directory, self.settings(MEDIA_ROOT=directory):
            photo = MessageAttachment.objects.create(message=self.message,
                image=SimpleUploadedFile("recent.gif", b"GIF89a", content_type="image/gif"))
            Team.objects.filter(pk=self.team.pk).update(ended_at=timezone.now() - timedelta(days=6, hours=23))
            self.assertEqual(cleanup_expired_attachments(), 0)
            self.assertTrue(Path(photo.image.path).exists())

    def test_setting_is_exposed_in_admin_and_team_list_for_both_modes(self):
        for enabled in [False, True]:
            with self.subTest(enabled=enabled), self.settings(ENDED_TEAM_AUTO_DELETE_ENABLED=enabled):
                dashboard = self.client.get(f"/api/teams/{self.team.code}/admin/dashboard/").data
                teams = self.client.get("/api/teams/mine/").data["teams"]
                self.assertIs(dashboard["ended_team_auto_delete_enabled"], enabled)
                self.assertIs(teams[0]["ended_team_auto_delete_enabled"], enabled)

    def test_reenabling_restores_existing_seven_day_expiration(self):
        with self.settings(ENDED_TEAM_AUTO_DELETE_ENABLED=True):
            self.assertEqual(self.client.get(f"/api/chat/{self.room_id}/messages/").status_code, 403)
            self.assertEqual(cleanup_expired_ended_teams(), 1)
        self.assertFalse(Team.objects.filter(pk=self.team.pk).exists())

    def test_notification_expiration_still_runs_when_team_deletion_is_disabled(self):
        notice = Notification.objects.create(team=self.team, recipient=self.owner,
            kind=Notification.Kind.RESULT_AVAILABLE, title="결과")
        Notification.objects.filter(pk=notice.pk).update(created_at=timezone.now() - timedelta(days=8))
        self.assertEqual(cleanup_expired_notifications(), 1)
        self.assertTrue(Team.objects.filter(pk=self.team.pk).exists())
