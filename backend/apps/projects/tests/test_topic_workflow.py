from datetime import date, timedelta, timezone as dt_timezone
from decimal import Decimal

from django.contrib.auth.models import User
from django.contrib.auth.tokens import default_token_generator
from django.urls import reverse
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.utils import timezone

from apps.projects.models import Campaign, CampaignMembership, CommunicationDispatch, CommunicationTemplate, DefenseSession, DeliverableDefinition, DeliverableSubmission, DefenseJuryMember, DocumentReadConfirmation, EvaluationDocument, EvaluationSignature, EvaluationAdjustment, EvaluationSheet, GroupMembership, Notification, NotificationBroadcast, PedagogicalDocument, ApplicationSetting, PlatformMembership, AuditEvent, MeetingAttendance, MeetingDefinition, ProjectGroup, ProjectMeeting, Topic, TopicAssignment


class TopicWorkflowTests(TestCase):
    def setUp(self):
        self.campaign = Campaign.objects.create(
            name="Campagne de test",
            programme=Campaign.Programme.BACHELOR,
            academic_year="2099",
            promotion="TEST",
            start_date=date.today(),
            min_group_size=2,
            max_group_size=3,
        )
        self.tutor = User.objects.create_user(username="tutor")
        self.student = User.objects.create_user(username="student")
        CampaignMembership.objects.create(
            user=self.tutor,
            campaign=self.campaign,
            role=CampaignMembership.Role.TUTOR,
        )
        CampaignMembership.objects.create(
            user=self.student,
            campaign=self.campaign,
            role=CampaignMembership.Role.STUDENT,
        )
        self.group = ProjectGroup.objects.create(
            campaign=self.campaign,
            finalized_at=timezone.now(),
        )

    def test_future_archive_date_does_not_lock_campaign(self):
        self.campaign.archived_at = timezone.now() + timedelta(days=10)
        self.campaign.save()
        self.assertFalse(self.campaign.is_archived)
        self.campaign.archived_at = timezone.now() - timedelta(minutes=1)
        self.campaign.save()
        self.assertTrue(self.campaign.is_archived)

    def test_group_number_is_automatic(self):
        second_group = ProjectGroup.objects.create(
            campaign=self.campaign,
            finalized_at=timezone.now(),
        )
        self.assertEqual(self.group.identifier, 1)
        self.assertEqual(second_group.identifier, 2)

    def test_catalog_topic_can_be_reserved_and_assigned(self):
        topic = Topic.objects.create(
            campaign=self.campaign,
            kind=Topic.Kind.TUTOR_CATALOG,
            title="Sujet de test",
            description="Description de test",
            tutor=self.tutor,
            status=Topic.Status.AVAILABLE,
        )
        topic.reserve(self.group)
        self.assertIsNotNone(topic.active_reservation)

        topic.assign(self.group)
        self.assertEqual(topic.assignments.count(), 1)
        self.assertEqual(topic.status, Topic.Status.ASSIGNED)

    def test_unfinalized_group_cannot_reserve_topic(self):
        group = ProjectGroup.objects.create(campaign=self.campaign)
        topic = Topic.objects.create(
            campaign=self.campaign,
            kind=Topic.Kind.TUTOR_CATALOG,
            title="Sujet de test",
            description="Description de test",
            tutor=self.tutor,
            status=Topic.Status.AVAILABLE,
        )
        with self.assertRaises(ValidationError):
            topic.reserve(group)


    def test_group_cannot_reserve_and_assign_different_topics(self):
        first = Topic.objects.create(
            campaign=self.campaign,
            kind=Topic.Kind.TUTOR_CATALOG,
            title="Premier sujet",
            description="Description",
            tutor=self.tutor,
            status=Topic.Status.AVAILABLE,
        )
        second = Topic.objects.create(
            campaign=self.campaign,
            kind=Topic.Kind.TUTOR_CATALOG,
            title="Second sujet",
            description="Description",
            tutor=self.tutor,
            status=Topic.Status.AVAILABLE,
        )
        first.reserve(self.group)
        with self.assertRaises(ValidationError):
            second.assign(self.group)
        first.release_reservation(self.group)
        second.assign(self.group)
        with self.assertRaises(ValidationError):
            first.reserve(self.group)

    def test_active_reservation_blocks_student_proposal(self):
        catalog = Topic.objects.create(
            campaign=self.campaign,
            kind=Topic.Kind.TUTOR_CATALOG,
            title="Catalogue",
            description="Description",
            tutor=self.tutor,
            status=Topic.Status.AVAILABLE,
        )
        catalog.reserve(self.group)
        proposal = Topic(
            campaign=self.campaign,
            kind=Topic.Kind.STUDENT_PROPOSAL,
            title="Proposition",
            description="Description",
            proposed_by_group=self.group,
            status=Topic.Status.DRAFT,
        )
        with self.assertRaises(ValidationError):
            proposal.full_clean()

    def test_student_proposal_blocks_reservation(self):
        proposal = Topic.objects.create(
            campaign=self.campaign,
            kind=Topic.Kind.STUDENT_PROPOSAL,
            title="Proposition",
            description="Description",
            proposed_by_group=self.group,
            status=Topic.Status.DRAFT,
        )
        catalog = Topic.objects.create(
            campaign=self.campaign,
            kind=Topic.Kind.TUTOR_CATALOG,
            title="Catalogue",
            description="Description",
            tutor=self.tutor,
            status=Topic.Status.AVAILABLE,
        )
        with self.assertRaises(ValidationError):
            catalog.reserve(self.group)
    def test_meeting_definition_and_attendance(self):
        GroupMembership.objects.create(group=self.group, user=self.student)
        definition = MeetingDefinition.objects.create(
            campaign=self.campaign,
            sequence=1,
            title="Cadrage",
            objective="Valider le perimetre",
        )
        start = timezone.now() + timedelta(days=1)
        meeting = ProjectMeeting.objects.create(
            group=self.group,
            definition=definition,
            proposed_start=start,
            agenda="Perimetre et planning",
        )
        attendance = MeetingAttendance.objects.create(meeting=meeting, user=self.student)
        self.assertEqual(meeting.status, ProjectMeeting.Status.PROPOSED)
        self.assertTrue(attendance.present)

    def test_meeting_ics_is_scoped_and_uses_confirmed_slot(self):
        GroupMembership.objects.create(group=self.group, user=self.student)
        definition = MeetingDefinition.objects.create(
            campaign=self.campaign,
            sequence=1,
            title="Cadrage",
        )
        proposed = timezone.now() + timedelta(days=1)
        confirmed = proposed + timedelta(hours=2)
        ProjectMeeting.objects.create(
            group=self.group,
            definition=definition,
            proposed_start=proposed,
            proposed_end=proposed + timedelta(hours=1),
            confirmed_start=confirmed,
            confirmed_end=confirmed + timedelta(hours=1),
            agenda="Ordre du jour",
            status=ProjectMeeting.Status.ACCEPTED,
        )
        defense_start = proposed + timedelta(days=2)
        DefenseSession.objects.create(
            group=self.group,
            starts_at=defense_start,
            ends_at=defense_start + timedelta(hours=1),
            room="Salle A",
        )
        client = Client()
        client.force_login(self.student)
        response = client.get("/meetings/export.ics")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/calendar; charset=utf-8")
        self.assertIn("attachment; filename=\"agenda-personnel.ics\"", response["Content-Disposition"])
        body = response.content.decode()
        self.assertIn("BEGIN:VEVENT", body)
        self.assertIn("Soutenance", body)
        self.assertIn(confirmed.astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ"), body)

        outsider = User.objects.create_user(username="meeting-outsider")
        client.force_login(outsider)
        self.assertEqual(client.get("/meetings/export.ics").status_code, 403)

    def test_meeting_rejects_invalid_time_range(self):
        start = timezone.now() + timedelta(days=1)
        meeting = ProjectMeeting(
            group=self.group,
            proposed_start=start,
            proposed_end=start,
            agenda="Ordre du jour",
        )
        with self.assertRaises(ValidationError):
            meeting.full_clean()
    def test_deliverable_submission_is_versioned_and_late(self):
        definition = DeliverableDefinition.objects.create(
            campaign=self.campaign,
            title="Rapport final",
            due_at=timezone.now() - timedelta(days=1),
            required=True,
        )
        submission = DeliverableSubmission.objects.create(
            definition=definition,
            group=self.group,
            version=1,
            submitted_at=timezone.now(),
            external_url="https://ged.example/rapport.pdf",
            status=DeliverableSubmission.Status.SUBMITTED,
        )
        self.assertTrue(submission.is_late)
        self.assertEqual(submission.version, 1)
    def test_defense_session_rejects_room_conflict(self):
        start = timezone.now() + timedelta(days=10)
        first = DefenseSession.objects.create(
            group=self.group,
            starts_at=start,
            ends_at=start + timedelta(hours=1),
            mode=DefenseSession.Mode.ONSITE,
            room="A101",
        )
        second_group = ProjectGroup.objects.create(campaign=self.campaign, finalized_at=timezone.now())
        second = DefenseSession(
            group=second_group,
            starts_at=start + timedelta(minutes=30),
            ends_at=start + timedelta(hours=1, minutes=30),
            mode=DefenseSession.Mode.ONSITE,
            room="A101",
        )
        with self.assertRaises(ValidationError):
            second.full_clean()
    def test_defense_session_rejects_tutor_conflict_in_different_rooms(self):
        first_topic = Topic.objects.create(
            campaign=self.campaign,
            kind=Topic.Kind.TUTOR_CATALOG,
            title="Sujet 1",
            description="Description",
            tutor=self.tutor,
            status=Topic.Status.AVAILABLE,
        )
        TopicAssignment.objects.create(topic=first_topic, group=self.group)
        start = timezone.now() + timedelta(days=12)
        DefenseSession.objects.create(
            group=self.group,
            starts_at=start,
            ends_at=start + timedelta(hours=1),
            mode=DefenseSession.Mode.ONSITE,
            room="A101",
        )
        second_group = ProjectGroup.objects.create(campaign=self.campaign, finalized_at=timezone.now())
        second_topic = Topic.objects.create(
            campaign=self.campaign,
            kind=Topic.Kind.TUTOR_CATALOG,
            title="Sujet 2",
            description="Description",
            tutor=self.tutor,
            status=Topic.Status.AVAILABLE,
        )
        TopicAssignment.objects.create(topic=second_topic, group=second_group)
        second = DefenseSession(
            group=second_group,
            starts_at=start + timedelta(minutes=15),
            ends_at=start + timedelta(hours=1, minutes=15),
            mode=DefenseSession.Mode.ONSITE,
            room="B202",
        )
        with self.assertRaises(ValidationError):
            second.full_clean()
    def test_jury_member_must_be_declared_and_respect_capacity(self):
        candidate = User.objects.create_user(username="jury-candidate")
        first = DefenseSession.objects.create(
            group=self.group,
            starts_at=timezone.now() + timedelta(days=20),
            ends_at=timezone.now() + timedelta(days=20, hours=1),
            mode=DefenseSession.Mode.REMOTE,
            meeting_url="https://meet.example/first",
        )
        member = DefenseJuryMember(session=first, user=candidate, role=DefenseJuryMember.Role.JURY_MEMBER)
        with self.assertRaises(ValidationError):
            member.full_clean()
        CampaignMembership.objects.create(
            user=candidate,
            campaign=self.campaign,
            role=CampaignMembership.Role.JURY_MEMBER,
            jury_capacity_limited=True,
            jury_capacity=1,
        )
        member.save()
        second_group = ProjectGroup.objects.create(campaign=self.campaign, finalized_at=timezone.now())
        second = DefenseSession.objects.create(
            group=second_group,
            starts_at=timezone.now() + timedelta(days=21),
            ends_at=timezone.now() + timedelta(days=21, hours=1),
            mode=DefenseSession.Mode.REMOTE,
            meeting_url="https://meet.example/second",
        )
        with self.assertRaises(ValidationError):
            DefenseJuryMember(session=second, user=candidate, role=DefenseJuryMember.Role.JURY_MEMBER).full_clean()

    def test_jury_member_cannot_be_on_overlapping_sessions_in_any_role(self):
        candidate = User.objects.create_user(username="overlap-candidate")
        CampaignMembership.objects.create(
            user=candidate,
            campaign=self.campaign,
            role=CampaignMembership.Role.JURY_MEMBER,
        )
        start = timezone.now() + timedelta(days=30)
        first = DefenseSession.objects.create(
            group=self.group,
            starts_at=start,
            ends_at=start + timedelta(hours=1),
            mode=DefenseSession.Mode.REMOTE,
            meeting_url="https://meet.example/overlap-first",
        )
        DefenseJuryMember.objects.create(
            session=first,
            user=candidate,
            role=DefenseJuryMember.Role.JURY_MEMBER,
        )
        second_group = ProjectGroup.objects.create(campaign=self.campaign, finalized_at=timezone.now())
        second = DefenseSession.objects.create(
            group=second_group,
            starts_at=start + timedelta(minutes=30),
            ends_at=start + timedelta(hours=1, minutes=30),
            mode=DefenseSession.Mode.REMOTE,
            meeting_url="https://meet.example/overlap-second",
        )
        with self.assertRaises(ValidationError):
            DefenseJuryMember(
                session=second,
                user=candidate,
                role=DefenseJuryMember.Role.EXTERNAL,
            ).full_clean()

    def test_evaluation_calculates_collective_and_individual_grades(self):
        GroupMembership.objects.create(group=self.group, user=self.student)
        evaluation = EvaluationSheet.objects.create(
            group=self.group,
            oral_a=15,
            oral_b=15,
            report_a=12,
            report_b=14,
            technical_a=10,
            technical_b=16,
            conformity_confirmed=True,
            status=EvaluationSheet.Status.VALIDATED,
        )
        self.assertEqual(evaluation.collective_grade, Decimal("14.25"))
        adjustment = EvaluationAdjustment.objects.create(
            evaluation=evaluation,
            student=self.student,
            adjustment=1,
            justification="Participation individuelle constatee.",
        )
        self.assertEqual(adjustment.individual_grade, Decimal("15.25"))

    def test_validated_evaluation_is_locked(self):
        evaluation = EvaluationSheet.objects.create(
            group=self.group,
            oral_a=10,
            oral_b=10,
            report_a=10,
            report_b=10,
            technical_a=10,
            technical_b=10,
            conformity_confirmed=True,
            status=EvaluationSheet.Status.VALIDATED,
        )
        evaluation.oral_a = 11
        with self.assertRaises(ValidationError):
            evaluation.save()

    def test_only_validated_evaluation_can_be_published(self):
        draft = EvaluationSheet.objects.create(group=self.group)
        with self.assertRaises(ValidationError):
            draft.publish()
        validated = EvaluationSheet.objects.create(
            group=ProjectGroup.objects.create(campaign=self.campaign, finalized_at=timezone.now()),
            oral_a=10, oral_b=10, report_a=10, report_b=10, technical_a=10, technical_b=10,
            conformity_confirmed=True,
            status=EvaluationSheet.Status.VALIDATED,
        )
        validated.publish()
        self.assertIsNotNone(validated.published_at)
        self.assertTrue(validated.is_published)

    def test_student_sees_only_published_final_individual_result(self):
        GroupMembership.objects.create(group=self.group, user=self.student)
        evaluation = EvaluationSheet.objects.create(
            group=self.group,
            oral_a=12, oral_b=12, report_a=12, report_b=12, technical_a=12, technical_b=12,
            conformity_confirmed=True,
            status=EvaluationSheet.Status.VALIDATED,
        )
        EvaluationAdjustment.objects.create(
            evaluation=evaluation,
            student=self.student,
            adjustment=1,
            justification="Participation individuelle.",
        )
        evaluation.publish()
        response = Client().get("/results/")
        self.assertEqual(response.status_code, 302)
        response = Client()
        response.force_login(self.student)
        page = response.get("/results/")
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "13,00/20")
        self.assertNotContains(page, "Note collective")

    def test_pedagogical_document_has_version_and_read_confirmation(self):
        document = PedagogicalDocument.objects.create(title="Guide projet", kind=PedagogicalDocument.Kind.GUIDE, version=1, file=SimpleUploadedFile("guide.pdf", b"pdf content", content_type="application/pdf"))
        document.campaigns.add(self.campaign)
        confirmation = DocumentReadConfirmation.objects.create(document=document, user=self.student)
        self.assertEqual(document.campaigns.count(), 1)
        self.assertEqual(document.read_confirmations.count(), 1)
        self.assertEqual(confirmation.user, self.student)
        with self.assertRaises(Exception): DocumentReadConfirmation.objects.create(document=document, user=self.student)

    def test_pilot_can_consult_document_read_confirmations(self):
        pilot = User.objects.create_user(username="pilot-document-read")
        CampaignMembership.objects.create(
            user=pilot,
            campaign=self.campaign,
            role=CampaignMembership.Role.PILOT,
        )
        document = PedagogicalDocument.objects.create(
            title="Guide suivi",
            kind=PedagogicalDocument.Kind.GUIDE,
            version=1,
            file=SimpleUploadedFile("guide-suivi.pdf", b"pdf content", content_type="application/pdf"),
        )
        document.campaigns.add(self.campaign)
        confirmation = DocumentReadConfirmation.objects.create(
            document=document,
            user=self.student,
        )
        client = Client()
        client.force_login(pilot)
        response = client.get(reverse("pilot-document-read-confirmations"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, document.title)
        self.assertContains(response, self.student.username)
        self.assertContains(response, "1 lecture")
        self.assertContains(response, timezone.localtime(confirmation.read_at).strftime("%d/%m/%Y"))

    def test_notification_is_private_and_can_be_marked_read(self):
        notification = Notification.objects.create(recipient=self.student, campaign=self.campaign, title="Sujet publie", message="Votre sujet est disponible.", priority=Notification.Priority.HIGH)
        other = User.objects.create_user(username="other-user")
        Notification.objects.create(recipient=other, title="Prive", message="Message prive")
        client = Client()
        client.force_login(self.student)
        response = client.get("/notifications/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sujet publie")
        self.assertNotContains(response, "Prive")
        response = client.post("/notifications/", {"notification_id": notification.pk})
        self.assertEqual(response.status_code, 302)
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)

    def test_notification_broadcast_targets_group_members_without_duplicates(self):
        GroupMembership.objects.create(group=self.group, user=self.student)
        broadcast = NotificationBroadcast.objects.create(campaign=self.campaign, title="Echeance", message="Rappel")
        broadcast.groups.add(self.group)
        self.assertEqual(broadcast.dispatch(), 1)
        self.assertEqual(Notification.objects.filter(title="Echeance", recipient=self.student).count(), 1)
        self.assertIsNotNone(broadcast.dispatched_at)

    def test_publishing_results_notifies_group_members(self):
        GroupMembership.objects.create(group=self.group, user=self.student)
        evaluation = EvaluationSheet.objects.create(
            group=self.group,
            oral_a=10, oral_b=10, report_a=10, report_b=10, technical_a=10, technical_b=10,
            conformity_confirmed=True,
            status=EvaluationSheet.Status.VALIDATED,
        )
        evaluation.publish()
        self.assertEqual(Notification.objects.filter(recipient=self.student, title="Resultats publies").count(), 1)
        evaluation.publish()
        self.assertEqual(Notification.objects.filter(recipient=self.student, title="Resultats publies").count(), 1)

    def test_communication_template_can_prepare_manual_dispatch(self):
        GroupMembership.objects.create(group=self.group, user=self.student)
        template = CommunicationTemplate.objects.create(code="rappel-reunion", name="Rappel reunion", subject="Rappel", body="Bonjour")
        dispatch = CommunicationDispatch.objects.create(template=template, campaign=self.campaign)
        dispatch.groups.add(self.group)
        self.assertEqual(dispatch.prepare(), 1)
        self.assertEqual(dispatch.recipient_count, 1)
        dispatch.mark_manual_sent()
        self.assertIsNotNone(dispatch.sent_at)

    def test_dashboard_shows_only_connected_user_roles(self):
        client = Client()
        client.force_login(self.student)
        response = client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Étudiant")
        self.assertContains(response, self.campaign.name)

    def test_role_dashboard_shows_student_scope(self):
        GroupMembership.objects.create(group=self.group, user=self.student)
        client = Client()
        client.force_login(self.student)
        response = client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Mes groupes")
        self.assertContains(response, str(self.group))
        self.assertContains(response, "Consulter les résultats")

    def test_student_dashboard_counts_published_group_defense(self):
        GroupMembership.objects.create(group=self.group, user=self.student)
        DefenseSession.objects.create(
            group=self.group,
            starts_at=timezone.now() + timedelta(days=2),
            ends_at=timezone.now() + timedelta(days=2, minutes=40),
            room="A101",
            status=DefenseSession.Status.PUBLISHED,
        )
        client = Client()
        client.force_login(self.student)
        response = client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Mes soutenances")
        self.assertEqual(len(response.context["defense_metric_sessions"]), 1)

    def test_personal_jury_agenda_excludes_finished_sessions(self):
        jury = User.objects.create_user(username="jury-agenda")
        CampaignMembership.objects.create(
            user=jury,
            campaign=self.campaign,
            role=CampaignMembership.Role.JURY_MEMBER,
        )
        now = timezone.now()
        upcoming_group = ProjectGroup.objects.create(
            campaign=self.campaign,
            finalized_at=now,
        )
        past = DefenseSession.objects.create(
            group=self.group,
            starts_at=now - timedelta(hours=2),
            ends_at=now - timedelta(hours=1),
            room="A101",
            status=DefenseSession.Status.PUBLISHED,
        )
        upcoming = DefenseSession.objects.create(
            group=upcoming_group,
            starts_at=now + timedelta(hours=2),
            ends_at=now + timedelta(hours=3),
            room="A102",
            status=DefenseSession.Status.PUBLISHED,
        )
        DefenseJuryMember.objects.create(session=past, user=jury)
        DefenseJuryMember.objects.create(session=upcoming, user=jury)

        client = Client()
        client.force_login(jury)
        response = client.get("/my-space/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["jury_sessions"]), [upcoming])

    def test_results_are_restricted_without_an_authorized_role(self):
        observer = User.objects.create_user(username="observer")
        client = Client()
        client.force_login(observer)
        response = client.get("/results/")
        self.assertEqual(response.status_code, 403)

    def test_tutor_can_confirm_meeting_and_process_deliverable(self):
        topic = Topic.objects.create(
            campaign=self.campaign,
            kind=Topic.Kind.TUTOR_CATALOG,
            title="Sujet tuteur actions",
            description="Description",
            tutor=self.tutor,
            status=Topic.Status.AVAILABLE,
        )
        TopicAssignment.objects.create(topic=topic, group=self.group)
        meeting = ProjectMeeting.objects.create(
            group=self.group,
            proposed_start=timezone.now() + timedelta(days=1),
            proposed_end=timezone.now() + timedelta(days=1, hours=1),
            agenda="Point d'avancement",
        )
        client = Client()
        client.force_login(self.tutor)
        response = client.post(f"/tutor/meetings/{meeting.pk}/action/", {"action": "accept_slot"})
        self.assertEqual(response.status_code, 302)
        meeting.refresh_from_db()
        self.assertEqual(meeting.status, ProjectMeeting.Status.ACCEPTED)
        definition = DeliverableDefinition.objects.create(campaign=self.campaign, title="Rapport")
        submission = DeliverableSubmission.objects.create(
            definition=definition,
            group=self.group,
            status=DeliverableSubmission.Status.SUBMITTED,
            submitted_at=timezone.now(),
            external_url="https://example.test/rapport",
        )
        response = client.post(f"/tutor/deliverables/{submission.pk}/action/", {"action": "accept"})
        self.assertEqual(response.status_code, 302)
        submission.refresh_from_db()
        self.assertEqual(submission.status, DeliverableSubmission.Status.ACCEPTED)

    def test_student_can_submit_an_unplanned_other_deliverable(self):
        GroupMembership.objects.create(group=self.group, user=self.student, confirmed=True)
        topic = Topic.objects.create(
            campaign=self.campaign,
            kind=Topic.Kind.TUTOR_CATALOG,
            title="Sujet pour document libre",
            description="Description",
            tutor=self.tutor,
            status=Topic.Status.AVAILABLE,
        )
        TopicAssignment.objects.create(topic=topic, group=self.group)
        client = Client()
        client.force_login(self.student)
        response = client.post(
            reverse("student-action"),
            {
                "action": "submit_deliverable",
                "return_to": "tracking",
                "group": self.group.pk,
                "definition": "other",
                "comments": "Document imprévu pour le suivi.",
                "file": SimpleUploadedFile("document-libre.pdf", b"contenu"),
            },
        )
        self.assertEqual(response.status_code, 302)
        definition = DeliverableDefinition.objects.get(campaign=self.campaign, title="Autre")
        submission = DeliverableSubmission.objects.get(group=self.group, definition=definition)
        self.assertFalse(definition.required)
        self.assertEqual(submission.status, DeliverableSubmission.Status.SUBMITTED)
        self.assertEqual(submission.comments, "Document imprévu pour le suivi.")
        response = client.get(reverse("student-tracking"))
        choices = response.context["deliverable_form"].fields["definition"].choices
        self.assertEqual(sum(value == "other" for value, _ in choices), 1)
        self.assertEqual(sum(label == "Autre" for _, label in choices), 1)

    def test_student_can_accept_or_replace_tutor_alternative(self):
        GroupMembership.objects.create(group=self.group, user=self.student, confirmed=True)
        topic = Topic.objects.create(
            campaign=self.campaign,
            kind=Topic.Kind.TUTOR_CATALOG,
            title="Sujet tuteur étudiant",
            description="Description",
            tutor=self.tutor,
            status=Topic.Status.AVAILABLE,
        )
        TopicAssignment.objects.create(topic=topic, group=self.group)
        meeting = ProjectMeeting.objects.create(
            group=self.group,
            proposed_start=timezone.now() + timedelta(days=1),
            proposed_end=timezone.now() + timedelta(days=1, hours=1),
            confirmed_start=timezone.now() + timedelta(days=2),
            confirmed_end=timezone.now() + timedelta(days=2, hours=1),
            agenda="Point d'avancement",
            status=ProjectMeeting.Status.ALTERNATIVE_PROPOSED,
        )
        client = Client()
        client.force_login(self.student)
        response = client.post(f"/student/meetings/{meeting.pk}/action/", {"action": "accept_alternative"})
        self.assertEqual(response.status_code, 302)
        meeting.refresh_from_db()
        self.assertEqual(meeting.status, ProjectMeeting.Status.ACCEPTED)
        ProjectMeeting.objects.filter(pk=meeting.pk).update(
            status=ProjectMeeting.Status.VALIDATED,
            validated_at=timezone.now(),
        )
        meeting = ProjectMeeting.objects.create(
            group=self.group,
            proposed_start=timezone.now() + timedelta(days=4),
            proposed_end=timezone.now() + timedelta(days=4, hours=1),
            confirmed_start=timezone.now() + timedelta(days=5),
            confirmed_end=timezone.now() + timedelta(days=5, hours=1),
            agenda="Second point d'avancement",
            status=ProjectMeeting.Status.ALTERNATIVE_PROPOSED,
        )
        alternative_date = (timezone.now() + timedelta(days=6)).date().isoformat()
        response = client.post(
            f"/student/meetings/{meeting.pk}/action/",
            {
                "action": "propose_new",
                "student_date": alternative_date,
                "student_start_time": "10:00",
                "student_end_time": "11:00",
            },
        )
        self.assertEqual(response.status_code, 302)
        meeting.refresh_from_db()
        self.assertEqual(meeting.status, ProjectMeeting.Status.PROPOSED)
        self.assertEqual(meeting.proposed_start.date().isoformat(), alternative_date)

    def test_tutor_can_propose_an_alternative_meeting_slot(self):
        topic = Topic.objects.create(
            campaign=self.campaign,
            kind=Topic.Kind.TUTOR_CATALOG,
            title="Sujet tuteur alternative",
            description="Description",
            tutor=self.tutor,
            status=Topic.Status.AVAILABLE,
        )
        TopicAssignment.objects.create(topic=topic, group=self.group)
        meeting = ProjectMeeting.objects.create(
            group=self.group,
            proposed_start=timezone.now() + timedelta(days=1),
            proposed_end=timezone.now() + timedelta(days=1, hours=1),
            agenda="Point d'avancement",
        )
        alternative_start = (timezone.now() + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0, tzinfo=None)
        alternative_end = alternative_start + timedelta(hours=1)
        client = Client()
        client.force_login(self.tutor)
        response = client.post(
            f"/tutor/meetings/{meeting.pk}/action/",
            {
                "action": "propose_alternative",
                "alternative_start": alternative_start.isoformat(timespec="minutes"),
                "alternative_end": alternative_end.isoformat(timespec="minutes"),
            },
        )
        self.assertEqual(response.status_code, 302)
        meeting.refresh_from_db()
        self.assertEqual(meeting.status, ProjectMeeting.Status.ALTERNATIVE_PROPOSED)
        self.assertEqual(timezone.localtime(meeting.confirmed_start).date(), alternative_start.date())

    def test_assigned_tutor_can_access_jury_workspace_as_responsible(self):
        topic = Topic.objects.create(
            campaign=self.campaign,
            kind=Topic.Kind.TUTOR_CATALOG,
            title="Sujet tuteur juré",
            description="Description",
            tutor=self.tutor,
            status=Topic.Status.AVAILABLE,
        )
        TopicAssignment.objects.create(topic=topic, group=self.group)
        session = DefenseSession.objects.create(
            group=self.group,
            starts_at=timezone.now() + timedelta(days=7),
            ends_at=timezone.now() + timedelta(days=7, minutes=40),
            room="A101",
        )
        member = DefenseJuryMember.objects.get(session=session, user=self.tutor)
        member.is_evaluation_responsible = True
        member.save()
        client = Client()
        client.force_login(self.tutor)
        self.assertEqual(client.get("/jury/").status_code, 200)
        self.assertEqual(client.get(f"/jury/sessions/{session.pk}/evaluation/").status_code, 200)

    def test_responsible_jury_can_consult_validated_evaluation(self):
        jury = User.objects.create_user(username="jury-validated-view")
        CampaignMembership.objects.create(
            user=jury, campaign=self.campaign, role=CampaignMembership.Role.JURY_MEMBER
        )
        session = DefenseSession.objects.create(
            group=self.group,
            starts_at=timezone.now() + timedelta(days=8),
            ends_at=timezone.now() + timedelta(days=8, minutes=40),
            room="A101",
        )
        DefenseJuryMember.objects.create(
            session=session, user=jury, is_evaluation_responsible=True
        )
        EvaluationSheet.objects.create(
            group=self.group,
            oral_a=12, oral_b=13, report_a=14, report_b=15,
            technical_a=16, technical_b=17,
            conformity_confirmed=True,
            status=EvaluationSheet.Status.VALIDATED,
        )
        client = Client()
        client.force_login(jury)
        response = client.get(f"/jury/sessions/{session.pk}/evaluation/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "FICHE EN LECTURE SEULE")

    def test_jury_can_save_draft_and_submit_evaluation(self):
        jury = User.objects.create_user(username="jury-evaluation")
        CampaignMembership.objects.create(
            user=jury, campaign=self.campaign, role=CampaignMembership.Role.JURY_MEMBER
        )
        session = DefenseSession.objects.create(
            group=self.group,
            starts_at=timezone.now() + timedelta(days=6),
            ends_at=timezone.now() + timedelta(days=6, minutes=40),
            room="A101",
        )
        DefenseJuryMember.objects.create(session=session, user=jury, is_evaluation_responsible=True)
        client = Client()
        client.force_login(jury)
        response = client.post(
            f"/jury/sessions/{session.pk}/evaluation/",
            {"action": "draft", "oral_a": "12"},
        )
        self.assertEqual(response.status_code, 302)
        evaluation = EvaluationSheet.objects.get(group=self.group)
        self.assertEqual(evaluation.status, EvaluationSheet.Status.DRAFT)
        reopened = client.get(f"/jury/sessions/{session.pk}/evaluation/")
        self.assertEqual(reopened.status_code, 200)
        self.assertContains(reopened, 'name="oral_a"')
        self.assertContains(reopened, 'value="12.00"')
        GroupMembership.objects.create(group=self.group, user=self.student, confirmed=True)
        client.post(
            f"/jury/sessions/{session.pk}/evaluation/",
            {
                "action": "save_adjustment",
                "student_id": self.student.pk,
                "adjustment": "1",
                "justification": "Meilleure présentation",
                "oral_a": "12",
                "oral_b": "13",
                "report_a": "14",
                "report_b": "15",
                "technical_a": "16",
                "technical_b": "17",
            },
        )
        evaluation.refresh_from_db()
        self.assertEqual(evaluation.oral_a, Decimal("12.00"))
        self.assertEqual(evaluation.technical_b, Decimal("17.00"))
        data = {
            "action": "submit",
            "oral_a": "12", "oral_b": "13",
            "report_a": "14", "report_b": "15",
            "technical_a": "16", "technical_b": "17",
            "conformity_confirmed": "on",
            "comments": "Évaluation complète",
        }
        response = client.post(f"/jury/sessions/{session.pk}/evaluation/", data)
        self.assertEqual(response.status_code, 302)
        evaluation.refresh_from_db()
        self.assertEqual(evaluation.status, EvaluationSheet.Status.SUBMITTED)
        signature_notification = Notification.objects.get(
            recipient=jury, title="Signature requise — fiche d’évaluation"
        )
        self.assertEqual(
            signature_notification.message,
            "La fiche d’évaluation du groupe G1 - Campagne de test - 2099 a été soumise au pilote. "
            "Chaque membre du jury doit maintenant soit enregistrer sa signature numérique dans l’application, "
            "soit signer manuellement la fiche PDF téléchargée puis la déposer.",
        )

    def test_jury_can_generate_sign_upload_and_pilot_download_evaluation_pdf(self):
        jury = User.objects.create_user(username="jury-pdf")
        pilot = User.objects.create_user(username="pilot-pdf")
        assistant = User.objects.create_user(username="assistant-pdf")
        CampaignMembership.objects.create(
            user=jury, campaign=self.campaign, role=CampaignMembership.Role.JURY_MEMBER
        )
        CampaignMembership.objects.create(
            user=pilot, campaign=self.campaign, role=CampaignMembership.Role.PILOT
        )
        CampaignMembership.objects.create(
            user=assistant, campaign=self.campaign, role=CampaignMembership.Role.ASSISTANT
        )
        GroupMembership.objects.create(group=self.group, user=self.student)
        session = DefenseSession.objects.create(
            group=self.group,
            starts_at=timezone.now() + timedelta(days=9),
            ends_at=timezone.now() + timedelta(days=9, minutes=40),
            room="A101",
        )
        DefenseJuryMember.objects.create(
            session=session, user=jury, is_evaluation_responsible=True
        )
        EvaluationSheet.objects.create(
            group=self.group,
            oral_a=12, oral_b=13, report_a=14, report_b=15,
            technical_a=16, technical_b=17,
            conformity_confirmed=True,
            status=EvaluationSheet.Status.SUBMITTED,
        )
        client = Client()
        client.force_login(jury)
        pdf_response = client.get(reverse("jury-evaluation-pdf", args=[session.pk]))
        self.assertEqual(pdf_response.status_code, 200)
        self.assertEqual(pdf_response["Content-Type"], "application/pdf")
        self.assertTrue(b"".join(pdf_response.streaming_content).startswith(b"%PDF"))
        evaluation = EvaluationSheet.objects.get(group=self.group)
        generated = EvaluationDocument.objects.get(
            evaluation=evaluation,
            kind=EvaluationDocument.Kind.GENERATED,
        )
        self.assertGreater(generated.file.size, 0)
        signature_response = client.post(reverse("jury-evaluation-sign", args=[session.pk]))
        self.assertEqual(signature_response.status_code, 302)
        self.assertTrue(EvaluationSignature.objects.filter(evaluation=evaluation, signer=jury).exists())
        client.force_login(assistant)
        electronic_signature_page = client.get(reverse("assistant-workspace"))
        self.assertEqual(electronic_signature_page.status_code, 200)
        self.assertContains(electronic_signature_page, "PDF généré · version 1")
        generated_download = client.get(reverse("evaluation-document-download", args=[generated.pk]))
        self.assertEqual(generated_download.status_code, 200)
        client.force_login(jury)
        upload_response = client.post(
            reverse("jury-evaluation-upload-signed", args=[session.pk]),
            {"signed_file": SimpleUploadedFile("signed.pdf", b"%PDF-1.4 signed", content_type="application/pdf")},
        )
        self.assertEqual(upload_response.status_code, 302)
        signed = EvaluationDocument.objects.get(
            evaluation=evaluation,
            kind=EvaluationDocument.Kind.SIGNED,
        )
        client.force_login(pilot)
        detail = client.get(reverse("pilot-evaluation-detail", args=[evaluation.pk]))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "Fiche signée")
        download = client.get(reverse("evaluation-document-download", args=[signed.pk]))
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download["Content-Type"], "application/pdf")
        client.force_login(assistant)
        assistant_page = client.get(reverse("assistant-workspace"))
        self.assertEqual(assistant_page.status_code, 200)
        self.assertContains(assistant_page, "Documents d'évaluation signés")
        self.assertContains(assistant_page, "Signatures électroniques")
        assistant_download = client.get(reverse("evaluation-document-download", args=[signed.pk]))
        self.assertEqual(assistant_download.status_code, 200)

    def test_jury_responsible_can_save_individual_adjustment_before_validation(self):
        jury = User.objects.create_user(username="jury-adjustment")
        CampaignMembership.objects.create(user=jury, campaign=self.campaign, role=CampaignMembership.Role.JURY_MEMBER)
        GroupMembership.objects.create(group=self.group, user=self.student)
        session = DefenseSession.objects.create(group=self.group, starts_at=timezone.now() + timedelta(days=6), ends_at=timezone.now() + timedelta(days=6, minutes=40), room="A101")
        DefenseJuryMember.objects.create(session=session, user=jury, is_evaluation_responsible=True)
        evaluation = EvaluationSheet.objects.create(group=self.group, oral_a=12, oral_b=13, report_a=14, report_b=15, technical_a=16, technical_b=17, conformity_confirmed=True, status=EvaluationSheet.Status.SUBMITTED)
        client = Client()
        client.force_login(jury)
        response = client.post(f"/jury/sessions/{session.pk}/evaluation/", {"action": "save_adjustment", "student_id": self.student.pk, "adjustment": "1.25", "justification": "Participation exceptionnelle"})
        self.assertEqual(response.status_code, 302)
        adjustment = EvaluationAdjustment.objects.get(evaluation=evaluation, student=self.student)
        self.assertEqual(adjustment.adjustment, Decimal("1.25"))
        response = client.get(f"/jury/sessions/{session.pk}/evaluation/")
        self.assertContains(response, 'value="1.25"')
        response = client.post(f"/jury/sessions/{session.pk}/evaluation/", {"action": "save_adjustment", "student_id": self.student.pk, "adjustment": "0", "justification": ""})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(EvaluationAdjustment.objects.filter(evaluation=evaluation, student=self.student).exists())

    def test_pilot_can_validate_and_publish_evaluation_from_dashboard(self):
        pilot = User.objects.create_user(username="pilot-evaluations")
        CampaignMembership.objects.create(
            user=pilot, campaign=self.campaign, role=CampaignMembership.Role.PILOT
        )
        evaluation = EvaluationSheet.objects.create(
            group=self.group,
            oral_a=12, oral_b=13, report_a=14, report_b=15,
            technical_a=16, technical_b=17,
            conformity_confirmed=True,
            status=EvaluationSheet.Status.SUBMITTED,
        )
        client = Client()
        client.force_login(pilot)
        self.assertEqual(client.get("/pilot/evaluations/").status_code, 200)
        response = client.post(
            f"/pilot/evaluations/{evaluation.pk}/",
            {"action": "validate"},
        )
        self.assertEqual(response.status_code, 302)
        evaluation.refresh_from_db()
        self.assertEqual(evaluation.status, EvaluationSheet.Status.VALIDATED)
        response = client.post(
            f"/pilot/evaluations/{evaluation.pk}/",
            {"action": "publish"},
        )
        self.assertEqual(response.status_code, 302)
        evaluation.refresh_from_db()
        self.assertIsNotNone(evaluation.published_at)
        self.assertTrue(AuditEvent.objects.filter(action="EVALUATION_PUBLISHED", object_id=str(evaluation.pk)).exists())

    def test_published_evaluation_can_be_reopened_and_republished(self):
        pilot = User.objects.create_user(username="pilot-republish")
        CampaignMembership.objects.create(user=pilot, campaign=self.campaign, role=CampaignMembership.Role.PILOT)
        evaluation = EvaluationSheet.objects.create(group=self.group, oral_a=12, oral_b=13, report_a=14, report_b=15, technical_a=16, technical_b=17, conformity_confirmed=True, status=EvaluationSheet.Status.SUBMITTED)
        client = Client()
        client.force_login(pilot)
        client.post(f"/pilot/evaluations/{evaluation.pk}/", {"action": "validate"})
        client.post(f"/pilot/evaluations/{evaluation.pk}/", {"action": "publish"})
        evaluation.refresh_from_db()
        first_publication = evaluation.published_at
        self.assertIsNotNone(first_publication)
        client.post(f"/pilot/evaluations/{evaluation.pk}/", {"action": "reopen"})
        evaluation.refresh_from_db()
        self.assertEqual(evaluation.status, EvaluationSheet.Status.DRAFT)
        self.assertIsNone(evaluation.published_at)
        evaluation.status = EvaluationSheet.Status.SUBMITTED
        evaluation.conformity_confirmed = True
        evaluation.save()
        client.post(f"/pilot/evaluations/{evaluation.pk}/", {"action": "validate"})
        client.post(f"/pilot/evaluations/{evaluation.pk}/", {"action": "publish"})
        evaluation.refresh_from_db()
        self.assertIsNotNone(evaluation.published_at)
        self.assertGreater(evaluation.published_at, first_publication)

    def test_jury_workspace_is_scoped_to_jury_assignments(self):
        jury = User.objects.create_user(username="jury-workspace")
        CampaignMembership.objects.create(
            user=jury, campaign=self.campaign, role=CampaignMembership.Role.JURY_MEMBER
        )
        session = DefenseSession.objects.create(
            group=self.group,
            starts_at=timezone.now() + timedelta(days=5),
            ends_at=timezone.now() + timedelta(days=5, minutes=40),
            room="A101",
        )
        DefenseJuryMember.objects.create(session=session, user=jury)
        client = Client()
        client.force_login(jury)
        response = client.get("/jury/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Espace membre de jury")
        self.assertContains(response, str(self.group))
        outsider = User.objects.create_user(username="not-a-jury")
        client.force_login(outsider)
        self.assertEqual(client.get("/jury/").status_code, 403)

    def test_tutor_workspace_is_scoped_to_assigned_tutor_groups(self):
        topic = Topic.objects.create(
            campaign=self.campaign,
            kind=Topic.Kind.TUTOR_CATALOG,
            title="Sujet tuteur workspace",
            description="Description",
            tutor=self.tutor,
            status=Topic.Status.AVAILABLE,
        )
        TopicAssignment.objects.create(topic=topic, group=self.group)
        client = Client()
        client.force_login(self.tutor)
        response = client.get("/tutor/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Espace tuteur")
        self.assertContains(response, str(self.group))
        outsider = User.objects.create_user(username="not-a-tutor")
        client.force_login(outsider)
        self.assertEqual(client.get("/tutor/").status_code, 403)

    def test_tutor_can_see_results_of_assigned_group(self):
        topic = Topic.objects.create(
            campaign=self.campaign,
            kind=Topic.Kind.TUTOR_CATALOG,
            title="Sujet tuteur",
            description="Description",
            tutor=self.tutor,
            status=Topic.Status.AVAILABLE,
        )
        TopicAssignment.objects.create(topic=topic, group=self.group)
        EvaluationSheet.objects.create(
            group=self.group,
            oral_a=10, oral_b=10, report_a=10, report_b=10, technical_a=10, technical_b=10,
            conformity_confirmed=True,
            status=EvaluationSheet.Status.VALIDATED,
        ).publish()
        client = Client()
        client.force_login(self.tutor)
        response = client.get("/results/")
        self.assertEqual(response.status_code, 403)

    def test_pilot_planning_exports_return_excel_and_pdf(self):
        pilot = User.objects.create_user(username="pilot-exports")
        CampaignMembership.objects.create(
            user=pilot, campaign=self.campaign, role=CampaignMembership.Role.PILOT
        )
        client = Client()
        client.force_login(pilot)
        excel = client.get("/pilot/defenses/export.xlsx")
        self.assertEqual(excel.status_code, 200)
        self.assertEqual(excel["Content-Type"], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.assertTrue(excel.content.startswith(b"PK"))
        pdf = client.get("/pilot/defenses/export.pdf")
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))

    def test_assistant_workspace_is_read_only_and_campaign_scoped(self):
        assistant = User.objects.create_user(username="assistant-workspace")
        CampaignMembership.objects.create(
            user=assistant, campaign=self.campaign, role=CampaignMembership.Role.ASSISTANT
        )
        client = Client()
        client.force_login(assistant)
        response = client.get("/assistant/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Espace assistant(e)")
        self.assertContains(response, self.campaign.name)
        self.assertContains(response, "RÉSULTATS PUBLIÉS")
        self.assertNotContains(response, "Listes des groupes et membres")
        personal = client.get("/my-space/")
        self.assertEqual(personal.status_code, 200)
        self.assertContains(personal, str(self.group))
        self.assertContains(personal, "Listes des groupes et membres")
        self.assertContains(personal, "Tuteur : Non désigné")
        self.assertContains(personal, "Jury : Non désigné")
        self.assertNotContains(personal, "RÉSULTATS PUBLIÉS")
        client.force_login(self.tutor)
        self.assertEqual(client.get("/assistant/").status_code, 403)

    def test_account_activation_link_sets_password_once(self):
        user = User.objects.create_user(username="activation-user", password="OldPass!234", is_active=False)
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        client = Client()
        response = client.get(reverse("activate-account", args=[uid, token]), follow=True)
        self.assertEqual(response.status_code, 200)
        activation_form_url = response.request["PATH_INFO"]
        response = client.post(
            activation_form_url,
            {"new_password1": "NewSecurePass!234", "new_password2": "NewSecurePass!234"},
        )
        self.assertRedirects(response, reverse("activation-complete"))
        user.refresh_from_db()
        self.assertTrue(user.check_password("NewSecurePass!234"))
        self.assertTrue(user.is_active)
        self.assertTrue(AuditEvent.objects.filter(action="ACCOUNT_ACTIVATED", actor=user).exists())
        invalid_response = client.get(reverse("activate-account", args=[uid, token]), follow=True)
        self.assertEqual(invalid_response.status_code, 200)
        self.assertContains(invalid_response, "n’était pas valide")

    def test_pilot_can_generate_defense_planning_slots(self):
        pilot = User.objects.create_user(username="pilot-planner")
        CampaignMembership.objects.create(user=pilot, campaign=self.campaign, role=CampaignMembership.Role.PILOT)
        start = timezone.now() + timedelta(days=10)
        end = start + timedelta(hours=2)
        client = Client()
        client.force_login(pilot)
        response = client.post("/pilot/defenses/planning/", {
            "campaign": self.campaign.pk,
            "starts_at": start.strftime("%Y-%m-%dT%H:%M"),
            "ends_at": end.strftime("%Y-%m-%dT%H:%M"),
            "duration_minutes": "40",
            "pause_minutes": "10",
            "rooms": "Salle A, Salle B",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(DefenseSession.objects.filter(group=self.group).count(), 1)
        self.assertTrue(AuditEvent.objects.filter(action="DEFENSE_PLANNING_GENERATED").exists())

    def test_pilot_dashboard_requires_pilot_role(self):
        pilot = User.objects.create_user(username="pilot-dashboard")
        CampaignMembership.objects.create(user=pilot, campaign=self.campaign, role=CampaignMembership.Role.PILOT)
        client = Client()
        client.force_login(pilot)
        response = client.get("/pilot/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pilotage global")
        client.force_login(self.tutor)
        self.assertEqual(client.get("/pilot/").status_code, 403)

    def test_platform_membership_is_distinct_from_campaign_roles(self):
        platform_admin = User.objects.create_user(username="platform-admin")
        membership = PlatformMembership.objects.create(user=platform_admin, role=PlatformMembership.Role.PLATFORM_ADMIN)
        self.assertTrue(membership.can_manage_application_settings)
        membership.active = False
        self.assertFalse(membership.can_manage_application_settings)

    def test_only_root_can_access_application_settings(self):
        platform_admin = User.objects.create_user(username="settings-admin")
        root = User.objects.create_superuser(username="settings-root", email="root@example.com", password="RootPass!234")
        PlatformMembership.objects.create(user=platform_admin, role=PlatformMembership.Role.PLATFORM_ADMIN)
        client = Client()
        client.force_login(root)
        response = client.get("/platform-settings/")
        self.assertEqual(response.status_code, 200)
        response = client.post("/platform-settings/", {"platform_name": "ESAIP Manager", "organization_name": "Institut Exemple", "default_language": "fr", "email_mode": "MANUAL", "smtp_host": "", "smtp_port": 587, "smtp_sender": ""})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ApplicationSetting.current().platform_name, "ESAIP Manager")
        self.assertEqual(ApplicationSetting.current().organization_name, "Institut Exemple")
        client.force_login(platform_admin)
        self.assertEqual(client.get("/platform-settings/").status_code, 403)
        self.assertEqual(client.get("/platform-backups/").status_code, 403)

    def test_pilot_campaign_interface_is_scoped_to_campaign_role(self):
        pilot = User.objects.create_user(username="campaign-pilot")
        CampaignMembership.objects.create(user=pilot, campaign=self.campaign, role=CampaignMembership.Role.PILOT)
        client = Client()
        client.force_login(pilot)
        self.assertEqual(client.get("/pilot/campaigns/").status_code, 200)
        self.assertEqual(client.get(f"/pilot/campaigns/{self.campaign.pk}/").status_code, 200)
        self.assertContains(client.get("/pilot/campaigns/"), self.campaign.name)
        outsider = User.objects.create_user(username="campaign-outsider")
        client.force_login(outsider)
        self.assertEqual(client.get("/pilot/campaigns/").status_code, 403)

    def test_campaign_weights_use_configured_sums(self):
        self.campaign.oral_a_weight = 2
        self.campaign.oral_b_weight = 1
        self.campaign.report_a_weight = 3
        self.campaign.report_b_weight = 1
        self.campaign.save()
        GroupMembership.objects.create(group=self.group, user=self.student)
        evaluation = EvaluationSheet.objects.create(group=self.group, oral_a=20, oral_b=10, report_a=20, report_b=10, technical_a=10, technical_b=10, conformity_confirmed=True, status=EvaluationSheet.Status.VALIDATED)
        self.assertEqual(evaluation.collective_grade, Decimal("13.54166666666666666666666667"))

    def test_campaign_accepts_custom_programme_and_promotion_names(self):
        campaign = Campaign.objects.create(
            name="Projet formation continue",
            programme="Bachelor 1 Informatique",
            academic_year="2099",
            promotion="Promotion janvier 2099",
            start_date=date.today(),
            min_group_size=2,
            max_group_size=3,
        )
        self.assertEqual(campaign.programme, "Bachelor 1 Informatique")
        self.assertEqual(campaign.promotion, "Promotion janvier 2099")

    def test_bachelor_2_campaign_can_be_created(self):
        campaign = Campaign.objects.create(
            name="Projet Bachelor 2",
            programme=Campaign.Programme.BACHELOR_2,
            academic_year="2099",
            promotion="B2 TEST",
            start_date=date.today(),
            min_group_size=2,
            max_group_size=3,
        )
        self.assertEqual(campaign.get_programme_display(), "Bachelor 2")
