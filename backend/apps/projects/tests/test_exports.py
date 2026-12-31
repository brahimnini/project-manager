from datetime import date, timedelta
from io import BytesIO

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.utils import timezone
from openpyxl import load_workbook

from apps.projects.models import (
    Campaign,
    CampaignMembership,
    DefenseSession,
    EvaluationSheet,
    GroupMembership,
    ProjectGroup,
    Topic,
)


class PilotCampaignExportTests(TestCase):
    def setUp(self):
        self.campaign = Campaign.objects.create(
            name="Campagne export",
            programme=Campaign.Programme.BACHELOR,
            academic_year="2099",
            promotion="TEST",
            start_date=date.today(),
            min_group_size=1,
            max_group_size=3,
        )
        self.pilot = User.objects.create_user(username="pilot-export")
        self.tutor = User.objects.create_user(username="tutor-export", first_name="Alice", last_name="Tutor")
        self.student = User.objects.create_user(username="student-export", first_name="Sam", last_name="Student")
        CampaignMembership.objects.create(user=self.pilot, campaign=self.campaign, role=CampaignMembership.Role.PILOT)
        CampaignMembership.objects.create(user=self.tutor, campaign=self.campaign, role=CampaignMembership.Role.TUTOR)
        CampaignMembership.objects.create(user=self.student, campaign=self.campaign, role=CampaignMembership.Role.STUDENT)
        self.group = ProjectGroup.objects.create(campaign=self.campaign, name="Équipe export")
        GroupMembership.objects.create(group=self.group, user=self.student, confirmed=True)
        topic = Topic.objects.create(
            campaign=self.campaign,
            kind=Topic.Kind.TUTOR_CATALOG,
            title="Sujet export",
            description="Description",
            tutor=self.tutor,
            status=Topic.Status.AVAILABLE,
        )
        topic.assign(self.group)
        starts_at = timezone.now() + timedelta(days=2)
        self.session = DefenseSession.objects.create(
            group=self.group,
            starts_at=starts_at,
            ends_at=starts_at + timedelta(minutes=40),
            room="A1",
        )
        evaluation = EvaluationSheet.objects.create(
            group=self.group,
            session=self.session,
            oral_a=12,
            oral_b=12,
            report_a=14,
            report_b=14,
            technical_a=15,
            technical_b=15,
            conformity_confirmed=True,
            status=EvaluationSheet.Status.VALIDATED,
        )
        EvaluationSheet.objects.filter(pk=evaluation.pk).update(published_at=timezone.now())

    def test_pilot_export_page_is_campaign_scoped(self):
        client = Client()
        client.force_login(self.pilot)
        response = client.get(f"/pilot/exports/?campaign={self.campaign.pk}")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Exports d’une campagne")
        self.assertContains(response, "Télécharger le classeur Excel")

    def test_workbook_contains_tutors_results_and_defenses(self):
        client = Client()
        client.force_login(self.pilot)
        response = client.get(f"/pilot/exports.xlsx?campaign={self.campaign.pk}")
        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(BytesIO(response.content), read_only=True, data_only=True)
        self.assertEqual(workbook.sheetnames, ["Tuteurs", "Résultats", "Soutenances"])
        tutor_values = list(workbook["Tuteurs"].values)
        result_values = list(workbook["Résultats"].values)
        defense_values = list(workbook["Soutenances"].values)
        self.assertIn("Alice Tutor", tutor_values[1])
        self.assertIn("Sam Student", result_values[1])
        self.assertTrue(any("Équipe export" in str(value) for value in defense_values[1]))
