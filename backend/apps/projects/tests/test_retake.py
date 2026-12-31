from datetime import date, timedelta

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import Client, TestCase
from django.utils import timezone

from apps.projects.models import (
    Campaign, CampaignMembership, DefenseJuryMember, DefenseSession,
    DefenseSessionParticipant, EvaluationSheet, EvaluationSignature,
    GroupMembership, ProjectGroup,
)


class RetakeDefenseTests(TestCase):
    def setUp(self):
        self.campaign = Campaign.objects.create(
            name="Campagne rattrapage",
            programme=Campaign.Programme.BACHELOR,
            academic_year="2099",
            promotion="TEST",
            start_date=date.today(),
            min_group_size=1,
            max_group_size=3,
        )
        self.users = [User.objects.create_user(username=f"student-{index}") for index in range(3)]
        for user in self.users:
            CampaignMembership.objects.create(user=user, campaign=self.campaign, role=CampaignMembership.Role.STUDENT)
        self.group = ProjectGroup.objects.create(campaign=self.campaign)
        self.memberships = [GroupMembership.objects.create(group=self.group, user=user, confirmed=True) for user in self.users]

    def test_retake_keeps_group_and_accepts_a_subset_of_members(self):
        start = timezone.now() + timedelta(days=10)
        normal = DefenseSession.objects.create(group=self.group, starts_at=start, ends_at=start + timedelta(minutes=40), room="A1")
        retake = DefenseSession.objects.create(
            group=self.group,
            kind=DefenseSession.Kind.RETAKE,
            starts_at=start + timedelta(days=2),
            ends_at=start + timedelta(days=2, minutes=40),
            room="A2",
        )
        DefenseSessionParticipant.objects.create(session=retake, membership=self.memberships[0])
        DefenseSessionParticipant.objects.create(session=retake, membership=self.memberships[2])

        self.assertEqual(normal.group_id, retake.group_id)
        self.assertEqual(retake.participants.count(), 2)
        self.assertEqual({item.membership_id for item in retake.participants.all()}, {self.memberships[0].pk, self.memberships[2].pk})
        self.assertEqual(set(retake.participant_users().values_list("pk", flat=True)), {self.users[0].pk, self.users[2].pk})

    def test_only_one_retake_is_allowed_for_a_group(self):
        start = timezone.now() + timedelta(days=10)
        DefenseSession.objects.create(group=self.group, starts_at=start, ends_at=start + timedelta(minutes=40), room="A1")
        DefenseSession.objects.create(group=self.group, kind=DefenseSession.Kind.RETAKE, starts_at=start + timedelta(days=2), ends_at=start + timedelta(days=2, minutes=40), room="A2")
        with self.assertRaises(Exception):
            DefenseSession.objects.create(group=self.group, kind=DefenseSession.Kind.RETAKE, starts_at=start + timedelta(days=3), ends_at=start + timedelta(days=3, minutes=40), room="A3")

    def test_participant_must_belong_to_the_same_group(self):
        other_group = ProjectGroup.objects.create(campaign=self.campaign)
        outsider = User.objects.create_user(username="outsider")
        CampaignMembership.objects.create(user=outsider, campaign=self.campaign, role=CampaignMembership.Role.STUDENT)
        other_member = GroupMembership.objects.create(group=other_group, user=outsider, confirmed=True)
        start = timezone.now() + timedelta(days=10)
        retake = DefenseSession.objects.create(group=self.group, kind=DefenseSession.Kind.RETAKE, starts_at=start, ends_at=start + timedelta(minutes=40), room="A1")
        with self.assertRaises(ValidationError):
            DefenseSessionParticipant.objects.create(session=retake, membership=other_member)

    def test_retake_jury_member_can_sign_retake_sheet_when_group_has_normal_defense(self):
        start = timezone.now() + timedelta(days=10)
        DefenseSession.objects.create(
            group=self.group,
            starts_at=start,
            ends_at=start + timedelta(minutes=40),
            room="A1",
        )
        retake = DefenseSession.objects.create(
            group=self.group,
            kind=DefenseSession.Kind.RETAKE,
            starts_at=start + timedelta(days=2),
            ends_at=start + timedelta(days=2, minutes=40),
            room="A2",
        )
        jury_member = User.objects.create_user(username="pilot-jury")
        CampaignMembership.objects.create(
            user=jury_member, campaign=self.campaign, role=CampaignMembership.Role.JURY_MEMBER
        )
        DefenseJuryMember.objects.create(session=retake, user=jury_member)
        evaluation = EvaluationSheet.objects.create(group=self.group, session=retake)

        signature = EvaluationSignature.objects.create(
            evaluation=evaluation,
            signer=jury_member,
        )

        self.assertEqual(signature.evaluation.session_id, retake.pk)

    def test_pilot_evaluation_detail_shows_single_retake_participant(self):
        self.users[0].first_name = "Étudiant"
        self.users[0].last_name = "Rattrapage"
        self.users[0].save(update_fields=["first_name", "last_name"])
        pilot = User.objects.create_user(username="pilot-retake")
        CampaignMembership.objects.create(
            user=pilot, campaign=self.campaign, role=CampaignMembership.Role.PILOT
        )
        start = timezone.now() + timedelta(days=10)
        DefenseSession.objects.create(
            group=self.group,
            starts_at=start,
            ends_at=start + timedelta(minutes=40),
            room="A1",
        )
        retake = DefenseSession.objects.create(
            group=self.group,
            kind=DefenseSession.Kind.RETAKE,
            starts_at=start + timedelta(days=2),
            ends_at=start + timedelta(days=2, minutes=40),
            room="A2",
        )
        DefenseSessionParticipant.objects.create(session=retake, membership=self.memberships[0])
        evaluation = EvaluationSheet.objects.create(group=self.group, session=retake)

        client = Client()
        client.force_login(pilot)
        response = client.get(f"/pilot/evaluations/{evaluation.pk}/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Étudiant concerné par le rattrapage")
        self.assertContains(response, "Étudiant Rattrapage")
        self.assertNotContains(response, "AJUSTEMENTS INDIVIDUELS")

    def test_group_dossier_shows_retake_session_and_result(self):
        pilot = User.objects.create_user(username="pilot-dossier")
        CampaignMembership.objects.create(
            user=pilot, campaign=self.campaign, role=CampaignMembership.Role.PILOT
        )
        start = timezone.now() + timedelta(days=10)
        normal = DefenseSession.objects.create(
            group=self.group, starts_at=start, ends_at=start + timedelta(minutes=40), room="A1"
        )
        retake = DefenseSession.objects.create(
            group=self.group, kind=DefenseSession.Kind.RETAKE,
            starts_at=start + timedelta(days=2), ends_at=start + timedelta(days=2, minutes=40), room="A2"
        )
        DefenseSessionParticipant.objects.create(session=retake, membership=self.memberships[0])
        EvaluationSheet.objects.create(
            group=self.group, session=normal, oral_a=12, oral_b=12, report_a=12,
            report_b=12, technical_a=12, technical_b=12,
        )
        EvaluationSheet.objects.create(
            group=self.group, session=retake, oral_a=10, oral_b=10, report_a=10,
            report_b=10, technical_a=10, technical_b=10,
        )

        client = Client()
        client.force_login(pilot)
        response = client.get(f"/pilot/groups/{self.group.pk}/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Soutenance de rattrapage")
        self.assertContains(response, "Fiche d’évaluation · Rattrapage")
        self.assertContains(response, "10,00 / 20")

    def test_retake_can_be_scheduled_after_the_normal_defense_period(self):
        period_start = timezone.now() + timedelta(days=10)
        period_end = period_start + timedelta(days=2)
        self.campaign.defense_period_start = period_start
        self.campaign.defense_period_end = period_end
        self.campaign.save()

        normal_start = period_start + timedelta(hours=1)
        DefenseSession.objects.create(
            group=self.group,
            starts_at=normal_start,
            ends_at=normal_start + timedelta(minutes=40),
            room="A1",
        )
        retake_start = period_end + timedelta(days=7)
        retake = DefenseSession.objects.create(
            group=self.group,
            kind=DefenseSession.Kind.RETAKE,
            starts_at=retake_start,
            ends_at=retake_start + timedelta(minutes=40),
            room="A2",
        )
        self.assertEqual(retake.kind, DefenseSession.Kind.RETAKE)
