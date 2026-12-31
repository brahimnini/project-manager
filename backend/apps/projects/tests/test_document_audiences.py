from datetime import date
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from apps.projects.models import Campaign, CampaignMembership, PedagogicalDocument
class PedagogicalDocumentAudienceTests(TestCase):
    def setUp(self):
        self.campaign = Campaign.objects.create(
            name="Campagne documents",
            programme=Campaign.Programme.BACHELOR,
            academic_year="2099",
            promotion="TEST",
            start_date=date.today(),
            min_group_size=1,
            max_group_size=3,
        )
        self.student = User.objects.create_user(username="student-docs")
        self.tutor = User.objects.create_user(username="tutor-docs")
        CampaignMembership.objects.create(user=self.student, campaign=self.campaign, role=CampaignMembership.Role.STUDENT)
        CampaignMembership.objects.create(user=self.tutor, campaign=self.campaign, role=CampaignMembership.Role.TUTOR)
        self.student_document = PedagogicalDocument.objects.create(
            title="Manuel étudiant",
            kind=PedagogicalDocument.Kind.GUIDE,
            file=SimpleUploadedFile("student.pdf", b"student"),
            audience_roles=[CampaignMembership.Role.STUDENT],
        )
        self.tutor_document = PedagogicalDocument.objects.create(
            title="Manuel tuteur",
            kind=PedagogicalDocument.Kind.GUIDE,
            file=SimpleUploadedFile("tutor.pdf", b"tutor"),
            audience_roles=[CampaignMembership.Role.TUTOR],
        )
    def test_library_and_download_are_filtered_by_role(self):
        client = Client()
        client.force_login(self.student)
        student_page = client.get("/documents/")
        self.assertEqual(student_page.status_code, 200)
        self.assertContains(student_page, "Manuel étudiant")
        self.assertNotContains(student_page, "Manuel tuteur")
        self.assertEqual(client.get(f"/documents/{self.student_document.pk}/download/").status_code, 200)
        self.assertEqual(client.get(f"/documents/{self.tutor_document.pk}/download/").status_code, 404)
        client.force_login(self.tutor)
        tutor_page = client.get("/documents/")
        self.assertContains(tutor_page, "Manuel tuteur")
        self.assertNotContains(tutor_page, "Manuel étudiant")
