import csv
import re
import unicodedata
from decimal import Decimal
from pathlib import Path
from datetime import datetime, time, timedelta, timezone as dt_timezone
from io import BytesIO, StringIO
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.management import call_command
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, F, Max, Prefetch, Q
from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.core.mail import send_mail
from django.core.files.base import ContentFile
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib import messages
from django.utils import timezone
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.views.decorators.cache import never_cache
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from xml.sax.saxutils import escape as xml_escape

from .audit import record_audit
from .forms import ApplicationSettingForm, DefensePlanningForm, CampaignForm, JuryEvaluationForm, JuryEvaluationAdjustmentForm, ProfileUserForm, ProfileForm, PilotCampaignMembershipForm, PilotAssignmentForm, PilotUserCreationForm, PilotReplacementForm, PilotRoleUserCreationForm, PilotRoleAssignmentForm, PilotExistingTutorForm, PilotExistingRoleAttachmentForm, PilotUsersImportForm, StudentGroupCreationForm, StudentMeetingProposalForm, StudentMeetingReportForm, StudentDeliverableSubmissionForm, PilotMeetingDefinitionForm, PilotDeliverableDefinitionForm, PilotMeetingReportForm, StudentTopicEditForm, StudentTopicProposalForm, TutorMeetingRecordForm, TutorTopicForm, PilotDefenseSessionForm, PilotDefenseCreateForm, PilotRetakeCreateForm, PilotPedagogicalDocumentForm, PlatformAssistantAssignmentForm
from .models import ApplicationSetting, Campaign, CampaignMembership, DeliverableDefinition, UserProfile, UserRoleDeclaration, DefenseSession, EvaluationAdjustment, EvaluationSheet, GroupMembership, MeetingAttendance, MeetingDefinition, PlatformMembership, ProjectGroup, ProjectMeeting, DeliverableSubmission, DefenseJuryMember, DefenseSessionParticipant, Topic, TopicAssignment, TopicReservation, TopicSelectionConfirmation, Notification, PedagogicalDocument, DocumentReadConfirmation, EvaluationDocument, EvaluationSignature, AuditEvent


@login_required(login_url="/login/")
def profile(request):
    user = request.user
    profile, _ = UserProfile.objects.get_or_create(user=user)
    if request.method == "POST":
        user_form = ProfileUserForm(request.POST, instance=user)
        profile_form = ProfileForm(request.POST, instance=profile)
        if user_form.is_valid() and profile_form.is_valid():
            user_form.save()
            profile_form.save()
            messages.success(request, "Votre profil a été mis à jour.")
            return redirect("profile")
    else:
        user_form = ProfileUserForm(instance=user)
        profile_form = ProfileForm(instance=profile)
    memberships = CampaignMembership.objects.filter(user=user).select_related("campaign")
    return render(request, "projects/profile.html", {"user_form": user_form, "profile_form": profile_form, "memberships": memberships})


@login_required(login_url="/login/")
def campaign_calendar(request):
    roles = [
        CampaignMembership.Role.STUDENT,
        CampaignMembership.Role.TUTOR,
        CampaignMembership.Role.JURY_MEMBER,
    ]
    campaigns = Campaign.objects.filter(
        memberships__user=request.user,
        memberships__role__in=roles,
    ).distinct().order_by("-academic_year", "name", "promotion")
    selected_campaign = None
    campaign_id = request.GET.get("campaign")
    if campaign_id:
        selected_campaign = get_object_or_404(campaigns, pk=campaign_id)
    else:
        selected_campaign = campaigns.first()

    events = []

    def as_datetime(value):
        if isinstance(value, datetime):
            return timezone.make_aware(value) if timezone.is_naive(value) else value
        return timezone.make_aware(datetime.combine(value, time.min))

    def add_event(value, title, kind, kind_label, detail="", all_day=False):
        if value:
            events.append({
                "at": as_datetime(value),
                "title": title,
                "kind": kind,
                "kind_label": kind_label,
                "detail": detail,
                "all_day": all_day,
            })

    if selected_campaign:
        add_event(selected_campaign.start_date, "Début de la campagne", "campaign", "Campagne", selected_campaign.name, all_day=True)
        add_event(selected_campaign.group_creation_deadline, "Date limite de création des groupes", "deadline", "Échéance", selected_campaign.name)
        add_event(selected_campaign.subject_deadline, "Date limite de définition des sujets", "deadline", "Échéance", selected_campaign.name)
        add_event(selected_campaign.defense_period_start, "Début de la période des soutenances", "defense", "Soutenances", selected_campaign.name)
        add_event(selected_campaign.defense_period_end, "Fin de la période des soutenances", "defense", "Soutenances", selected_campaign.name)
        add_event(selected_campaign.publication_deadline, "Date de publication des résultats", "results", "Résultats", selected_campaign.name)
        add_event(selected_campaign.archived_at, "Archivage de la campagne", "campaign", "Campagne", selected_campaign.name)

        for definition in selected_campaign.meeting_definitions.all():
            add_event(
                definition.due_at,
                f"R{definition.sequence} · {definition.title}",
                "meeting",
                "Réunion",
                definition.objective or "Échéance de la réunion définie par le pilote.",
            )
        for definition in selected_campaign.deliverable_definitions.all():
            detail = "Livrable obligatoire" if definition.required else "Livrable facultatif"
            if definition.meeting_definition_id:
                detail += f" · {definition.meeting_definition.title}"
            add_event(definition.due_at, definition.title, "deliverable", "Livrable", detail)

    events.sort(key=lambda event: event["at"])
    return render(request, "projects/campaign_calendar.html", {
        "campaigns": campaigns,
        "selected_campaign": selected_campaign,
        "calendar_events": events,
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
    })


@login_required(login_url="/login/")
def student_results(request):
    user = request.user
    if not CampaignMembership.objects.filter(
        user=user, role=CampaignMembership.Role.STUDENT
    ).exists():
        raise PermissionDenied("Cette page est réservée aux étudiants.")
    student_scope = Q(
        group__members__user=user,
        group__campaign__memberships__user=user,
        group__campaign__memberships__role=CampaignMembership.Role.STUDENT,
    )
    evaluations = EvaluationSheet.objects.filter(
        published_at__isnull=False,
    ).filter(student_scope).select_related(
        "group", "group__campaign"
    ).prefetch_related("adjustments").distinct()
    if not evaluations.exists():
        has_role = CampaignMembership.objects.filter(
            user=user,
            role__in=[
                CampaignMembership.Role.STUDENT,
                CampaignMembership.Role.TUTOR,
                CampaignMembership.Role.JURY_MEMBER,
            ],
        ).exists()
        if not has_role:
            raise PermissionDenied("Aucun role autorise pour consulter les resultats.")
    rows = []
    for evaluation in evaluations:
        is_student = GroupMembership.objects.filter(
            group=evaluation.group, user=user
        ).exists() and CampaignMembership.objects.filter(
            user=user, campaign=evaluation.group.campaign, role=CampaignMembership.Role.STUDENT
        ).exists()
        adjustment = evaluation.adjustments.filter(student=user).first() if is_student else None
        rows.append({
            "campaign": evaluation.group.campaign,
            "group": evaluation.group,
            "grade": adjustment.individual_grade if adjustment else evaluation.collective_grade,
            "grade_label": "Note finale individuelle" if adjustment else "Note collective",
            "published_at": evaluation.published_at,
        })
    return render(request, "projects/student_results.html", {"results": rows, "unread_count": request.user.notifications.filter(read_at__isnull=True).count()})


@never_cache
@login_required(login_url="/login/")
def notifications(request):
    all_notifications = request.user.notifications.select_related("campaign")
    notification_filter = request.GET.get("status", "all")
    if notification_filter not in {"all", "unread", "read"}:
        notification_filter = "all"
    if notification_filter == "unread":
        queryset = all_notifications.filter(read_at__isnull=True)
    elif notification_filter == "read":
        queryset = all_notifications.filter(read_at__isnull=False)
    else:
        queryset = all_notifications
    if request.method == "POST":
        action = request.POST.get("action")
        if request.POST.get("mark_all") == "1" or action == "mark_all":
            all_notifications.filter(read_at__isnull=True).update(read_at=timezone.now())
        elif action == "delete":
            notification = get_object_or_404(all_notifications, pk=request.POST.get("notification_id"))
            notification.delete()
        elif action == "clear_all":
            all_notifications.delete()
        else:
            notification = get_object_or_404(all_notifications, pk=request.POST.get("notification_id"))
            notification.mark_read()
        unread_count = all_notifications.filter(read_at__isnull=True).count()
        if request.headers.get("x-requested-with") == "XMLHttpRequest":
            return JsonResponse({"unread_count": unread_count})
        return redirect("notifications")
    unread_count = all_notifications.filter(read_at__isnull=True).count()
    response = render(request, "projects/notifications.html", {
        "notifications": queryset,
        "unread_count": unread_count,
        "read_count": all_notifications.filter(read_at__isnull=False).count(),
        "total_count": all_notifications.count(),
        "notification_filter": notification_filter,
    })
    response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response


@never_cache
@login_required(login_url="/login/")
def notification_count(request):
    return JsonResponse({
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
    })

@never_cache
def _render_personal_dashboard(request):
    user = request.user
    memberships = CampaignMembership.objects.filter(user=user).select_related("campaign")
    student_groups = ProjectGroup.objects.filter(
        members__user=user,
        campaign__memberships__user=user,
        campaign__memberships__role=CampaignMembership.Role.STUDENT,
    ).select_related("campaign").distinct()
    tutor_groups = ProjectGroup.objects.filter(
        topic_assignments__topic__tutor=user,
        campaign__memberships__user=user,
        campaign__memberships__role=CampaignMembership.Role.TUTOR,
    ).select_related("campaign").distinct()
    assistant_groups_queryset = ProjectGroup.objects.filter(
        campaign__memberships__user=user,
        campaign__memberships__role=CampaignMembership.Role.ASSISTANT,
    ).distinct()
    assistant_groups = list(assistant_groups_queryset.select_related("campaign").prefetch_related(
        "members__user",
        Prefetch(
            "topic_assignments",
            queryset=TopicAssignment.objects.select_related("topic__tutor"),
        ),
        Prefetch(
            "defense_sessions__jury_members",
            queryset=DefenseJuryMember.objects.select_related("user"),
        ),
    ))
    for assistant_group in assistant_groups:
        assignment = next(iter(assistant_group.topic_assignments.all()), None)
        assistant_group.assigned_tutor = assignment.topic.tutor if assignment and assignment.topic.tutor_id else None
        if assistant_group.defense_session:
            assistant_group.assigned_jury_members = list(assistant_group.defense_session.jury_members.all())
        else:
            assistant_group.assigned_jury_members = []
    assistant_campaigns = Campaign.objects.filter(
        memberships__user=user,
        memberships__role=CampaignMembership.Role.ASSISTANT,
    ).distinct()
    assistant_published_evaluations = list(EvaluationSheet.objects.filter(
        group__campaign__in=assistant_campaigns,
        published_at__isnull=False,
    ).select_related("group", "group__campaign").prefetch_related(
        "group__members__user", "adjustments__student"
    ).order_by("-published_at"))
    for evaluation in assistant_published_evaluations:
        adjustments = {item.student_id: item for item in evaluation.adjustments.all()}
        evaluation.individual_results = []
        for membership in evaluation.group.members.all():
            adjustment = adjustments.get(membership.user_id)
            evaluation.individual_results.append({
                "student": membership.user,
                "adjustment": adjustment,
                "grade": adjustment.individual_grade if adjustment else evaluation.collective_grade,
            })
    student_defense_sessions = DefenseSession.objects.filter(
        group__in=student_groups,
        status__in=[DefenseSession.Status.PUBLISHED, DefenseSession.Status.COMPLETED],
    ).filter(
        Q(kind=DefenseSession.Kind.NORMAL) | Q(kind=DefenseSession.Kind.RETAKE, participants__membership__user=user)
    ).distinct().select_related("group", "group__campaign").order_by("starts_at")
    jury_sessions = DefenseSession.objects.filter(
        jury_members__user=user,
        ends_at__gt=timezone.now(),
    ).exclude(
        status=DefenseSession.Status.COMPLETED,
    ).select_related("group", "group__campaign").order_by("starts_at")
    is_student = memberships.filter(role=CampaignMembership.Role.STUDENT).exists()
    defense_metric_sessions = student_defense_sessions if is_student else jury_sessions
    role_labels = list(memberships.values_list("role", flat=True).distinct())
    return render(request, "projects/dashboard.html", {
        "memberships": memberships,
        "student_groups": student_groups,
        "tutor_groups": tutor_groups,
        "assistant_groups": assistant_groups,
        "assistant_published_evaluations": assistant_published_evaluations,
        "jury_sessions": jury_sessions,
        "defense_metric_sessions": defense_metric_sessions,
        "role_labels": role_labels,
        "is_platform_admin": user.is_superuser or PlatformMembership.objects.filter(
            user=user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True
        ).exists(),
        "is_pilot": memberships.filter(role=CampaignMembership.Role.PILOT).exists(),
        "is_student": is_student,
        "is_tutor": memberships.filter(role=CampaignMembership.Role.TUTOR).exists(),
        "is_jury_member": memberships.filter(role=CampaignMembership.Role.JURY_MEMBER).exists() or DefenseJuryMember.objects.filter(user=user).exists(),
        "is_assistant": memberships.filter(role=CampaignMembership.Role.ASSISTANT).exists(),
        "group_count": (student_groups | tutor_groups | assistant_groups_queryset).distinct().count(),
        "unread_count": user.notifications.filter(read_at__isnull=True).count(),
    })

@login_required(login_url="/login/")
def dashboard(request):
    is_platform_admin = PlatformMembership.objects.filter(
        user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True
    ).exists()
    if request.user.is_superuser or is_platform_admin:
        return redirect("platform-dashboard")
    if CampaignMembership.objects.filter(user=request.user, role=CampaignMembership.Role.PILOT).exists():
        return redirect("pilot-dashboard")
    return _render_personal_dashboard(request)


@login_required(login_url="/login/")
def platform_dashboard(request):
    allowed = request.user.is_superuser or PlatformMembership.objects.filter(
        user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True
    ).exists()
    if not allowed:
        raise PermissionDenied("Cet espace est réservé à l’administrateur de plateforme.")
    return render(request, "projects/platform_dashboard.html", {
        "campaigns": Campaign.objects.all(),
        "is_root": request.user.is_superuser,
    })


@login_required(login_url="/login/")
def platform_backups(request):
    if not request.user.is_superuser:
        raise PermissionDenied("Les sauvegardes sont réservées au compte root.")
    backup_root = Path(settings.BACKUP_ROOT)
    backup_root.mkdir(parents=True, exist_ok=True)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "create":
            organization_slug = re.sub(
                r"[^a-z0-9]+",
                "-",
                unicodedata.normalize("NFKD", ApplicationSetting.current().organization_name).encode("ascii", "ignore").decode().lower(),
            ).strip("-") or "organisation"
            filename = f"{organization_slug}-project-manager-{timezone.now():%Y%m%d-%H%M%S}.json"
            target = backup_root / filename
            call_command("dumpdata", "--natural-foreign", "--natural-primary", "--indent", "2", "--exclude", "sessions", "--exclude", "admin.logentry", output=str(target))
            messages.success(request, f"La sauvegarde {filename} a été créée.")
            return redirect("platform-backups")
        if action == "download":
            filename = Path(request.POST.get("filename", "")).name
            target = backup_root / filename
            if target.suffix != ".json" or not target.is_file():
                raise Http404("Sauvegarde introuvable.")
            return FileResponse(target.open("rb"), as_attachment=True, filename=target.name)
        if action == "restore":
            uploaded = request.FILES.get("backup_file")
            if not uploaded or not uploaded.name.lower().endswith(".json"):
                messages.error(request, "Sélectionnez une sauvegarde JSON valide.")
            else:
                filename = Path(uploaded.name).name
                target = backup_root / f"uploaded-{timezone.now():%Y%m%d-%H%M%S}-{filename}"
                with target.open("wb") as destination:
                    for chunk in uploaded.chunks():
                        destination.write(chunk)
                safety = backup_root / f"before-restore-{timezone.now():%Y%m%d-%H%M%S}.json"
                call_command("dumpdata", "--natural-foreign", "--natural-primary", "--indent", "2", "--exclude", "sessions", "--exclude", "admin.logentry", output=str(safety))
                call_command("flush", "--noinput")
                call_command("loaddata", str(target))
                return redirect("login")
    backup_paths = sorted((item for item in backup_root.glob("*.json") if item.is_file()), key=lambda item: item.stat().st_mtime, reverse=True)
    backups = [{"name": item.name, "file_size": item.stat().st_size} for item in backup_paths]
    return render(request, "projects/platform_backups.html", {"backups": backups, "backup_root": str(backup_root)})


@login_required(login_url="/login/")
def personal_dashboard(request):
    return _render_personal_dashboard(request)




def _campaign_scope(campaigns, request):
    """Return active campaigns by default, with an explicit historical filter."""
    campaigns = campaigns.order_by("-academic_year", "name", "id")
    selected_id = str(request.GET.get("campaign", "")).strip()
    now = timezone.now()
    active = campaigns.filter(Q(archived_at__isnull=True) | Q(archived_at__gt=now))
    historical = campaigns.filter(archived_at__isnull=False, archived_at__lte=now)
    if selected_id and campaigns.filter(pk=selected_id).exists():
        visible = campaigns.filter(pk=selected_id)
        historical = historical.exclude(pk=selected_id)
    else:
        selected_id = ""
        visible = active
    return {"all": campaigns, "visible": visible, "historical": historical, "selected_id": selected_id}


@login_required(login_url="/login/")
def tutor_workspace(request):
    tutor_memberships = CampaignMembership.objects.filter(user=request.user, role=CampaignMembership.Role.TUTOR).select_related("campaign")
    if not tutor_memberships.exists():
        raise PermissionDenied("Cet espace est réservé aux tuteurs.")
    tutor_campaigns = Campaign.objects.filter(pk__in=tutor_memberships.values("campaign_id"))
    scope = _campaign_scope(tutor_campaigns, request)
    visible_campaigns, historical_campaigns = scope["visible"], scope["historical"]
    topic_form = TutorTopicForm(campaigns=visible_campaigns, tutor=request.user)
    if request.method == "POST" and request.POST.get("action") == "propose_topic":
        topic_form = TutorTopicForm(request.POST, campaigns=visible_campaigns, tutor=request.user)
        if topic_form.is_valid():
            topic = Topic(campaign=topic_form.cleaned_data["campaign"], title=topic_form.cleaned_data["title"], description=topic_form.cleaned_data["description"], kind=Topic.Kind.TUTOR_CATALOG, tutor=request.user, status=Topic.Status.DRAFT)
            try:
                topic.full_clean()
                topic.save()
            except ValidationError as error:
                topic_form.add_error(None, error)
            else:
                record_audit(request.user, "TOPIC_PROPOSED", topic, kind=topic.kind)
                messages.success(request, "Votre sujet a été proposé au pilote et enregistré comme brouillon.")
                return redirect("tutor-workspace")
    groups = ProjectGroup.objects.filter(topic_assignments__topic__tutor=request.user, campaign__in=visible_campaigns).select_related("campaign").distinct()
    historical_groups = ProjectGroup.objects.filter(campaign__in=historical_campaigns).filter(Q(topic_assignments__topic__tutor=request.user) | Q(proposed_topics__tutor=request.user)).select_related("campaign").distinct()
    visible_memberships = tutor_memberships.filter(campaign__in=visible_campaigns)
    for membership in visible_memberships:
        membership.followed_group_count = groups.filter(campaign_id=membership.campaign_id).count()
        membership.remaining_capacity = max(membership.tutor_capacity - membership.followed_group_count, 0) if membership.tutor_capacity_limited and membership.tutor_capacity is not None else None
    meetings = ProjectMeeting.objects.filter(group__in=groups).select_related("group", "definition").order_by("proposed_start")
    submissions = DeliverableSubmission.objects.filter(group__in=groups).select_related("group", "definition").order_by("-submitted_at", "definition__due_at")
    topics = list(Topic.objects.filter(tutor=request.user, campaign__in=visible_campaigns).select_related("campaign").order_by("-updated_at", "title"))
    historical_topics = list(Topic.objects.filter(tutor=request.user, campaign__in=historical_campaigns).select_related("campaign").order_by("-updated_at", "title"))
    for topic in topics + historical_topics:
        topic.can_delete = not topic.assignments.exists() and not topic.reservations.filter(expires_at__gt=timezone.now()).exists() and not topic.campaign.is_archived
    return render(request, "projects/tutor_workspace.html", {
        "tutor_memberships": visible_memberships,
        "historical_tutor_memberships": tutor_memberships.filter(campaign__in=historical_campaigns),
        "campaign_filter_options": scope["all"],
        "selected_campaign_id": scope["selected_id"],
        "topic_form": topic_form,
        "topics": topics,
        "historical_topics": historical_topics,
        "groups": groups,
        "historical_groups": historical_groups,
        "meetings": meetings,
        "submissions": submissions,
        "pending_meetings": meetings.filter(status__in=[ProjectMeeting.Status.PROPOSED, ProjectMeeting.Status.REPORT_SUBMITTED]).count(),
        "pending_submissions": submissions.filter(status=DeliverableSubmission.Status.SUBMITTED).count(),
    })


def _tutor_followed_groups(user, campaigns=None):
    tutor_campaigns = CampaignMembership.objects.filter(user=user, role=CampaignMembership.Role.TUTOR).values("campaign_id")
    groups = ProjectGroup.objects.filter(campaign_id__in=tutor_campaigns).filter(Q(topic_assignments__topic__tutor=user) | Q(proposed_topics__tutor=user))
    if campaigns is not None:
        groups = groups.filter(campaign__in=campaigns)
    groups = groups.select_related("campaign").prefetch_related("members__user", "meetings__definition").distinct()
    for group in groups:
        assignment = group.topic_assignments.filter(topic__tutor=user).select_related("topic").first()
        group.followed_topic = assignment.topic if assignment else group.proposed_topics.filter(tutor=user).order_by("-updated_at").first()
        group.meeting_total = group.meetings.count()
    return groups


@login_required(login_url="/login/")
def tutor_tracking(request):
    tutor_memberships = CampaignMembership.objects.filter(user=request.user, role=CampaignMembership.Role.TUTOR).select_related("campaign")
    if not tutor_memberships.exists():
        raise PermissionDenied("Cet espace est réservé aux tuteurs.")
    scope = _campaign_scope(Campaign.objects.filter(pk__in=tutor_memberships.values("campaign_id")), request)
    groups = _tutor_followed_groups(request.user, scope["visible"])
    historical_groups = _tutor_followed_groups(request.user, scope["historical"])
    visible_memberships = tutor_memberships.filter(campaign__in=scope["visible"])
    for membership in visible_memberships:
        membership.followed_group_count = groups.filter(campaign_id=membership.campaign_id).count()
        membership.remaining_capacity = max(membership.tutor_capacity - membership.followed_group_count, 0) if membership.tutor_capacity_limited and membership.tutor_capacity is not None else None
    return render(request, "projects/tutor_tracking.html", {
        "groups": groups,
        "historical_groups": historical_groups,
        "tutor_memberships": visible_memberships,
        "historical_tutor_memberships": tutor_memberships.filter(campaign__in=scope["historical"]),
        "campaign_filter_options": scope["all"],
        "selected_campaign_id": scope["selected_id"],
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
    })


@login_required(login_url="/login/")
def tutor_group_tracking(request, group_id):
    group = get_object_or_404(
        ProjectGroup.objects.select_related("campaign").prefetch_related("members__user"),
        pk=group_id,
    )
    if not CampaignMembership.objects.filter(
        user=request.user,
        campaign=group.campaign,
        role=CampaignMembership.Role.TUTOR,
    ).exists():
        raise PermissionDenied("Vous ne pouvez consulter que les groupes de vos campagnes.")
    followed_topic = Topic.objects.filter(
        Q(assignments__group=group, tutor=request.user)
        | Q(proposed_by_group=group, tutor=request.user)
    ).select_related("tutor").order_by("-updated_at").first()
    if followed_topic is None:
        raise PermissionDenied("Ce groupe ne vous est pas affecté comme tuteur.")

    meetings = list(ProjectMeeting.objects.filter(group=group).select_related("definition").order_by("proposed_start"))
    submissions = list(DeliverableSubmission.objects.filter(group=group).select_related("definition", "definition__meeting_definition").order_by("-submitted_at", "definition__due_at"))
    attendance_by_meeting = {}
    open_meeting_id = request.GET.get("open_meeting")
    for meeting in meetings:
        meeting.is_open = str(meeting.pk) == open_meeting_id
        meeting.missing_required_deliverables = _missing_required_deliverables(meeting)
        attendances = {attendance.user_id: attendance for attendance in MeetingAttendance.objects.filter(meeting=meeting).select_related("user")}
        attendance_by_meeting[meeting.pk] = attendances
        meeting.submissions = [submission for submission in submissions if meeting.definition_id and submission.definition.meeting_definition_id == meeting.definition_id]
        meeting.attendance_rows = [{"member": member, "attendance": attendances.get(member.user_id)} for member in group.members.all()]
    unassociated_submissions = [submission for submission in submissions if not submission.definition.meeting_definition_id]

    if request.method == "POST":
        action = request.POST.get("action")
        is_ajax = request.headers.get("x-requested-with") == "XMLHttpRequest"
        if action in {"save_meeting_record", "save_report", "return_report", "validate_report", "save_attendance", "accept_slot", "propose_alternative", "cancel_meeting"}:
            meeting = get_object_or_404(ProjectMeeting, pk=request.POST.get("meeting_id"), group=group)
        else:
            meeting = None

        if action == "cancel_meeting":
            reason = request.POST.get("cancellation_reason", "").strip()
            if meeting.status not in {
                ProjectMeeting.Status.PROPOSED,
                ProjectMeeting.Status.ALTERNATIVE_PROPOSED,
                ProjectMeeting.Status.ACCEPTED,
            }:
                messages.error(request, "Seul un créneau qui n’a pas encore fait l’objet d’un compte rendu peut être annulé.")
            elif not reason:
                messages.error(request, "Un motif est obligatoire pour annuler la réunion.")
            else:
                meeting.status = ProjectMeeting.Status.CANCELLED
                meeting.cancellation_reason = reason
                meeting.save()
                _notify_meeting_users(
                    meeting,
                    "Réunion annulée",
                    f"La réunion « {meeting.definition.title if meeting.definition_id else 'Réunion supplémentaire'} » du groupe {meeting.group} a été annulée. Motif : {reason}",
                    "/student/tracking/",
                    priority=Notification.Priority.HIGH,
                )
                messages.success(request, "La réunion a été annulée. Un nouveau créneau peut maintenant être proposé.")
            return redirect(f"{reverse('tutor-group-tracking', kwargs={'group_id': group.pk})}?open_meeting={meeting.pk}#meeting-{meeting.pk}")

        if action in {"save_report", "validate_report"}:
            form = PilotMeetingReportForm(request.POST)
            if form.is_valid() and meeting.status == ProjectMeeting.Status.REPORT_SUBMITTED:
                for field in ("work_completed", "difficulties", "decisions", "next_actions", "documents"):
                    setattr(meeting, field, form.cleaned_data.get(field, ""))
                if action == "validate_report":
                    missing = _missing_required_deliverables(meeting)
                    if missing:
                        names = ", ".join(definition.title for definition in missing)
                        messages.error(
                            request,
                            "Validation impossible : les livrables obligatoires suivants doivent d’abord être déposés puis acceptés par le tuteur : " + names + ".",
                        )
                    else:
                        meeting.status = ProjectMeeting.Status.VALIDATED
                        meeting.save()
                        _notify_meeting_users(meeting, "Compte rendu validé par le tuteur", f"Le compte rendu de la rencontre « {meeting.definition.title if meeting.definition_id else 'Réunion supplémentaire'} » a été validé par le tuteur.", "/student/tracking/", include_tutor=False, priority=Notification.Priority.HIGH)
                        messages.success(request, "Le compte rendu a été validé.")
                else:
                    meeting.save()
                    messages.success(request, "Les modifications du compte rendu ont été enregistrées.")
            else:
                messages.error(request, "Le compte rendu ne peut plus être modifié dans cet état.")
            return redirect("tutor-group-tracking", group_id=group.pk)

        if action == "return_report":
            note = request.POST.get("pilot_review_notes", "").strip()
            if meeting.status != ProjectMeeting.Status.REPORT_SUBMITTED:
                messages.error(request, "Seul un compte rendu soumis peut être retourné.")
            elif not note:
                messages.error(request, "Une remarque est obligatoire pour demander une correction.")
            else:
                meeting.status = ProjectMeeting.Status.REPORT_TO_CORRECT
                meeting.pilot_review_notes = note
                meeting.save(update_fields=["status", "pilot_review_notes"])
                _notify_meeting_users(meeting, "Compte rendu à corriger", f"Le tuteur demande une correction du compte rendu de la rencontre « {meeting.definition.title if meeting.definition_id else 'Réunion supplémentaire'} ». Remarque : {note}", "/student/tracking/", include_tutor=False, priority=Notification.Priority.HIGH)
                messages.success(request, "Le compte rendu a été retourné aux étudiants avec la remarque du tuteur.")
            return redirect("tutor-group-tracking", group_id=group.pk)

        if action == "save_meeting_record":
            form = TutorMeetingRecordForm(request.POST)
            if form.is_valid():
                meeting.tutor_observations = form.cleaned_data["tutor_observations"]
                meeting.save(update_fields=["tutor_observations"])
                message = "Les observations du tuteur ont été enregistrées."
                if is_ajax:
                    return JsonResponse({"ok": True, "message": message})
                messages.success(request, message)
            else:
                message = "Les observations n’ont pas pu être enregistrées."
                if is_ajax:
                    return JsonResponse({"ok": False, "message": message}, status=400)
                messages.error(request, message)
            return redirect(f"{reverse('tutor-group-tracking', kwargs={'group_id': group.pk})}?open_meeting={meeting.pk}#meeting-{meeting.pk}")
        if action == "save_attendance":
            if meeting.status == ProjectMeeting.Status.VALIDATED:
                message = "Les présences et absences sont verrouillées après validation du compte rendu."
                if is_ajax:
                    return JsonResponse({"ok": False, "message": message}, status=400)
                messages.error(request, message)
                return redirect(f"{reverse('tutor-group-tracking', kwargs={'group_id': group.pk})}?open_meeting={meeting.pk}#meeting-{meeting.pk}")
            invalid = False
            for member in group.members.all():
                status = request.POST.get(f"attendance_{member.user_id}", "")
                if status not in {"present", "justified", "absent", ""}:
                    invalid = True
                    break
            if invalid:
                message = "La saisie des présences est invalide."
                if is_ajax:
                    return JsonResponse({"ok": False, "message": message}, status=400)
                messages.error(request, message)
            else:
                for member in group.members.all():
                    status = request.POST.get(f"attendance_{member.user_id}", "")
                    observation = request.POST.get(f"observation_{member.user_id}", "").strip()
                    if not status:
                        MeetingAttendance.objects.filter(meeting=meeting, user=member.user).delete()
                        continue
                    present = status == "present"
                    justified_absence = status == "justified"
                    attendance, _ = MeetingAttendance.objects.update_or_create(
                        meeting=meeting,
                        user=member.user,
                        defaults={"present": present, "justified_absence": justified_absence, "observation": observation},
                    )
                    attendance.full_clean()
                message = "Les présences et absences ont été enregistrées."
                if is_ajax:
                    return JsonResponse({"ok": True, "message": message})
                messages.success(request, message)
            return redirect(f"{reverse('tutor-group-tracking', kwargs={'group_id': group.pk})}?open_meeting={meeting.pk}#meeting-{meeting.pk}")
        if action == "validate_report" and meeting.status == ProjectMeeting.Status.REPORT_SUBMITTED:
            meeting.status = ProjectMeeting.Status.VALIDATED
            meeting.save()
            _notify_meeting_users(meeting, "Compte rendu validé par le tuteur", f"Le compte rendu de la rencontre « {meeting.definition.title if meeting.definition_id else 'Réunion supplémentaire'} » a été validé.", "/student/tracking/", include_tutor=False)
            messages.success(request, "Le compte rendu a été validé.")
            return redirect("tutor-group-tracking", group_id=group.pk)

        if action == "accept_slot" and meeting.status in {ProjectMeeting.Status.PROPOSED, ProjectMeeting.Status.ALTERNATIVE_PROPOSED}:
            meeting.status = ProjectMeeting.Status.ACCEPTED
            if meeting.confirmed_start is None:
                meeting.confirmed_start = meeting.proposed_start
                meeting.confirmed_end = meeting.proposed_end
            meeting.save()
            _notify_meeting_users(meeting, "Créneau de rencontre confirmé", f"Le créneau de la rencontre « {meeting.definition.title if meeting.definition_id else 'Réunion supplémentaire'} » est confirmé pour le {meeting.confirmed_start:%d/%m/%Y à %H:%M}.", "/student/tracking/", include_tutor=False)
            messages.success(request, "Le créneau a été confirmé.")
            return redirect("tutor-group-tracking", group_id=group.pk)

        if action == "propose_alternative" and meeting.status in {ProjectMeeting.Status.PROPOSED, ProjectMeeting.Status.ALTERNATIVE_PROPOSED}:
            try:
                alternative_start, alternative_end = _same_day_slot_from_post(request)
            except ValueError as error:
                messages.error(request, str(error))
                return redirect("tutor-group-tracking", group_id=group.pk)
            meeting.confirmed_start = alternative_start
            meeting.confirmed_end = alternative_end
            meeting.status = ProjectMeeting.Status.ALTERNATIVE_PROPOSED
            meeting.save()
            _notify_meeting_users(meeting, "Nouveau créneau proposé par le tuteur", f"Le tuteur propose le créneau du {alternative_start:%d/%m/%Y à %H:%M} au {alternative_end:%H:%M}.", "/student/tracking/", include_tutor=False, priority=Notification.Priority.HIGH)
            messages.success(request, "Le nouveau créneau a été proposé au groupe.")
            return redirect("tutor-group-tracking", group_id=group.pk)

        messages.error(request, "Cette action n’est pas disponible pour l’état actuel de la réunion.")
        return redirect("tutor-group-tracking", group_id=group.pk)

    return render(request, "projects/tutor_group_tracking.html", {
        "group": group,
        "topic": followed_topic,
        "meetings": meetings,
        "submissions": submissions,
        "unassociated_submissions": unassociated_submissions,
        "meeting_record_form": TutorMeetingRecordForm(),
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
    })


@login_required(login_url="/login/")
def tutor_topic_detail(request, topic_id):
    topic = get_object_or_404(
        Topic.objects.select_related("campaign", "tutor"),
        pk=topic_id,
    )
    former_tutor_view = False
    if topic.tutor_id != request.user.id:
        former_notification_link = f"/tutor/topics/{topic.id}/"
        former_tutor_view = Notification.objects.filter(
            recipient=request.user,
            title="Votre encadrement a été remplacé.",
            link=former_notification_link,
        ).exists()
        if not former_tutor_view:
            raise PermissionDenied("Vous ne pouvez consulter que les sujets qui vous sont affectés ou qui ont été réattribués.")
    elif not CampaignMembership.objects.filter(
        user=request.user,
        campaign=topic.campaign,
        role=CampaignMembership.Role.TUTOR,
    ).exists():
        raise PermissionDenied("Vous ne pouvez consulter que vos sujets dans vos campagnes.")
    topic.can_delete = (
        not former_tutor_view
        and not topic.assignments.exists()
        and not topic.reservations.filter(expires_at__gt=timezone.now()).exists()
        and not topic.campaign.is_archived
    )
    return render(request, "projects/tutor_topic_detail.html", {
        "topic": topic,
        "former_tutor_view": former_tutor_view,
    })


@login_required(login_url="/login/")
def tutor_topic_delete(request, topic_id):
    topic = get_object_or_404(
        Topic.objects.select_related("campaign"),
        pk=topic_id,
        tutor=request.user,
        kind=Topic.Kind.TUTOR_CATALOG,
    )
    if not CampaignMembership.objects.filter(
        user=request.user,
        campaign=topic.campaign,
        role=CampaignMembership.Role.TUTOR,
    ).exists():
        raise PermissionDenied("Vous ne pouvez supprimer que vos sujets dans vos campagnes.")
    if request.method != "POST":
        messages.error(request, "La suppression doit être confirmée depuis le formulaire.")
        return redirect("tutor-topic-detail", topic_id=topic.id)
    if topic.campaign.is_archived:
        messages.error(request, "Une campagne archivée est en lecture seule.")
        return redirect("tutor-topic-detail", topic_id=topic.id)
    if topic.assignments.exists():
        messages.error(request, "Ce sujet est déjà attribué à un groupe et ne peut plus être supprimé.")
        return redirect("tutor-topic-detail", topic_id=topic.id)
    if topic.reservations.filter(expires_at__gt=timezone.now()).exists():
        messages.error(request, "Ce sujet est actuellement réservé par un groupe et ne peut pas être supprimé.")
        return redirect("tutor-topic-detail", topic_id=topic.id)
    title = topic.title
    campaign = topic.campaign
    record_audit(request.user, "TOPIC_DELETED", topic, title=title)
    topic.delete()
    messages.success(request, f"Le sujet « {title} » a été supprimé.")
    return redirect("tutor-workspace")


@login_required(login_url="/login/")
def tutor_topic_edit(request, topic_id):
    topic = get_object_or_404(
        Topic.objects.select_related("campaign"),
        pk=topic_id,
        tutor=request.user,
    )
    if not CampaignMembership.objects.filter(
        user=request.user,
        campaign=topic.campaign,
        role=CampaignMembership.Role.TUTOR,
    ).exists():
        raise PermissionDenied("Vous ne pouvez modifier que vos sujets dans vos campagnes.")
    editable = {Topic.Status.DRAFT, Topic.Status.TO_CORRECT}
    if topic.status not in editable:
        messages.error(request, "Ce sujet est verrouillé après sa validation ou son affectation par le pilote.")
        return redirect("tutor-topic-detail", topic_id=topic.id)
    campaigns = Campaign.objects.filter(pk=topic.campaign_id)
    if request.method == "POST":
        form = TutorTopicForm(
            request.POST,
            campaigns=campaigns,
            tutor=request.user,
            allow_after_deadline=True,
        )
        if form.is_valid():
            topic.title = form.cleaned_data["title"]
            topic.description = form.cleaned_data["description"]
            topic.kind = Topic.Kind.TUTOR_CATALOG
            topic.tutor = request.user
            topic.tutor_revision_pending = True
            topic.tutor_revision_at = timezone.now()
            try:
                topic.full_clean()
                topic.save(update_fields=["title", "description", "tutor_revision_pending", "tutor_revision_at", "updated_at"])
            except ValidationError as error:
                form.add_error(None, error)
            else:
                record_audit(request.user, "TOPIC_UPDATED", topic, title=topic.title)
                _notify_users(
                    _campaign_pilot_ids(topic.campaign),
                    topic.campaign,
                    "Sujet modifié par le tuteur",
                    f"Le tuteur a modifié le sujet « {topic.title} ». Une vérification est nécessaire.",
                    reverse("pilot-topic-detail", kwargs={"topic_id": topic.pk}),
                    mandatory=True,
                )
                messages.success(request, "Votre sujet a été mis à jour.")
                return redirect("tutor-topic-detail", topic_id=topic.id)
    else:
        form = TutorTopicForm(
            initial={
                "campaign": topic.campaign_id,
                "title": topic.title,
                "description": topic.description,
            },
            campaigns=campaigns,
            tutor=request.user,
            allow_after_deadline=True,
        )
    return render(request, "projects/tutor_topic_edit.html", {"topic": topic, "form": form})


def _meeting_tutor(meeting):
    assignment = TopicAssignment.objects.filter(
        group=meeting.group,
        topic__tutor__isnull=False,
    ).select_related("topic__tutor").first()
    if assignment:
        return assignment.topic.tutor
    topic = Topic.objects.filter(
        proposed_by_group=meeting.group,
        tutor__isnull=False,
    ).select_related("tutor").order_by("-updated_at").first()
    return topic.tutor if topic else None


def _meeting_tutor_for_group(group):
    assignment = TopicAssignment.objects.filter(group=group, topic__tutor__isnull=False).select_related('topic__tutor').first()
    if assignment:
        return assignment.topic.tutor
    topic = Topic.objects.filter(proposed_by_group=group, tutor__isnull=False).select_related('tutor').order_by('-updated_at').first()
    return topic.tutor if topic else None


def _missing_required_deliverables(meeting):
    """Return mandatory deliverables not currently accepted for this meeting."""
    if not meeting.definition_id:
        return []
    definitions = DeliverableDefinition.objects.filter(
        campaign_id=meeting.group.campaign_id,
        meeting_definition_id=meeting.definition_id,
        required=True,
    ).order_by("due_at", "title")
    missing = []
    for definition in definitions:
        latest = DeliverableSubmission.objects.filter(
            group=meeting.group,
            definition=definition,
        ).order_by("-version").first()
        definition.latest_submission = latest
        if latest is None or latest.status != DeliverableSubmission.Status.ACCEPTED:
            missing.append(definition)
    return missing


def _group_has_active_meeting(group):
    return ProjectMeeting.objects.filter(
        group=group,
        status__in=ProjectMeeting.ACTIVE_STATUSES,
    ).exists()


def _notify_meeting_users(meeting, title, message, link, include_tutor=True, priority=Notification.Priority.NORMAL):
    recipient_ids = set(meeting.group.members.values_list("user_id", flat=True))
    tutor = _meeting_tutor(meeting)
    if include_tutor and tutor:
        recipient_ids.add(tutor.pk)
    if not recipient_ids:
        return 0
    meeting_anchor = f"?open_meeting={meeting.pk}#meeting-{meeting.pk}"
    tutor_link = reverse("tutor-group-tracking", kwargs={"group_id": meeting.group.pk}) + meeting_anchor
    student_link = link
    if link.rstrip("/") == reverse("student-tracking").rstrip("/"):
        student_link = reverse("student-tracking") + meeting_anchor
    notifications = [
        Notification(
            recipient_id=user_id,
            campaign=meeting.group.campaign,
            title=title,
            message=message,
            priority=priority,
            mandatory=False,
            link=tutor_link if tutor and user_id == tutor.pk else student_link,
        )
        for user_id in recipient_ids
    ]
    Notification.objects.bulk_create(notifications)
    _send_optional_notification_emails(notifications)
    return len(recipient_ids)


def _send_optional_notification_emails(notifications):
    """Send optional notification emails according to each user's profile preference."""
    notifications = list(notifications)
    if not notifications:
        return 0
    recipient_ids = {notification.recipient_id for notification in notifications if notification.recipient_id}
    users = get_user_model().objects.filter(pk__in=recipient_ids).only(
        "id", "email", "first_name", "last_name", "username"
    )
    user_by_id = {user.pk: user for user in users if user.email}
    preferences = dict(
        UserProfile.objects.filter(user_id__in=user_by_id).values_list(
            "user_id", "notification_email_preference"
        )
    )
    setting = ApplicationSetting.current()
    sender = getattr(setting, "smtp_sender", "") or None
    sent = 0
    for notification in notifications:
        user = user_by_id.get(notification.recipient_id)
        preference = preferences.get(
            notification.recipient_id,
            UserProfile.NotificationEmailPreference.INTERNAL_ONLY,
        )
        important = notification.mandatory or notification.priority in {
            Notification.Priority.HIGH,
            Notification.Priority.URGENT,
        }
        allowed = preference == UserProfile.NotificationEmailPreference.ALL or (
            important
            and preference == UserProfile.NotificationEmailPreference.IMPORTANT
        )
        if not user or not allowed:
            continue
        subject = f"{notification.title} - {setting.platform_name}"
        greeting = user.first_name or user.username
        body = (
            f"Bonjour {greeting},\n\n{notification.message}\n\n"
            f"Ouvrir dans l’application : {notification.link or 'consultez votre espace personnel'}\n\n"
            f"{setting.platform_name}"
        )
        send_mail(subject, body, sender, [user.email], fail_silently=True)
        sent += 1
    return sent


def _create_notification(*, send_optional_email=True, **kwargs):
    notification = Notification.objects.create(**kwargs)
    if send_optional_email:
        _send_optional_notification_emails([notification])
    return notification


def _notify_users(
    recipient_ids,
    campaign,
    title,
    message,
    link,
    priority=Notification.Priority.NORMAL,
    mandatory=False,
    dedupe_minutes=2,
    send_optional_email=True,
):
    recipient_ids = {getattr(value, "pk", value) for value in recipient_ids if getattr(value, "pk", value)}
    if not recipient_ids:
        return 0
    existing = set(Notification.objects.filter(
        recipient_id__in=recipient_ids,
        campaign=campaign,
        title=title,
        link=link,
        created_at__gte=timezone.now() - timedelta(minutes=dedupe_minutes),
    ).values_list("recipient_id", flat=True))
    pending = recipient_ids - existing
    if not pending:
        return 0
    notifications = [
        Notification(
            recipient_id=recipient_id,
            campaign=campaign,
            title=title,
            message=message,
            priority=priority,
            mandatory=mandatory,
            link=link,
        )
        for recipient_id in pending
    ]
    Notification.objects.bulk_create(notifications)
    if send_optional_email:
        _send_optional_notification_emails(notifications)
    return len(pending)


def _campaign_pilot_ids(campaign):
    return CampaignMembership.objects.filter(
        campaign=campaign,
        role=CampaignMembership.Role.PILOT,
    ).values_list("user_id", flat=True)


def _notify_topic_review(topic, title, message, link, priority=Notification.Priority.HIGH):
    if topic.kind == Topic.Kind.STUDENT_PROPOSAL and topic.proposed_by_group_id:
        recipients = topic.proposed_by_group.members.values_list("user_id", flat=True)
    elif topic.tutor_id:
        recipients = [topic.tutor_id]
    else:
        recipients = []
    return _notify_users(recipients, topic.campaign, title, message, link, priority=priority, mandatory=True)


def _same_day_slot_from_post(request, prefix="alternative"):
    date_value = request.POST.get(f"{prefix}_date", "")
    start_value = request.POST.get(f"{prefix}_start_time", "")
    end_value = request.POST.get(f"{prefix}_end_time", "")
    if not date_value and request.POST.get(f"{prefix}_start") and request.POST.get(f"{prefix}_end"):
        try:
            legacy_start = datetime.fromisoformat(request.POST[f"{prefix}_start"])
            legacy_end = datetime.fromisoformat(request.POST[f"{prefix}_end"])
        except ValueError:
            raise ValueError("Saisissez une date et des heures valides.")
        if timezone.is_aware(legacy_start):
            legacy_start = timezone.localtime(legacy_start).replace(tzinfo=None)
            legacy_end = timezone.localtime(legacy_end).replace(tzinfo=None)
        if legacy_start.date() != legacy_end.date() or legacy_end <= legacy_start:
            raise ValueError("La fin du créneau doit être postérieure au début et le rendez-vous doit rester le même jour.")
        return (
            timezone.make_aware(legacy_start),
            timezone.make_aware(legacy_end),
        )
    try:
        slot_date = datetime.strptime(date_value, "%Y-%m-%d").date()
        start_time = datetime.strptime(start_value, "%H:%M").time()
        end_time = datetime.strptime(end_value, "%H:%M").time()
    except ValueError:
        raise ValueError("Saisissez une date et des heures valides.")
    if end_time <= start_time:
        raise ValueError("La fin du créneau doit être postérieure à son début.")
    return (
        timezone.make_aware(datetime.combine(slot_date, start_time)),
        timezone.make_aware(datetime.combine(slot_date, end_time)),
    )


@login_required(login_url="/login/")
def tutor_meeting_action(request, meeting_id):
    if request.method != "POST":
        return redirect("tutor-workspace")
    meeting = get_object_or_404(
        ProjectMeeting,
        pk=meeting_id,
        group__topic_assignments__topic__tutor=request.user,
    )
    if not CampaignMembership.objects.filter(
        user=request.user,
        campaign=meeting.group.campaign,
        role=CampaignMembership.Role.TUTOR,
    ).exists():
        raise PermissionDenied("Vous ne pouvez agir que sur vos groupes encadrés.")
    action = request.POST.get("action")
    if action == "cancel_meeting":
        reason = request.POST.get("cancellation_reason", "").strip()
        if meeting.status not in {
            ProjectMeeting.Status.PROPOSED,
            ProjectMeeting.Status.ALTERNATIVE_PROPOSED,
            ProjectMeeting.Status.ACCEPTED,
        }:
            messages.error(request, "Seul un créneau qui n’a pas encore fait l’objet d’un compte rendu peut être annulé.")
        elif not reason:
            messages.error(request, "Un motif est obligatoire pour annuler la réunion.")
        else:
            meeting.status = ProjectMeeting.Status.CANCELLED
            meeting.cancellation_reason = reason
            meeting.save()
            _notify_meeting_users(
                meeting,
                "Réunion annulée",
                f"La réunion « {meeting.definition.title if meeting.definition_id else 'Réunion supplémentaire'} » du groupe {meeting.group} a été annulée. Motif : {reason}",
                "/student/",
                priority=Notification.Priority.HIGH,
            )
            messages.success(request, "La réunion a été annulée. Un nouveau créneau peut maintenant être proposé.")
    elif action == "propose_alternative" and meeting.status in {
        ProjectMeeting.Status.PROPOSED,
        ProjectMeeting.Status.ALTERNATIVE_PROPOSED,
    }:
        try:
            alternative_start, alternative_end = _same_day_slot_from_post(request)
        except ValueError as error:
            messages.error(request, str(error))
            return redirect("tutor-workspace")
        meeting.confirmed_start = alternative_start
        meeting.confirmed_end = alternative_end
        meeting.status = ProjectMeeting.Status.ALTERNATIVE_PROPOSED
        meeting.save()
        _notify_meeting_users(meeting, "Nouveau créneau proposé par le tuteur", f"Le tuteur propose le créneau du {alternative_start:%d/%m/%Y à %H:%M} au {alternative_end:%H:%M}.", "/student/", include_tutor=False, priority=Notification.Priority.HIGH)
        messages.success(request, "Le nouveau créneau a été proposé au groupe.")
    elif action == "accept_slot" and meeting.status in {
        ProjectMeeting.Status.PROPOSED,
        ProjectMeeting.Status.ALTERNATIVE_PROPOSED,
    }:
        meeting.status = ProjectMeeting.Status.ACCEPTED
        if meeting.status == ProjectMeeting.Status.ACCEPTED and meeting.confirmed_start is None:
            meeting.confirmed_start = meeting.proposed_start
            meeting.confirmed_end = meeting.proposed_end
        meeting.save()
        _notify_meeting_users(meeting, "Créneau de rencontre confirmé", f"Le créneau de la rencontre « {meeting.definition.title if meeting.definition_id else 'Réunion supplémentaire'} » est confirmé pour le {meeting.confirmed_start:%d/%m/%Y à %H:%M}.", "/student/", include_tutor=False)
        messages.success(request, "Le créneau a été confirmé.")
    elif action == "validate_report" and meeting.status == ProjectMeeting.Status.REPORT_SUBMITTED:
        meeting.status = ProjectMeeting.Status.VALIDATED
        meeting.save()
        _notify_meeting_users(meeting, "Compte rendu validé par le tuteur", f"Le compte rendu de la rencontre « {meeting.definition.title if meeting.definition_id else 'Réunion supplémentaire'} » a été validé.", "/student/", include_tutor=False)
        messages.success(request, "Le compte rendu a été validé.")
    else:
        messages.error(request, "Cette action n'est pas disponible pour l'état actuel de la réunion.")
    return redirect("tutor-workspace")


    if request.method != "POST":
        return redirect("tutor-workspace")
    meeting = _tutor_group_or_403(
        request, "pk", meeting_id, ProjectMeeting
    )
    if not ProjectGroup.objects.filter(
        pk=meeting.group_id,
        topic_assignments__topic__tutor=request.user,
    ).exists():
        raise PermissionDenied("Cette réunion ne concerne pas un groupe que vous encadrez.")
    action = request.POST.get("action")
    if action == "accept_slot" and meeting.status in {
        ProjectMeeting.Status.PROPOSED,
        ProjectMeeting.Status.ALTERNATIVE_PROPOSED,
    }:
        meeting.status = ProjectMeeting.Status.ACCEPTED
        meeting.save()
        messages.success(request, "Le créneau a été confirmé.")
    elif action == "validate_report" and meeting.status == ProjectMeeting.Status.REPORT_SUBMITTED:
        meeting.status = ProjectMeeting.Status.VALIDATED
        meeting.save()
        messages.success(request, "Le compte rendu a été validé.")
    else:
        messages.error(request, "Cette action n'est pas disponible pour l'état actuel de la réunion.")
    return redirect("tutor-workspace")



@login_required(login_url="/login/")
def tutor_deliverable_download(request, submission_id):
    submission = get_object_or_404(
        DeliverableSubmission,
        pk=submission_id,
        group__topic_assignments__topic__tutor=request.user,
    )
    if not CampaignMembership.objects.filter(
        user=request.user,
        campaign=submission.group.campaign,
        role=CampaignMembership.Role.TUTOR,
    ).exists():
        raise PermissionDenied("Vous ne pouvez télécharger que les documents de vos groupes encadrés.")
    if not submission.file:
        raise Http404("Ce dépôt ne contient pas de fichier téléversé.")
    filename = submission.file.name.rsplit("/", 1)[-1]
    return FileResponse(
        submission.file.open("rb"),
        as_attachment=True,
        filename=filename,
    )


@login_required(login_url="/login/")
def tutor_deliverable_action(request, submission_id):
    if request.method != "POST":
        return redirect("tutor-workspace")
    submission = get_object_or_404(
        DeliverableSubmission,
        pk=submission_id,
        group__topic_assignments__topic__tutor=request.user,
    )
    if not CampaignMembership.objects.filter(
        user=request.user,
        campaign=submission.group.campaign,
        role=CampaignMembership.Role.TUTOR,
    ).exists():
        raise PermissionDenied("Vous ne pouvez agir que sur vos groupes encadrés.")
    tracking_url = reverse("tutor-group-tracking", kwargs={"group_id": submission.group.pk})
    if submission.definition.meeting_definition_id:
        meeting = ProjectMeeting.objects.filter(
            group=submission.group,
            definition_id=submission.definition.meeting_definition_id,
        ).order_by("-proposed_start").first()
        if meeting:
            tracking_url += f"?open_meeting={meeting.pk}#meeting-{meeting.pk}"
    if submission.status != DeliverableSubmission.Status.SUBMITTED:
        messages.error(request, "Seul un livrable déposé peut être traité.")
        return redirect(tracking_url)
    action = request.POST.get("action")
    if action == "accept":
        submission.status = DeliverableSubmission.Status.ACCEPTED
        submission.save()
        _notify_users(
            submission.group.members.values_list("user_id", flat=True),
            submission.group.campaign,
            "Livrable accepté",
            f"Le livrable « {submission.definition.title} » du groupe {submission.group} a été accepté par le tuteur.",
            reverse("student-tracking") + f"#submission-{submission.pk}",
        )
        messages.success(request, "Le livrable a été accepté.")
    elif action == "refuse":
        submission.status = DeliverableSubmission.Status.REFUSED
        comments = request.POST.get("comments", "").strip()
        if comments:
            submission.comments = comments
        submission.save()
        _notify_users(
            submission.group.members.values_list("user_id", flat=True),
            submission.group.campaign,
            "Livrable à corriger",
            f"Le livrable « {submission.definition.title} » du groupe {submission.group} doit être corrigé par les étudiants.",
            reverse("student-tracking") + f"#submission-{submission.pk}",
            priority=Notification.Priority.HIGH,
            mandatory=True,
        )
        messages.success(request, "Le livrable a été renvoyé pour correction.")
    else:
        messages.error(request, "Action inconnue.")
    return redirect(tracking_url)


def _student_campaigns_for(user):
    return Campaign.objects.filter(
        memberships__user=user,
        memberships__role=CampaignMembership.Role.STUDENT,
    ).distinct()


def _student_group_or_403(request, group_id):
    return get_object_or_404(
        ProjectGroup.objects.select_related("campaign"),
        pk=group_id,
        members__user=request.user,
        campaign__memberships__user=request.user,
        campaign__memberships__role=CampaignMembership.Role.STUDENT,
    )


def _student_campaign_is_open(campaign, deadline_field):
    if campaign.is_archived:
        return False
    deadline = getattr(campaign, deadline_field)
    return not deadline or deadline > timezone.now()


@login_required(login_url="/login/")
def student_workspace(request):
    campaigns = _student_campaigns_for(request.user)
    if not campaigns.exists():
        raise PermissionDenied("Cet espace est réservé aux étudiants inscrits à une campagne.")
    groups = ProjectGroup.objects.filter(
        members__user=request.user,
        campaign__in=campaigns,
    ).select_related("campaign").prefetch_related(
        "members__user",
        "topic_assignments__topic__tutor",
    ).distinct()
    available_campaigns = campaigns.exclude(
        groups__members__user=request.user,
    ).filter(
        Q(archived_at__isnull=True) | Q(archived_at__gt=timezone.now()),
        Q(group_creation_deadline__isnull=True) | Q(group_creation_deadline__gt=timezone.now()),
    ).distinct()
    available_groups = ProjectGroup.objects.filter(
        campaign__in=campaigns,
    ).exclude(
        members__user=request.user,
    ).exclude(
        topic_assignments__isnull=False,
    ).exclude(
        proposed_topics__status__in=[Topic.Status.VALIDATED, Topic.Status.ASSIGNED],
    ).annotate(
        member_total=Count("members", distinct=True),
    ).filter(
        Q(campaign__archived_at__isnull=True) | Q(campaign__archived_at__gt=timezone.now()),
        Q(campaign__group_creation_deadline__isnull=True) | Q(campaign__group_creation_deadline__gt=timezone.now()),
        member_total__lt=F("campaign__max_group_size"),
    ).select_related("campaign").prefetch_related("members__user").distinct()
    finalized_groups = groups.filter(finalized_at__isnull=False)
    topic_groups = finalized_groups.exclude(
        proposed_topics__status__in=[
            Topic.Status.DRAFT,
            Topic.Status.TO_CORRECT,
            Topic.Status.VALIDATED,
            Topic.Status.ASSIGNED,
        ],
    ).exclude(
        topic_assignments__isnull=False,
    ).distinct()
    suspended_groups = groups.filter(
        members__user=request.user,
        members__confirmed=False,
    ).distinct()
    tutors = get_user_model().objects.filter(
        campaignmembership__campaign__in=campaigns,
        campaignmembership__role=CampaignMembership.Role.TUTOR,
    ).distinct().order_by("last_name", "first_name", "username")
    creation_form = StudentGroupCreationForm(campaigns=available_campaigns)
    topic_form = StudentTopicProposalForm(groups=topic_groups, tutors=tutors)

    available_topics = []
    for topic in Topic.objects.filter(
        campaign__in=campaigns,
        kind=Topic.Kind.TUTOR_CATALOG,
        status=Topic.Status.AVAILABLE,
    ).select_related("campaign", "tutor"):
        if not _student_campaign_is_open(topic.campaign, "subject_deadline"):
            continue
        if not topic.tutor_capacity_available or topic.active_reservation:
            continue
        eligible_group = next(
            (
                group for group in finalized_groups
                if group.campaign_id == topic.campaign_id
                and not TopicAssignment.objects.filter(group=group).exists()
                and not Topic.objects.filter(
                    proposed_by_group=group,
                    kind=Topic.Kind.STUDENT_PROPOSAL,
                ).exists()
                and not TopicReservation.objects.filter(
                    group=group,
                    expires_at__gt=timezone.now(),
                ).exists()
            ),
            None,
        )
        if eligible_group:
            topic.selection_group = eligible_group
            available_topics.append(topic)

    reservations = list(
        TopicReservation.objects.filter(
            group__in=groups,
            expires_at__gt=timezone.now(),
        ).select_related("topic", "topic__tutor", "group").prefetch_related(
            "group__members__user",
            "confirmations",
        )
    )
    for reservation in reservations:
        confirmed_ids = set(reservation.confirmations.values_list("user_id", flat=True))
        reservation.confirmed_count = len(confirmed_ids)
        reservation.member_count = reservation.group.member_count
        reservation.all_members_confirmed = (
            reservation.member_count > 0
            and confirmed_ids.issuperset(
                reservation.group.members.values_list("user_id", flat=True)
            )
        )
        for member in reservation.group.members.all():
            member.selection_confirmed = member.user_id in confirmed_ids
        reservation.current_user_confirmed = request.user.id in confirmed_ids

    student_topics = Topic.objects.filter(
        proposed_by_group__in=groups,
        kind=Topic.Kind.STUDENT_PROPOSAL,
    ).select_related("campaign", "requested_tutor", "tutor").order_by("-updated_at")

    meetings = ProjectMeeting.objects.filter(group__in=groups).select_related(
        "group", "definition"
    ).order_by("proposed_start")
    submissions = DeliverableSubmission.objects.filter(
        group__in=groups
    ).select_related("group", "definition").order_by("-submitted_at", "definition__due_at")
    defense_sessions = list(
        DefenseSession.objects.filter(
            group__in=groups,
            status__in=[DefenseSession.Status.PUBLISHED, DefenseSession.Status.COMPLETED],
        ).filter(
            Q(kind=DefenseSession.Kind.NORMAL) | Q(kind=DefenseSession.Kind.RETAKE, participants__membership__user=request.user)
        ).distinct().select_related("group", "group__campaign").prefetch_related("jury_members__user").order_by("starts_at")
    )
    meeting_groups = groups.filter(
        Q(topic_assignments__topic__tutor__isnull=False)
        | Q(proposed_topics__tutor__isnull=False)
    ).distinct()
    meeting_form = StudentMeetingProposalForm(
        groups=meeting_groups,
        definitions=MeetingDefinition.objects.filter(campaign__in=campaigns).order_by("campaign", "sequence"),
    )
    deliverable_form = StudentDeliverableSubmissionForm(
        groups=meeting_groups,
        definitions=DeliverableDefinition.objects.filter(campaign__in=campaigns).order_by("campaign", "due_at", "title"),
    )
    return render(request, "projects/student_workspace.html", {
        "campaigns": campaigns,
        "groups": groups,
        "suspended_groups": suspended_groups,
        "available_campaigns": available_campaigns,
        "available_groups": available_groups,
        "creation_form": creation_form,
        "topic_form": topic_form,
        "finalized_group_count": topic_groups.count(),
        "available_topics": available_topics,
        "reservations": reservations,
        "student_topics": student_topics,
        "meetings": meetings,
        "submissions": submissions,
        "defense_sessions": defense_sessions,
        "meeting_form": meeting_form,
        "deliverable_form": deliverable_form,
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
    })



@login_required(login_url="/login/")
def student_tracking(request):
    campaigns = _student_campaigns_for(request.user)
    if not campaigns.exists():
        raise PermissionDenied("Cet espace est réservé aux étudiants inscrits à une campagne.")
    groups = ProjectGroup.objects.filter(
        members__user=request.user,
        campaign__in=campaigns,
    ).select_related("campaign").prefetch_related(
        "members__user",
        "topic_assignments__topic__tutor",
        "proposed_topics__tutor",
    ).distinct()
    for group in groups:
        assignment = group.topic_assignments.filter(topic__tutor__isnull=False).select_related("topic__tutor").first()
        group.followed_tutor = assignment.topic.tutor if assignment else group.proposed_topics.filter(tutor__isnull=False).select_related("tutor").order_by("-updated_at").first().tutor if group.proposed_topics.filter(tutor__isnull=False).exists() else None
    meeting_groups = groups.filter(
        Q(topic_assignments__topic__tutor__isnull=False)
        | Q(proposed_topics__tutor__isnull=False)
    ).distinct()
    meetings = ProjectMeeting.objects.filter(group__in=groups).select_related(
        "group", "definition"
    ).order_by("proposed_start")
    submissions = DeliverableSubmission.objects.filter(
        group__in=groups
    ).select_related("group", "definition").order_by("-submitted_at", "definition__due_at")
    meeting_form = StudentMeetingProposalForm(
        groups=meeting_groups,
        definitions=MeetingDefinition.objects.filter(campaign__in=campaigns).order_by("campaign", "sequence"),
    )
    deliverable_form = StudentDeliverableSubmissionForm(
        groups=meeting_groups,
        definitions=DeliverableDefinition.objects.filter(campaign__in=campaigns).order_by("campaign", "due_at", "title"),
    )
    for meeting in meetings:
        meeting.missing_required_deliverables = _missing_required_deliverables(meeting)
    return render(request, "projects/student_tracking.html", {
        "groups": groups,
        "meetings": meetings,
        "submissions": submissions,
        "meeting_form": meeting_form,
        "deliverable_form": deliverable_form,
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
    })


@login_required(login_url="/login/")
def student_action(request):
    if request.method != "POST":
        return redirect("student-tracking" if request.POST.get("return_to") == "tracking" else "student-workspace")
    campaigns = _student_campaigns_for(request.user)
    groups = ProjectGroup.objects.filter(
        members__user=request.user,
        campaign__in=campaigns,
    ).select_related("campaign").distinct()
    tracking_groups = groups.filter(
        Q(topic_assignments__topic__tutor__isnull=False)
        | Q(proposed_topics__tutor__isnull=False)
    ).distinct()
    action = request.POST.get("action")
    if action not in {"confirm_group", "leave_group"} and GroupMembership.objects.filter(
        user=request.user,
        confirmed=False,
        group__campaign__in=campaigns,
    ).exists():
        messages.error(request, "Confirmez d’abord votre participation au groupe avant d’effectuer une autre action.")
        return redirect("student-tracking" if request.POST.get("return_to") == "tracking" else "student-workspace")
    if action == "create_group":
        form = StudentGroupCreationForm(request.POST, campaigns=campaigns.exclude(groups__members__user=request.user).distinct())
        if form.is_valid():
            campaign = form.cleaned_data["campaign"]
            if GroupMembership.objects.filter(user=request.user, group__campaign=campaign).exists():
                messages.error(request, "Vous appartenez déjà à un groupe dans cette campagne.")
            else:
                try:
                    with transaction.atomic():
                        group = ProjectGroup(
                            campaign=campaign,
                            name=form.cleaned_data["name"].strip(),
                        )
                        group.full_clean()
                        group.save()
                        GroupMembership.objects.create(group=group, user=request.user, confirmed=True)
                except ValidationError as error:
                    messages.error(request, " ".join(error.messages))
                else:
                    _notify_users(
                        _campaign_pilot_ids(campaign),
                        campaign,
                        "Nouveau groupe créé",
                        f"Un nouveau groupe, {group}, a été créé dans la campagne.",
                        reverse("pilot-group-detail", kwargs={"group_id": group.pk}),
                        mandatory=False,
                    )
                    messages.success(request, "Votre groupe a été créé. Invitez les autres étudiants à le rejoindre puis confirmez votre participation.")
        else:
            messages.error(request, " ".join(str(error) for error in form.errors.values()))
    elif action == "join_group":
        group = get_object_or_404(ProjectGroup.objects.select_related("campaign"), pk=request.POST.get("group_id"))
        if not CampaignMembership.objects.filter(user=request.user, campaign=group.campaign, role=CampaignMembership.Role.STUDENT).exists():
            raise PermissionDenied("Vous ne pouvez rejoindre que les groupes de vos campagnes.")
        has_decision = (
            TopicAssignment.objects.filter(group=group).exists()
            or Topic.objects.filter(
                proposed_by_group=group,
                status__in=[Topic.Status.VALIDATED, Topic.Status.ASSIGNED],
            ).exists()
        )
        was_finalized = bool(group.finalized_at)
        if not _student_campaign_is_open(group.campaign, "group_creation_deadline"):
            messages.error(request, "La création et l’adhésion aux groupes sont fermées pour cette campagne.")
        elif has_decision:
            messages.error(request, "Ce groupe a déjà un sujet définitivement affecté et ne peut plus accueillir de membre.")
        elif GroupMembership.objects.filter(user=request.user, group__campaign=group.campaign).exists():
            messages.error(request, "Vous appartenez déjà à un groupe dans cette campagne.")
        elif group.member_count >= group.campaign.max_group_size:
            messages.error(request, "Ce groupe est complet.")
        else:
            GroupMembership.objects.create(group=group, user=request.user)
            if was_finalized:
                group.finalized_at = None
                group.save(update_fields=["finalized_at"])
            messages.success(request, "Vous avez rejoint le groupe. Une nouvelle confirmation est nécessaire.")
    elif action == "leave_group":
        group = _student_group_or_403(request, request.POST.get("group_id"))
        membership = get_object_or_404(GroupMembership, group=group, user=request.user)
        if membership.confirmed:
            messages.error(request, "Vous devez annuler votre confirmation avant de quitter le groupe.")
        elif group.finalized_at:
            messages.error(request, "Ce groupe est finalisé et ne peut plus être quitté ici.")
        elif TopicAssignment.objects.filter(group=group).exists() or TopicReservation.objects.filter(group=group, expires_at__gt=timezone.now()).exists():
            messages.error(request, "Ce groupe a déjà engagé un sujet et ne peut plus être quitté.")
        else:
            membership.delete()
            if not group.members.exists():
                group.delete()
            messages.success(request, "Vous avez quitté le groupe.")
    elif action == "confirm_group":
        group = _student_group_or_403(request, request.POST.get("group_id"))
        if group.finalized_at:
            messages.error(request, "Ce groupe est déjà finalisé et ne peut plus être modifié ici.")
        else:
            membership = get_object_or_404(GroupMembership, group=group, user=request.user)
            membership.confirmed = request.POST.get("confirmed") == "1"
            membership.save()
            if group.finalized_at:
                _notify_users(
                    _campaign_pilot_ids(group.campaign),
                    group.campaign,
                    "Groupe finalisé",
                    f"Le groupe {group} est complet et toutes les participations sont confirmées.",
                    reverse("pilot-group-detail", kwargs={"group_id": group.pk}),
                    mandatory=False,
                )
                messages.success(request, "La confirmation unanime a finalisé le groupe.")
            else:
                messages.success(request, "Votre confirmation du groupe a été enregistrée.")
    elif action == "propose_meeting":
        meeting_form = StudentMeetingProposalForm(
            request.POST,
            groups=tracking_groups,
            definitions=MeetingDefinition.objects.filter(campaign__in=campaigns),
        )
        if meeting_form.is_valid():
            group = meeting_form.cleaned_data["group"]
            definition = meeting_form.cleaned_data["definition"]
            if not group.finalized_at:
                messages.error(request, "Le groupe doit être finalisé avant de proposer une rencontre.")
            elif not _meeting_tutor_for_group(group):
                messages.error(request, "Un tuteur doit être affecté au groupe avant de proposer une rencontre.")
            elif _group_has_active_meeting(group):
                messages.error(
                    request,
                    "Une autre réunion est encore active pour ce groupe. "
                    "Finalisez son compte rendu ou annulez la réunion si elle n’a pas eu lieu avant d’en proposer une nouvelle.",
                )
            else:
                try:
                    proposed_start, proposed_end = _same_day_slot_from_post(request, prefix="meeting")
                    meeting = ProjectMeeting.objects.create(
                        group=group,
                        definition=definition,
                        proposed_start=proposed_start,
                        proposed_end=proposed_end,
                        agenda=meeting_form.cleaned_data["agenda"],
                        status=ProjectMeeting.Status.PROPOSED,
                    )
                except (ValueError, ValidationError) as error:
                    messages.error(request, str(error))
                else:
                    tutor = _meeting_tutor(meeting)
                    if tutor:
                        _create_notification(
                            recipient=tutor,
                            campaign=group.campaign,
                            title="Nouveau créneau de rencontre à traiter",
                            message=f"Le groupe {group} propose le créneau du {proposed_start:%d/%m/%Y à %H:%M} au {proposed_end:%H:%M}.",
                            priority=Notification.Priority.HIGH,
                            link=reverse("tutor-group-tracking", kwargs={"group_id": group.pk}),
                        )
                    messages.success(request, "Le créneau a été proposé au tuteur.")
        else:
            messages.error(request, " ".join(str(error) for error in meeting_form.errors.values()))
    elif action == "submit_meeting_report":
        meeting = get_object_or_404(
            ProjectMeeting,
            pk=request.POST.get("meeting_id"),
            group__members__user=request.user,
            group__campaign__memberships__user=request.user,
            group__campaign__memberships__role=CampaignMembership.Role.STUDENT,
        )
        if meeting.status not in {ProjectMeeting.Status.ACCEPTED, ProjectMeeting.Status.REPORT_TO_CORRECT}:
            messages.error(request, "Le compte rendu peut être saisi après l’acceptation du créneau.")
        else:
            report_form = StudentMeetingReportForm(request.POST)
            if report_form.is_valid():
                for field in ("work_completed", "difficulties", "decisions", "next_actions", "documents"):
                    setattr(meeting, field, report_form.cleaned_data.get(field, ""))
                meeting.status = ProjectMeeting.Status.REPORT_SUBMITTED
                meeting.save()
                tutor = _meeting_tutor(meeting)
                if tutor:
                    _create_notification(
                        recipient=tutor,
                        campaign=meeting.group.campaign,
                        title="Compte rendu de rencontre à valider",
                        message=f"Le groupe {meeting.group} a soumis le compte rendu de la rencontre « {meeting.definition.title if meeting.definition_id else 'Réunion supplémentaire'} ».",
                        priority=Notification.Priority.HIGH,
                        link=reverse("tutor-group-tracking", kwargs={"group_id": meeting.group.pk}),
                    )
                messages.success(request, "Le compte rendu a été transmis au tuteur.")
            else:
                messages.error(request, " ".join(str(error) for error in report_form.errors.values()))
    elif action == "submit_deliverable":
        deliverable_form = StudentDeliverableSubmissionForm(
            request.POST,
            request.FILES,
            groups=tracking_groups,
            definitions=DeliverableDefinition.objects.filter(campaign__in=campaigns),
        )
        if deliverable_form.is_valid():
            group = deliverable_form.cleaned_data["group"]
            definition = deliverable_form.cleaned_data.get("definition")
            if deliverable_form.cleaned_data.get("is_other_definition"):
                definition, _ = DeliverableDefinition.objects.get_or_create(
                    campaign=group.campaign,
                    title="Autre",
                    defaults={
                        "description": "Document libre déposé hors des livrables prévus dans le guide.",
                        "required": False,
                        "format_hint": "",
                        "meeting_definition": None,
                    },
                )
            latest = DeliverableSubmission.objects.filter(
                group=group, definition=definition
            ).aggregate(max_version=Max("version"))["max_version"] or 0
            submission = DeliverableSubmission(
                group=group,
                definition=definition,
                version=latest + 1,
                file=deliverable_form.cleaned_data.get("file"),
                external_url=deliverable_form.cleaned_data.get("external_url", ""),
                comments=deliverable_form.cleaned_data.get("comments", ""),
                status=DeliverableSubmission.Status.SUBMITTED,
                submitted_at=timezone.now(),
            )
            try:
                submission.save()
            except ValidationError as error:
                messages.error(request, " ".join(error.messages))
            else:
                tutor = _meeting_tutor_for_group(group)
                if tutor:
                    _create_notification(
                        recipient=tutor,
                        campaign=group.campaign,
                        title="Nouveau document déposé",
                        message=f"Le groupe {group} a déposé « {definition.title} » (version {submission.version}).",
                        priority=Notification.Priority.NORMAL,
                        link=reverse("tutor-group-tracking", kwargs={"group_id": group.pk}),
                    )
                messages.success(request, "Le document a été déposé au tuteur.")
        else:
            messages.error(request, " ".join(str(error) for error in deliverable_form.errors.values()))
    elif action == "propose_student_topic":
        finalized_groups = ProjectGroup.objects.filter(
            members__user=request.user,
            finalized_at__isnull=False,
            campaign__in=campaigns,
        ).select_related("campaign")
        tutors = get_user_model().objects.filter(
            campaignmembership__campaign__in=campaigns,
            campaignmembership__role=CampaignMembership.Role.TUTOR,
        ).distinct()
        form = StudentTopicProposalForm(request.POST, groups=finalized_groups, tutors=tutors)
        if form.is_valid():
            group = form.cleaned_data["group"]
            existing = Topic.objects.filter(
                proposed_by_group=group,
                kind=Topic.Kind.STUDENT_PROPOSAL,
                status__in=[Topic.Status.DRAFT, Topic.Status.TO_CORRECT, Topic.Status.VALIDATED, Topic.Status.ASSIGNED],
            ).exists()
            if existing:
                messages.error(request, "Votre groupe a déjà une proposition de sujet en cours.")
            else:
                topic = Topic(
                    campaign=group.campaign,
                    kind=Topic.Kind.STUDENT_PROPOSAL,
                    title=form.cleaned_data["title"],
                    description=form.cleaned_data["description"],
                    proposed_by_group=group,
                    requested_tutor=form.cleaned_data["requested_tutor"],
                    status=Topic.Status.DRAFT,
                )
                try:
                    topic.full_clean()
                    topic.save()
                except ValidationError as error:
                    messages.error(request, " ".join(error.messages))
                else:
                    record_audit(request.user, "STUDENT_TOPIC_PROPOSED", topic, group=str(group))
                    _notify_users(
                        _campaign_pilot_ids(group.campaign),
                        group.campaign,
                        "Nouvelle proposition de sujet",
                        f"Le groupe {group} a proposé le sujet « {topic.title} ». Une validation est nécessaire.",
                        reverse("pilot-topic-detail", kwargs={"topic_id": topic.pk}),
                        mandatory=True,
                    )
                    messages.success(request, "La proposition de sujet a été transmise au pilote.")
        else:
            messages.error(request, " ".join(str(error) for error in form.errors.values()))
    elif action == "reserve_topic":
        group = _student_group_or_403(request, request.POST.get("group_id"))
        topic = get_object_or_404(
            Topic.objects.select_related("campaign", "tutor"),
            pk=request.POST.get("topic_id"),
            kind=Topic.Kind.TUTOR_CATALOG,
        )
        if topic.status != Topic.Status.AVAILABLE:
            messages.error(request, "Ce sujet n’est plus disponible.")
        elif not _student_campaign_is_open(topic.campaign, "subject_deadline"):
            messages.error(request, "La sélection des sujets est fermée pour cette campagne.")
        elif not topic.tutor_capacity_available:
            messages.error(request, "La capacité du tuteur est atteinte pour cette campagne.")
        else:
            try:
                with transaction.atomic():
                    reservation = topic.reserve(group)
                    selected = reservation.confirm(request.user)
                if selected:
                    messages.success(request, "La sélection unanime a affecté automatiquement le tuteur à votre groupe.")
                else:
                    messages.success(request, "Le sujet est réservé pendant 24 heures. Les autres membres doivent confirmer la sélection.")
            except ValidationError as error:
                messages.error(request, " ".join(error.messages))
    elif action == "confirm_topic":
        group = _student_group_or_403(request, request.POST.get("group_id"))
        reservation = get_object_or_404(
            TopicReservation.objects.select_related("topic", "group"),
            pk=request.POST.get("reservation_id"),
            group=group,
            expires_at__gt=timezone.now(),
        )
        try:
            with transaction.atomic():
                selected = reservation.confirm(request.user)
            if selected:
                messages.success(request, "La sélection unanime a affecté automatiquement le tuteur à votre groupe.")
            else:
                messages.success(request, "Votre confirmation a été enregistrée.")
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
    elif action == "release_topic":
        group = _student_group_or_403(request, request.POST.get("group_id"))
        reservation = get_object_or_404(
            TopicReservation,
            pk=request.POST.get("reservation_id"),
            group=group,
            expires_at__gt=timezone.now(),
        )
        reservation.topic.release_reservation(group)
        messages.success(request, "La réservation a été annulée.")
    else:
        messages.error(request, "Action inconnue.")
    return redirect("student-tracking" if request.POST.get("return_to") == "tracking" else "student-workspace")


@login_required(login_url="/login/")
def student_topic_detail(request, topic_id):
    topic = get_object_or_404(
        Topic.objects.select_related("campaign", "proposed_by_group", "requested_tutor", "tutor"),
        pk=topic_id,
        kind=Topic.Kind.STUDENT_PROPOSAL,
        proposed_by_group__members__user=request.user,
    )
    return render(request, "projects/student_topic_detail.html", {"topic": topic})


@login_required(login_url="/login/")
def student_catalog_topic_detail(request, topic_id):
    topic = get_object_or_404(
        Topic.objects.select_related("campaign", "tutor"),
        pk=topic_id,
        kind=Topic.Kind.TUTOR_CATALOG,
    )
    group = ProjectGroup.objects.filter(
        members__user=request.user,
    ).filter(
        Q(topic_reservations__topic=topic, topic_reservations__expires_at__gt=timezone.now())
        | Q(topic_assignments__topic=topic)
    ).select_related("campaign").distinct().first()
    if group is None:
        raise PermissionDenied("Vous ne pouvez consulter que les sujets sélectionnés par votre groupe.")
    reservation = topic.reservations.filter(
        group=group,
        expires_at__gt=timezone.now(),
    ).first()
    return render(request, "projects/student_catalog_topic_detail.html", {
        "topic": topic,
        "group": group,
        "reservation": reservation,
    })


@login_required(login_url="/login/")
def student_topic_edit(request, topic_id):
    topic = get_object_or_404(
        Topic.objects.select_related("campaign", "proposed_by_group"),
        pk=topic_id,
        kind=Topic.Kind.STUDENT_PROPOSAL,
        proposed_by_group__members__user=request.user,
    )
    if topic.status not in {Topic.Status.DRAFT, Topic.Status.TO_CORRECT}:
        messages.error(request, "Ce sujet est verrouillé après sa validation ou son refus.")
        return redirect("student-topic-detail", topic_id=topic.id)
    tutors = get_user_model().objects.filter(
        campaignmembership__campaign=topic.campaign,
        campaignmembership__role=CampaignMembership.Role.TUTOR,
    ).distinct()
    if request.method == "POST":
        form = StudentTopicEditForm(request.POST, tutors=tutors)
        if form.is_valid():
            topic.title = form.cleaned_data["title"]
            topic.description = form.cleaned_data["description"]
            topic.requested_tutor = form.cleaned_data["requested_tutor"]
            topic.status = Topic.Status.DRAFT
            topic.student_revision_pending = True
            topic.student_revision_at = timezone.now()
            try:
                topic.full_clean()
                topic.save(update_fields=[
                    "title",
                    "description",
                    "requested_tutor",
                    "status",
                    "student_revision_pending",
                    "student_revision_at",
                    "updated_at",
                ])
            except ValidationError as error:
                form.add_error(None, error)
            else:
                record_audit(request.user, "STUDENT_TOPIC_UPDATED", topic, group=str(topic.proposed_by_group))
                messages.success(request, "La proposition de votre groupe a été mise à jour et renvoyée au pilote.")
                return redirect("student-topic-detail", topic_id=topic.id)
    else:
        form = StudentTopicEditForm(
            initial={
                "title": topic.title,
                "description": topic.description,
                "requested_tutor": topic.requested_tutor_id,
            },
            tutors=tutors,
        )
    return render(request, "projects/student_topic_edit.html", {"topic": topic, "form": form})


@login_required(login_url="/login/")
def student_meeting_action(request, meeting_id):
    if request.method != "POST":
        return redirect(redirect_name)
    meeting = get_object_or_404(
        ProjectMeeting,
        pk=meeting_id,
        group__members__user=request.user,
        group__members__confirmed=True,
        group__campaign__memberships__user=request.user,
        group__campaign__memberships__role=CampaignMembership.Role.STUDENT,
    )
    action = request.POST.get("action")
    redirect_name = "student-tracking" if request.POST.get("return_to") == "tracking" else "student-workspace"
    if action == "accept_alternative" and meeting.status == ProjectMeeting.Status.ALTERNATIVE_PROPOSED:
        meeting.status = ProjectMeeting.Status.ACCEPTED
        meeting.save()
        tutor = _meeting_tutor(meeting)
        if tutor:
            _create_notification(recipient=tutor, campaign=meeting.group.campaign, title="Créneau accepté par le groupe", message=f"Le groupe {meeting.group} a accepté le créneau proposé pour la rencontre.", priority=Notification.Priority.NORMAL, link=reverse("tutor-group-tracking", kwargs={"group_id": meeting.group.pk}))
        messages.success(request, "Le créneau proposé par le tuteur a été accepté.")
    elif action == "propose_new":
        try:
            new_start, new_end = _same_day_slot_from_post(request, prefix="student")
        except ValueError as error:
            messages.error(request, str(error))
            return redirect(redirect_name)
        meeting.proposed_start = new_start
        meeting.proposed_end = new_end
        meeting.confirmed_start = None
        meeting.confirmed_end = None
        meeting.status = ProjectMeeting.Status.PROPOSED
        meeting.save()
        tutor = _meeting_tutor(meeting)
        if tutor:
            _create_notification(recipient=tutor, campaign=meeting.group.campaign, title="Nouveau créneau proposé par le groupe", message=f"Le groupe {meeting.group} propose le {new_start:%d/%m/%Y à %H:%M} au {new_end:%H:%M}.", priority=Notification.Priority.HIGH, link=reverse("tutor-group-tracking", kwargs={"group_id": meeting.group.pk}))
        messages.success(request, "Votre nouveau créneau a été proposé au tuteur.")
    else:
        messages.error(request, "Cette action n'est pas disponible pour l'état actuel de la réunion.")
    return redirect(redirect_name)


@login_required(login_url="/login/")
def assistant_workspace(request):
    memberships = CampaignMembership.objects.filter(user=request.user, role=CampaignMembership.Role.ASSISTANT).select_related("campaign")
    if not memberships.exists():
        raise PermissionDenied("Cet espace est réservé aux assistants.")
    scope = _campaign_scope(Campaign.objects.filter(pk__in=memberships.values("campaign_id")), request)
    campaigns, historical_campaigns = scope["visible"], scope["historical"]
    groups = ProjectGroup.objects.filter(campaign__in=campaigns).select_related("campaign").prefetch_related("members__user").order_by("campaign", "identifier")
    historical_groups = ProjectGroup.objects.filter(campaign__in=historical_campaigns).select_related("campaign").prefetch_related("members__user").order_by("campaign", "identifier")
    sessions = DefenseSession.objects.filter(group__campaign__in=campaigns, ends_at__gte=timezone.now()).exclude(status=DefenseSession.Status.COMPLETED).select_related("group", "group__campaign").order_by("starts_at")
    historical_sessions = DefenseSession.objects.filter(group__campaign__in=historical_campaigns).select_related("group", "group__campaign").order_by("-starts_at")
    published_evaluations = list(EvaluationSheet.objects.filter(group__campaign__in=campaigns, published_at__isnull=False).select_related("group", "group__campaign").prefetch_related("group__members__user", "adjustments__student").order_by("-published_at"))
    historical_published_evaluations = EvaluationSheet.objects.filter(group__campaign__in=historical_campaigns, published_at__isnull=False).count()
    signed_evaluations = EvaluationSheet.objects.filter(group__campaign__in=campaigns).filter(Q(documents__kind=EvaluationDocument.Kind.SIGNED) | Q(signatures__isnull=False)).distinct().select_related("group", "group__campaign").prefetch_related(
        Prefetch("documents", queryset=EvaluationDocument.objects.filter(kind=EvaluationDocument.Kind.SIGNED).select_related("uploaded_by"), to_attr="signed_documents"),
        Prefetch("documents", queryset=EvaluationDocument.objects.filter(kind=EvaluationDocument.Kind.GENERATED).select_related("uploaded_by"), to_attr="generated_documents"),
        Prefetch("signatures", queryset=EvaluationSignature.objects.select_related("signer"), to_attr="electronic_signatures"),
    ).order_by("-published_at", "-id")
    for evaluation in published_evaluations:
        adjustments = {item.student_id: item for item in evaluation.adjustments.all()}
        evaluation.individual_results = []
        for membership in evaluation.group.members.all():
            adjustment = adjustments.get(membership.user_id)
            evaluation.individual_results.append({"student": membership.user, "adjustment": adjustment, "grade": adjustment.individual_grade if adjustment else evaluation.collective_grade})
    return render(request, "projects/assistant_workspace.html", {
        "memberships": memberships.filter(campaign__in=campaigns),
        "historical_memberships": memberships.filter(campaign__in=historical_campaigns),
        "campaigns": campaigns,
        "historical_campaigns": historical_campaigns,
        "campaign_filter_options": scope["all"],
        "selected_campaign_id": scope["selected_id"],
        "groups": groups,
        "historical_groups": historical_groups,
        "sessions": sessions,
        "historical_sessions": historical_sessions,
        "published_evaluations": published_evaluations,
        "historical_published_evaluations": historical_published_evaluations,
        "signed_evaluations": signed_evaluations,
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
    })


@login_required(login_url="/login/")
def jury_workspace(request):
    assigned_sessions = DefenseSession.objects.filter(jury_members__user=request.user).select_related("group", "group__campaign").prefetch_related("jury_members__user").order_by("starts_at")
    jury_memberships = CampaignMembership.objects.filter(user=request.user, role=CampaignMembership.Role.JURY_MEMBER)
    campaign_ids = set(jury_memberships.values_list("campaign_id", flat=True))
    campaign_ids.update(assigned_sessions.values_list("group__campaign_id", flat=True))
    if not campaign_ids:
        raise PermissionDenied("Cet espace est réservé aux membres de jury.")
    scope = _campaign_scope(Campaign.objects.filter(pk__in=campaign_ids), request)
    memberships = CampaignMembership.objects.filter(user=request.user, campaign__in=scope["visible"], role__in=[CampaignMembership.Role.JURY_MEMBER, CampaignMembership.Role.TUTOR]).select_related("campaign")
    historical_memberships = CampaignMembership.objects.filter(user=request.user, campaign__in=scope["historical"], role__in=[CampaignMembership.Role.JURY_MEMBER, CampaignMembership.Role.TUTOR]).select_related("campaign")
    sessions = assigned_sessions.filter(group__campaign__in=scope["visible"])
    historical_sessions = assigned_sessions.filter(group__campaign__in=scope["historical"])
    all_evaluations = EvaluationSheet.objects.filter(session__jury_members__user=request.user, group__campaign__in=scope["all"]).select_related("group", "group__campaign").distinct()
    evaluations = all_evaluations.filter(group__campaign__in=scope["visible"])
    evaluation_by_session = {evaluation.session_id: evaluation for evaluation in all_evaluations}
    for session in list(sessions) + list(historical_sessions):
        session.assigned_evaluation = evaluation_by_session.get(session.pk)
        session.is_evaluation_responsible = session.jury_members.filter(user=request.user, is_evaluation_responsible=True).exists()
    return render(request, "projects/jury_workspace.html", {
        "memberships": memberships,
        "historical_memberships": historical_memberships,
        "sessions": sessions,
        "historical_sessions": historical_sessions,
        "campaign_filter_options": scope["all"],
        "selected_campaign_id": scope["selected_id"],
        "evaluations": evaluations,
        "evaluation_by_group": evaluation_by_session,
        "pending_evaluations": evaluations.exclude(status=EvaluationSheet.Status.VALIDATED).count(),
    })


def _notify_jury_signature_required(request, session):
    jury_members = list(session.jury_members.select_related("user"))
    if not jury_members:
        return

    retake_label = " de rattrapage" if session.is_retake else ""
    title = f"Signature requise — fiche d’évaluation{retake_label}"
    message = (
        f"La fiche d’évaluation{retake_label} du groupe {session.group} a été soumise au pilote. "
        "Chaque membre du jury doit maintenant soit enregistrer sa signature numérique dans l’application, "
        "soit signer manuellement la fiche PDF téléchargée puis la déposer."
    )
    link = reverse("jury-evaluation", kwargs={"session_id": session.pk})
    _notify_users(
        [member.user_id for member in jury_members],
        session.group.campaign,
        title,
        message,
        link,
        priority=Notification.Priority.HIGH,
        mandatory=True,
        dedupe_minutes=5,
        send_optional_email=False,
    )

    setting = ApplicationSetting.current()
    subject = f"{title} - {setting.platform_name}"
    absolute_link = request.build_absolute_uri(link)
    body = (
        f"Bonjour,\n\n{message}\n\n"
        f"Ouvrez la fiche et signez-la ici : {absolute_link}\n\n"
        f"{setting.platform_name}"
    )
    for member in jury_members:
        if member.user.email:
            send_mail(subject, body, getattr(setting, "smtp_sender", "") or None, [member.user.email])


@login_required(login_url="/login/")
def jury_evaluation(request, session_id):
    session = get_object_or_404(
        DefenseSession,
        pk=session_id,
        jury_members__user=request.user,
    )
    is_responsible = session.jury_members.filter(
        user=request.user, is_evaluation_responsible=True
    ).exists()
    show_individual_adjustments = not session.is_retake or session.participants.count() > 1
    participant_memberships = list(
        session.participant_memberships()
        if session.is_retake
        else session.group.members.select_related("user")
    )
    retake_participants = [
        membership.membership.user for membership in participant_memberships
    ] if session.is_retake else []
    evaluation = EvaluationSheet.objects.filter(session=session).first()
    if evaluation is None and session.kind == DefenseSession.Kind.NORMAL:
        # Réutilise aussi une ancienne fiche du groupe qui n’était pas encore
        # rattachée à une soutenance, au lieu de créer une fiche vide.
        evaluation = EvaluationSheet.objects.filter(
            group=session.group,
        ).filter(
            Q(session__isnull=True) | Q(session__kind=DefenseSession.Kind.NORMAL)
        ).order_by("-pk").first()
    def build_adjustment_rows(current_evaluation):
        existing = {}
        if current_evaluation is not None and current_evaluation.pk:
            existing = {a.student_id: a for a in current_evaluation.adjustments.select_related("student")}
        rows = []
        seen = set()
        for membership in participant_memberships:
            user = membership.membership.user if session.is_retake else membership.user
            rows.append({"student": user, "adjustment": existing.get(user.pk)})
            seen.add(user.pk)
        for adjustment in existing.values():
            if adjustment.student_id not in seen:
                rows.append({"student": adjustment.student, "adjustment": adjustment})
        return rows

    document_context = _jury_evaluation_document_context(evaluation, request.user)
    if evaluation and evaluation.status == EvaluationSheet.Status.VALIDATED:
        return render(request, "projects/jury_evaluation_readonly.html", {
            "session": session, "evaluation": evaluation,
            "adjustment_rows": build_adjustment_rows(evaluation),
            "show_individual_adjustments": show_individual_adjustments,
            "retake_participants": retake_participants,
            **document_context,
        })
    if not is_responsible:
        return render(request, "projects/jury_evaluation_readonly.html", {
            "session": session, "evaluation": evaluation,
            "adjustment_rows": build_adjustment_rows(evaluation),
            "show_individual_adjustments": show_individual_adjustments,
            "retake_participants": retake_participants,
            **document_context,
        })
    if evaluation is None:
        evaluation = EvaluationSheet(group=session.group, session=session)
    if request.method == "POST":
        action = request.POST.get("action", "draft")
        if action == "sign_evaluation":
            if not evaluation or not evaluation.pk:
                messages.error(request, "La fiche doit être créée avant sa signature.")
            elif not EvaluationDocument.objects.filter(
                evaluation=evaluation, kind=EvaluationDocument.Kind.GENERATED
            ).exists():
                messages.error(request, "Générez d’abord la fiche PDF avant de la signer.")
            else:
                EvaluationSignature.objects.get_or_create(
                    evaluation=evaluation,
                    signer=request.user,
                    defaults={"ip_address": request.META.get("REMOTE_ADDR")},
                )
                record_audit(
                    request.user,
                    "EVALUATION_SIGNED",
                    evaluation,
                    campaign=evaluation.group.campaign,
                )
                messages.success(request, "Votre signature électronique a été enregistrée.")
            return redirect("jury-evaluation", session_id=session.pk)
        if action == "save_adjustment":
            if not show_individual_adjustments:
                messages.error(
                    request,
                    "Aucun ajustement individuel n’est nécessaire pour un rattrapage concernant un seul étudiant.",
                )
                return redirect("jury-evaluation", session_id=session.pk)
            if not evaluation.pk:
                evaluation.group = session.group
                evaluation.session = session
                evaluation.status = EvaluationSheet.Status.DRAFT
                evaluation.save()

            # Le formulaire d’ajustement est séparé du formulaire de notation.
            # Le navigateur lui transmet désormais les notes visibles au moment
            # du clic afin de ne jamais perdre une saisie non encore brouillonnée.
            grade_fields = ("oral_a", "oral_b", "report_a", "report_b", "technical_a", "technical_b")
            if all(field in request.POST for field in grade_fields):
                grade_data = {field: request.POST.get(field, "") for field in grade_fields}
                grade_data["conformity_confirmed"] = "on" if evaluation.conformity_confirmed else ""
                grade_data["comments"] = evaluation.comments
                grade_form = JuryEvaluationForm(grade_data, instance=evaluation)
                if not grade_form.is_valid():
                    messages.error(request, "Les notes saisies ne sont pas valides.")
                    return redirect("jury-evaluation", session_id=session.pk)
                saved_evaluation = grade_form.save(commit=False)
                saved_evaluation.group = session.group
                saved_evaluation.session = session
                saved_evaluation.status = evaluation.status
                saved_evaluation.save()

            student = get_object_or_404(get_user_model(), pk=request.POST.get("student_id"), groupmembership__group=session.group)
            adjustment = EvaluationAdjustment.objects.filter(evaluation=evaluation, student=student).first()
            if adjustment is None:
                adjustment = EvaluationAdjustment(evaluation=evaluation, student=student)
            adjustment_form = JuryEvaluationAdjustmentForm(request.POST, instance=adjustment)
            if adjustment_form.is_valid():
                saved = adjustment_form.save(commit=False)
                saved.evaluation = evaluation
                saved.student = student
                if saved.adjustment == 0 and not saved.justification.strip():
                    if saved.pk:
                        saved.delete()
                    messages.success(request, "L'ajustement individuel a été annulé.")
                else:
                    saved.save()
                    messages.success(request, "L'ajustement individuel a été enregistré.")
            else:
                messages.error(request, "Vérifiez la valeur et la justification de l'ajustement.")
            return redirect("jury-evaluation", session_id=session.pk)
        was_submitted = bool(evaluation.pk and evaluation.status == EvaluationSheet.Status.SUBMITTED)
        evaluation.status = (
            EvaluationSheet.Status.SUBMITTED
            if action == "submit"
            else EvaluationSheet.Status.DRAFT
        )
        form = JuryEvaluationForm(request.POST, instance=evaluation)
        if form.is_valid():
            saved = form.save(commit=False)
            saved.group = session.group
            saved.session = session
            saved.status = evaluation.status
            saved.save()
            if action == "submit" and not was_submitted:
                retake_label = " de rattrapage" if session.is_retake else ""
                title = f"Fiche d’évaluation{retake_label} soumise"
                message = f"La fiche d’évaluation{retake_label} du groupe {session.group} a été soumise par le jury et doit être validée."
                link = reverse("pilot-evaluation-detail", kwargs={"evaluation_id": saved.pk})
                pilot_ids = set(CampaignMembership.objects.filter(
                    campaign=session.group.campaign,
                    role=CampaignMembership.Role.PILOT,
                ).values_list("user_id", flat=True))
                existing_recipient_ids = set(Notification.objects.filter(
                    recipient_id__in=pilot_ids,
                    campaign=session.group.campaign,
                    title=title,
                    link=link,
                    created_at__gte=timezone.now() - timedelta(minutes=5),
                ).values_list("recipient_id", flat=True))
                notifications = [
                    Notification(
                        recipient_id=user_id,
                        campaign=session.group.campaign,
                        title=title,
                        message=message,
                        priority=Notification.Priority.HIGH,
                        mandatory=True,
                        link=link,
                    ) for user_id in pilot_ids - existing_recipient_ids
                ]
                Notification.objects.bulk_create(notifications)
                _send_optional_notification_emails(notifications)
                _notify_jury_signature_required(request, session)
            messages.success(
                request,
                "La fiche a été soumise au pilote."
                if action == "submit"
                else "Le brouillon de la fiche a été enregistré.",
            )
            return redirect("jury-workspace")
    else:
        form = JuryEvaluationForm(instance=evaluation)
    return render(request, "projects/jury_evaluation_form.html", {
        "form": form,
        "session": session,
        "evaluation": evaluation,
        "adjustment_rows": build_adjustment_rows(evaluation),
        "show_individual_adjustments": show_individual_adjustments,
        "retake_participants": retake_participants,
        **document_context,
    })


def _jury_evaluation_document_context(evaluation, user):
    if not evaluation or not evaluation.pk:
        return {
            "generated_document": None,
            "signed_documents": [],
            "evaluation_signatures": [],
            "current_signature": None,
        }
    return {
        "generated_document": EvaluationDocument.objects.filter(
            evaluation=evaluation,
            kind=EvaluationDocument.Kind.GENERATED,
        ).select_related("uploaded_by").first(),
        "signed_documents": EvaluationDocument.objects.filter(
            evaluation=evaluation,
            kind=EvaluationDocument.Kind.SIGNED,
        ).select_related("uploaded_by"),
        "evaluation_signatures": evaluation.signatures.select_related("signer"),
        "current_signature": evaluation.signatures.filter(signer=user).first(),
    }


def _can_access_evaluation_documents(user, evaluation):
    campaign = evaluation.group.campaign
    if user.is_superuser or PlatformMembership.objects.filter(
        user=user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True
    ).exists():
        return True
    if CampaignMembership.objects.filter(
        user=user,
        campaign=campaign,
        role__in=[
            CampaignMembership.Role.PILOT,
            CampaignMembership.Role.ASSISTANT,
        ],
    ).exists():
        return True
    return DefenseJuryMember.objects.filter(
        session__group=evaluation.group,
        user=user,
    ).exists()


def _evaluation_pdf_value(value):
    return f"{value:.2f}" if value is not None else "-"


def _evaluation_pdf_paragraph(text, style):
    safe = xml_escape(str(text or "")).replace("\n", "<br/>")
    return Paragraph(safe, style)


def _organization_label(setting):
    if setting.organization_abbreviation:
        return f"{setting.organization_name} - {setting.organization_abbreviation}"
    return setting.organization_name


def _draw_organization_mark(canvas, setting, page_width, page_height, right_margin, size=20):
    if not setting.organization_mark:
        return
    try:
        canvas.drawImage(
            ImageReader(setting.organization_mark.path),
            page_width - right_margin - size,
            page_height - size - 8,
            width=size,
            height=size,
            preserveAspectRatio=True,
            anchor="c",
            mask="auto",
        )
    except Exception:
        # A missing or unreadable optional sigle must not prevent PDF generation.
        return



def _build_evaluation_pdf(evaluation, session):
    campaign = evaluation.group.campaign
    organization_setting = ApplicationSetting.current()
    organization_name = organization_setting.organization_name
    organization_label = _organization_label(organization_setting)
    members = list(evaluation.group.members.select_related("user").order_by("user__last_name", "user__first_name"))
    jury_members = list(session.jury_members.select_related("user").order_by("role", "user__last_name", "user__first_name"))
    assignment = session.group.topic_assignments.select_related("topic__tutor").first()
    evaluation_title = "Fiche d'évaluation — Rattrapage" if session.is_retake else "Fiche d'évaluation finale"
    topic = assignment.topic if assignment else None
    signatures = {
        signature.signer_id: signature
        for signature in evaluation.signatures.select_related("signer")
    }

    buffer = BytesIO()
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="EvaluationTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=19,
        leading=23,
        textColor=colors.HexColor("#102a43"),
        alignment=1,
        spaceAfter=5,
    ))
    styles.add(ParagraphStyle(
        name="EvaluationSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#526074"),
        alignment=1,
        spaceAfter=16,
    ))
    styles.add(ParagraphStyle(
        name="EvaluationSection",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=16,
        textColor=colors.HexColor("#245ed5"),
        spaceBefore=10,
        spaceAfter=7,
    ))
    styles.add(ParagraphStyle(
        name="EvaluationBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=8.3,
        leading=10.4,
        textColor=colors.HexColor("#243b53"),
    ))
    styles.add(ParagraphStyle(
        name="EvaluationSmall",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=7.5,
        leading=9.2,
        textColor=colors.HexColor("#526074"),
    ))
    styles.add(ParagraphStyle(
        name="EvaluationHeaderCell",
        parent=styles["BodyText"],
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=9.5,
        textColor=colors.white,
    ))
    styles.add(ParagraphStyle(
        name="EvaluationCell",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=7.6,
        leading=9.2,
        textColor=colors.HexColor("#243b53"),
    ))
    styles.add(ParagraphStyle(
        name="EvaluationCellBold",
        parent=styles["BodyText"],
        fontName="Helvetica-Bold",
        fontSize=7.6,
        leading=9.2,
        textColor=colors.HexColor("#102a43"),
    ))

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=34,
        leftMargin=34,
        topMargin=36,
        bottomMargin=38,
        title=f"{evaluation_title} - {evaluation.group}",
        author=organization_name,
    )
    story = [
        _evaluation_pdf_paragraph(organization_label, styles["EvaluationSubtitle"]),
        _evaluation_pdf_paragraph(
            evaluation_title,
            styles["EvaluationTitle"],
        ),
        _evaluation_pdf_paragraph(
            f"{campaign.get_programme_display()} - {campaign.promotion} - {campaign.academic_year}",
            styles["EvaluationSubtitle"],
        ),
    ]

    info_rows = [
        [
            _evaluation_pdf_paragraph("Campagne", styles["EvaluationCellBold"]),
            _evaluation_pdf_paragraph(f"{campaign.name} - {campaign.academic_year}", styles["EvaluationCell"]),
            _evaluation_pdf_paragraph("Groupe", styles["EvaluationCellBold"]),
            _evaluation_pdf_paragraph(str(evaluation.group), styles["EvaluationCell"]),
        ],
        [
            _evaluation_pdf_paragraph("Sujet", styles["EvaluationCellBold"]),
            _evaluation_pdf_paragraph(topic.title if topic else "Aucun sujet attribué", styles["EvaluationCell"]),
            _evaluation_pdf_paragraph("Tuteur", styles["EvaluationCellBold"]),
            _evaluation_pdf_paragraph(
                topic.tutor.get_full_name() or topic.tutor.username if topic and topic.tutor else "Non désigné",
                styles["EvaluationCell"],
            ),
        ],
        [
            _evaluation_pdf_paragraph("Soutenance", styles["EvaluationCellBold"]),
            _evaluation_pdf_paragraph(
                f"{session.get_kind_display()} · {timezone.localtime(session.starts_at):%d/%m/%Y à %H:%M} - {timezone.localtime(session.ends_at):%H:%M}",
                styles["EvaluationCell"],
            ),
            _evaluation_pdf_paragraph("Modalité", styles["EvaluationCellBold"]),
            _evaluation_pdf_paragraph(
                f"{session.get_mode_display()} - {session.room or session.meeting_url or 'Sans précision'}",
                styles["EvaluationCell"],
            ),
        ],
    ]
    info_rows.append([
        _evaluation_pdf_paragraph("Étudiants", styles["EvaluationCellBold"]),
        _evaluation_pdf_paragraph(
            "\n".join(
                xml_escape(member.user.get_full_name() or member.user.username)
                for member in members
            ) or "Aucun étudiant",
            styles["EvaluationCell"],
        ),
        _evaluation_pdf_paragraph("Statut", styles["EvaluationCellBold"]),
        _evaluation_pdf_paragraph(evaluation.get_status_display(), styles["EvaluationCell"]),
    ])
    info_table = Table(info_rows, colWidths=[67, 205, 67, 205], repeatRows=0)
    info_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#edf3ff")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#edf3ff")),
        ("BOX", (0, 0), (-1, -1), .6, colors.HexColor("#b9cdf5")),
        ("INNERGRID", (0, 0), (-1, -1), .35, colors.HexColor("#dbe5f1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.extend([info_table, Spacer(1, 12)])

    is_msc = str(campaign.programme).upper() == Campaign.Programme.MSC
    technical_b_label = "Qualité de la réalisation technique" if is_msc else "Gestion de projet et réalisation technique"
    technical_b_criteria = (
        "Niveau technique du projet; méthode de travail et qualité de l'analyse; gestion de projet et répartition des rôles; intérêt des solutions; aboutissement concret; esprit critique; autonomie, initiative et curiosité."
        if is_msc
        else
        "Planning et répartition des rôles; méthodologie de gestion de projet; niveau technique; qualité de l'analyse; intérêt des solutions; aboutissement concret; esprit critique; autonomie, initiative et curiosité."
    )
    sections = [
        (
            "1. Évaluation de la présentation orale",
            [
                ("A. Forme", "Clarté de la présentation et communication; clarté des supports utilisés.", evaluation.oral_a),
                ("B. Fond", "Problématique; analyse et argumentation; résultats obtenus; démonstration; perspectives du projet.", evaluation.oral_b),
            ],
            evaluation.oral_a,
            evaluation.oral_b,
            campaign.oral_a_weight,
            campaign.oral_b_weight,
            "Note finale de la soutenance orale",
        ),
        (
            "2. Évaluation du rapport",
            [
                ("A. Forme", "Structure, plan, table des matières, annexes et résumé; qualité de l'expression; mise en page, schémas et légendes.", evaluation.report_a),
                ("B. Fond", "Objectifs et intérêts du projet; cahier des charges; analyse et réalisations; bilan et perspectives.", evaluation.report_b),
            ],
            evaluation.report_a,
            evaluation.report_b,
            campaign.report_a_weight,
            campaign.report_b_weight,
            "Note finale du rapport",
        ),
        (
            "3. Réalisation technique",
            [
                ("A. Suivi pédagogique", "Note issue du suivi pédagogique et de la fiche du tuteur.", evaluation.technical_a),
                (f"B. {technical_b_label}", technical_b_criteria, evaluation.technical_b),
            ],
            evaluation.technical_a,
            evaluation.technical_b,
            campaign.technique_a_weight,
            campaign.technique_b_weight,
            "Note finale de la réalisation technique",
        ),
    ]

    def weighted_average(first, second, first_weight, second_weight):
        if first is None or second is None:
            return None
        return (
            first * Decimal(str(first_weight)) + second * Decimal(str(second_weight))
        ) / Decimal(str(first_weight + second_weight))

    for title, rows, first, second, first_weight, second_weight, final_label in sections:
        story.append(_evaluation_pdf_paragraph(title, styles["EvaluationSection"]))
        table_rows = [[
            _evaluation_pdf_paragraph("Partie", styles["EvaluationHeaderCell"]),
            _evaluation_pdf_paragraph("Points à examiner", styles["EvaluationHeaderCell"]),
            _evaluation_pdf_paragraph("Note sur 20", styles["EvaluationHeaderCell"]),
        ]]
        for label, criteria, score in rows:
            table_rows.append([
                _evaluation_pdf_paragraph(label, styles["EvaluationCellBold"]),
                _evaluation_pdf_paragraph(criteria, styles["EvaluationCell"]),
                _evaluation_pdf_paragraph(_evaluation_pdf_value(score), styles["EvaluationCell"]),
            ])
        section_grade = weighted_average(first, second, first_weight, second_weight)
        table_rows.append([
            _evaluation_pdf_paragraph(final_label, styles["EvaluationCellBold"]),
            _evaluation_pdf_paragraph(
                f"Calcul pondéré : ({first_weight} x A + {second_weight} x B) / {first_weight + second_weight}",
                styles["EvaluationSmall"],
            ),
            _evaluation_pdf_paragraph(_evaluation_pdf_value(section_grade), styles["EvaluationCellBold"]),
        ])
        table = Table(table_rows, colWidths=[125, 350, 69], repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#245ed5")),
            ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#edf3ff")),
            ("BOX", (0, 0), (-1, -1), .6, colors.HexColor("#b9cdf5")),
            ("INNERGRID", (0, 0), (-1, -1), .35, colors.HexColor("#dbe5f1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.extend([table, Spacer(1, 9)])

    story.append(_evaluation_pdf_paragraph("Synthèse et pondérations", styles["EvaluationSection"]))
    final_formula = (
        f"Note finale = (Note orale x {campaign.final_oral_weight} + "
        f"Note rapport x {campaign.final_report_weight} + "
        f"Note technique x {campaign.final_technical_weight}) / "
        f"{campaign.final_oral_weight + campaign.final_report_weight + campaign.final_technical_weight}"
    )
    summary_rows = [
        [_evaluation_pdf_paragraph("Note finale collective", styles["EvaluationCellBold"]), _evaluation_pdf_paragraph(f"{_evaluation_pdf_value(evaluation.collective_grade)} / 20", styles["EvaluationCellBold"])],
        [_evaluation_pdf_paragraph("Formule", styles["EvaluationCellBold"]), _evaluation_pdf_paragraph(final_formula, styles["EvaluationCell"])],
        [_evaluation_pdf_paragraph("Conformité confirmée", styles["EvaluationCellBold"]), _evaluation_pdf_paragraph("Oui" if evaluation.conformity_confirmed else "Non", styles["EvaluationCell"])],
    ]
    summary_table = Table(summary_rows, colWidths=[180, 364])
    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#edf3ff")),
        ("BOX", (0, 0), (-1, -1), .6, colors.HexColor("#b9cdf5")),
        ("INNERGRID", (0, 0), (-1, -1), .35, colors.HexColor("#dbe5f1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.extend([summary_table, Spacer(1, 9)])

    adjustments = list(evaluation.adjustments.select_related("student"))
    story.append(_evaluation_pdf_paragraph("Notes individuelles", styles["EvaluationSection"]))
    individual_rows = [[
        _evaluation_pdf_paragraph("Étudiant", styles["EvaluationHeaderCell"]),
        _evaluation_pdf_paragraph("Note sans ajustement", styles["EvaluationHeaderCell"]),
        _evaluation_pdf_paragraph("Ajustement", styles["EvaluationHeaderCell"]),
        _evaluation_pdf_paragraph("Note finale", styles["EvaluationHeaderCell"]),
    ]]
    adjustment_by_student = {item.student_id: item for item in adjustments}
    for member in members:
        adjustment = adjustment_by_student.get(member.user_id)
        individual_rows.append([
            _evaluation_pdf_paragraph(member.user.get_full_name() or member.user.username, styles["EvaluationCell"]),
            _evaluation_pdf_paragraph(_evaluation_pdf_value(evaluation.collective_grade), styles["EvaluationCell"]),
            _evaluation_pdf_paragraph(_evaluation_pdf_value(adjustment.adjustment) if adjustment else "0.00", styles["EvaluationCell"]),
            _evaluation_pdf_paragraph(
                _evaluation_pdf_value(adjustment.individual_grade if adjustment else evaluation.collective_grade),
                styles["EvaluationCell"],
            ),
        ])
    individual_table = Table(individual_rows, colWidths=[235, 105, 85, 119], repeatRows=1)
    individual_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#245ed5")),
        ("BOX", (0, 0), (-1, -1), .6, colors.HexColor("#b9cdf5")),
        ("INNERGRID", (0, 0), (-1, -1), .35, colors.HexColor("#dbe5f1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.extend([individual_table, Spacer(1, 10)])

    if evaluation.comments:
        story.append(_evaluation_pdf_paragraph("Commentaires du jury", styles["EvaluationSection"]))
        story.append(_evaluation_pdf_paragraph(evaluation.comments, styles["EvaluationBody"]))
        story.append(Spacer(1, 8))

    story.append(_evaluation_pdf_paragraph("Signatures des membres du jury", styles["EvaluationSection"]))
    jury_rows = [[
        _evaluation_pdf_paragraph("Membre / rôle", styles["EvaluationHeaderCell"]),
        _evaluation_pdf_paragraph("Signature", styles["EvaluationHeaderCell"]),
    ]]
    for member in jury_members:
        signature = signatures.get(member.user_id)
        role = member.get_role_display()
        if member.is_evaluation_responsible:
            role += " - responsable de l'évaluation"
        signature_text = (
            f"Signature électronique enregistrée le {timezone.localtime(signature.signed_at):%d/%m/%Y à %H:%M}"
            if signature else
            "Signature manuscrite ou électronique"
        )
        jury_rows.append([
            _evaluation_pdf_paragraph(f"{member.user.get_full_name() or member.user.username}\n{role}", styles["EvaluationCell"]),
            _evaluation_pdf_paragraph(signature_text + "\n\n", styles["EvaluationCell"]),
        ])
    if not jury_members:
        jury_rows.append([
            _evaluation_pdf_paragraph("Aucun membre du jury désigné", styles["EvaluationCell"]),
            _evaluation_pdf_paragraph("", styles["EvaluationCell"]),
        ])
    jury_table = Table(jury_rows, colWidths=[270, 274], repeatRows=1)
    jury_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#245ed5")),
        ("BOX", (0, 0), (-1, -1), .6, colors.HexColor("#b9cdf5")),
        ("INNERGRID", (0, 0), (-1, -1), .35, colors.HexColor("#dbe5f1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
    ]))
    story.extend([jury_table, Spacer(1, 10)])
    story.append(_evaluation_pdf_paragraph(
        f"Document généré le {timezone.localtime(timezone.now()):%d/%m/%Y à %H:%M}. "
        "La fiche reprend les pondérations et les données enregistrées dans la campagne.",
        styles["EvaluationSmall"],
    ))

    def draw_footer(canvas, document):
        canvas.saveState()
        _draw_organization_mark(canvas, organization_setting, A4[0], A4[1], document.rightMargin, size=20)
        canvas.setStrokeColor(colors.HexColor("#dbe5f1"))
        canvas.line(document.leftMargin, 27, A4[0] - document.rightMargin, 27)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#627d98"))
        canvas.drawString(document.leftMargin, 16, f"{organization_label} - {evaluation_title}")
        canvas.drawRightString(A4[0] - document.rightMargin, 16, f"Page {canvas.getPageNumber()}")
        canvas.restoreState()

    doc.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    return buffer.getvalue()


def _create_generated_evaluation_document(evaluation, session, uploaded_by):
    content = _build_evaluation_pdf(evaluation, session)
    next_version = (
        EvaluationDocument.objects.filter(
            evaluation=evaluation, kind=EvaluationDocument.Kind.GENERATED
        ).aggregate(max_version=Max("version"))["max_version"] or 0
    ) + 1
    return EvaluationDocument.objects.create(
        evaluation=evaluation,
        kind=EvaluationDocument.Kind.GENERATED,
        version=next_version,
        uploaded_by=uploaded_by,
        file=ContentFile(
            content,
            name=(
                f"fiche-evaluation-{evaluation.group.identifier or evaluation.group.pk}"
                f"{'-rattrapage' if session.is_retake else ''}-v{next_version}.pdf"
            ),
        ),
    )


@login_required(login_url="/login/")
def jury_evaluation_pdf(request, session_id):
    session = get_object_or_404(DefenseSession, pk=session_id, jury_members__user=request.user)
    evaluation = get_object_or_404(EvaluationSheet, session=session)
    document = _create_generated_evaluation_document(evaluation, session, request.user)
    record_audit(request.user, "EVALUATION_PDF_GENERATED", evaluation, campaign=evaluation.group.campaign)
    response = FileResponse(
        document.file.open("rb"),
        as_attachment=True,
        filename=document.file.name.rsplit("/", 1)[-1],
        content_type="application/pdf",
    )
    return response


@login_required(login_url="/login/")
def jury_evaluation_upload_signed(request, session_id):
    session = get_object_or_404(DefenseSession, pk=session_id, jury_members__user=request.user)
    evaluation = get_object_or_404(EvaluationSheet, session=session)
    if request.method != "POST":
        return redirect("jury-evaluation", session_id=session.pk)
    uploaded_file = request.FILES.get("signed_file")
    if not uploaded_file or not uploaded_file.name.lower().endswith(".pdf"):
        messages.error(request, "Déposez un fichier PDF signé.")
        return redirect("jury-evaluation", session_id=session.pk)
    next_version = (
        EvaluationDocument.objects.filter(
            evaluation=evaluation, kind=EvaluationDocument.Kind.SIGNED
        ).aggregate(max_version=Max("version"))["max_version"] or 0
    ) + 1
    document = EvaluationDocument.objects.create(
        evaluation=evaluation,
        kind=EvaluationDocument.Kind.SIGNED,
        version=next_version,
        uploaded_by=request.user,
        file=uploaded_file,
        note=request.POST.get("note", "").strip(),
    )
    record_audit(request.user, "EVALUATION_SIGNED_PDF_UPLOADED", evaluation, campaign=evaluation.group.campaign)
    pilot_ids = set(CampaignMembership.objects.filter(
        campaign=evaluation.group.campaign,
        role=CampaignMembership.Role.PILOT,
    ).values_list("user_id", flat=True))
    assistant_ids = set(CampaignMembership.objects.filter(
        campaign=evaluation.group.campaign,
        role=CampaignMembership.Role.ASSISTANT,
    ).values_list("user_id", flat=True))
    retake_label = " de rattrapage" if evaluation.session and evaluation.session.is_retake else ""
    title = f"Fiche d'évaluation{retake_label} signée déposée"
    message = f"Une fiche d'évaluation{retake_label} signée du groupe {evaluation.group} a été déposée."
    notifications = [
        Notification(
            recipient_id=user_id,
            campaign=evaluation.group.campaign,
            title=title,
            message=message,
            priority=Notification.Priority.HIGH,
            link=reverse("pilot-evaluation-detail", kwargs={"evaluation_id": evaluation.pk})
            if user_id in pilot_ids else reverse("assistant-workspace"),
        )
        for user_id in pilot_ids | assistant_ids
    ]
    if notifications:
        Notification.objects.bulk_create(notifications)
        _send_optional_notification_emails(notifications)
    messages.success(request, f"La fiche signée a été déposée (version {document.version}).")
    return redirect("jury-evaluation", session_id=session.pk)


@login_required(login_url="/login/")
def jury_evaluation_sign(request, session_id):
    session = get_object_or_404(DefenseSession, pk=session_id, jury_members__user=request.user)
    evaluation = get_object_or_404(EvaluationSheet, session=session)
    if request.method == "POST":
        if not EvaluationDocument.objects.filter(
            evaluation=evaluation, kind=EvaluationDocument.Kind.GENERATED
        ).exists():
            messages.error(request, "Générez d’abord la fiche PDF avant de la signer.")
        else:
            signature, created = EvaluationSignature.objects.get_or_create(
                evaluation=evaluation,
                signer=request.user,
                defaults={"ip_address": request.META.get("REMOTE_ADDR")},
            )
            if created:
                generated_document = _create_generated_evaluation_document(evaluation, session, request.user)
                record_audit(request.user, "EVALUATION_SIGNED", evaluation, campaign=evaluation.group.campaign)
                record_audit(
                    request.user,
                    "EVALUATION_PDF_REGENERATED_AFTER_SIGNATURE",
                    evaluation,
                    campaign=evaluation.group.campaign,
                    document_id=generated_document.pk,
                )
                messages.success(
                    request,
                    "Votre signature électronique a été enregistrée et le PDF a été régénéré avec les signatures actuelles.",
                )
            else:
                messages.info(request, "Votre signature électronique était déjà enregistrée.")
    return redirect("jury-evaluation", session_id=session.pk)


@login_required(login_url="/login/")
def evaluation_document_download(request, document_id):
    document = get_object_or_404(
        EvaluationDocument.objects.select_related("evaluation__group__campaign"),
        pk=document_id,
    )
    if not _can_access_evaluation_documents(request.user, document.evaluation):
        raise PermissionDenied("Vous n'êtes pas autorisé à télécharger cette fiche.")
    filename = document.file.name.rsplit("/", 1)[-1]
    return FileResponse(
        document.file.open("rb"),
        as_attachment=True,
        filename=filename,
        content_type="application/pdf",
    )


def _pilot_campaign_queryset(user):
    if user.is_superuser or PlatformMembership.objects.filter(
        user=user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True
    ).exists():
        return Campaign.objects.all()
    return Campaign.objects.filter(
        memberships__user=user,
        memberships__role=CampaignMembership.Role.PILOT,
    ).distinct()


def _document_campaigns_for_user(user):
    return Campaign.objects.filter(
        memberships__user=user,
        memberships__role__in=[
            CampaignMembership.Role.STUDENT,
            CampaignMembership.Role.TUTOR,
            CampaignMembership.Role.JURY_MEMBER,
            CampaignMembership.Role.ASSISTANT,
            CampaignMembership.Role.PILOT,
        ],
    ).distinct()


def _visible_pedagogical_documents(user, campaigns):
    roles = set(CampaignMembership.objects.filter(
        user=user,
        campaign__in=campaigns,
    ).values_list("role", flat=True))
    documents = PedagogicalDocument.objects.filter(active=True).filter(
        Q(campaigns__isnull=True) | Q(campaigns__in=campaigns)
    ).distinct()
    return [
        document for document in documents
        if not document.audience_roles or roles.intersection(document.audience_roles)
    ]


@login_required(login_url="/login/")
def documents_library(request):
    campaigns = _document_campaigns_for_user(request.user)
    if not campaigns.exists():
        raise PermissionDenied("La bibliothèque documentaire est réservée aux étudiants, tuteurs et membres du jury inscrits.")
    documents = _visible_pedagogical_documents(request.user, campaigns)
    read_ids = set(DocumentReadConfirmation.objects.filter(
        user=request.user, document_id__in=[document.id for document in documents]
    ).values_list("document_id", flat=True))
    for document in documents:
        document.is_read_by_user = document.id in read_ids
    return render(request, "projects/documents_library.html", {
        "documents": documents,
        "campaigns": campaigns,
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
    })


@login_required(login_url="/login/")
def pedagogical_document_download(request, document_id):
    campaigns = _document_campaigns_for_user(request.user)
    if not campaigns.exists():
        raise PermissionDenied("Vous n’êtes pas autorisé à télécharger ces documents.")
    document = next(
        (item for item in _visible_pedagogical_documents(request.user, campaigns) if item.pk == document_id),
        None,
    )
    if document is None:
        raise Http404("Ce document n’est pas disponible pour votre rôle ou votre campagne.")
    DocumentReadConfirmation.objects.get_or_create(document=document, user=request.user)
    filename = document.file.name.rsplit("/", 1)[-1]
    return FileResponse(document.file.open("rb"), as_attachment=True, filename=filename)


@login_required(login_url="/login/")
def pilot_document_read_confirmations(request):
    is_platform_admin = request.user.is_superuser or PlatformMembership.objects.filter(
        user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True
    ).exists()
    campaigns = _pilot_campaign_queryset(request.user)
    if not is_platform_admin and not campaigns.exists():
        raise PermissionDenied("Cet espace est réservé au pilotage.")

    selected_campaign = None
    campaign_id = request.GET.get("campaign")
    if campaign_id:
        selected_campaign = get_object_or_404(campaigns, pk=campaign_id)

    document_scope = Q(campaigns__isnull=True)
    if selected_campaign:
        document_scope |= Q(campaigns=selected_campaign)
    else:
        document_scope |= Q(campaigns__in=campaigns)

    confirmations_qs = DocumentReadConfirmation.objects.select_related("user").order_by("-read_at")
    documents = list(
        PedagogicalDocument.objects.filter(document_scope)
        .distinct()
        .prefetch_related("campaigns", Prefetch("read_confirmations", queryset=confirmations_qs))
    )
    confirmation_count = 0
    documents_without_confirmation = 0
    for document in documents:
        document.confirmations = list(document.read_confirmations.all())
        document.confirmation_count = len(document.confirmations)
        confirmation_count += document.confirmation_count
        if not document.confirmations:
            documents_without_confirmation += 1

    return render(request, "projects/pilot_document_read_confirmations.html", {
        "campaigns": campaigns,
        "selected_campaign": selected_campaign,
        "documents": documents,
        "document_count": len(documents),
        "confirmation_count": confirmation_count,
        "documents_without_confirmation": documents_without_confirmation,
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
    })


@login_required(login_url="/login/")
def pilot_documents(request):
    allowed = request.user.is_superuser or PlatformMembership.objects.filter(
        user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True
    ).exists() or CampaignMembership.objects.filter(
        user=request.user, role=CampaignMembership.Role.PILOT
    ).exists()
    if not allowed:
        raise PermissionDenied("Cet espace est réservé au pilotage.")
    campaigns = _pilot_campaign_queryset(request.user)
    visible_documents = PedagogicalDocument.objects.filter(
        Q(campaigns__isnull=True) | Q(campaigns__in=campaigns)
    ).distinct()
    document_form = PilotPedagogicalDocumentForm(campaigns=campaigns)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "upload":
            document_form = PilotPedagogicalDocumentForm(
                request.POST, request.FILES, campaigns=campaigns
            )
            if document_form.is_valid():
                document_form.save()
                messages.success(request, "Le document a été ajouté à la bibliothèque.")
                return redirect("pilot-documents")
        elif action == "toggle":
            document = get_object_or_404(visible_documents, pk=request.POST.get("document_id"))
            document.active = not document.active
            document.save()
            messages.success(request, "La disponibilité du document a été mise à jour.")
            return redirect("pilot-documents")
    return render(request, "projects/pilot_documents.html", {
        "document_form": document_form,
        "documents": visible_documents.prefetch_related("campaigns"),
        "campaigns": campaigns,
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
    })


def _campaign_has_operations(campaign):
    return any((
        campaign.groups.exists(),
        campaign.topics.exists(),
        campaign.meeting_definitions.exists(),
        campaign.deliverable_definitions.exists(),
        DefenseSession.objects.filter(group__campaign=campaign).exists(),
        EvaluationSheet.objects.filter(group__campaign=campaign).exists(),
    ))


@login_required(login_url="/login/")
def platform_pilots(request):
    allowed = request.user.is_superuser or PlatformMembership.objects.filter(user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True).exists()
    if not allowed:
        raise PermissionDenied("Cet espace est réservé à l’administrateur de plateforme.")
    academic_years = list(Campaign.objects.values_list("academic_year", flat=True).distinct().order_by("-academic_year"))
    selected_year = request.POST.get("academic_year") or request.GET.get("academic_year") or ""
    campaigns = Campaign.objects.filter(academic_year=selected_year) if selected_year else Campaign.objects.all()
    if request.method == "POST" and request.POST.get("action") == "remove_pilot":
        create_form = PilotUserCreationForm()
        assignment_form = PilotAssignmentForm(campaigns=campaigns)
        membership = get_object_or_404(CampaignMembership, pk=request.POST.get("membership_id"), role=CampaignMembership.Role.PILOT, campaign__in=campaigns)
        if _campaign_has_operations(membership.campaign):
            messages.error(request, "Ce pilote ne peut pas être retiré : des opérations ont déjà commencé dans cette campagne.")
        else:
            membership.delete()
            messages.success(request, "Le pilote a été retiré de la campagne.")
    elif request.method == "POST" and request.POST.get("action") == "replace_pilot":
        create_form = PilotUserCreationForm()
        assignment_form = PilotAssignmentForm(campaigns=campaigns)
        membership = get_object_or_404(CampaignMembership, pk=request.POST.get("membership_id"), role=CampaignMembership.Role.PILOT, campaign__in=campaigns)
        replacement_form = PilotReplacementForm(request.POST, exclude_user=membership.user)
        if replacement_form.is_valid():
            new_user = replacement_form.cleaned_data["user"]
            campaign = membership.campaign
            with transaction.atomic():
                CampaignMembership.objects.filter(campaign=campaign, role=CampaignMembership.Role.PILOT).delete()
                CampaignMembership.objects.create(user=new_user, campaign=campaign, role=CampaignMembership.Role.PILOT)
            messages.success(request, "Le pilote a été remplacé. Le nouveau pilote accède à toutes les données de la campagne.")
        else:
            messages.error(request, "Sélectionnez un nouveau pilote valide.")
    elif request.method == "POST" and request.POST.get("action") == "create_user":
        create_form = PilotUserCreationForm(request.POST)
        assignment_form = PilotAssignmentForm(campaigns=campaigns)
        if create_form.is_valid():
            data = create_form.cleaned_data
            user_model = get_user_model()
            user = user_model(username=data["username"], first_name=data["first_name"], last_name=data["last_name"], email=data["email"], is_active=False)
            user.set_unusable_password()
            user.save()
            messages.success(request, "L’utilisateur a été créé. Vous pouvez maintenant l’affecter comme pilote.")
            create_form = PilotUserCreationForm()
    elif request.method == "POST" and request.POST.get("action") == "assign":
        create_form = PilotUserCreationForm()
        assignment_form = PilotAssignmentForm(request.POST, campaigns=campaigns)
        if assignment_form.is_valid():
            user = assignment_form.cleaned_data["user"]
            for campaign in assignment_form.cleaned_data["campaigns"]:
                CampaignMembership.objects.get_or_create(user=user, campaign=campaign, role=CampaignMembership.Role.PILOT)
            messages.success(request, "Le pilote a été affecté. Utilisez ensuite le bouton d’envoi dans le suivi des affectations.")
            assignment_form = PilotAssignmentForm(campaigns=campaigns)
    elif request.method == "POST" and request.POST.get("action") == "send_message":
        create_form = PilotUserCreationForm()
        assignment_form = PilotAssignmentForm(campaigns=campaigns)
        user = get_object_or_404(get_user_model(), pk=request.POST.get("user_id"))
        pilot_campaigns = Campaign.objects.filter(memberships__user=user, memberships__role=CampaignMembership.Role.PILOT).distinct()
        if not user.email:
            messages.error(request, "Ce pilote n’a pas d’adresse e-mail.")
        else:
            login_link = request.build_absolute_uri("/login/")
            if user.is_active:
                subject = f"Affectation pilote - {ApplicationSetting.current().platform_name}"
                body = f"Bonjour {user.get_full_name() or user.username},\n\nVous êtes affecté(e) comme pilote aux campagnes suivantes :\n" + "\n".join(f"- {campaign}" for campaign in pilot_campaigns) + f"\n\nConnectez-vous ici : {login_link}\n"
            else:
                uid = urlsafe_base64_encode(force_bytes(user.pk))
                token = default_token_generator.make_token(user)
                activation_link = request.build_absolute_uri(reverse("activate-account", args=[uid, token]))
                subject = f"Activation de votre compte pilote - {ApplicationSetting.current().platform_name}"
                body = f"Bonjour {user.get_full_name() or user.username},\n\nVotre compte pilote a été créé. Activez-le avec ce lien valable 72 heures :\n{activation_link}\n\nCampagnes affectées :\n" + "\n".join(f"- {campaign}" for campaign in pilot_campaigns)
            send_mail(subject, body, None, [user.email])
            messages.success(request, "Le message a été préparé et envoyé dans le backend courriel configuré.")
    else:
        create_form = PilotUserCreationForm()
        assignment_form = PilotAssignmentForm(campaigns=campaigns)
    pilots = CampaignMembership.objects.filter(campaign__in=campaigns, role=CampaignMembership.Role.PILOT).select_related("user", "campaign").order_by("user__last_name", "user__first_name", "campaign")
    return render(request, "projects/platform_pilots.html", {"create_form": create_form, "assignment_form": assignment_form, "replacement_form": locals().get("replacement_form"), "pilots": pilots, "campaigns": campaigns, "academic_years": academic_years, "selected_year": selected_year})


@login_required(login_url="/login/")
def platform_assistants(request):
    allowed = request.user.is_superuser or PlatformMembership.objects.filter(
        user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True
    ).exists()
    if not allowed:
        raise PermissionDenied("Cet espace est réservé à l’administrateur de plateforme.")

    academic_years = list(Campaign.objects.values_list("academic_year", flat=True).distinct().order_by("-academic_year"))
    selected_year = request.POST.get("academic_year") or request.GET.get("academic_year") or ""
    campaigns = Campaign.objects.filter(academic_year=selected_year) if selected_year else Campaign.objects.all()
    create_form = PilotUserCreationForm()
    assignment_form = PlatformAssistantAssignmentForm(campaigns=campaigns)

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "create_user":
            create_form = PilotUserCreationForm(request.POST)
            if create_form.is_valid():
                data = create_form.cleaned_data
                user_model = get_user_model()
                user = user_model(
                    username=data["username"], first_name=data["first_name"],
                    last_name=data["last_name"], email=data["email"], is_active=False,
                )
                user.set_unusable_password()
                user.save()
                if user.email:
                    _send_activation_message(request, user)
                messages.success(request, "L’assistant a été créé et le message d’activation a été préparé.")
                create_form = PilotUserCreationForm()
        elif action == "assign":
            assignment_form = PlatformAssistantAssignmentForm(request.POST, campaigns=campaigns)
            if assignment_form.is_valid():
                user = assignment_form.cleaned_data["user"]
                selected_campaigns = assignment_form.cleaned_data["campaigns"]
                for campaign in selected_campaigns:
                    CampaignMembership.objects.get_or_create(
                        user=user, campaign=campaign, role=CampaignMembership.Role.ASSISTANT,
                    )
                messages.success(request, "L’assistant a été affecté aux campagnes sélectionnées.")
                assignment_form = PlatformAssistantAssignmentForm(campaigns=campaigns)
        elif action == "remove_assistant":
            membership = get_object_or_404(
                CampaignMembership,
                pk=request.POST.get("membership_id"),
                role=CampaignMembership.Role.ASSISTANT,
                campaign__in=campaigns,
            )
            membership.delete()
            messages.success(request, "L’assistant a été retiré de cette campagne.")
        elif action == "send_message":
            user = get_object_or_404(get_user_model(), pk=request.POST.get("user_id"))
            assistant_campaigns = Campaign.objects.filter(
                memberships__user=user,
                memberships__role=CampaignMembership.Role.ASSISTANT,
                pk__in=campaigns,
            ).distinct()
            if not user.email:
                messages.error(request, "Cet assistant n’a pas d’adresse e-mail.")
            elif user.is_active:
                _send_role_assignment_message(request, user, CampaignMembership.Role.ASSISTANT, assistant_campaigns)
                messages.success(request, "Le message d’information a été préparé.")
            else:
                _send_activation_message(request, user)
                messages.success(request, "Le message d’activation a été préparé.")

    assistants = CampaignMembership.objects.filter(
        campaign__in=campaigns, role=CampaignMembership.Role.ASSISTANT,
    ).select_related("user", "campaign").order_by("user__last_name", "user__first_name", "campaign")
    return render(request, "projects/platform_assistants.html", {
        "create_form": create_form,
        "assignment_form": assignment_form,
        "assistants": assistants,
        "campaigns": campaigns,
        "academic_years": academic_years,
        "selected_year": selected_year,
    })


PILOT_MANAGED_ROLES = {
    "students": CampaignMembership.Role.STUDENT,
    "tutors": CampaignMembership.Role.TUTOR,
    "jury": CampaignMembership.Role.JURY_MEMBER,
}
PILOT_ROLE_LABELS = {
    CampaignMembership.Role.STUDENT: "Étudiants",
    CampaignMembership.Role.TUTOR: "Tuteurs",
    CampaignMembership.Role.JURY_MEMBER: "Membres du jury",
}

def _pilot_role_from_slug(role_slug):
    return PILOT_MANAGED_ROLES.get(role_slug)

@login_required(login_url="/login/")
def pilot_memberships(request):
    return redirect("pilot-role-users", role_slug="students")


CSV_HEADER_ALIASES = {
    "username": {"username", "identifiant", "login", "nom_utilisateur", "matricule", "user_name"},
    "first_name": {"first_name", "firstname", "prenom", "given_name"},
    "last_name": {"last_name", "lastname", "nom", "nom_de_famille", "family_name"},
    "email": {"email", "e_mail", "adresse_email", "adresse_e_mail", "mail", "courriel"},
}

def _normalize_csv_header(value):
    value = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "_", value).strip("_")

def _csv_column_map(fieldnames):
    columns = {}
    for fieldname in fieldnames or []:
        normalized = _normalize_csv_header(fieldname)
        for target, aliases in CSV_HEADER_ALIASES.items():
            if normalized in aliases and target not in columns:
                columns[target] = fieldname
    return columns

def _send_activation_message(request, user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    activation_link = request.build_absolute_uri(reverse("activate-account", args=[uid, token]))
    subject = f"Activation de votre compte - {ApplicationSetting.current().platform_name}"
    body = (
        f"Bonjour {user.get_full_name() or user.username},\n\n"
        f"Votre compte a été créé sur {ApplicationSetting.current().platform_name}.\n"
        f"Activez-le et choisissez votre mot de passe avec ce lien valable 72 heures :\n"
        f"{activation_link}\n"
    )
    send_mail(subject, body, None, [user.email])


def _send_role_assignment_message(request, user, role, campaigns, tutor_limited=False, tutor_capacity=None, jury_limited=False, jury_capacity=None):
    if not user.email:
        return False
    role_label = dict(CampaignMembership.Role.choices).get(role, role)
    capacity = ""
    if role == CampaignMembership.Role.TUTOR:
        capacity = f"\nLimitation d’encadrement : {tutor_capacity} groupe(s) maximum.\n" if tutor_limited and tutor_capacity is not None else "\nLimitation d’encadrement : aucune limite définie.\n"
    elif role == CampaignMembership.Role.JURY_MEMBER:
        capacity = f"\nLimitation de participation aux jurys : {jury_capacity} jury(s) maximum.\n" if jury_limited and jury_capacity is not None else "\nLimitation de participation aux jurys : aucune limite définie.\n"
    subject = f"Affectation {role_label} - {ApplicationSetting.current().platform_name}"
    body = (
        f"Bonjour {user.get_full_name() or user.username},\n\n"
        f"Vous êtes affecté(e) comme {role_label.lower()} aux campagnes suivantes :\n"
        + "\n".join(f"- {campaign}" for campaign in campaigns)
        + capacity
        + "\nConnectez-vous à votre espace ici : "
        + request.build_absolute_uri("/login/")
        + "\n"
    )
    send_mail(subject, body, None, [user.email])
    return True


def _declare_user_role(user, role, declared_by=None):
    declared_role = UserRoleDeclaration.Role(role)
    if declared_role == UserRoleDeclaration.Role.STUDENT:
        conflict = UserRoleDeclaration.objects.filter(
            user=user,
            role__in=[UserRoleDeclaration.Role.TUTOR, UserRoleDeclaration.Role.JURY_MEMBER],
        ).exists()
    else:
        conflict = UserRoleDeclaration.objects.filter(user=user, role=UserRoleDeclaration.Role.STUDENT).exists()
    if conflict:
        raise ValidationError("Un étudiant ne peut pas être tuteur ou membre du jury, et inversement.")
    declaration, _ = UserRoleDeclaration.objects.get_or_create(user=user, role=declared_role)
    if declared_by is not None and declaration.declared_by_id is None:
        declaration.declared_by = declared_by
        declaration.save(update_fields=["declared_by"])
    return declaration


def _attach_role_membership(user, campaign, role, form, actor):
    _declare_user_role(user, role, declared_by=actor)
    membership, _ = CampaignMembership.objects.get_or_create(
        user=user,
        campaign=campaign,
        role=role,
    )
    membership.tutor_capacity_limited = (
        form.cleaned_data.get("tutor_capacity_limited", False)
        if role == CampaignMembership.Role.TUTOR else False
    )
    membership.tutor_capacity = (
        form.cleaned_data.get("tutor_capacity")
        if role == CampaignMembership.Role.TUTOR and membership.tutor_capacity_limited else None
    )
    membership.jury_capacity_limited = (
        form.cleaned_data.get("jury_capacity_limited", False)
        if role == CampaignMembership.Role.JURY_MEMBER else False
    )
    membership.jury_capacity = (
        form.cleaned_data.get("jury_capacity")
        if role == CampaignMembership.Role.JURY_MEMBER and membership.jury_capacity_limited else None
    )
    membership.full_clean()
    membership.save()
    return membership


def _role_membership_has_operations(membership):
    if membership.role == CampaignMembership.Role.STUDENT:
        return GroupMembership.objects.filter(user=membership.user, group__campaign=membership.campaign).exists()
    if membership.role == CampaignMembership.Role.TUTOR:
        return Topic.objects.filter(campaign=membership.campaign, tutor=membership.user).exists()
    if membership.role == CampaignMembership.Role.JURY_MEMBER:
        return DefenseJuryMember.objects.filter(user=membership.user, session__group__campaign=membership.campaign).exists()
    return True


@login_required(login_url="/login/")
def pilot_role_users(request, role_slug):
    role = _pilot_role_from_slug(role_slug)
    if role is None:
        raise PermissionDenied("Ce rôle est géré par l’administrateur de plateforme.")
    campaigns = _pilot_campaign_queryset(request.user)
    if not campaigns.exists() and not request.user.is_superuser:
        raise PermissionDenied("Aucune campagne ne vous est affectée.")
    create_form = PilotRoleUserCreationForm()
    assignment_form = PilotRoleAssignmentForm(role=role, campaigns=campaigns, actor=request.user)
    existing_tutor_form = PilotExistingTutorForm(campaigns=campaigns)
    existing_role_form = PilotExistingRoleAttachmentForm(campaigns=campaigns, source_role=role, target_role=role) if role == CampaignMembership.Role.JURY_MEMBER else None
    cross_source_role = CampaignMembership.Role.JURY_MEMBER if role == CampaignMembership.Role.TUTOR else CampaignMembership.Role.TUTOR
    cross_role_form = PilotExistingRoleAttachmentForm(campaigns=campaigns, source_role=cross_source_role, target_role=role) if role in {CampaignMembership.Role.TUTOR, CampaignMembership.Role.JURY_MEMBER} else None
    import_form = PilotUsersImportForm()
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "create":
            create_form = PilotRoleUserCreationForm(request.POST)
            if create_form.is_valid():
                data = create_form.cleaned_data
                User = get_user_model()
                user = User(username=data["username"], first_name=data["first_name"], last_name=data["last_name"], email=data["email"], is_active=False)
                user.set_unusable_password()
                user.save()
                try:
                    _declare_user_role(user, role, declared_by=request.user)
                except ValidationError as error:
                    user.delete()
                    create_form.add_error(None, error.message)
                else:
                    _send_activation_message(request, user)
                messages.success(request, "L’utilisateur a été créé et le message d’activation a été généré.")
                create_form = PilotRoleUserCreationForm()
        elif action == "import":
            import_form = PilotUsersImportForm(request.POST, request.FILES)
            if import_form.is_valid():
                User = get_user_model()
                try:
                    decoded = import_form.cleaned_data["file"].read().decode("utf-8-sig")
                except UnicodeDecodeError:
                    import_form.add_error("file", "Le fichier doit être encodé en UTF-8.")
                else:
                    try:
                        dialect = csv.Sniffer().sniff(decoded[:4096], delimiters=",;\t|")
                    except csv.Error:
                        dialect = csv.excel
                    reader = csv.DictReader(StringIO(decoded), dialect=dialect)
                    columns = _csv_column_map(reader.fieldnames)
                    required = {"first_name", "last_name", "email"}
                    missing = required - set(columns)
                    if missing:
                        import_form.add_error("file", f"Colonnes manquantes : {', '.join(sorted(missing))}. Entêtes acceptées : Nom, Prénom, E-mail et éventuellement Identifiant.")
                    else:
                        created_count = 0
                        existing_count = 0
                        errors = []
                        for row_number, row in enumerate(reader, start=2):
                            values = {target: (row.get(source) or '').strip() for target, source in columns.items()}
                            username = values.get("username", "")
                            email = values.get("email", "")
                            first_name = values.get("first_name", "")
                            last_name = values.get("last_name", "")
                            if not all((email, first_name, last_name)):
                                errors.append(f"Ligne {row_number} : les colonnes Nom, Prénom et E-mail sont obligatoires.")
                                continue
                            by_username = User.objects.filter(username__iexact=username).first() if username else None
                            by_email = User.objects.filter(email__iexact=email).first()
                            if by_username and by_email and by_username.pk != by_email.pk:
                                errors.append(f"Ligne {row_number} : l’identifiant et l’adresse e-mail appartiennent à deux comptes différents.")
                                continue
                            if by_username or by_email:
                                existing_user = by_username or by_email
                                if existing_user.is_superuser or PlatformMembership.objects.filter(user=existing_user).exists():
                                    errors.append(f"Ligne {row_number} : ce compte appartient à l’administration de la plateforme.")
                                    continue
                                try:
                                    _declare_user_role(existing_user, role, declared_by=request.user)
                                except ValidationError as error:
                                    errors.append(f"Ligne {row_number} : {error.message}")
                                    continue
                                existing_count += 1
                                continue
                            if not username:
                                username = re.sub(r"[^a-zA-Z0-9._-]+", "_", email.split("@", 1)[0]).strip("._-") or f"{first_name}.{last_name}"
                                candidate = username
                                suffix = 2
                                while User.objects.filter(username__iexact=username).exists():
                                    username = f"{candidate}{suffix}"
                                    suffix += 1
                            user = User(username=username, first_name=first_name, last_name=last_name, email=email, is_active=False)
                            user.set_unusable_password()
                            user.save()
                            _declare_user_role(user, role, declared_by=request.user)
                            _send_activation_message(request, user)
                            created_count += 1
                        messages.success(request, f"Import terminé : {created_count} utilisateur(s) créé(s), {existing_count} compte(s) déjà existant(s).")
                        if errors:
                            messages.warning(request, " ".join(errors[:5]) + (" D’autres lignes sont également en erreur." if len(errors) > 5 else ""))
                        import_form = PilotUsersImportForm()
        elif action == "attach_existing_role":
            if role != CampaignMembership.Role.JURY_MEMBER:
                raise PermissionDenied("Ce rattachement est disponible uniquement dans l’onglet des membres du jury.")
            existing_role_form = PilotExistingRoleAttachmentForm(
                request.POST,
                campaigns=campaigns,
                source_role=role,
                target_role=role,
            )
            if existing_role_form.is_valid():
                user = existing_role_form.cleaned_data["role_user"]
                campaign = existing_role_form.cleaned_data["campaign"]
                try:
                    with transaction.atomic():
                        _attach_role_membership(user, campaign, role, existing_role_form, request.user)
                except ValidationError as error:
                    existing_role_form.add_error(None, error.message)
                else:
                    _send_role_assignment_message(
                        request,
                        user,
                        role,
                        [campaign],
                        False,
                        None,
                        existing_role_form.cleaned_data.get("jury_capacity_limited", False),
                        existing_role_form.cleaned_data.get("jury_capacity") if existing_role_form.cleaned_data.get("jury_capacity_limited") else None,
                    )
                    messages.success(request, "Le membre du jury existant a été rattaché à la campagne sans créer de nouveau compte.")
                    existing_role_form = PilotExistingRoleAttachmentForm(campaigns=campaigns, source_role=role, target_role=role)
        elif action == "attach_cross_role":
            if role not in {CampaignMembership.Role.TUTOR, CampaignMembership.Role.JURY_MEMBER}:
                raise PermissionDenied("Le cumul de rôles n’est pas disponible dans cet onglet.")
            cross_source_role = CampaignMembership.Role.JURY_MEMBER if role == CampaignMembership.Role.TUTOR else CampaignMembership.Role.TUTOR
            cross_role_form = PilotExistingRoleAttachmentForm(
                request.POST,
                campaigns=campaigns,
                source_role=cross_source_role,
                target_role=role,
            )
            if cross_role_form.is_valid():
                user = cross_role_form.cleaned_data["role_user"]
                campaign = cross_role_form.cleaned_data["campaign"]
                try:
                    with transaction.atomic():
                        _attach_role_membership(user, campaign, role, cross_role_form, request.user)
                except ValidationError as error:
                    cross_role_form.add_error(None, error.message)
                else:
                    tutor_limited = cross_role_form.cleaned_data.get("tutor_capacity_limited", False) if role == CampaignMembership.Role.TUTOR else False
                    tutor_capacity = cross_role_form.cleaned_data.get("tutor_capacity") if tutor_limited else None
                    jury_limited = cross_role_form.cleaned_data.get("jury_capacity_limited", False) if role == CampaignMembership.Role.JURY_MEMBER else False
                    jury_capacity = cross_role_form.cleaned_data.get("jury_capacity") if jury_limited else None
                    _send_role_assignment_message(request, user, role, [campaign], tutor_limited, tutor_capacity, jury_limited, jury_capacity)
                    messages.success(request, "Le second rôle a été attribué à l’utilisateur existant et rattaché à la campagne sans duplication.")
                    cross_role_form = PilotExistingRoleAttachmentForm(campaigns=campaigns, source_role=cross_source_role, target_role=role)
        elif action == "attach_tutor":
            if role != CampaignMembership.Role.TUTOR:
                raise PermissionDenied("Le rattachement d’un tuteur est disponible uniquement dans l’onglet Tuteurs.")
            existing_tutor_form = PilotExistingTutorForm(request.POST, campaigns=campaigns)
            if existing_tutor_form.is_valid():
                user = existing_tutor_form.cleaned_data["tutor_user"]
                campaign = existing_tutor_form.cleaned_data["campaign"]
                tutor_limited = existing_tutor_form.cleaned_data.get("tutor_capacity_limited", False)
                tutor_capacity = existing_tutor_form.cleaned_data.get("tutor_capacity") if tutor_limited else None
                needs_declaration = existing_tutor_form.cleaned_data.get("tutor_needs_declaration", False)
                try:
                    with transaction.atomic():
                        _declare_user_role(user, CampaignMembership.Role.TUTOR, declared_by=request.user)
                        membership, _ = CampaignMembership.objects.get_or_create(
                            user=user,
                            campaign=campaign,
                            role=CampaignMembership.Role.TUTOR,
                        )
                        membership.tutor_capacity_limited = tutor_limited
                        membership.tutor_capacity = tutor_capacity
                        membership.full_clean()
                        membership.save()
                except ValidationError as error:
                    existing_tutor_form.add_error(None, error.message)
                else:
                    if _send_role_assignment_message(
                        request,
                        user,
                        CampaignMembership.Role.TUTOR,
                        [campaign],
                        tutor_limited,
                        tutor_capacity,
                        False,
                        None,
                    ):
                        if needs_declaration:
                            messages.success(request, "Le compte existant a été déclaré comme tuteur, affecté à la campagne et informé.")
                        else:
                            messages.success(request, "Le tuteur existant a été affecté à la campagne et informé.")
                    else:
                        if needs_declaration:
                            messages.success(request, "Le compte existant a été déclaré comme tuteur et affecté à la campagne. Son adresse e-mail est absente.")
                        else:
                            messages.success(request, "Le tuteur existant a été affecté à la campagne. Son adresse e-mail est absente.")
                    existing_tutor_form = PilotExistingTutorForm(campaigns=campaigns)
        elif action == "remove_role":
            membership = get_object_or_404(CampaignMembership, pk=request.POST.get("membership_id"), campaign__in=campaigns, role=role)
            if _role_membership_has_operations(membership):
                messages.error(request, "Ce rôle ne peut pas être retiré : des opérations y sont déjà liées dans cette campagne.")
            else:
                membership.delete()
                messages.success(request, "Le rôle a été retiré de cette campagne. Vous pouvez maintenant affecter la personne dans la bonne page.")
        elif action == "assign":
            assignment_form = PilotRoleAssignmentForm(request.POST, role=role, campaigns=campaigns, actor=request.user)
            if assignment_form.is_valid():
                users = list(assignment_form.cleaned_data["users"])
                selected_campaigns = list(assignment_form.cleaned_data["campaigns"])
                tutor_limited = assignment_form.cleaned_data.get("tutor_capacity_limited", False) if role == CampaignMembership.Role.TUTOR else False
                tutor_capacity = assignment_form.cleaned_data.get("tutor_capacity") if role == CampaignMembership.Role.TUTOR and tutor_limited else None
                jury_limited = assignment_form.cleaned_data.get("jury_capacity_limited", False) if role == CampaignMembership.Role.JURY_MEMBER else False
                jury_capacity = assignment_form.cleaned_data.get("jury_capacity") if role == CampaignMembership.Role.JURY_MEMBER and jury_limited else None
                sent_count = 0
                missing_email_count = 0
                for user in users:
                    _declare_user_role(user, role, declared_by=request.user)
                    for campaign in selected_campaigns:
                        membership, created = CampaignMembership.objects.get_or_create(user=user, campaign=campaign, role=role)
                        membership.tutor_capacity_limited = tutor_limited
                        membership.tutor_capacity = tutor_capacity
                        membership.jury_capacity_limited = jury_limited
                        membership.jury_capacity = jury_capacity
                        membership.full_clean()
                        membership.save()
                    if _send_role_assignment_message(request, user, role, selected_campaigns, tutor_limited, tutor_capacity, jury_limited, jury_capacity):
                        sent_count += 1
                    else:
                        missing_email_count += 1
                messages.success(request, f"{len(users)} utilisateur(s) affecté(s) à {len(selected_campaigns)} campagne(s). {sent_count} message(s) d’information généré(s).")
                if missing_email_count:
                    messages.warning(request, f"{missing_email_count} utilisateur(s) n’ont pas reçu de message : adresse e-mail absente.")
                assignment_form = PilotRoleAssignmentForm(role=role, campaigns=campaigns, actor=request.user)
    assignments = CampaignMembership.objects.filter(
        campaign__in=campaigns,
        role=role,
    ).select_related("user", "campaign").order_by(
        "user__last_name",
        "user__first_name",
        "user__username",
        "campaign__academic_year",
        "campaign__name",
    )
    return render(request, "projects/pilot_role_users.html", {"role_slug": role_slug, "role": role, "role_label": PILOT_ROLE_LABELS[role], "create_form": create_form, "assignment_form": assignment_form, "existing_tutor_form": existing_tutor_form, "existing_role_form": existing_role_form, "cross_role_form": cross_role_form, "import_form": import_form, "assignments": assignments, "campaigns": campaigns})


@login_required(login_url="/login/")
def pilot_evaluations(request):
    campaigns = _pilot_campaign_queryset(request.user)
    if not campaigns.exists() and not request.user.is_superuser:
        raise PermissionDenied("Cet espace est réservé aux pilotes.")
    evaluations = EvaluationSheet.objects.filter(
        group__campaign__in=campaigns
    ).select_related("group", "group__campaign", "session").order_by("status", "group")
    if request.method == "POST" and request.POST.get("action") == "publish_selected":
        selected_ids = request.POST.getlist("evaluation_ids")
        selected = EvaluationSheet.objects.filter(pk__in=selected_ids, group__campaign__in=campaigns, status=EvaluationSheet.Status.VALIDATED, published_at__isnull=True)
        count = 0
        for evaluation in selected:
            try:
                evaluation.publish()
                record_audit(request.user, "EVALUATION_PUBLISHED", evaluation, campaign=evaluation.group.campaign)
                count += 1
            except ValidationError as error:
                messages.error(request, f"{evaluation.group} : {'; '.join(error.messages)}")
        if count:
            messages.success(request, f"{count} résultat(s) publié(s).")
        if not selected_ids:
            messages.warning(request, "Sélectionnez au moins une fiche validée.")
    selected_campaign = request.GET.get("campaign", "")
    selected_status = request.GET.get("status", "")
    if selected_campaign and campaigns.filter(pk=selected_campaign).exists():
        evaluations = evaluations.filter(group__campaign_id=selected_campaign)
    else:
        selected_campaign = ""
    valid_statuses = {value for value, label in EvaluationSheet.Status.choices}
    if selected_status in valid_statuses:
        evaluations = evaluations.filter(status=selected_status)
    else:
        selected_status = ""
    return render(request, "projects/pilot_evaluations.html", {
        "evaluations": evaluations,
        "campaigns": campaigns,
        "selected_campaign": selected_campaign,
        "selected_status": selected_status,
        "pending_count": evaluations.filter(status=EvaluationSheet.Status.SUBMITTED).count(),
        "validated_count": evaluations.filter(status=EvaluationSheet.Status.VALIDATED).count(),
        "published_count": evaluations.filter(published_at__isnull=False).count(),
        "publishable_count": evaluations.filter(status=EvaluationSheet.Status.VALIDATED, published_at__isnull=True).count(),
        "status_choices": EvaluationSheet.Status.choices,
    })


@login_required(login_url="/login/")
def pilot_post_defense(request):
    campaigns = _pilot_campaign_queryset(request.user)
    if not campaigns.exists() and not request.user.is_superuser:
        raise PermissionDenied("Cet espace est réservé aux pilotes.")
    selected_campaign = request.GET.get("campaign", "")
    scoped_campaigns = campaigns
    if selected_campaign and campaigns.filter(pk=selected_campaign).exists():
        scoped_campaigns = campaigns.filter(pk=selected_campaign)
    else:
        selected_campaign = ""

    sessions = list(
        DefenseSession.objects.filter(group__campaign__in=scoped_campaigns)
        .select_related("group", "group__campaign")
        .prefetch_related("jury_members__user")
        .order_by("starts_at", "group__identifier")
    )
    evaluations = {
        evaluation.session_id: evaluation
        for evaluation in EvaluationSheet.objects.filter(session_id__in=[session.pk for session in sessions])
    }
    now = timezone.now()
    state_labels = {
        "UPCOMING": "Soutenance à venir",
        "NO_EVALUATION": "Fiche non créée",
        "TO_VALIDATE": "Fiche soumise à valider",
        "READY_TO_PUBLISH": "Résultat prêt à publier",
        "DRAFT": "Fiche en brouillon",
        "CLOSED": "Dossier clôturé",
    }
    state_classes = {
        "UPCOMING": "upcoming",
        "NO_EVALUATION": "attention",
        "TO_VALIDATE": "review",
        "READY_TO_PUBLISH": "publish",
        "DRAFT": "draft",
        "CLOSED": "closed",
    }
    for session in sessions:
        session.evaluation = evaluations.get(session.pk)
        if session.evaluation and session.evaluation.published_at:
            state = "CLOSED"
        elif session.status != DefenseSession.Status.COMPLETED and session.starts_at > now:
            state = "UPCOMING"
        elif not session.evaluation:
            state = "NO_EVALUATION"
        elif session.evaluation.status == EvaluationSheet.Status.SUBMITTED:
            state = "TO_VALIDATE"
        elif session.evaluation.status == EvaluationSheet.Status.VALIDATED:
            state = "READY_TO_PUBLISH"
        else:
            state = "DRAFT"
        session.workflow_state = state
        session.workflow_label = state_labels[state]
        session.workflow_class = state_classes[state]
        session.retake_eligible_count = len(_retake_failed_members(session, session.evaluation)) if session.kind == DefenseSession.Kind.NORMAL else 0
        session.retake_exists = DefenseSession.objects.filter(group=session.group, kind=DefenseSession.Kind.RETAKE).exists()

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "publish_selected":
            selected_ids = request.POST.getlist("session_ids")
            selected_evaluations = EvaluationSheet.objects.filter(
                group__campaign__in=campaigns,
                session__pk__in=selected_ids,
                status=EvaluationSheet.Status.VALIDATED,
                published_at__isnull=True,
            )
            count = 0
            for evaluation in selected_evaluations:
                try:
                    evaluation.publish()
                    record_audit(request.user, "EVALUATION_PUBLISHED", evaluation, campaign=evaluation.group.campaign)
                    count += 1
                except ValidationError as error:
                    messages.error(request, f"{evaluation.group} : {'; '.join(error.messages)}")
            if count:
                messages.success(request, f"{count} dossier(s) clôturé(s) : résultats publiés et soutenances verrouillées automatiquement.")
            if not selected_ids:
                messages.warning(request, "Sélectionnez au moins un résultat prêt à publier.")
            return redirect(f"{reverse('pilot-post-defense')}?campaign={selected_campaign}")
        messages.error(request, "Action de clôture inconnue.")

    state_filter = request.GET.get("state", "")
    valid_states = set(state_labels)
    if state_filter not in valid_states:
        state_filter = ""
    visible_sessions = [session for session in sessions if not state_filter or session.workflow_state == state_filter]
    state_counts = {state: sum(session.workflow_state == state for session in sessions) for state in state_labels}
    visible_publishable_count = sum(session.workflow_state == "READY_TO_PUBLISH" for session in visible_sessions)
    return render(request, "projects/pilot_post_defense.html", {
        "sessions": visible_sessions,
        "campaigns": campaigns,
        "selected_campaign": selected_campaign,
        "selected_state": state_filter,
        "state_labels": state_labels,
        "state_counts": state_counts,
        "publishable_count": state_counts["READY_TO_PUBLISH"],
        "visible_publishable_count": visible_publishable_count,
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
    })


def _retake_failed_members(session, evaluation):
    if not evaluation or not evaluation.published_at:
        return []
    adjustments = {item.student_id: item for item in evaluation.adjustments.select_related("student")}
    failed = []
    passing_mark = session.group.campaign.retake_passing_mark
    for membership in session.group.members.select_related("user"):
        adjustment = adjustments.get(membership.user_id)
        grade = adjustment.individual_grade if adjustment else evaluation.collective_grade
        if grade is not None and grade < passing_mark:
            failed.append(membership)
    return failed


@login_required(login_url="/login/")
def pilot_retake_create(request, session_id):
    campaigns = _pilot_campaign_queryset(request.user)
    if not campaigns.exists() and not request.user.is_superuser:
        raise PermissionDenied("Cet espace est réservé aux pilotes.")
    session = get_object_or_404(
        DefenseSession.objects.select_related("group", "group__campaign"),
        pk=session_id,
        kind=DefenseSession.Kind.NORMAL,
        group__campaign__in=campaigns,
    )
    evaluation = EvaluationSheet.objects.filter(session=session).first()
    failed_members = _retake_failed_members(session, evaluation)
    existing = DefenseSession.objects.filter(group=session.group, kind=DefenseSession.Kind.RETAKE).first()
    if existing:
        messages.info(request, "Une soutenance de rattrapage existe déjà pour ce groupe.")
        return redirect(f"{reverse('pilot-defenses')}?campaign={session.group.campaign_id}&open={existing.pk}")
    if not failed_members:
        messages.error(request, "Aucun étudiant n’est éligible à une soutenance de rattrapage.")
        return redirect("pilot-post-defense")
    eligible = GroupMembership.objects.filter(pk__in=[membership.pk for membership in failed_members]).select_related("user")
    if request.method == "POST":
        form = PilotRetakeCreateForm(request.POST, eligible_members=eligible)
        if form.is_valid():
            retake = DefenseSession(
                group=session.group,
                kind=DefenseSession.Kind.RETAKE,
                starts_at=form.cleaned_data["starts_at"],
                ends_at=form.cleaned_data["ends_at"],
                mode=form.cleaned_data["mode"],
                room=form.cleaned_data.get("room", ""),
                meeting_url=form.cleaned_data.get("meeting_url", ""),
                status=DefenseSession.Status.DRAFT,
                locked=False,
            )
            try:
                with transaction.atomic():
                    retake.save()
                    for membership in form.cleaned_data["participants"]:
                        DefenseSessionParticipant.objects.create(session=retake, membership=membership)
                record_audit(request.user, "DEFENSE_RETAKE_CREATED", retake, campaign=session.group.campaign, participant_count=len(form.cleaned_data["participants"]))
                messages.success(request, "La soutenance de rattrapage a été créée en brouillon.")
                return redirect(f"{reverse('pilot-defenses')}?campaign={session.group.campaign_id}&open={retake.pk}")
            except ValidationError as error:
                form.add_error(None, "; ".join(error.messages))
    else:
        form = PilotRetakeCreateForm(eligible_members=eligible)
    return render(request, "projects/pilot_retake_create.html", {
        "form": form,
        "session": session,
        "evaluation": evaluation,
        "failed_members": failed_members,
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
    })


@login_required(login_url="/login/")
def pilot_evaluation_detail(request, evaluation_id):
    evaluation = get_object_or_404(
        EvaluationSheet.objects.select_related("group", "group__campaign", "session"),
        pk=evaluation_id,
    )
    if not _pilot_can_access_campaign(request.user, evaluation.group.campaign):
        raise PermissionDenied("Vous ne pouvez pas gérer cette fiche.")
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "validate":
            if evaluation.status != EvaluationSheet.Status.SUBMITTED:
                messages.error(request, "Seule une fiche soumise peut être validée définitivement.")
            else:
                evaluation.status = EvaluationSheet.Status.VALIDATED
                evaluation.save()
                session = evaluation.session or DefenseSession.objects.filter(group=evaluation.group, kind=DefenseSession.Kind.NORMAL).first()
                if session:
                    _notify_users(
                        session.jury_members.values_list("user_id", flat=True),
                        evaluation.group.campaign,
                        f"Fiche d’évaluation{' de rattrapage' if session.is_retake else ''} validée",
                        f"La fiche d’évaluation{' de rattrapage' if session.is_retake else ''} du groupe {evaluation.group} a été validée définitivement par le pilote.",
                        reverse("jury-evaluation", kwargs={"session_id": session.pk}),
                        priority=Notification.Priority.HIGH,
                        mandatory=True,
                    )
                record_audit(request.user, "EVALUATION_VALIDATED", evaluation, campaign=evaluation.group.campaign)
                messages.success(request, "La fiche a été validée définitivement.")
        elif action == "publish":
            try:
                evaluation.publish()
                record_audit(request.user, "EVALUATION_PUBLISHED", evaluation, campaign=evaluation.group.campaign)
                messages.success(request, "Les résultats ont été publiés.")
            except ValidationError as error:
                messages.error(request, "; ".join(error.messages))
        elif action == "reopen":
            if evaluation.status != EvaluationSheet.Status.VALIDATED:
                messages.error(request, "Seule une fiche validée peut être rouverte.")
            else:
                EvaluationSheet.objects.filter(pk=evaluation.pk).update(
                    status=EvaluationSheet.Status.DRAFT,
                    conformity_confirmed=False,
                    submitted_at=None,
                    validated_at=None,
                    published_at=None,
                )
                session = evaluation.session or DefenseSession.objects.filter(group=evaluation.group, kind=DefenseSession.Kind.NORMAL).first()
                if session:
                    _notify_users(
                        session.jury_members.values_list("user_id", flat=True),
                        evaluation.group.campaign,
                        f"Fiche d’évaluation{' de rattrapage' if session.is_retake else ''} rouverte",
                        f"La fiche d’évaluation{' de rattrapage' if session.is_retake else ''} du groupe {evaluation.group} a été rouverte par le pilote et doit être corrigée puis resoumise.",
                        reverse("jury-evaluation", kwargs={"session_id": session.pk}),
                        priority=Notification.Priority.HIGH,
                        mandatory=True,
                    )
                record_audit(request.user, "EVALUATION_REOPENED", evaluation, campaign=evaluation.group.campaign)
                messages.success(request, "La fiche a été rouverte pour correction.")
        return redirect("pilot-evaluation-detail", evaluation_id=evaluation.pk)
    existing = {a.student_id: a for a in evaluation.adjustments.select_related("student")}
    adjustment_rows = []
    seen = set()
    session = evaluation.session or DefenseSession.objects.filter(group=evaluation.group, kind=DefenseSession.Kind.NORMAL).first()
    memberships = list(session.participant_memberships()) if session and session.is_retake else list(evaluation.group.members.select_related("user"))
    show_individual_adjustments = not session or not session.is_retake or len(memberships) > 1
    retake_participants = [
        membership.membership.user for membership in memberships
    ] if session and session.is_retake else []
    for membership in memberships:
        user = membership.membership.user if session and session.is_retake else membership.user
        adjustment_rows.append({"student": user, "adjustment": existing.get(user.pk)})
        seen.add(user.pk)
    for adjustment in existing.values():
        if adjustment.student_id not in seen:
            adjustment_rows.append({"student": adjustment.student, "adjustment": adjustment})
    return render(request, "projects/pilot_evaluation_detail.html", {
        "evaluation": evaluation,
        "session": session,
        "campaign": evaluation.group.campaign,
        "adjustment_rows": adjustment_rows,
        "retake_participants": retake_participants,
        "show_individual_adjustments": show_individual_adjustments,
        "evaluation_documents": evaluation.documents.select_related("uploaded_by"),
        "evaluation_signatures": evaluation.signatures.select_related("signer"),
    })

@login_required(login_url="/login/")
def pilot_defense_planning(request):
    campaigns = _pilot_campaign_queryset(request.user)
    if not campaigns.exists() and not request.user.is_superuser:
        raise PermissionDenied("Cet espace est réservé aux pilotes.")
    selected_campaign_id = request.POST.get("campaign") if request.method == "POST" else request.GET.get("campaign")
    selected_campaign = campaigns.filter(pk=selected_campaign_id).first() if selected_campaign_id else None
    planning_initial = {}
    if selected_campaign:
        if selected_campaign.defense_period_start:
            planning_initial["starts_at"] = timezone.localtime(selected_campaign.defense_period_start).strftime("%Y-%m-%dT%H:%M")
        if selected_campaign.defense_period_end:
            planning_initial["ends_at"] = timezone.localtime(selected_campaign.defense_period_end).strftime("%Y-%m-%dT%H:%M")
    if request.method == "POST":
        form = DefensePlanningForm(request.POST, campaigns=campaigns)
        if form.is_valid():
            campaign = form.cleaned_data["campaign"]
            groups = list(ProjectGroup.objects.filter(
                campaign=campaign).exclude(defense_sessions__kind=DefenseSession.Kind.NORMAL
            ).order_by("identifier"))
            start = form.cleaned_data["starts_at"]
            end = form.cleaned_data["ends_at"]
            slot_length = timedelta(minutes=form.cleaned_data["duration_minutes"])
            step = slot_length + timedelta(minutes=form.cleaned_data["pause_minutes"])
            rooms = form.cleaned_data["rooms_list"]
            created = 0
            cursor = start
            conflict_reasons = {}
            with transaction.atomic():
                while groups and cursor + slot_length <= end:
                    deferred = []
                    for room in rooms:
                        if not groups or cursor + slot_length > end:
                            break
                        placed = False
                        while groups:
                            group = groups.pop(0)
                            try:
                                DefenseSession.objects.create(
                                    group=group, starts_at=cursor, ends_at=cursor + slot_length,
                                    mode=DefenseSession.Mode.ONSITE, room=room,
                                    status=DefenseSession.Status.DRAFT,
                                )
                            except ValidationError as error:
                                deferred.append(group)
                                if hasattr(error, "message_dict"):
                                    reason = "; ".join(
                                        message
                                        for messages_list in error.message_dict.values()
                                        for message in messages_list
                                    )
                                else:
                                    reason = "; ".join(error.messages)
                                conflict_reasons.setdefault(group, reason)
                                continue
                            created += 1
                            placed = True
                            break
                        if not placed:
                            break
                    groups = deferred + groups
                    cursor += step
            record_audit(request.user, "DEFENSE_PLANNING_GENERATED", campaign, groups_created=created, rooms=rooms)
            if created:
                messages.success(request, f"{created} créneau(x) de soutenance proposé(s).")
            else:
                messages.warning(request, "Aucun créneau n’a pu être créé dans la plage indiquée.")
            if groups:
                reasons = sorted(set(conflict_reasons.values()))
                detail = f" Motif principal : {reasons[0]}" if reasons else ""
                messages.warning(request, f"{len(groups)} groupe(s) n’ont pas pu être planifié(s) dans la plage indiquée.{detail}")
            return redirect(f"{reverse('pilot-defenses')}?campaign={campaign.pk}")
    else:
        form = DefensePlanningForm(campaigns=campaigns, initial=planning_initial)
    defense_periods = {}
    for campaign in campaigns:
        defense_periods[str(campaign.pk)] = {
            "start": timezone.localtime(campaign.defense_period_start).strftime("%Y-%m-%dT%H:%M") if campaign.defense_period_start else "",
            "end": timezone.localtime(campaign.defense_period_end).strftime("%Y-%m-%dT%H:%M") if campaign.defense_period_end else "",
            "label": str(campaign),
        }
    return render(request, "projects/pilot_defense_planning.html", {
        "form": form,
        "campaigns": campaigns,
        "defense_periods": defense_periods,
        "selected_campaign_id": str(selected_campaign_id or ""),
    })



def _notify_defense_published(session):
    recipient_links = {}
    student_link = reverse("student-workspace") + f"#defense-{session.pk}"
    jury_link = reverse("jury-workspace") + f"#session-{session.pk}"
    tutor_link = reverse("tutor-group-tracking", kwargs={"group_id": session.group.pk}) + f"#defense-{session.pk}"
    for user_id in session.participant_users().values_list("id", flat=True):
        recipient_links[user_id] = student_link
    tutor = _meeting_tutor_for_group(session.group)
    if tutor:
        recipient_links[tutor.pk] = tutor_link
    for member in session.jury_members.select_related("user"):
        recipient_links[member.user_id] = jury_link
    created = 0
    title = "Planning de soutenance de rattrapage publié" if session.is_retake else "Planning de soutenance publié"
    jury_names = [
        member.user.get_full_name() or member.user.username
        for member in session.jury_members.select_related("user")
    ]
    jury_label = ", ".join(jury_names) if jury_names else "Aucun membre de jury désigné"
    notification_message = (
        f"La soutenance {'de rattrapage ' if session.is_retake else ''}du groupe {session.group} est planifiée le "
        f"{timezone.localtime(session.starts_at):%d/%m/%Y à %H:%M} "
        f"jusqu’à {timezone.localtime(session.ends_at):%H:%M}. "
        f"Jury : {jury_label}."
    )
    for user_id, link in recipient_links.items():
        if Notification.objects.filter(
            recipient_id=user_id,
            campaign=session.group.campaign,
            title=title,
            message=notification_message,
            created_at__gte=timezone.now() - timedelta(days=1),
        ).exists():
            continue
        _create_notification(
            recipient_id=user_id,
            campaign=session.group.campaign,
            title=title,
            message=notification_message,
            priority=Notification.Priority.HIGH,
            mandatory=True,
            link=link,
        )
        created += 1
    return created


def _defense_is_finalized(session):
    return (
        session.status == DefenseSession.Status.COMPLETED
        or EvaluationSheet.objects.filter(
            session=session,
            published_at__isnull=False,
        ).exists()
    )


@login_required(login_url="/login/")
def pilot_defenses(request):
    campaigns = _pilot_campaign_queryset(request.user)
    if not campaigns.exists() and not request.user.is_superuser:
        raise PermissionDenied("Cet espace est réservé aux pilotes.")
    selected_campaign = request.GET.get("campaign") or request.POST.get("campaign")
    selected_status = request.GET.get("status", "")
    sessions = DefenseSession.objects.filter(
        group__campaign__in=campaigns,
    ).select_related("group", "group__campaign").prefetch_related("jury_members__user")
    if selected_campaign:
        sessions = sessions.filter(group__campaign_id=selected_campaign)
    if selected_status:
        sessions = sessions.filter(status=selected_status)

    create_form = PilotDefenseCreateForm(campaigns=campaigns)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "create_session":
            create_form = PilotDefenseCreateForm(request.POST, campaigns=campaigns)
            if create_form.is_valid():
                session = create_form.save(commit=False)
                session.status = DefenseSession.Status.DRAFT
                session.locked = False
                session.save()
                messages.success(request, "La soutenance manuelle a été créée en brouillon.")
                return redirect(f"{reverse('pilot-defenses')}?campaign={session.group.campaign_id}")
            messages.error(request, "La soutenance n’a pas pu être créée. Vérifiez le groupe, les dates et la salle.")
            return redirect("pilot-defenses")
        if action == "publish_all":
            bulk_campaign_id = request.POST.get("campaign") or selected_campaign
            bulk_sessions = DefenseSession.objects.filter(
                group__campaign__in=campaigns,
                status__in=[DefenseSession.Status.DRAFT, DefenseSession.Status.SCHEDULED],
            ).select_related("group", "group__campaign").prefetch_related("jury_members__user").order_by("starts_at", "group__identifier")
            if bulk_campaign_id:
                bulk_sessions = bulk_sessions.filter(group__campaign_id=bulk_campaign_id)
            published_count = 0
            notified_count = 0
            for bulk_session in bulk_sessions:
                if bulk_session.group.campaign.is_archived:
                    continue
                bulk_session.status = DefenseSession.Status.PUBLISHED
                bulk_session.published_at = timezone.now()
                bulk_session.save(update_fields=["status", "published_at"])
                notified_count += _notify_defense_published(bulk_session)
                record_audit(
                    request.user,
                    "DEFENSE_PUBLISHED",
                    bulk_session,
                    campaign=bulk_session.group.campaign,
                    bulk=True,
                )
                published_count += 1
            if published_count:
                messages.success(
                    request,
                    f"{published_count} soutenance(s) ont été publiées et {notified_count} notification(s) ont été créée(s).",
                )
            else:
                messages.info(request, "Aucune soutenance non publiée n’est disponible pour cette sélection.")
            redirect_url = reverse("pilot-defenses")
            if bulk_campaign_id:
                redirect_url += f"?campaign={bulk_campaign_id}"
            return redirect(redirect_url)
        session = get_object_or_404(
            DefenseSession,
            pk=request.POST.get("session_id"),
            group__campaign__in=campaigns,
        )
        redirect_url = reverse("pilot-defenses")
        redirect_params = []
        if selected_campaign:
            redirect_params.append(f"campaign={selected_campaign}")
        if selected_status:
            redirect_params.append(f"status={selected_status}")
        if action != "delete_session" and request.POST.get("session_id"):
            redirect_params.append(f"open={request.POST.get('session_id')}")
        if redirect_params:
            redirect_url += "?" + "&".join(redirect_params)
        if action == "update_session":
            if _defense_is_finalized(session):
                messages.error(request, "Cette soutenance est verrouillée automatiquement car les résultats sont publiés.")
            else:
                form = PilotDefenseSessionForm(request.POST, instance=session)
                if form.is_valid():
                    form.save()
                    messages.success(request, "La soutenance a été mise à jour.")
                else:
                    validation_errors = []
                    for field_errors in form.errors.values():
                        validation_errors.extend(str(error) for error in field_errors)
                    details = " ".join(validation_errors)
                    messages.error(
                        request,
                        "La modification n’a pas été enregistrée." + (f" {details}" if details else " Vérifiez les dates, le mode et la salle de la soutenance."),
                    )
        elif action == "publish_session":
            if _defense_is_finalized(session):
                messages.error(request, "Cette soutenance est verrouillée automatiquement car les résultats sont publiés.")
            else:
                session.status = DefenseSession.Status.PUBLISHED
                session.published_at = timezone.now()
                session.save(update_fields=["status", "published_at"])
                notified = _notify_defense_published(session)
                record_audit(request.user, "DEFENSE_PUBLISHED", session, campaign=session.group.campaign, notifications=notified)
                messages.success(request, "La soutenance a été publiée et les personnes concernées ont été notifiées.")
        elif action == "toggle_lock":
            messages.error(request, "Le verrouillage est automatique après la publication des résultats.")
        elif action == "delete_session":
            if _defense_is_finalized(session) or session.status == DefenseSession.Status.PUBLISHED:
                messages.error(request, "Une soutenance publiée ne peut pas être supprimée. Modifiez plutôt son créneau avant la publication des résultats.")
            else:
                session.delete()
                messages.success(request, "La soutenance a été supprimée.")
        elif action == "add_jury":
            if _defense_is_finalized(session):
                messages.error(request, "Cette soutenance est verrouillée automatiquement car les résultats sont publiés.")
            else:
                user_id = (request.POST.get("user_id") or "").strip()
                if not user_id:
                    messages.error(request, "Sélectionnez un membre du jury avant de l’ajouter.")
                else:
                    user = get_object_or_404(
                        get_user_model(),
                        pk=user_id,
                        campaignmembership__campaign=session.group.campaign,
                        campaignmembership__role=CampaignMembership.Role.JURY_MEMBER,
                    )
                    try:
                        DefenseJuryMember.objects.create(session=session, user=user, role=DefenseJuryMember.Role.JURY_MEMBER)
                        messages.success(request, f"{user.get_full_name() or user.username} a été ajouté au jury.")
                    except ValidationError as error:
                        messages.error(request, " ".join(error.messages))
        elif action == "remove_jury":
            if _defense_is_finalized(session):
                messages.error(request, "Cette soutenance est verrouillée automatiquement car les résultats sont publiés.")
            else:
                member = get_object_or_404(DefenseJuryMember, pk=request.POST.get("member_id"), session=session)
                if member.role == DefenseJuryMember.Role.TUTOR:
                    messages.error(request, "Le tuteur ajouté automatiquement ne peut pas être retiré du jury.")
                else:
                    member.delete()
                    messages.success(request, "Le membre a été retiré du jury.")
        elif action == "set_responsible":
            if _defense_is_finalized(session):
                messages.error(request, "Cette soutenance est verrouillée automatiquement car les résultats sont publiés.")
            else:
                member = get_object_or_404(DefenseJuryMember, pk=request.POST.get("member_id"), session=session)
                try:
                    with transaction.atomic():
                        DefenseJuryMember.objects.filter(session=session, is_evaluation_responsible=True).update(is_evaluation_responsible=False)
                        member.is_evaluation_responsible = True
                        member.save()
                    messages.success(request, "Le responsable de l’évaluation a été désigné.")
                except ValidationError as error:
                    messages.error(request, " ".join(error.messages))
        else:
            messages.error(request, "Action inconnue.")
        return redirect(redirect_url)

    status_choices = DefenseSession.Status.choices
    open_session_id = request.GET.get("open") or ""
    sessions = list(sessions.order_by("starts_at", "group__identifier"))
    for index, session in enumerate(sessions):
        session.is_open = str(session.pk) == str(open_session_id) or (not open_session_id and index == 0)
        session.finalized = _defense_is_finalized(session)
        session.eligible_jury_users = get_user_model().objects.filter(
            campaignmembership__campaign=session.group.campaign,
            campaignmembership__role=CampaignMembership.Role.JURY_MEMBER,
        ).exclude(defense_juries__session=session).order_by("last_name", "first_name", "username")
        session.edit_form = PilotDefenseSessionForm(instance=session)
    unpublished_sessions = DefenseSession.objects.filter(
        group__campaign__in=campaigns,
        status__in=[DefenseSession.Status.DRAFT, DefenseSession.Status.SCHEDULED],
    )
    if selected_campaign:
        unpublished_sessions = unpublished_sessions.filter(group__campaign_id=selected_campaign)
    return render(request, "projects/pilot_defenses.html", {
        "campaigns": campaigns,
        "selected_campaign": str(selected_campaign or ""),
        "selected_status": selected_status,
        "status_choices": status_choices,
        "create_form": create_form,
        "unpublished_count": unpublished_sessions.count(),
        "sessions": sessions,
    })

@login_required(login_url="/login/")
def pilot_topics(request):
    campaigns = _pilot_campaign_queryset(request.user)
    if not campaigns.exists() and not request.user.is_superuser:
        raise PermissionDenied("Aucune campagne ne vous est affectée.")
    selected_campaign_id = request.GET.get("campaign") or ""
    scoped_campaigns = campaigns
    if selected_campaign_id:
        selected_campaign = campaigns.filter(pk=selected_campaign_id).first()
        if selected_campaign:
            scoped_campaigns = campaigns.filter(pk=selected_campaign.pk)
        else:
            selected_campaign_id = ""
    topics = list(
        Topic.objects.filter(campaign__in=scoped_campaigns)
        .select_related("campaign", "tutor", "requested_tutor", "proposed_by_group")
        .prefetch_related(
            Prefetch("assignments", queryset=TopicAssignment.objects.select_related("group"), to_attr="pilot_assignments"),
            Prefetch("reservations", queryset=TopicReservation.objects.select_related("group"), to_attr="pilot_reservations"),
        )
        .order_by("campaign__academic_year", "campaign__name", "-updated_at", "title")
    )
    for topic in topics:
        topic.pilot_group = topic.proposed_by_group or (
            topic.pilot_assignments[0].group if topic.pilot_assignments else None
        )
        topic.available_tutors = get_user_model().objects.filter(
            campaignmembership__campaign=topic.campaign,
            campaignmembership__role=CampaignMembership.Role.TUTOR,
        ).distinct().order_by("last_name", "first_name", "username")
    return render(request, "projects/pilot_topics.html", {
        "campaigns": campaigns,
        "selected_campaign": str(selected_campaign_id),
        "topics": topics,
        "topic_count": len(topics),
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
    })


@login_required(login_url="/login/")
def pilot_topic_detail(request, topic_id):
    topic = get_object_or_404(
        Topic.objects.select_related("campaign", "tutor"),
        pk=topic_id,
        kind=Topic.Kind.TUTOR_CATALOG,
    )
    if not _pilot_can_access_campaign(request.user, topic.campaign):
        raise PermissionDenied("Vous ne pouvez consulter que les sujets de vos campagnes.")
    return render(request, "projects/pilot_topic_detail.html", {"topic": topic})


def _notify_topic_validation(topic):
    group = topic.proposed_by_group
    if not group:
        return 0
    recipient_ids = set(group.members.values_list("user_id", flat=True))
    if topic.tutor_id:
        recipient_ids.add(topic.tutor_id)
    if not recipient_ids:
        return 0
    users = get_user_model().objects.filter(pk__in=recipient_ids)
    notifications = []
    for user in users:
        if user.pk == topic.tutor_id:
            link = f"/tutor/topics/{topic.id}/"
            message = f"Le projet « {topic.title} » du groupe {group} a été validé. Vous êtes le tuteur affecté."
        else:
            link = f"/student/topics/{topic.id}/"
            message = f"Le projet « {topic.title} » de votre groupe a été validé par le pilote. Le tuteur affecté est {topic.tutor.get_full_name() or topic.tutor.username}."
        notifications.append(Notification(
            recipient=user,
            campaign=topic.campaign,
            title="Projet validé par le pilote",
            message=message,
            priority=Notification.Priority.HIGH,
            mandatory=True,
            link=link,
        ))
    Notification.objects.bulk_create(notifications)
    _send_optional_notification_emails(notifications)
    return len(notifications)


def _notify_tutor_reassignment(topic, previous_tutor, new_tutor):
    assignment = topic.assignments.select_related("group").first()
    group = topic.proposed_by_group or (assignment.group if assignment else None)
    if group is None:
        return 0

    recipient_messages = {}
    if previous_tutor and previous_tutor.pk != new_tutor.pk:
        recipient_messages[previous_tutor.pk] = (
            "Votre encadrement a été remplacé.",
            "Vous n’êtes plus le tuteur affecté au projet "
            f"« {topic.title} » du groupe {group}.",
            "",
        )
    recipient_messages[new_tutor.pk] = (
        "Vous êtes le nouveau tuteur affecté",
        f"Vous êtes maintenant le tuteur du projet « {topic.title} » du groupe {group}.",
        f"/tutor/topics/{topic.id}/",
    )
    student_link = (
        f"/student/topics/{topic.id}/"
        if topic.kind == Topic.Kind.STUDENT_PROPOSAL
        else f"/student/catalog/topics/{topic.id}/"
    )
    for student_id in group.members.values_list("user_id", flat=True):
        recipient_messages[student_id] = (
            "Changement de tuteur",
            f"Le tuteur du projet « {topic.title} » de votre groupe a été remplacé. "
            f"Le nouveau tuteur est {new_tutor.get_full_name() or new_tutor.username}.",
            student_link,
        )

    users = get_user_model().objects.filter(pk__in=recipient_messages)
    notifications = [
        Notification(
            recipient=user,
            campaign=topic.campaign,
            title=recipient_messages[user.pk][0],
            message=recipient_messages[user.pk][1],
            priority=Notification.Priority.HIGH,
            mandatory=True,
            link=recipient_messages[user.pk][2],
        )
        for user in users
    ]
    Notification.objects.bulk_create(notifications)
    _send_optional_notification_emails(notifications)
    return len(notifications)


def _notify_tutor_topic_available(topic):
    if not topic.tutor_id:
        return 0
    _create_notification(
        recipient=topic.tutor,
        campaign=topic.campaign,
        title="Sujet validé par le pilote",
        message=f"Votre sujet « {topic.title} » a été validé et est maintenant disponible dans le catalogue.",
        priority=Notification.Priority.NORMAL,
        link=f"/tutor/topics/{topic.id}/",
    )
    return 1


@login_required(login_url="/login/")
def pilot_topic_action(request, topic_id):
    if request.method != "POST":
        return redirect("pilot-topics")
    topic = get_object_or_404(
        Topic.objects.select_related("campaign", "tutor"),
        pk=topic_id,
        kind__in=[Topic.Kind.TUTOR_CATALOG, Topic.Kind.STUDENT_PROPOSAL],
    )
    if not _pilot_can_access_campaign(request.user, topic.campaign):
        raise PermissionDenied("Vous ne pouvez traiter que les sujets de vos campagnes.")
    if topic.campaign.is_archived:
        messages.error(request, "Une campagne archivee est en lecture seule.")
        return redirect("pilot-topics")
    action = request.POST.get("action")
    notes = request.POST.get("review_notes", "").strip()
    if action == "change_tutor":
        if topic.status != Topic.Status.ASSIGNED:
            messages.error(request, "Seul un sujet déjà attribué peut changer de tuteur.")
        else:
            tutor_id = request.POST.get("tutor_id")
            tutor = get_object_or_404(get_user_model(), pk=tutor_id) if tutor_id else None
            previous_tutor = topic.tutor
            try:
                topic.validate_tutor(tutor)
                topic.tutor = tutor
                topic.full_clean()
                topic.save(update_fields=["tutor", "updated_at"])
            except ValidationError as error:
                messages.error(request, "Le changement de tuteur est impossible : " + " ".join(error.messages))
            else:
                notified_count = _notify_tutor_reassignment(topic, previous_tutor, tutor)
                record_audit(
                    request.user,
                    "TOPIC_TUTOR_CHANGED",
                    topic,
                    previous_tutor=str(previous_tutor or ""),
                    new_tutor=str(tutor or ""),
                    notified_count=notified_count,
                )
                messages.success(
                    request,
                    f"Le tuteur du groupe a été remplacé. {notified_count} notification(s) interne(s) ont été créée(s).",
                )
        return redirect("pilot-tutor-assignments")
    if topic.status not in {Topic.Status.DRAFT, Topic.Status.TO_CORRECT}:
        messages.error(request, "Ce sujet a déjà été traité.")
        return redirect("pilot-topics")
    if action == "validate":
        try:
            if topic.kind == Topic.Kind.STUDENT_PROPOSAL:
                tutor_id = request.POST.get("tutor_id") or topic.requested_tutor_id
                tutor = get_object_or_404(
                    get_user_model(),
                    pk=tutor_id,
                ) if tutor_id else None
                topic.student_revision_pending = False
                topic.confirm_student_proposal(topic.proposed_by_group, tutor=tutor)
                notified_count = _notify_topic_validation(topic)
                record_audit(request.user, "STUDENT_TOPIC_VALIDATED", topic, tutor=str(tutor or ""), notified_count=notified_count)
                messages.success(request, f"La proposition étudiante a été validée et affectée au tuteur. {notified_count} notification(s) interne(s) ont été créée(s).")
            else:
                topic.status = Topic.Status.AVAILABLE
                topic.tutor_revision_pending = False
                topic.full_clean()
                topic.save(update_fields=["status", "tutor_revision_pending", "updated_at"])
                notified_count = _notify_tutor_topic_available(topic)
                record_audit(request.user, "TOPIC_VALIDATED", topic, notified_count=notified_count)
                messages.success(request, "Le sujet a été validé et est maintenant disponible pour les groupes.")
        except ValidationError as error:
            messages.error(request, "Le sujet ne peut pas être validé : " + " ".join(error.messages))
    elif action == "request_correction":
        if not notes:
            messages.error(request, "Une remarque est obligatoire pour demander une correction.")
        else:
            topic.status = Topic.Status.TO_CORRECT
            topic.review_notes = notes
            topic.tutor_revision_pending = False
            topic.student_revision_pending = False
            try:
                topic.full_clean()
                topic.save(update_fields=[
                    "status",
                    "review_notes",
                    "tutor_revision_pending",
                    "student_revision_pending",
                    "updated_at",
                ])
            except ValidationError as error:
                messages.error(request, "Le retour en correction est impossible : " + " ".join(error.messages))
            else:
                record_audit(request.user, "TOPIC_CORRECTION_REQUESTED", topic, review_notes=notes)
                target_link = reverse("student-topic-detail", kwargs={"topic_id": topic.pk}) if topic.kind == Topic.Kind.STUDENT_PROPOSAL else reverse("tutor-topic-detail", kwargs={"topic_id": topic.pk})
                _notify_topic_review(
                    topic,
                    "Sujet à corriger",
                    f"Le pilote demande des corrections pour le sujet « {topic.title} ». Remarque : {notes}",
                    target_link,
                )
                messages.success(request, "Le sujet a été retourné au tuteur pour correction.")
    elif action == "refuse":
        if not notes:
            messages.error(request, "Une justification est obligatoire pour refuser un sujet.")
        else:
            topic.status = Topic.Status.REFUSED
            topic.review_notes = notes
            topic.tutor_revision_pending = False
            topic.student_revision_pending = False
            try:
                topic.full_clean()
                topic.save(update_fields=[
                    "status",
                    "review_notes",
                    "tutor_revision_pending",
                    "student_revision_pending",
                    "updated_at",
                ])
            except ValidationError as error:
                messages.error(request, "Le refus est impossible : " + " ".join(error.messages))
            else:
                record_audit(request.user, "TOPIC_REFUSED", topic, review_notes=notes)
                target_link = reverse("student-topic-detail", kwargs={"topic_id": topic.pk}) if topic.kind == Topic.Kind.STUDENT_PROPOSAL else reverse("tutor-topic-detail", kwargs={"topic_id": topic.pk})
                _notify_topic_review(
                    topic,
                    "Sujet refusé",
                    f"Le sujet « {topic.title} » a été refusé par le pilote. Motif : {notes}",
                    target_link,
                )
                messages.success(request, "Le sujet a été refusé.")
    else:
        messages.error(request, "Action inconnue.")
    return redirect("pilot-topics")



@login_required(login_url="/login/")
def pilot_deliverables(request):
    campaigns = _pilot_campaign_queryset(request.user)
    if not campaigns.exists() and not request.user.is_superuser:
        raise PermissionDenied("Aucune campagne ne vous est affectée.")
    selected_campaign_id = request.GET.get("campaign") or ""
    submissions = DeliverableSubmission.objects.filter(
        group__campaign__in=campaigns,
        status__in=[
            DeliverableSubmission.Status.SUBMITTED,
            DeliverableSubmission.Status.ACCEPTED,
            DeliverableSubmission.Status.REFUSED,
        ],
    ).select_related(
        "group",
        "group__campaign",
        "definition",
    ).order_by("-submitted_at", "-pk")
    if selected_campaign_id:
        submissions = submissions.filter(group__campaign_id=selected_campaign_id)
    return render(request, "projects/pilot_deliverables.html", {
        "campaigns": campaigns.order_by("-academic_year", "name"),
        "selected_campaign_id": str(selected_campaign_id),
        "submissions": submissions,
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
    })

@login_required(login_url="/login/")
def pilot_group_overview(request):
    campaigns = _pilot_campaign_queryset(request.user)
    if not campaigns.exists() and not request.user.is_superuser:
        raise PermissionDenied("Aucune campagne ne vous est affectée.")
    selected_campaign_id = request.GET.get("campaign") or ""
    selected_campaign = None
    scoped_campaigns = campaigns
    if selected_campaign_id:
        selected_campaign = campaigns.filter(pk=selected_campaign_id).first()
        if selected_campaign:
            scoped_campaigns = campaigns.filter(pk=selected_campaign.pk)
        else:
            selected_campaign_id = ""
    groups = list(ProjectGroup.objects.filter(
        campaign__in=scoped_campaigns,
    ).annotate(
        member_total=Count("members", distinct=True),
        confirmed_total=Count("members", filter=Q(members__confirmed=True), distinct=True),
    ).select_related("campaign").prefetch_related(
        "members__user",
        "topic_assignments__topic__tutor",
        "topic_reservations__topic__tutor",
        "proposed_topics__tutor",
    ).order_by("campaign__academic_year", "campaign__name", "identifier"))
    now = timezone.now()
    for group in groups:
        group.active_reservation = next(
            (reservation for reservation in group.topic_reservations.all() if reservation.expires_at > now),
            None,
        )
        group.pending_topic_review = any(
            topic.status in {Topic.Status.DRAFT, Topic.Status.TO_CORRECT}
            for topic in group.proposed_topics.all()
        )
        group.has_project = bool(
            next(iter(group.topic_assignments.all()), None)
            or next(iter(group.proposed_topics.all()), None)
        )
        group.needs_follow_up = (
            group.finalized_at is None
            or group.active_reservation is not None
            or group.pending_topic_review
        )
    finalized_groups = [group for group in groups if not group.needs_follow_up]
    groups_in_progress = [group for group in groups if group.needs_follow_up]
    students_without_group = []
    memberships = CampaignMembership.objects.filter(
        campaign__in=scoped_campaigns,
        role=CampaignMembership.Role.STUDENT,
    ).select_related("campaign", "user").order_by("campaign__academic_year", "user__last_name", "user__first_name", "user__username")
    for membership in memberships:
        if not GroupMembership.objects.filter(
            user=membership.user,
            group__campaign=membership.campaign,
        ).exists():
            students_without_group.append(membership)
    return render(request, "projects/pilot_group_overview.html", {
        "campaigns": campaigns,
        "selected_campaign": selected_campaign,
        "selected_campaign_id": str(selected_campaign_id),
        "finalized_groups": finalized_groups,
        "groups_in_progress": groups_in_progress,
        "students_without_group": students_without_group,
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
    })


@login_required(login_url="/login/")
def pilot_group_detail(request, group_id):
    campaigns = _pilot_campaign_queryset(request.user)
    if not campaigns.exists() and not request.user.is_superuser:
        raise PermissionDenied("Aucune campagne ne vous est affectée.")
    group = get_object_or_404(
        ProjectGroup.objects.select_related("campaign"),
        pk=group_id,
        campaign__in=campaigns,
    )

    def parse_datetime(value):
        if not value:
            return None
        parsed = datetime.fromisoformat(value)
        if timezone.is_naive(parsed):
            parsed = timezone.make_aware(parsed, timezone.get_current_timezone())
        return parsed

    def save_audit(action, section, **details):
        record_audit(
            request.user,
            action,
            group,
            campaign=group.campaign,
            section=section,
            **details,
        )

    if request.method == "POST":
        action = request.POST.get("action")
        section = request.POST.get("section", "group")
        try:
            with transaction.atomic():
                if action == "update_group":
                    old_values = {
                        "name": group.name,
                        "finalized_at": group.finalized_at.isoformat() if group.finalized_at else None,
                        "pedagogically_validated_at": group.pedagogically_validated_at.isoformat() if group.pedagogically_validated_at else None,
                    }
                    group.name = request.POST.get("name", "").strip()
                    group.finalized_at = parse_datetime(request.POST.get("finalized_at"))
                    group.pedagogically_validated_at = parse_datetime(request.POST.get("pedagogically_validated_at"))
                    group.full_clean()
                    group.save(update_fields=("name", "finalized_at", "pedagogically_validated_at"))
                    save_audit("PILOT_GROUP_DOSSIER_UPDATED", "group", before=old_values, after={
                        "name": group.name,
                        "finalized_at": group.finalized_at.isoformat() if group.finalized_at else None,
                        "pedagogically_validated_at": group.pedagogically_validated_at.isoformat() if group.pedagogically_validated_at else None,
                    })
                    messages.success(request, "Les informations du groupe ont été enregistrées.")

                elif action == "update_members":
                    members = list(group.members.select_related("user"))
                    changed = []
                    for membership in members:
                        confirmed = f"confirmed_{membership.pk}" in request.POST
                        if membership.confirmed != confirmed:
                            membership.confirmed = confirmed
                            membership.save(update_fields=("confirmed",))
                            changed.append({"user_id": membership.user_id, "confirmed": confirmed})
                    save_audit("PILOT_GROUP_DOSSIER_UPDATED", "members", changes=changed)
                    messages.success(request, "Les confirmations des membres ont été enregistrées.")

                elif action == "update_topic":
                    topic = get_object_or_404(
                        Topic.objects.filter(
                            Q(assignments__group=group)
                            | Q(proposed_by_group=group)
                            | Q(reservations__group=group)
                        ).distinct(),
                        pk=request.POST.get("topic_id"),
                        campaign=group.campaign,
                    )
                    topic.title = request.POST.get("title", "").strip()
                    topic.description = request.POST.get("description", "").strip()
                    topic.review_notes = request.POST.get("review_notes", "").strip()
                    topic.status = request.POST.get("status", topic.status)
                    tutor_id = request.POST.get("tutor_id") or None
                    topic.tutor_id = tutor_id
                    if topic.tutor_id:
                        topic.validate_tutor(topic.tutor)
                    topic.full_clean()
                    has_group_assignment = TopicAssignment.objects.filter(topic=topic, group=group).exists()
                    has_group_reservation = TopicReservation.objects.filter(
                        topic=topic, group=group, expires_at__gt=timezone.now()
                    ).exists()
                    if topic.status == Topic.Status.ASSIGNED and not has_group_assignment:
                        raise ValidationError("Un sujet ne peut être marqué attribué que si son affectation à ce groupe existe.")
                    if topic.status == Topic.Status.RESERVED and not has_group_reservation:
                        raise ValidationError("Un sujet ne peut être marqué réservé que si sa réservation active existe pour ce groupe.")
                    topic.save()
                    save_audit("PILOT_GROUP_DOSSIER_UPDATED", "topic", topic_id=topic.pk, status=topic.status, tutor_id=topic.tutor_id)
                    messages.success(request, "Le sujet a été enregistré.")

                elif action == "update_meeting":
                    meeting = get_object_or_404(ProjectMeeting, pk=request.POST.get("meeting_id"), group=group)
                    meeting.proposed_start = parse_datetime(request.POST.get("proposed_start"))
                    meeting.proposed_end = parse_datetime(request.POST.get("proposed_end"))
                    meeting.confirmed_start = parse_datetime(request.POST.get("confirmed_start"))
                    meeting.confirmed_end = parse_datetime(request.POST.get("confirmed_end"))
                    meeting.agenda = request.POST.get("agenda", "").strip()
                    meeting.status = request.POST.get("status", meeting.status)
                    for field_name in ("work_completed", "difficulties", "decisions", "next_actions", "documents", "tutor_observations", "pilot_review_notes"):
                        setattr(meeting, field_name, request.POST.get(field_name, "").strip())
                    meeting.full_clean()
                    meeting.save()
                    save_audit("PILOT_GROUP_DOSSIER_UPDATED", "meeting", meeting_id=meeting.pk, status=meeting.status)
                    messages.success(request, "La réunion a été enregistrée.")

                elif action == "update_deliverable":
                    submission = get_object_or_404(
                        DeliverableSubmission.objects.select_related("definition"),
                        pk=request.POST.get("submission_id"),
                        group=group,
                    )
                    submission.status = request.POST.get("status", submission.status)
                    submission.comments = request.POST.get("comments", "").strip()
                    submission.external_url = request.POST.get("external_url", "").strip()
                    if request.FILES.get("file"):
                        submission.file = request.FILES["file"]
                    submission.save()
                    save_audit("PILOT_GROUP_DOSSIER_UPDATED", "deliverable", submission_id=submission.pk, status=submission.status)
                    messages.success(request, "Le livrable a été enregistré.")

                elif action == "update_defense":
                    defense = get_object_or_404(DefenseSession, pk=request.POST.get("defense_id"), group=group)
                    if _defense_is_finalized(defense):
                        raise ValidationError("Cette soutenance est verrouillée par la publication des résultats.")
                    form = PilotDefenseSessionForm(request.POST, instance=defense)
                    if not form.is_valid():
                        raise ValidationError(" ".join(sum(form.errors.values(), [])))
                    form.save()
                    save_audit("PILOT_GROUP_DOSSIER_UPDATED", "defense", defense_id=defense.pk, status=defense.status)
                    messages.success(request, "La soutenance a été enregistrée.")

                elif action == "update_evaluation":
                    evaluation = get_object_or_404(EvaluationSheet, pk=request.POST.get("evaluation_id"), group=group)
                    if evaluation.status == EvaluationSheet.Status.VALIDATED:
                        raise ValidationError("Une fiche validée définitivement doit être rouverte avant modification.")
                    form = JuryEvaluationForm(request.POST, instance=evaluation)
                    if not form.is_valid():
                        raise ValidationError(" ".join(sum(form.errors.values(), [])))
                    form.save()
                    save_audit("PILOT_GROUP_DOSSIER_UPDATED", "evaluation", evaluation_id=evaluation.pk, status=evaluation.status)
                    messages.success(request, "La fiche d’évaluation a été enregistrée.")
                else:
                    raise ValidationError("Action de dossier inconnue.")
        except (ValidationError, ValueError) as error:
            error_messages = getattr(error, "messages", [str(error)])
            messages.error(request, " ".join(str(message) for message in error_messages))
        return redirect(f"{reverse('pilot-group-detail', kwargs={'group_id': group.pk})}?open={section}")

    members = list(group.members.select_related("user"))
    topics = list(
        Topic.objects.filter(
            Q(assignments__group=group)
            | Q(proposed_by_group=group)
            | Q(reservations__group=group)
        ).distinct().select_related("tutor", "requested_tutor", "proposed_by_group")
    )
    meetings = list(group.meetings.select_related("definition").prefetch_related("attendances__user"))
    submissions = list(group.deliverable_submissions.select_related("definition"))
    defenses = list(
        DefenseSession.objects.filter(group=group)
        .select_related("group")
        .prefetch_related("jury_members__user")
        .order_by("starts_at", "pk")
    )
    evaluations = list(
        EvaluationSheet.objects.filter(group=group)
        .select_related("session")
        .prefetch_related("adjustments__student")
        .order_by("-session__starts_at", "-pk")
    )
    evaluation = evaluations[0] if evaluations else None
    evaluation_by_session = {item.session_id: item for item in evaluations if item.session_id}
    for defense in defenses:
        defense.dossier_evaluation = evaluation_by_session.get(defense.pk)
    for current_evaluation in evaluations:
        if current_evaluation.session and current_evaluation.session.is_retake:
            participant_users = [
                item.membership.user
                for item in current_evaluation.session.participant_memberships()
            ]
        else:
            participant_users = [member.user for member in members]
        adjustment_by_student = {
            item.student_id: item for item in current_evaluation.adjustments.all()
        }
        current_evaluation.dossier_results = [
            {
                "student": student,
                "adjustment": adjustment_by_student.get(student.pk),
                "grade": (
                    adjustment_by_student[student.pk].individual_grade
                    if student.pk in adjustment_by_student
                    else current_evaluation.collective_grade
                ),
            }
            for student in participant_users
        ]
    topic_ids = [topic.pk for topic in topics]
    meeting_ids = [meeting.pk for meeting in meetings]
    submission_ids = [submission.pk for submission in submissions]
    defense_ids = [item.pk for item in defenses]
    evaluation_ids = [item.pk for item in evaluations]
    audit_filter = Q(object_type="ProjectGroup", object_id=str(group.pk))
    for object_type, ids in ((
        "Topic", topic_ids,
    ), (
        "ProjectMeeting", meeting_ids,
    ), (
        "DeliverableSubmission", submission_ids,
    ), (
        "DefenseSession", defense_ids,
    ), (
        "EvaluationSheet", evaluation_ids,
    )):
        if ids:
            audit_filter |= Q(object_type=object_type, object_id__in=[str(item) for item in ids])
    audit_events = AuditEvent.objects.filter(campaign=group.campaign).filter(audit_filter).select_related("actor").order_by("-created_at")[:100]
    return render(request, "projects/pilot_group_dossier.html", {
        "group": group,
        "members": members,
        "topics": topics,
        "meetings": meetings,
        "submissions": submissions,
        "defenses": defenses,
        "evaluations": evaluations,
        "defense": defenses[0] if defenses else None,
        "evaluation": evaluation,
        "audit_events": audit_events,
        "tutor_candidates": get_user_model().objects.filter(
            campaignmembership__campaign=group.campaign,
            campaignmembership__role=CampaignMembership.Role.TUTOR,
        ).distinct().order_by("last_name", "first_name", "username"),
        "topic_status_choices": Topic.Status.choices,
        "meeting_status_choices": ProjectMeeting.Status.choices,
        "submission_status_choices": DeliverableSubmission.Status.choices,
        "open_section": request.GET.get("open", "group"),
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
    })

@login_required(login_url="/login/")
def pilot_dashboard(request):
    is_platform_admin = PlatformMembership.objects.filter(
        user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True
    ).exists()
    if not request.user.is_superuser and not is_platform_admin and not CampaignMembership.objects.filter(
        user=request.user, role=CampaignMembership.Role.PILOT
    ).exists():
        raise PermissionDenied("Cet espace est reserve aux pilotes.")
    campaigns = Campaign.objects.filter(
        memberships__user=request.user,
        memberships__role=CampaignMembership.Role.PILOT,
    ).distinct()
    if request.user.is_superuser or is_platform_admin:
        campaigns = Campaign.objects.all()
    groups = ProjectGroup.objects.filter(campaign__in=campaigns)
    topics_to_review = Topic.objects.filter(
        campaign__in=campaigns,
        status__in=[Topic.Status.DRAFT, Topic.Status.TO_CORRECT],
    )
    tutor_topics_to_review = topics_to_review.filter(
        kind=Topic.Kind.TUTOR_CATALOG,
    ).select_related("campaign", "tutor")
    student_topics_to_review = topics_to_review.filter(
        kind=Topic.Kind.STUDENT_PROPOSAL,
    ).select_related("campaign", "proposed_by_group", "requested_tutor")
    for topic in student_topics_to_review:
        topic.available_tutors = get_user_model().objects.filter(
            campaignmembership__campaign=topic.campaign,
            campaignmembership__role=CampaignMembership.Role.TUTOR,
        ).distinct().order_by("last_name", "first_name", "username")
    pending_evaluations = EvaluationSheet.objects.filter(
        group__campaign__in=campaigns,
        status=EvaluationSheet.Status.VALIDATED,
        published_at__isnull=True,
    )
    groups_to_follow = groups.filter(finalized_at__isnull=True).count()
    meetings_to_follow = ProjectMeeting.objects.filter(
        group__campaign__in=campaigns,
        status__in=[ProjectMeeting.Status.PROPOSED, ProjectMeeting.Status.ALTERNATIVE_PROPOSED, ProjectMeeting.Status.REPORT_SUBMITTED],
    ).count()
    deliverables_to_follow = DeliverableSubmission.objects.filter(
        group__campaign__in=campaigns,
        status=DeliverableSubmission.Status.SUBMITTED,
    ).count()
    submitted_evaluation_count = EvaluationSheet.objects.filter(
        group__campaign__in=campaigns,
        status=EvaluationSheet.Status.SUBMITTED,
    ).count()
    upcoming_defenses = DefenseSession.objects.filter(
        group__campaign__in=campaigns,
        ends_at__gte=timezone.now(),
    ).exclude(
        status=DefenseSession.Status.COMPLETED,
    ).select_related("group").order_by("starts_at")[:5]
    return render(request, "projects/pilot_dashboard.html", {
        "campaigns": campaigns,
        "group_count": groups.count(),
        "topic_review_count": topics_to_review.count(),
        "tutor_topics_to_review": tutor_topics_to_review,
        "student_topics_to_review": student_topics_to_review,
        "assigned_topic_count": Topic.objects.filter(
            campaign__in=campaigns,
            status=Topic.Status.ASSIGNED,
        ).count(),
        "pending_evaluation_count": pending_evaluations.count(),
        "groups_to_follow": groups_to_follow,
        "meetings_to_follow": meetings_to_follow,
        "deliverables_to_follow": deliverables_to_follow,
        "submitted_evaluation_count": submitted_evaluation_count,
        "upcoming_defenses": upcoming_defenses,
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
        "can_manage_application_settings": request.user.is_superuser or PlatformMembership.objects.filter(user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True).exists(),
    })


@login_required(login_url="/login/")
def pilot_meeting_tracking(request):
    all_pilot_campaigns = _pilot_campaign_queryset(request.user)
    if not all_pilot_campaigns.exists() and not request.user.is_superuser and not PlatformMembership.objects.filter(
        user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True
    ).exists():
        raise PermissionDenied("Cet espace est réservé aux pilotes.")
    selected_campaign_id = request.GET.get("campaign")
    selected_campaign = None
    pilot_campaigns = all_pilot_campaigns
    if selected_campaign_id:
        selected_campaign = all_pilot_campaigns.filter(pk=selected_campaign_id).first()
        if selected_campaign:
            pilot_campaigns = all_pilot_campaigns.filter(pk=selected_campaign.pk)
    meetings = ProjectMeeting.objects.filter(
        group__campaign__in=pilot_campaigns,
    ).select_related("group", "group__campaign", "definition").order_by("confirmed_start", "proposed_start")
    reports_to_review = meetings.filter(status=ProjectMeeting.Status.REPORT_SUBMITTED)
    processed_meetings = meetings.filter(status__in=[
        ProjectMeeting.Status.VALIDATED,
        ProjectMeeting.Status.REPORT_TO_CORRECT,
        ProjectMeeting.Status.CANCELLED,
    ])

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "cancel_meeting":
            meeting = get_object_or_404(
                ProjectMeeting,
                pk=request.POST.get("meeting_id"),
                group__campaign__in=pilot_campaigns,
            )
            reason = request.POST.get("cancellation_reason", "").strip()
            if meeting.status not in {
                ProjectMeeting.Status.PROPOSED,
                ProjectMeeting.Status.ALTERNATIVE_PROPOSED,
                ProjectMeeting.Status.ACCEPTED,
            }:
                messages.error(request, "Seul un créneau qui n’a pas encore fait l’objet d’un compte rendu peut être annulé.")
            elif not reason:
                messages.error(request, "Un motif est obligatoire pour annuler la réunion.")
            else:
                meeting.status = ProjectMeeting.Status.CANCELLED
                meeting.cancellation_reason = reason
                meeting.save()
                _notify_meeting_users(
                    meeting,
                    "Réunion annulée",
                    f"La réunion « {meeting.definition.title if meeting.definition_id else 'Réunion supplémentaire'} » du groupe {meeting.group} a été annulée par le pilote. Motif : {reason}",
                    "/student/tracking/",
                    priority=Notification.Priority.HIGH,
                )
                messages.success(request, "La réunion a été annulée. Un nouveau créneau peut maintenant être proposé.")
            return redirect(
                f"{reverse('pilot-meeting-tracking')}?campaign={meeting.group.campaign_id}"
            )
        messages.error(request, "Les comptes rendus étudiants sont traités dans l’espace tuteur.")
        return redirect("pilot-meeting-tracking")

    meeting_list = list(meetings.order_by("confirmed_start", "proposed_start"))
    now = timezone.now()
    for meeting in meeting_list:
        if meeting.confirmed_start and meeting.confirmed_start <= now and meeting.status == ProjectMeeting.Status.ACCEPTED:
            meeting.follow_up_label = "Réunion passée · compte rendu attendu"
        else:
            meeting.follow_up_label = meeting.get_status_display()

    finalized_groups = list(
        ProjectGroup.objects.filter(
            campaign__in=pilot_campaigns, finalized_at__isnull=False
        ).select_related("campaign").order_by("campaign", "identifier")
    )
    definitions = list(
        MeetingDefinition.objects.filter(campaign__in=pilot_campaigns)
        .select_related("campaign")
        .order_by("campaign", "sequence")
    )
    existing_meeting_keys = set(
        ProjectMeeting.objects.filter(
            group__in=finalized_groups, definition__isnull=False
        ).exclude(status=ProjectMeeting.Status.CANCELLED).values_list("group_id", "definition_id")
    )
    unorganized_meetings = [
        {"group": group, "definition": definition, "tutor": _meeting_tutor_for_group(group)}
        for group in finalized_groups
        for definition in definitions
        if definition.campaign_id == group.campaign_id
        and (group.pk, definition.pk) not in existing_meeting_keys
    ]
    groups_by_id = {group.pk: group for group in finalized_groups}
    for meeting in meeting_list:
        groups_by_id[meeting.group_id] = meeting.group
    tracking_groups = []
    for group in sorted(groups_by_id.values(), key=lambda item: (item.campaign.name, item.identifier)):
        group.tracked_meetings = [meeting for meeting in meeting_list if meeting.group_id == group.pk]
        group.unorganized_meetings = [row for row in unorganized_meetings if row["group"].pk == group.pk]
        if not group.tracked_meetings and not group.unorganized_meetings:
            continue
        group.meeting_count = len(group.tracked_meetings)
        group.unorganized_count = len(group.unorganized_meetings)
        group.report_count = sum(meeting.status == ProjectMeeting.Status.REPORT_SUBMITTED for meeting in group.tracked_meetings)
        tracking_groups.append(group)

    return render(request, "projects/pilot_meeting_tracking.html", {
        "reports_to_review": reports_to_review,
        "processed_meetings": processed_meetings,
        "tracked_meetings": meeting_list,
        "unorganized_meetings": unorganized_meetings,
        "tracking_groups": tracking_groups,
        "filter_campaigns": all_pilot_campaigns.order_by("-academic_year", "name"),
        "selected_campaign": selected_campaign,
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
    })


@login_required(login_url="/login/")
def pilot_tutor_assignments(request):
    is_platform_admin = PlatformMembership.objects.filter(
        user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True
    ).exists()
    if not request.user.is_superuser and not is_platform_admin and not CampaignMembership.objects.filter(
        user=request.user, role=CampaignMembership.Role.PILOT
    ).exists():
        raise PermissionDenied("Cet espace est reserve aux pilotes.")
    campaigns = Campaign.objects.filter(
        memberships__user=request.user,
        memberships__role=CampaignMembership.Role.PILOT,
    ).distinct()
    if request.user.is_superuser or is_platform_admin:
        campaigns = Campaign.objects.all()
    assigned_topics = Topic.objects.filter(
        campaign__in=campaigns,
        status=Topic.Status.ASSIGNED,
    ).select_related("campaign", "proposed_by_group", "requested_tutor", "tutor").prefetch_related(
        "assignments__group",
    )
    for topic in assigned_topics:
        assignment = next(iter(topic.assignments.all()), None)
        topic.assigned_group = topic.proposed_by_group or (assignment.group if assignment else None)
        topic.available_tutors = get_user_model().objects.filter(
            campaignmembership__campaign=topic.campaign,
            campaignmembership__role=CampaignMembership.Role.TUTOR,
        ).distinct().order_by("last_name", "first_name", "username")
    return render(request, "projects/pilot_tutor_assignments.html", {
        "assigned_topics": assigned_topics,
        "is_platform_admin": is_platform_admin or request.user.is_superuser,
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
    })


@login_required(login_url="/login/")
def application_settings(request):
    if not request.user.is_superuser:
        raise PermissionDenied("Les paramètres globaux sont réservés au compte root.")
    setting = ApplicationSetting.current()
    if request.method == "POST":
        form = ApplicationSettingForm(request.POST, request.FILES, instance=setting)
        if form.is_valid():
            setting = form.save(commit=False)
            setting.updated_by = request.user
            setting.save()
            messages.success(request, "Les parametres de l application ont ete enregistres.")
            return redirect("application-settings")
    else:
        form = ApplicationSettingForm(instance=setting)
    return render(request, "projects/application_settings.html", {"form": form, "setting": setting})

def _pilot_can_access_campaign(user, campaign):
    if user.is_superuser or PlatformMembership.objects.filter(
        user=user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True
    ).exists():
        return True
    return CampaignMembership.objects.filter(
        user=user, campaign=campaign, role=CampaignMembership.Role.PILOT
    ).exists()


def _ics_escape(value):
    return str(value or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _meeting_groups_for_user(user):
    if user.is_superuser or PlatformMembership.objects.filter(
        user=user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True
    ).exists():
        return ProjectGroup.objects.all()
    pilot_campaigns = _pilot_campaign_queryset(user)
    if pilot_campaigns.exists():
        return ProjectGroup.objects.filter(campaign__in=pilot_campaigns)
    tutor_campaigns = CampaignMembership.objects.filter(
        user=user, role=CampaignMembership.Role.TUTOR
    ).values("campaign_id")
    tutor_groups = ProjectGroup.objects.filter(
        campaign_id__in=tutor_campaigns,
        topic_assignments__topic__tutor=user,
    )
    student_campaigns = CampaignMembership.objects.filter(
        user=user, role=CampaignMembership.Role.STUDENT
    ).values("campaign_id")
    student_groups = ProjectGroup.objects.filter(
        campaign_id__in=student_campaigns, members__user=user
    )
    return ProjectGroup.objects.filter(
        pk__in=tutor_groups.values("pk")
    ) | ProjectGroup.objects.filter(pk__in=student_groups.values("pk"))


@login_required(login_url="/login/")
def meeting_ics(request):
    groups = _meeting_groups_for_user(request.user).distinct()
    meetings = ProjectMeeting.objects.filter(group__in=groups).select_related(
        "group", "group__campaign", "definition"
    ).order_by("proposed_start")
    organization_name = _ics_escape(ApplicationSetting.current().organization_name)
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0",
        f"PRODID:-//{organization_name}//Project Manager Meetings//FR",
        "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
    ]
    for meeting in meetings:
        if meeting.status in {ProjectMeeting.Status.ACCEPTED, ProjectMeeting.Status.VALIDATED, ProjectMeeting.Status.ALTERNATIVE_PROPOSED} and meeting.confirmed_start and meeting.confirmed_end:
            start_value, end_value = meeting.confirmed_start, meeting.confirmed_end
            slot_label = "Créneau confirmé" if meeting.status != ProjectMeeting.Status.ALTERNATIVE_PROPOSED else "Créneau proposé par le tuteur"
        else:
            start_value, end_value = meeting.proposed_start, meeting.proposed_end
            slot_label = "Créneau proposé"
        if not end_value:
            continue
        start = start_value.astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        end = end_value.astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        title = meeting.definition.title if meeting.definition_id else "Réunion supplémentaire"
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:meeting-{meeting.pk}@esaip-project-manager",
            f"DTSTAMP:{start}", f"DTSTART:{start}", f"DTEND:{end}",
            f"SUMMARY:{_ics_escape(f'{title} - {meeting.group}')}",
            f"DESCRIPTION:{_ics_escape(f'{slot_label}\n{meeting.agenda}\nStatut : {meeting.get_status_display()}')}",
            "END:VEVENT",
        ])
    defenses = DefenseSession.objects.filter(
        Q(group__in=groups) | Q(jury_members__user=request.user)
    ).select_related("group", "group__campaign").distinct().order_by("starts_at")
    if not groups.exists() and not defenses.exists():
        raise PermissionDenied("Aucun événement autorisé pour exporter le calendrier.")
    for session in defenses:
        start = session.starts_at.astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        end = session.ends_at.astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:defense-{session.pk}@esaip-project-manager",
            f"DTSTAMP:{start}", f"DTSTART:{start}", f"DTEND:{end}",
            f"SUMMARY:{_ics_escape(('Soutenance de rattrapage' if session.is_retake else 'Soutenance') + ' - ' + str(session.group))}",
            f"LOCATION:{_ics_escape(session.room or 'Distanciel')}",
            f"DESCRIPTION:{_ics_escape(f'{session.group.campaign.name}\nStatut : {session.get_status_display()}\n{session.meeting_url}')}",
            "END:VEVENT",
        ])
    lines.append("END:VCALENDAR")
    response = HttpResponse("\r\n".join(lines) + "\r\n", content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="agenda-personnel.ics"'
    return response


@login_required(login_url="/login/")
def pilot_defense_ics(request):
    campaigns = _pilot_campaign_queryset(request.user)
    if not campaigns.exists() and not request.user.is_superuser:
        raise PermissionDenied("Cet espace est réservé aux pilotes.")
    sessions = DefenseSession.objects.filter(group__campaign__in=campaigns).select_related("group", "group__campaign")
    selected_campaign_id = request.GET.get("campaign") or ""
    if selected_campaign_id:
        sessions = sessions.filter(group__campaign_id=selected_campaign_id)
    def escape(value):
        return str(value or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
    organization_name = _ics_escape(ApplicationSetting.current().organization_name)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:-//{organization_name}//Project Manager//FR", "CALSCALE:GREGORIAN", "METHOD:PUBLISH"]
    for session in sessions:
        start = session.starts_at.astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        end = session.ends_at.astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        lines.extend(["BEGIN:VEVENT", f"UID:defense-{session.pk}@esaip-project-manager", f"DTSTAMP:{start}", f"DTSTART:{start}", f"DTEND:{end}", f"SUMMARY:{escape(('Soutenance de rattrapage' if session.is_retake else 'Soutenance') + ' - ' + str(session.group))}", f"LOCATION:{escape(session.room or 'Distanciel')}", f"DESCRIPTION:{escape(session.meeting_url or session.group.campaign.name)}", "END:VEVENT"])
    lines.append("END:VCALENDAR")
    response = HttpResponse("\r\n".join(lines) + "\r\n", content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="planning-soutenances.ics"'
    return response

def _pilot_defense_sessions_for_export(request):
    campaigns = _pilot_campaign_queryset(request.user)
    if not campaigns.exists() and not request.user.is_superuser:
        raise PermissionDenied("Cet espace est réservé aux pilotes.")
    sessions = DefenseSession.objects.filter(
        group__campaign__in=campaigns
    ).select_related("group", "group__campaign").prefetch_related("jury_members__user").order_by("starts_at")
    selected_campaign_id = request.GET.get("campaign") or ""
    if selected_campaign_id:
        sessions = sessions.filter(group__campaign_id=selected_campaign_id)
    return sessions


def _export_user_label(user):
    if not user:
        return ""
    return user.get_full_name() or user.username


def _style_export_sheet(sheet, headers):
    sheet.append(headers)
    sheet.freeze_panes = "A2"
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(fill_type="solid", fgColor="2563EB")


def _fit_export_sheet(sheet, maximum=42):
    sheet.auto_filter.ref = sheet.dimensions
    for column in sheet.columns:
        width = min(max(len(str(cell.value or "")) for cell in column) + 2, maximum)
        sheet.column_dimensions[column[0].column_letter].width = max(width, 12)


def _campaign_tutor_export_rows(campaign):
    memberships = list(
        CampaignMembership.objects.filter(
            campaign=campaign,
            role=CampaignMembership.Role.TUTOR,
        ).select_related("user").order_by("user__last_name", "user__first_name", "user__username")
    )
    assignments = list(
        TopicAssignment.objects.filter(
            group__campaign=campaign,
            topic__campaign=campaign,
            topic__tutor__isnull=False,
            topic__status=Topic.Status.ASSIGNED,
        ).select_related("group", "topic", "topic__tutor")
        .order_by("topic__tutor__last_name", "topic__tutor__first_name", "group__identifier")
    )
    assignments_by_tutor = {}
    for assignment in assignments:
        assignments_by_tutor.setdefault(assignment.topic.tutor_id, []).append(assignment)
    rows = []
    for membership in memberships:
        tutor = membership.user
        tutor_assignments = assignments_by_tutor.get(tutor.pk, [])
        capacity = "Non limitée"
        if membership.tutor_capacity_limited:
            capacity = str(membership.tutor_capacity or "")
        if not tutor_assignments:
            rows.append([
                str(campaign), _export_user_label(tutor), tutor.email,
                "Aucun groupe affecté", "", len(tutor_assignments), capacity,
            ])
            continue
        for assignment in tutor_assignments:
            rows.append([
                str(campaign), _export_user_label(tutor), tutor.email,
                str(assignment.group), assignment.topic.title,
                len(tutor_assignments), capacity,
            ])
    return rows


def _campaign_result_export_rows(campaign):
    evaluations = list(
        EvaluationSheet.objects.filter(
            group__campaign=campaign,
            published_at__isnull=False,
        ).select_related("group", "session", "group__campaign").prefetch_related(
            "adjustments__student",
            "group__members__user",
            "session__participants__membership__user",
        ).order_by("group__identifier", "session__starts_at")
    )
    rows = []
    for evaluation in evaluations:
        session = evaluation.session or evaluation.group.defense_session
        memberships = list(session.participant_memberships()) if session else list(evaluation.group.members.select_related("user"))
        adjustments = {adjustment.student_id: adjustment for adjustment in evaluation.adjustments.all()}
        for membership in memberships:
            student = membership.membership.user if hasattr(membership, "membership") else membership.user
            adjustment = adjustments.get(student.pk)
            collective_grade = evaluation.collective_grade
            final_grade = adjustment.individual_grade if adjustment else collective_grade
            rows.append([
                str(campaign), str(evaluation.group), _export_user_label(student), student.email,
                session.get_kind_display() if session else "Soutenance",
                timezone.localtime(session.starts_at).strftime("%d/%m/%Y %H:%M") if session else "",
                f"{collective_grade:.2f}" if collective_grade is not None else "",
                f"{adjustment.adjustment:+.2f}" if adjustment else "0.00",
                f"{final_grade:.2f}" if final_grade is not None else "",
                evaluation.published_at.strftime("%d/%m/%Y %H:%M") if evaluation.published_at else "",
            ])
    return rows


def _campaign_defense_export_rows(campaign):
    sessions = DefenseSession.objects.filter(
        group__campaign=campaign,
    ).select_related("group", "group__campaign").prefetch_related("jury_members__user").order_by("starts_at")
    rows = []
    for session in sessions:
        jury = ", ".join(_export_user_label(member.user) for member in session.jury_members.all())
        rows.append([
            str(campaign), str(session.group), session.get_kind_display(),
            timezone.localtime(session.starts_at).strftime("%d/%m/%Y %H:%M"),
            timezone.localtime(session.ends_at).strftime("%d/%m/%Y %H:%M"),
            session.room or "Distanciel", session.get_mode_display(),
            session.get_status_display(), jury,
        ])
    return rows


@login_required(login_url="/login/")
def pilot_exports(request):
    campaigns = _pilot_campaign_queryset(request.user)
    if not campaigns.exists() and not request.user.is_superuser:
        raise PermissionDenied("Cet espace est réservé aux pilotes.")
    selected_id = request.GET.get("campaign") or ""
    selected_campaign = campaigns.filter(pk=selected_id).first() if selected_id else campaigns.order_by("-academic_year", "name").first()
    context = {
        "campaigns": campaigns.order_by("-academic_year", "name"),
        "selected_campaign": selected_campaign,
        "tutor_count": 0,
        "tutor_assignment_count": 0,
        "result_count": 0,
        "defense_count": 0,
    }
    if selected_campaign:
        context.update({
            "tutor_count": CampaignMembership.objects.filter(campaign=selected_campaign, role=CampaignMembership.Role.TUTOR).count(),
            "tutor_assignment_count": TopicAssignment.objects.filter(group__campaign=selected_campaign, topic__status=Topic.Status.ASSIGNED).count(),
            "result_count": EvaluationSheet.objects.filter(group__campaign=selected_campaign, published_at__isnull=False).count(),
            "defense_count": DefenseSession.objects.filter(group__campaign=selected_campaign).count(),
        })
    return render(request, "projects/pilot_exports.html", context)


@login_required(login_url="/login/")
def pilot_campaign_exports_xlsx(request):
    campaigns = _pilot_campaign_queryset(request.user)
    if not campaigns.exists() and not request.user.is_superuser:
        raise PermissionDenied("Cet espace est réservé aux pilotes.")
    campaign = get_object_or_404(campaigns, pk=request.GET.get("campaign"))
    workbook = Workbook()

    tutor_sheet = workbook.active
    tutor_sheet.title = "Tuteurs"
    _style_export_sheet(tutor_sheet, ["Campagne", "Tuteur", "E-mail", "Groupe suivi", "Sujet", "Groupes suivis", "Capacité"])
    for row in _campaign_tutor_export_rows(campaign):
        tutor_sheet.append(row)
    _fit_export_sheet(tutor_sheet)

    result_sheet = workbook.create_sheet("Résultats")
    _style_export_sheet(result_sheet, ["Campagne", "Groupe", "Étudiant", "E-mail", "Type de soutenance", "Date de soutenance", "Note collective /20", "Ajustement", "Note finale /20", "Publié le"])
    for row in _campaign_result_export_rows(campaign):
        result_sheet.append(row)
    _fit_export_sheet(result_sheet)

    defense_sheet = workbook.create_sheet("Soutenances")
    _style_export_sheet(defense_sheet, ["Campagne", "Groupe", "Type", "Début", "Fin", "Salle", "Mode", "Statut", "Jury"])
    for row in _campaign_defense_export_rows(campaign):
        defense_sheet.append(row)
    _fit_export_sheet(defense_sheet)

    output = BytesIO()
    workbook.save(output)
    response = HttpResponse(output.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = f'attachment; filename="syntheses-{campaign.academic_year}.xlsx"'
    return response


@login_required(login_url="/login/")
def pilot_defense_xlsx(request):
    sessions = _pilot_defense_sessions_for_export(request)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Soutenances"
    headers = ["Campagne", "Groupe", "Type", "Début", "Fin", "Salle", "Mode", "Statut", "Jury"]
    sheet.append(headers)
    for session in sessions:
        jury = ", ".join(str(member.user) for member in session.jury_members.all())
        sheet.append([
            str(session.group.campaign), str(session.group), session.get_kind_display(),
            timezone.localtime(session.starts_at).strftime("%d/%m/%Y %H:%M"),
            timezone.localtime(session.ends_at).strftime("%d/%m/%Y %H:%M"),
            session.room or "Distanciel", session.get_mode_display(),
            session.get_status_display(), jury,
        ])
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for column in sheet.columns:
        width = min(max(len(str(cell.value or "")) for cell in column) + 2, 42)
        sheet.column_dimensions[column[0].column_letter].width = width
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(fill_type="solid", fgColor="2563EB")
    output = BytesIO()
    workbook.save(output)
    response = HttpResponse(output.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = 'attachment; filename="planning-soutenances.xlsx"'
    return response


@login_required(login_url="/login/")
def pilot_defense_pdf(request):
    sessions = _pilot_defense_sessions_for_export(request)
    organization_setting = ApplicationSetting.current()
    organization_label = _organization_label(organization_setting)
    output = BytesIO()
    page_size = landscape(A4)
    document = SimpleDocTemplate(output, pagesize=page_size, rightMargin=10 * mm, leftMargin=10 * mm, topMargin=16 * mm, bottomMargin=14 * mm)
    styles = getSampleStyleSheet()
    rows = [["Campagne", "Groupe", "Type", "Début", "Fin", "Salle", "Mode", "Statut", "Jury"]]
    for session in sessions:
        jury = ", ".join(str(member.user) for member in session.jury_members.all())
        rows.append([
            str(session.group.campaign), str(session.group), session.get_kind_display(),
            timezone.localtime(session.starts_at).strftime("%d/%m/%Y %H:%M"),
            timezone.localtime(session.ends_at).strftime("%d/%m/%Y %H:%M"),
            session.room or "Distanciel", session.get_mode_display(),
            session.get_status_display(), jury,
        ])
    table = Table([[Paragraph(str(value), styles["BodyText"]) for value in row] for row in rows], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2563EB")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    def draw_planning_header(canvas, document):
        canvas.saveState()
        _draw_organization_mark(canvas, organization_setting, page_size[0], page_size[1], document.rightMargin, size=20)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#526074"))
        canvas.drawString(document.leftMargin, 8, organization_label)
        canvas.restoreState()

    document.build(
        [Paragraph(organization_label, styles["Heading2"]), Paragraph("Planning des soutenances", styles["Title"]), table],
        onFirstPage=draw_planning_header,
        onLaterPages=draw_planning_header,
    )
    response = HttpResponse(output.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="planning-soutenances.pdf"'
    return response


@login_required(login_url="/login/")
def pilot_campaigns(request):
    if not request.user.is_superuser and not PlatformMembership.objects.filter(
        user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True
    ).exists() and not CampaignMembership.objects.filter(
        user=request.user, role=CampaignMembership.Role.PILOT
    ).exists():
        raise PermissionDenied("Cet espace est reserve aux pilotes.")
    if request.user.is_superuser or PlatformMembership.objects.filter(user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True).exists():
        campaigns = Campaign.objects.all()
    else:
        campaigns = Campaign.objects.filter(memberships__user=request.user, memberships__role=CampaignMembership.Role.PILOT).distinct()
    is_platform_admin = request.user.is_superuser or PlatformMembership.objects.filter(user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True).exists()
    return render(request, "projects/pilot_campaigns.html", {"campaigns": campaigns, "is_platform_admin": is_platform_admin})



@login_required(login_url="/login/")
def pilot_campaign_tracking(request, campaign_id):
    campaign = get_object_or_404(Campaign, pk=campaign_id)
    if not _pilot_can_access_campaign(request.user, campaign):
        raise PermissionDenied("Vous ne pouvez gérer que les campagnes qui vous sont affectées.")

    meeting_definitions = MeetingDefinition.objects.filter(campaign=campaign).order_by("sequence")
    deliverables = DeliverableDefinition.objects.filter(campaign=campaign).select_related("meeting_definition")
    is_platform_admin = request.user.is_superuser or PlatformMembership.objects.filter(
        user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True
    ).exists()

    if request.method == "POST":
        if campaign.is_archived:
            messages.error(request, "Cette campagne est archivée et ses définitions sont en lecture seule.")
            return redirect("pilot-campaign-tracking", campaign_id=campaign.pk)

        action = request.POST.get("action")
        if action in {"create_meeting", "update_meeting"}:
            instance = None
            if action == "update_meeting":
                instance = get_object_or_404(MeetingDefinition, pk=request.POST.get("definition_id"), campaign=campaign)
            form = PilotMeetingDefinitionForm(request.POST, instance=instance)
            sequence = form.data.get("sequence")
            duplicate = MeetingDefinition.objects.filter(campaign=campaign, sequence=sequence)
            if instance:
                duplicate = duplicate.exclude(pk=instance.pk)
            if sequence and duplicate.exists():
                form.add_error("sequence", "Ce numéro de réunion est déjà utilisé dans cette campagne.")
            if form.is_valid():
                definition = form.save(commit=False)
                definition.campaign = campaign
                definition.save()
                messages.success(request, "La définition de réunion a été enregistrée.")
                return redirect("pilot-campaign-tracking", campaign_id=campaign.pk)
            messages.error(request, "La définition de réunion contient des erreurs.")

        elif action == "delete_meeting":
            definition = get_object_or_404(MeetingDefinition, pk=request.POST.get("definition_id"), campaign=campaign)
            try:
                definition.delete()
                messages.success(request, "La définition de réunion a été supprimée.")
            except ProtectedError:
                messages.error(request, "Cette réunion est déjà utilisée par un rendez-vous et ne peut pas être supprimée.")
            return redirect("pilot-campaign-tracking", campaign_id=campaign.pk)

        elif action in {"create_deliverable", "update_deliverable"}:
            instance = DeliverableDefinition(campaign=campaign)
            if action == "update_deliverable":
                instance = get_object_or_404(DeliverableDefinition, pk=request.POST.get("definition_id"), campaign=campaign)
            form = PilotDeliverableDefinitionForm(
                request.POST,
                instance=instance,
                meeting_definitions=meeting_definitions,
            )
            if form.is_valid():
                definition = form.save(commit=False)
                definition.campaign = campaign
                definition.save()
                messages.success(request, "La définition de livrable a été enregistrée.")
                return redirect("pilot-campaign-tracking", campaign_id=campaign.pk)
            messages.error(request, "La définition de livrable contient des erreurs.")

        elif action == "delete_deliverable":
            definition = get_object_or_404(DeliverableDefinition, pk=request.POST.get("definition_id"), campaign=campaign)
            try:
                definition.delete()
                messages.success(request, "La définition de livrable a été supprimée.")
            except ProtectedError:
                messages.error(request, "Ce livrable est déjà utilisé par un dépôt et ne peut pas être supprimé.")
            return redirect("pilot-campaign-tracking", campaign_id=campaign.pk)

    meeting_form = PilotMeetingDefinitionForm()
    deliverable_form = PilotDeliverableDefinitionForm(meeting_definitions=meeting_definitions)
    return render(request, "projects/pilot_campaign_tracking.html", {
        "campaign": campaign,
        "meeting_definitions": meeting_definitions,
        "deliverables": deliverables,
        "meeting_form": meeting_form,
        "deliverable_form": deliverable_form,
        "is_platform_admin": is_platform_admin,
        "unread_count": request.user.notifications.filter(read_at__isnull=True).count(),
    })


@login_required(login_url="/login/")
def pilot_campaign_detail(request, campaign_id):
    campaign = get_object_or_404(Campaign, pk=campaign_id)
    if not _pilot_can_access_campaign(request.user, campaign):
        raise PermissionDenied("Vous ne pouvez pas gerer cette campagne.")
    if request.method == "POST" and request.POST.get("action") == "archive":
        if campaign.is_archived:
            messages.info(request, "Cette campagne est déjà archivée.")
        else:
            campaign.archived_at = timezone.now()
            campaign.save(update_fields=("archived_at",))
            record_audit(request.user, "CAMPAIGN_ARCHIVED", campaign)
            messages.success(request, "La campagne a été archivée et est maintenant en lecture seule.")
        return redirect("pilot-campaign-detail", campaign_id=campaign.pk)
    if campaign.is_archived:
        form = CampaignForm(instance=campaign)
        for field in form.fields.values():
            field.disabled = True
        return render(request, "projects/pilot_campaign_detail.html", {"form": form, "campaign": campaign, "is_platform_admin": request.user.is_superuser or PlatformMembership.objects.filter(user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True).exists()})
    if request.method == "POST":
        form = CampaignForm(request.POST, instance=campaign)
        if form.is_valid():
            form.save()
            record_audit(request.user, "CAMPAIGN_UPDATED", campaign)
            messages.success(request, "La campagne a ete mise a jour.")
            return redirect("pilot-campaign-detail", campaign_id=campaign.pk)
    else:
        form = CampaignForm(instance=campaign)
    return render(request, "projects/pilot_campaign_detail.html", {"form": form, "campaign": campaign, "is_platform_admin": request.user.is_superuser or PlatformMembership.objects.filter(user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True).exists()})

@login_required(login_url="/login/")
def pilot_campaign_new(request):
    if not request.user.is_superuser and not PlatformMembership.objects.filter(user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True).exists():
        raise PermissionDenied("La création des campagnes est réservée à l’administrateur de plateforme.")
    if request.method == "POST":
        form = CampaignForm(request.POST)
        if form.is_valid():
            campaign = form.save()
            if not request.user.is_superuser and not PlatformMembership.objects.filter(user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True).exists():
                CampaignMembership.objects.create(user=request.user, campaign=campaign, role=CampaignMembership.Role.PILOT)
            record_audit(request.user, "CAMPAIGN_CREATED", campaign)
            messages.success(request, "La campagne a été créée.")
            return redirect("pilot-campaign-detail", campaign_id=campaign.pk)
    else:
        form = CampaignForm()
    return render(request, "projects/pilot_campaign_new.html", {"form": form, "is_platform_admin": request.user.is_superuser or PlatformMembership.objects.filter(user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True).exists()})


@login_required(login_url="/login/")
def pilot_campaign_duplicate(request, campaign_id):
    source = get_object_or_404(Campaign, pk=campaign_id)
    is_platform_admin = request.user.is_superuser or PlatformMembership.objects.filter(user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True).exists()
    if not is_platform_admin:
        raise PermissionDenied("La duplication des campagnes est réservée à l’administrateur de plateforme.")
    if request.method != "POST":
        return redirect("pilot-campaign-detail", campaign_id=source.pk)
    fields = [field.name for field in Campaign._meta.fields if field.name not in {"id", "archived_at"}]
    values = {name: getattr(source, name) for name in fields}
    values["name"] = f"{source.name} - copie"
    duplicate = Campaign.objects.create(**values)
    if not request.user.is_superuser:
        CampaignMembership.objects.get_or_create(user=request.user, campaign=duplicate, role=CampaignMembership.Role.PILOT)
    record_audit(request.user, "CAMPAIGN_DUPLICATED", duplicate, source_campaign=source.pk)
    messages.success(request, "La campagne a été dupliquée sans reprendre les groupes, sujets, notes ni utilisateurs.")
    return redirect("pilot-campaign-detail", campaign_id=duplicate.pk)

@login_required(login_url="/login/")
def pilot_campaign_delete(request, campaign_id):
    campaign = get_object_or_404(Campaign, pk=campaign_id)
    if not request.user.is_superuser and not PlatformMembership.objects.filter(user=request.user, role=PlatformMembership.Role.PLATFORM_ADMIN, active=True).exists():
        raise PermissionDenied("Seul l'administrateur de plateforme peut supprimer une campagne.")
    if request.method != "POST":
        return redirect("pilot-campaign-detail", campaign_id=campaign.pk)
    if campaign.groups.exists() or campaign.memberships.exists() or campaign.topics.exists() or campaign.meeting_definitions.exists() or campaign.deliverable_definitions.exists():
        messages.error(request, "Cette campagne contient déjà des données. Archivez-la au lieu de la supprimer.")
        return redirect("pilot-campaign-detail", campaign_id=campaign.pk)
    record_audit(request.user, "CAMPAIGN_DELETED", campaign)
    campaign.delete()
    messages.success(request, "La campagne a été supprimée.")
    return redirect("pilot-campaigns")
