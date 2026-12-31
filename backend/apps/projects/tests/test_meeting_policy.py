from datetime import date, timedelta

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from apps.projects.models import Campaign, CampaignMembership, ProjectGroup, ProjectMeeting


class MeetingPolicyTests(TestCase):
    def setUp(self):
        self.campaign = Campaign.objects.create(
            name="Campagne réunions",
            programme=Campaign.Programme.BACHELOR,
            academic_year="2099",
            promotion="TEST",
            start_date=date.today(),
            min_group_size=1,
            max_group_size=3,
        )
        self.student = User.objects.create_user(username="meeting-student")
        CampaignMembership.objects.create(
            user=self.student,
            campaign=self.campaign,
            role=CampaignMembership.Role.STUDENT,
        )
        self.group = ProjectGroup.objects.create(
            campaign=self.campaign,
            finalized_at=timezone.now(),
        )

    def meeting(self, status=ProjectMeeting.Status.PROPOSED, **kwargs):
        start = timezone.now() + timedelta(days=1)
        return ProjectMeeting.objects.create(
            group=self.group,
            proposed_start=start,
            proposed_end=start + timedelta(hours=1),
            agenda="Point de suivi",
            status=status,
            **kwargs,
        )

    def test_only_one_active_meeting_is_allowed(self):
        self.meeting()
        with self.assertRaises(ValidationError):
            self.meeting()

    def test_same_category_can_be_repeated_after_validation(self):
        self.meeting(status=ProjectMeeting.Status.VALIDATED)
        second = self.meeting()
        self.assertEqual(second.status, ProjectMeeting.Status.PROPOSED)

    def test_cancellation_requires_reason_and_allows_a_new_meeting(self):
        first = self.meeting()
        first.status = ProjectMeeting.Status.CANCELLED
        with self.assertRaises(ValidationError):
            first.save()

        first.cancellation_reason = "Réunion non tenue : absence du tuteur."
        first.save()
        self.assertIsNotNone(first.cancelled_at)

        second = self.meeting()
        self.assertEqual(second.status, ProjectMeeting.Status.PROPOSED)

        first.status = ProjectMeeting.Status.ACCEPTED
        with self.assertRaises(ValidationError):
            first.save()
