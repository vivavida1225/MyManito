from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.teams.models import Participant, Team

from .guess_services import (
    ManitoGuessConflict,
    admin_manito_guess_payload,
    create_manito_guess_quiz,
    participant_manito_guess_payload,
    submit_manito_guess,
)


class ManitoGuessAnswerSerializer(serializers.Serializer):
    answer = serializers.CharField(trim_whitespace=False)

    def validate_answer(self, value):
        if not value.strip():
            raise serializers.ValidationError("답안을 입력해 주세요.")
        return value


def _guess_team(request, code, *, admin=False):
    team = get_object_or_404(Team, code=code)
    if admin:
        allowed = team.owner_id == request.user.id
    else:
        allowed = Participant.objects.filter(team=team, claimed_by=request.user).exists()
    if not allowed:
        raise PermissionDenied("팀 관리자만 사용할 수 있습니다." if admin else "이 팀의 참가자만 사용할 수 있습니다.")
    return team


class AdminManitoGuessView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, code):
        return Response(admin_manito_guess_payload(_guess_team(request, code, admin=True)))

    def post(self, request, code):
        team = _guess_team(request, code, admin=True)
        try:
            create_manito_guess_quiz(team)
        except ManitoGuessConflict as error:
            return Response({"detail": str(error)}, status=status.HTTP_409_CONFLICT)
        team.refresh_from_db()
        return Response(admin_manito_guess_payload(team), status=status.HTTP_201_CREATED)


class ParticipantManitoGuessView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, code):
        return Response(participant_manito_guess_payload(_guess_team(request, code), request.user))


class ManitoGuessAnswerView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, code):
        team = _guess_team(request, code)
        serializer = ManitoGuessAnswerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            submit_manito_guess(team, request.user, serializer.validated_data["answer"])
        except ManitoGuessConflict as error:
            return Response({"detail": str(error)}, status=status.HTTP_409_CONFLICT)
        team.refresh_from_db()
        return Response(participant_manito_guess_payload(team, request.user))
