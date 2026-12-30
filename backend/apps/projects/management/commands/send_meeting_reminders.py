from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from apps.projects.models import DeliverableDefinition, DeliverableSubmission, MeetingDefinition, Notification, ProjectGroup, ProjectMeeting, Topic, TopicAssignment


class Command(BaseCommand):
    help = "Crée les rappels des réunions confirmées et des rencontres prévues non encore organisées."

    def add_arguments(self, parser):
        parser.add_argument("--hours-before", type=int, default=24)
        parser.add_argument("--days-before", type=int, default=7)

    def handle(self, *args, **options):
        now = timezone.now()
        limit = now + timedelta(hours=options["hours_before"])
        meetings = ProjectMeeting.objects.filter(
            status=ProjectMeeting.Status.ACCEPTED,
            confirmed_start__gt=now,
            confirmed_start__lte=limit,
        ).select_related("group", "group__campaign", "definition")
        created = 0
        for meeting in meetings:
            tutor = TopicAssignment.objects.filter(
                group=meeting.group,
                topic__tutor__isnull=False,
            ).values_list("topic__tutor_id", flat=True).first()
            recipient_ids = set(meeting.group.members.values_list("user_id", flat=True))
            if tutor:
                recipient_ids.add(tutor)
            title = "Rappel : réunion à venir"
            tutor_link = f"/tutor/tracking/groups/{meeting.group.pk}/?open_meeting={meeting.pk}#meeting-{meeting.pk}"
            student_link = f"/student/tracking/?open_meeting={meeting.pk}#meeting-{meeting.pk}"
            for user_id in recipient_ids:
                link = tutor_link if tutor and user_id == tutor else student_link
                exists = Notification.objects.filter(
                    recipient_id=user_id,
                    campaign=meeting.group.campaign,
                    title=title,
                    link=link,
                    created_at__gte=now - timedelta(hours=24),
                ).exists()
                if exists:
                    continue
                Notification.objects.create(
                    recipient_id=user_id,
                    campaign=meeting.group.campaign,
                    title=title,
                    message=(
                        f"La rencontre « "
                        f"{meeting.definition.title if meeting.definition_id else 'Réunion supplémentaire'} » "
                        f"du groupe {meeting.group} est prévue le "
                        f"{timezone.localtime(meeting.confirmed_start):%d/%m/%Y à %H:%M} "
                        f"jusqu’à {timezone.localtime(meeting.confirmed_end):%H:%M}."
                    ),
                    priority=Notification.Priority.HIGH,
                    mandatory=False,
                    link=link,
                )
                created += 1
        deadline_limit = now + timedelta(days=options["days_before"])
        deadline_definitions = MeetingDefinition.objects.filter(
            Q(campaign__archived_at__isnull=True) | Q(campaign__archived_at__gt=now),
            due_at__isnull=False,
            due_at__gte=now - timedelta(days=1),
            due_at__lte=deadline_limit,
        ).select_related("campaign")
        for definition in deadline_definitions:
            groups = ProjectGroup.objects.filter(
                campaign=definition.campaign,
                finalized_at__isnull=False,
            ).select_related("campaign")
            for group in groups:
                if ProjectMeeting.objects.filter(group=group, definition=definition).exists():
                    continue
                tutor_id = TopicAssignment.objects.filter(
                    group=group, topic__tutor__isnull=False
                ).values_list("topic__tutor_id", flat=True).first()
                if not tutor_id:
                    tutor_id = Topic.objects.filter(
                        proposed_by_group=group, tutor__isnull=False
                    ).values_list("tutor_id", flat=True).order_by("-updated_at").first()
                recipient_ids = set(group.members.values_list("user_id", flat=True))
                if tutor_id:
                    recipient_ids.add(tutor_id)
                for user_id in recipient_ids:
                    link = (
                        f"/tutor/tracking/groups/{group.pk}/"
                        if user_id == tutor_id
                        else "/student/tracking/"
                    )
                    title = "Rappel : réunion à organiser"
                    exists = Notification.objects.filter(
                        recipient_id=user_id,
                        campaign=group.campaign,
                        title=title,
                        link=link,
                        created_at__gte=now - timedelta(days=1),
                    ).exists()
                    if exists:
                        continue
                    Notification.objects.create(
                        recipient_id=user_id,
                        campaign=group.campaign,
                        title=title,
                        message=(
                            f"La rencontre « {definition.title} » du groupe {group} "
                            f"doit encore être organisée avant le "
                            f"{timezone.localtime(definition.due_at):%d/%m/%Y à %H:%M}."
                        ),
                        priority=Notification.Priority.HIGH,
                        mandatory=False,
                        link=link,
                    )
                    created += 1

        deliverable_limit = now + timedelta(days=options["days_before"])
        deliverable_definitions = DeliverableDefinition.objects.filter(
            required=True,
            due_at__isnull=False,
            due_at__gte=now - timedelta(days=1),
            due_at__lte=deliverable_limit,
        ).filter(
            Q(campaign__archived_at__isnull=True) | Q(campaign__archived_at__gt=now),
        ).select_related("campaign")
        for definition in deliverable_definitions:
            groups = ProjectGroup.objects.filter(
                campaign=definition.campaign,
                finalized_at__isnull=False,
            ).select_related("campaign")
            for group in groups:
                latest = DeliverableSubmission.objects.filter(
                    group=group,
                    definition=definition,
                ).order_by("-version").first()
                if latest and latest.status == DeliverableSubmission.Status.ACCEPTED:
                    continue
                tutor_id = TopicAssignment.objects.filter(
                    group=group,
                    topic__tutor__isnull=False,
                ).values_list("topic__tutor_id", flat=True).first()
                if not tutor_id:
                    tutor_id = Topic.objects.filter(
                        proposed_by_group=group,
                        tutor__isnull=False,
                    ).values_list("tutor_id", flat=True).order_by("-updated_at").first()
                recipient_ids = set(group.members.values_list("user_id", flat=True))
                if tutor_id:
                    recipient_ids.add(tutor_id)
                for user_id in recipient_ids:
                    link = (
                        f"/tutor/tracking/groups/{group.pk}/"
                        if user_id == tutor_id
                        else "/student/tracking/"
                    )
                    title = "Rappel : livrable obligatoire"
                    exists = Notification.objects.filter(
                        recipient_id=user_id,
                        campaign=group.campaign,
                        title=title,
                        link=link,
                        created_at__gte=now - timedelta(days=1),
                    ).exists()
                    if exists:
                        continue
                    state = (
                        "doit être déposé"
                        if latest is None
                        else "doit être corrigé puis accepté"
                    )
                    Notification.objects.create(
                        recipient_id=user_id,
                        campaign=group.campaign,
                        title=title,
                        message=(
                            f"Le livrable obligatoire « {definition.title} » du groupe {group} {state} avant le "
                            f"{timezone.localtime(definition.due_at):%d/%m/%Y à %H:%M}."
                        ),
                        priority=Notification.Priority.HIGH,
                        mandatory=False,
                        link=link,
                    )
                    created += 1

        self.stdout.write(self.style.SUCCESS(f"{created} notification(s) de réunion ou de livrable créée(s)."))
