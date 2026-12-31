from datetime import datetime
from django import forms
from django.contrib import admin, messages
from django.contrib.admin.widgets import AdminTimeWidget
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm
from django.contrib.auth.tokens import default_token_generator
from django.urls import reverse
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet
from django.utils import timezone

from .models import Campaign, CampaignMembership, GroupMembership, DefenseJuryMember, DefenseSession, DeliverableDefinition, DeliverableSubmission, MeetingAttendance, MeetingDefinition, ProjectGroup, ProjectMeeting, Topic, TopicAssignment, TopicReservation, EvaluationSheet, EvaluationAdjustment, PedagogicalDocument, DocumentReadConfirmation, Notification, NotificationBroadcast, CommunicationTemplate, CommunicationDispatch, PlatformMembership, ApplicationSetting, NotificationBroadcast, AuditEvent


def is_platform_admin_request(request):
    """Django admin is reserved exclusively for the technical root account."""
    user = request.user
    return bool(getattr(user, "is_authenticated", False) and user.is_superuser)


def _root_only_admin_permission(self, request):
    return bool(request.user.is_active and request.user.is_superuser)


# The platform administrator uses the application dashboard, never Django admin.
admin.site.has_permission = _root_only_admin_permission.__get__(admin.site, admin.AdminSite)


class ProjectUserCreationForm(UserCreationForm):
    username = forms.CharField(label="Identifiant de connexion", help_text="Identifiant utilise pour se connecter. Ce n'est pas le nom ou le prenom.")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.is_active = False
        if commit:
            user.save()
            self.save_m2m()
        return user


class ProjectUserChangeForm(UserChangeForm):
    username = forms.CharField(label="Identifiant de connexion", help_text="Identifiant utilise pour se connecter. Le prenom et le nom sont affiches separement.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["groups"].label = "Groupes Django (droits globaux)"
        self.fields["groups"].help_text = "Ces groupes donnent des droits generaux dans l'administration. Les roles metier par campagne se gerent dans Campaign membership."


admin.site.unregister(User)


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    add_form = ProjectUserCreationForm
    form = ProjectUserChangeForm
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("username", "password1", "password2")}),)
    list_display = ("username", "first_name", "last_name", "email", "is_staff", "is_active")
    search_fields = ("username", "first_name", "last_name", "email")
    readonly_fields = ("last_login", "activation_link")
    fieldsets = DjangoUserAdmin.fieldsets + (("Activation du compte", {"fields": ("activation_link",)}),)

    @admin.display(description="Lien d activation (72 h)")
    def activation_link(self, obj):
        if not obj or not obj.pk:
            return "Enregistrez d abord l utilisateur."
        uid = urlsafe_base64_encode(force_bytes(obj.pk))
        token = default_token_generator.make_token(obj)
        return f"/activate/{uid}/{token}/"


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ("name", "programme", "academic_year", "promotion", "start_date", "group_creation_deadline", "subject_deadline", "archived_at")
    list_filter = ("programme", "academic_year", "default_language")
    search_fields = ("name", "promotion", "academic_year")
    fieldsets = (
        ("Identification", {"fields": ("name", "programme", "academic_year", "promotion", "default_language")}),
        ("Parametres pedagogiques", {"fields": ("min_group_size", "max_group_size", "required_meetings", "defense_duration_minutes", "report_deadline_hours", "retake_passing_mark", "oral_a_weight", "oral_b_weight", "report_a_weight", "report_b_weight", "technique_a_weight", "technique_b_weight", "final_oral_weight", "final_report_weight", "final_technical_weight")}),
        ("Calendrier de la campagne", {"fields": ("start_date", "group_creation_deadline", "subject_deadline", "defense_period_start", "defense_period_end", "publication_deadline", "archived_at")}),
    )


class CampaignMembershipForm(forms.ModelForm):
    class Meta:
        model = CampaignMembership
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("tutor_capacity", "jury_capacity"):
            self.fields[name].required = False
        for checkbox_name, value_name in (
            ("tutor_capacity_limited", "tutor_capacity"),
            ("jury_capacity_limited", "jury_capacity"),
        ):
            self.fields[checkbox_name].widget.attrs.update({
                "class": "limit-toggle",
                "data-limit-target": f"id_{value_name}",
            })
            self.fields[value_name].widget.attrs.update({
                "class": "limit-value",
                "data-limit-checkbox": f"id_{checkbox_name}",
                "inputmode": "numeric",
            })

    class Media:
        js = ("projects/limit-controls.js",)
        css = {"all": ("projects/limit-controls.css",)}

    def clean(self):
        cleaned = super().clean()
        role = cleaned.get("role")
        tutor_limited = cleaned.get("tutor_capacity_limited")
        tutor_capacity = cleaned.get("tutor_capacity")
        jury_limited = cleaned.get("jury_capacity_limited")
        jury_capacity = cleaned.get("jury_capacity")
        if role == CampaignMembership.Role.TUTOR and tutor_limited and tutor_capacity is None:
            self.add_error("tutor_capacity", "Saisissez la capacite tuteur ou desactivez la limite.")
        if role == CampaignMembership.Role.JURY_MEMBER and jury_limited and jury_capacity is None:
            self.add_error("jury_capacity", "Saisissez la capacite jury ou desactivez la limite.")
        if role != CampaignMembership.Role.TUTOR and (tutor_limited or tutor_capacity is not None):
            self.add_error("tutor_capacity_limited", "Ce champ ne concerne que le role Tuteur.")
        if role != CampaignMembership.Role.JURY_MEMBER and (jury_limited or jury_capacity is not None):
            self.add_error("jury_capacity_limited", "Ce champ ne concerne que le role Membre du jury.")
        return cleaned


@admin.register(CampaignMembership)
class CampaignMembershipAdmin(admin.ModelAdmin):
    form = CampaignMembershipForm
    list_display = ("user", "campaign", "role", "tutor_capacity_limited", "tutor_capacity", "jury_capacity_limited", "jury_capacity")
    list_filter = ("role", "campaign", "tutor_capacity_limited", "jury_capacity_limited")
    search_fields = ("user__username", "user__email", "campaign__name")
    autocomplete_fields = ("user", "campaign")
    fieldsets = (
        ("Inscription", {"fields": ("user", "campaign", "role")}),
        ("Limite d'encadrement tuteur", {"fields": ("tutor_capacity_limited", "tutor_capacity")}),
        ("Limite de participation aux jurys", {"fields": ("jury_capacity_limited", "jury_capacity")}),
    )


class GroupMembershipInlineFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(form.errors for form in self.forms) or not self.instance.campaign_id:
            return

        seen_users = set()
        for form in self.forms:
            if not getattr(form, "cleaned_data", None) or form.cleaned_data.get("DELETE"):
                continue
            user = form.cleaned_data.get("user")
            if not user:
                continue
            if not CampaignMembership.objects.filter(user=user, campaign_id=self.instance.campaign_id, role=CampaignMembership.Role.STUDENT).exists():
                raise ValidationError(f"{user} doit d'abord etre inscrit comme Etudiant dans cette campagne.")
            if user.pk in seen_users:
                raise ValidationError("Un etudiant ne peut apparaitre qu'une seule fois dans le groupe.")
            seen_users.add(user.pk)

            existing = GroupMembership.objects.filter(
                user=user,
                group__campaign_id=self.instance.campaign_id,
            )
            if self.instance.pk:
                existing = existing.exclude(group_id=self.instance.pk)
            if existing.exists():
                raise ValidationError(
                    f"{user} appartient deja a un autre groupe de cette campagne."
                )


class GroupMembershipInline(admin.TabularInline):
    model = GroupMembership
    formset = GroupMembershipInlineFormSet
    extra = 0
    fields = ("user", "confirmed", "joined_at")
    readonly_fields = ("joined_at",)
    autocomplete_fields = ("user",)



@admin.action(description="Finaliser les groupes complets selectionnes")
def finalize_groups(modeladmin, request, queryset):
    finalized = 0
    skipped = 0
    for group in queryset:
        if not group.is_complete or not group.is_unanimously_confirmed:
            skipped += 1
            continue
        before = group.finalized_at
        group.finalize_if_confirmed()
        if before is None and group.finalized_at is not None:
            finalized += 1
    message = f"{finalized} groupe(s) finalise(s)."
    if skipped:
        message += f" {skipped} groupe(s) ignore(s) car l'effectif n'est pas conforme."
    modeladmin.message_user(request, message)


@admin.register(ProjectGroup)
class ProjectGroupAdmin(admin.ModelAdmin):
    list_display = ("identifier", "campaign", "name", "member_count", "finalized_at", "pedagogically_validated_at")
    list_filter = ("campaign", "finalized_at", "pedagogically_validated_at")
    search_fields = ("name",)
    autocomplete_fields = ("campaign", "responsible")
    readonly_fields = ("identifier", "finalized_at", "pedagogically_validated_at")
    inlines = (GroupMembershipInline,)
    actions = (finalize_groups,)




class GroupMembershipForm(forms.ModelForm):
    class Meta:
        model = GroupMembership
        fields = "__all__"
        labels = {"user": "Etudiant"}
        help_texts = {"user": "Selectionnez un etudiant inscrit dans la campagne du groupe."}


@admin.register(GroupMembership)
class GroupMembershipAdmin(admin.ModelAdmin):
    form = GroupMembershipForm
    list_display = ("group", "user", "joined_at")
    list_filter = ("group__campaign",)
    search_fields = ("user__username", "user__email", "group__name")
    autocomplete_fields = ("group", "user")





class DefenseSessionForm(forms.ModelForm):
    ends_at = forms.TimeField(label="Heure de fin de soutenance", input_formats=["%H:%M", "%H:%M:%S"], widget=AdminTimeWidget(format="%H:%M:%S"), help_text="La date est automatiquement celle du debut de la soutenance.")

    class Meta:
        model = DefenseSession
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.ends_at:
            self.initial["ends_at"] = timezone.localtime(self.instance.ends_at).timetz().replace(tzinfo=None)

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get("starts_at")
        end_time = cleaned.get("ends_at")
        if start and end_time:
            local_start = timezone.localtime(start) if timezone.is_aware(start) else start
            combined = datetime.combine(local_start.date(), end_time)
            if timezone.is_aware(start):
                combined = timezone.make_aware(combined, timezone.get_current_timezone())
            if combined <= start:
                self.add_error("ends_at", "L'heure de fin doit être postérieure à l'heure de début.")
            cleaned["ends_at"] = combined
        return cleaned

class DefenseJuryMemberInline(admin.TabularInline):
    model = DefenseJuryMember
    extra = 0
    fields = ("user", "role", "is_evaluation_responsible")
    autocomplete_fields = ("user",)


@admin.action(description="Publier les soutenances selectionnees")
def publish_defenses(modeladmin, request, queryset):
    count = queryset.update(status=DefenseSession.Status.PUBLISHED, published_at=timezone.now())
    modeladmin.message_user(request, f"{count} soutenance(s) publiee(s).")


@admin.register(DefenseSession)
class DefenseSessionAdmin(admin.ModelAdmin):
    form = DefenseSessionForm
    list_display = ("group", "starts_at", "ends_at", "mode", "room", "status", "locked")
    list_filter = ("status", "mode", "locked", "group__campaign")
    search_fields = ("group__name", "group__identifier", "room")
    autocomplete_fields = ("group",)
    readonly_fields = ("published_at",)
    inlines = (DefenseJuryMemberInline,)
    actions = (publish_defenses,)

@admin.register(DeliverableDefinition)
class DeliverableDefinitionAdmin(admin.ModelAdmin):
    list_display = ("campaign", "title", "due_at", "required", "format_hint")
    list_filter = ("campaign", "required")
    search_fields = ("title", "description", "campaign__name")
    autocomplete_fields = ("campaign", "meeting_definition")


@admin.register(DeliverableSubmission)
class DeliverableSubmissionAdmin(admin.ModelAdmin):
    list_display = ("definition", "group", "version", "status", "submitted_at", "is_late")
    list_filter = ("status", "definition__campaign", "definition")
    search_fields = ("group__name", "group__identifier", "definition__title", "external_url")
    autocomplete_fields = ("definition", "group")
    readonly_fields = ("submitted_at", "is_late")

    def save_model(self, request, obj, form, change):
        if obj.status != DeliverableSubmission.Status.DRAFT and obj.submitted_at is None:
            obj.submitted_at = timezone.now()
        super().save_model(request, obj, form, change)

@admin.register(MeetingDefinition)
class MeetingDefinitionAdmin(admin.ModelAdmin):
    list_display = ("campaign", "sequence", "title", "due_at")
    list_filter = ("campaign",)
    search_fields = ("title", "campaign__name")
    autocomplete_fields = ("campaign",)


class ProjectMeetingForm(forms.ModelForm):
    proposed_end = forms.TimeField(required=False, label="Heure de fin du creneau propose", help_text="La date est automatiquement celle du debut propose.", input_formats=["%H:%M", "%H:%M:%S"], widget=AdminTimeWidget(format="%H:%M:%S"))
    confirmed_end = forms.TimeField(required=False, label="Heure de fin du creneau confirme", help_text="La date est automatiquement celle du debut confirme.", input_formats=["%H:%M", "%H:%M:%S"], widget=AdminTimeWidget(format="%H:%M:%S"))

    class Meta:
        model = ProjectMeeting
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("proposed_end", "confirmed_end"):
            value = getattr(self.instance, name, None)
            if value:
                self.initial[name] = timezone.localtime(value).timetz().replace(tzinfo=None)

    def clean(self):
        cleaned = super().clean()
        for start_name, end_name in (("proposed_start", "proposed_end"), ("confirmed_start", "confirmed_end")):
            start = cleaned.get(start_name)
            end_time = cleaned.get(end_name)
            if end_time and not start:
                self.add_error(start_name, "Saisissez d abord la date et l heure de debut.")
            elif start and end_time:
                local_start = timezone.localtime(start) if timezone.is_aware(start) else start
                combined = datetime.combine(local_start.date(), end_time)
                if timezone.is_aware(start):
                    combined = timezone.make_aware(combined, timezone.get_current_timezone())
                cleaned[end_name] = combined
        return cleaned

class MeetingAttendanceForm(forms.ModelForm):
    class Meta:
        model = MeetingAttendance
        fields = "__all__"

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("present") and cleaned.get("justified_absence"):
            raise ValidationError("Les cases Present et Absence justifiee sont exclusives.")
        return cleaned


class MeetingAttendanceInline(admin.TabularInline):
    model = MeetingAttendance
    form = MeetingAttendanceForm
    extra = 0
    fields = ("user", "present", "justified_absence", "observation")
    autocomplete_fields = ("user",)


@admin.action(description="Valider les reunions selectionnees")
def validate_meetings(modeladmin, request, queryset):
    count = 0
    for meeting in queryset:
        meeting.status = ProjectMeeting.Status.VALIDATED
        meeting.validated_at = timezone.now()
        meeting.save(update_fields=["status", "validated_at"])
        count += 1
    modeladmin.message_user(request, f"{count} reunion(s) validee(s) par le tuteur.")


@admin.register(ProjectMeeting)
class ProjectMeetingAdmin(admin.ModelAdmin):
    form = ProjectMeetingForm
    list_display = ("group", "definition", "proposed_start", "proposed_end", "confirmed_start", "confirmed_end", "status", "validated_at")
    list_filter = ("status", "group__campaign", "definition")
    search_fields = ("group__name", "group__identifier", "agenda")
    autocomplete_fields = ("group", "definition")
    readonly_fields = ("validated_at",)
    inlines = (MeetingAttendanceInline,)
    actions = (validate_meetings,)

class TopicAssignmentInline(admin.TabularInline):
    model = TopicAssignment
    extra = 0
    readonly_fields = ("assigned_at",)
    autocomplete_fields = ("group",)


class TopicReservationInline(admin.TabularInline):
    model = TopicReservation
    extra = 0
    readonly_fields = ("reserved_at",)
    autocomplete_fields = ("group",)


class TopicForm(forms.ModelForm):
    class Meta:
        model = Topic
        exclude = ("max_groups",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        kind = self.data.get("kind") or getattr(self.instance, "kind", None)
        if kind == Topic.Kind.STUDENT_PROPOSAL:
            self.fields["requested_tutor"].label = "Tuteur souhaite par le groupe (a confirmer)"
            self.fields["tutor"].label = "Tuteur confirme (affecte par le pilote)"
            self.fields["tutor"].help_text = "Laissez vide lors de la proposition ; le pilote le confirme ensuite."
            self.fields["status"].choices = [
                choice for choice in self.fields["status"].choices
                if choice[0] not in {Topic.Status.RESERVED, Topic.Status.AVAILABLE}
            ]
        elif kind == Topic.Kind.TUTOR_CATALOG:
            self.fields["requested_tutor"].required = False
            self.fields["requested_tutor"].widget = forms.HiddenInput()
            self.fields["tutor"].label = "Tuteur auteur / encadrant"

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("kind") == Topic.Kind.STUDENT_PROPOSAL and cleaned.get("tutor"):
            tutor = cleaned["tutor"]
            group = cleaned.get("proposed_by_group")
            probe = self.instance
            probe.tutor = tutor
            try:
                probe.validate_tutor(tutor)
                if group and TopicAssignment.objects.filter(group=group).exclude(topic=probe).exists():
                    raise ValidationError("Le groupe a deja un sujet attribue. Liberez son affectation avant de valider cette proposition.")
            except ValidationError as exc:
                self.add_error("tutor", exc.message)
        return cleaned


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    form = TopicForm
    list_display = ("title", "campaign", "kind", "status", "tutor", "assignment_count", "available_slots")
    exclude = ("max_groups",)
    list_filter = ("campaign", "kind", "status")
    search_fields = ("title", "description", "tutor__username", "tutor__last_name")
    autocomplete_fields = ("campaign", "proposed_by_group", "tutor")

    def save_model(self, request, obj, form, change):
        if obj.kind == Topic.Kind.STUDENT_PROPOSAL and obj.tutor_id:
            obj.status = Topic.Status.VALIDATED
        super().save_model(request, obj, form, change)
        if obj.kind == Topic.Kind.STUDENT_PROPOSAL and obj.tutor_id:
            obj.assign(obj.proposed_by_group)


@admin.action(description="Confirmer la selection des reservations")
def confirm_reservations(modeladmin, request, queryset):
    selected = 0
    errors = []
    for reservation in queryset.select_related("topic", "group"):
        try:
            reservation.topic.assign(reservation.group)
            selected += 1
        except ValidationError as exc:
            errors.append(f"{reservation.topic}: {exc.message}")
    message = f"{selected} reservation(s) transformee(s) en affectation."
    if errors:
        message += " Erreurs : " + " | ".join(errors)
    modeladmin.message_user(request, message)


@admin.action(description="Renoncer aux reservations selectionnees")
def release_reservations(modeladmin, request, queryset):
    released = 0
    for reservation in list(queryset.select_related("topic", "group")):
        reservation.topic.release_reservation(reservation.group)
        released += 1
    modeladmin.message_user(request, f"{released} reservation(s) supprimee(s).")


class TopicReservationForm(forms.ModelForm):
    class Meta:
        model = TopicReservation
        fields = ("topic", "group")

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("topic") and cleaned.get("group"):
            cleaned["topic"].validate_reservation(cleaned["group"])
        return cleaned


@admin.register(TopicReservation)
class TopicReservationAdmin(admin.ModelAdmin):
    form = TopicReservationForm
    list_display = ("topic", "group", "reserved_at", "expires_at")
    list_filter = ("topic__campaign",)
    autocomplete_fields = ("topic", "group")
    readonly_fields = ("reserved_at", "expires_at")
    actions = (confirm_reservations, release_reservations)

    def save_model(self, request, obj, form, change):
        obj.topic.reserve(obj.group)
        saved = TopicReservation.objects.get(topic=obj.topic, group=obj.group)
        obj.pk = saved.pk
        obj.reserved_at = saved.reserved_at
        obj.expires_at = saved.expires_at
        super().save_model(request, obj, form, change)

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class TopicAssignmentForm(forms.ModelForm):
    class Meta:
        model = TopicAssignment
        fields = ("topic", "group")

    def clean(self):
        cleaned = super().clean()
        topic = cleaned.get("topic")
        group = cleaned.get("group")
        if topic and group:
            topic.validate_assignment(group)
        return cleaned


@admin.register(TopicAssignment)
class TopicAssignmentAdmin(admin.ModelAdmin):
    form = TopicAssignmentForm
    list_display = ("campaign", "group", "topic", "tutor", "assigned_at")
    list_filter = ("topic__campaign", "topic__tutor")
    search_fields = (
        "group__name",
        "group__identifier",
        "topic__title",
        "topic__tutor__username",
        "topic__tutor__first_name",
        "topic__tutor__last_name",
    )
    readonly_fields = ("assigned_at",)
    autocomplete_fields = ("topic", "group")

    @admin.display(ordering="topic__campaign", description="Campagne")
    def campaign(self, obj):
        return obj.topic.campaign

    @admin.display(ordering="topic__tutor", description="Tuteur")
    def tutor(self, obj):
        return obj.topic.tutor
    def has_add_permission(self, request):
        return False


    def save_model(self, request, obj, form, change):
        obj.topic.assign(obj.group)
        saved = TopicAssignment.objects.get(topic=obj.topic, group=obj.group)
        obj.pk = saved.pk
        obj.assigned_at = saved.assigned_at
        super().save_model(request, obj, form, change)

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False



class EvaluationSheetAdminForm(forms.ModelForm):
    class Meta:
        model = EvaluationSheet
        fields = "__all__"

    def clean(self):
        cleaned_data = super().clean()
        if self.instance.pk and self.instance.status == EvaluationSheet.Status.VALIDATED and self.changed_data:
            raise forms.ValidationError(
                "Cette fiche est validee definitivement. Utilisez l action « Reouvrir pour correction (pilote) » avant de la modifier."
            )
        return cleaned_data


class EvaluationAdjustmentInlineForm(forms.ModelForm):
    class Meta:
        model = EvaluationAdjustment
        fields = "__all__"

    def clean(self):
        cleaned_data = super().clean()
        if self.instance.pk and self.instance.evaluation.status == EvaluationSheet.Status.VALIDATED and (self.has_changed() or cleaned_data.get("DELETE")):
            raise forms.ValidationError(
                "Cette fiche est validee definitivement. Rouvrez-la avant de modifier un ajustement individuel."
            )
        return cleaned_data


class EvaluationAdjustmentInlineFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if self.instance.pk and self.instance.status == EvaluationSheet.Status.VALIDATED and any(form.has_changed() for form in self.forms):
            raise forms.ValidationError(
                "Cette fiche est validee definitivement. Rouvrez-la avant de modifier ses ajustements individuels."
            )


class EvaluationAdjustmentInline(admin.TabularInline):
    model = EvaluationAdjustment
    form = EvaluationAdjustmentInlineForm
    formset = EvaluationAdjustmentInlineFormSet
    extra = 0


@admin.register(EvaluationSheet)
class EvaluationSheetAdmin(admin.ModelAdmin):
    form = EvaluationSheetAdminForm
    list_display = ("group", "status", "collective_grade", "conformity_confirmed", "validated_at", "published_at")
    list_filter = ("status", "group__campaign", "conformity_confirmed")
    search_fields = ("group__name", "group__identifier")
    readonly_fields = ("collective_grade", "submitted_at", "validated_at", "published_at")
    inlines = (EvaluationAdjustmentInline,)
    actions = ("reopen_for_correction", "publish_results")

    @admin.action(description="Publier les resultats valides (pilote)")
    def publish_results(self, request, queryset):
        if not request.user.is_superuser:
            pilot_campaigns = CampaignMembership.objects.filter(
                user=request.user,
                role=CampaignMembership.Role.PILOT,
            ).values_list("campaign_id", flat=True)
            queryset = queryset.filter(group__campaign_id__in=pilot_campaigns)
        count = 0
        for evaluation in queryset.filter(status=EvaluationSheet.Status.VALIDATED, published_at__isnull=True):
            try:
                evaluation.publish()
                count += 1
            except ValidationError:
                continue
        if count:
            self.message_user(request, f"{count} resultat(s) publie(s).", messages.SUCCESS)
        else:
            self.message_user(request, "Aucun resultat valide autorise n a ete publie.", messages.WARNING)

    @admin.action(description="Reouvrir pour correction (pilote)")
    def reopen_for_correction(self, request, queryset):
        if not request.user.is_superuser:
            pilot_campaigns = CampaignMembership.objects.filter(
                user=request.user,
                role=CampaignMembership.Role.PILOT,
            ).values_list("campaign_id", flat=True)
            queryset = queryset.filter(group__campaign_id__in=pilot_campaigns)
        count = queryset.filter(status=EvaluationSheet.Status.VALIDATED).update(
            status=EvaluationSheet.Status.DRAFT,
            conformity_confirmed=False,
            submitted_at=None,
            validated_at=None,
            published_at=None,
        )
        if count:
            self.message_user(request, f"{count} fiche(s) rouverte(s) pour correction.", messages.SUCCESS)
        else:
            self.message_user(request, "Aucune fiche validee autorisee n a ete rouverte.", messages.WARNING)


@admin.register(EvaluationAdjustment)
class EvaluationAdjustmentAdmin(admin.ModelAdmin):
    form = EvaluationAdjustmentInlineForm
    list_display = ("evaluation", "student", "adjustment", "individual_grade")
    list_filter = ("evaluation__group__campaign",)
    search_fields = ("student__username", "student__first_name", "student__last_name")


@admin.register(PedagogicalDocument)
class PedagogicalDocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "language", "version", "active", "uploaded_at")
    list_filter = ("kind", "language", "active", "campaigns")
    search_fields = ("title", "description")
    filter_horizontal = ("campaigns",)
    readonly_fields = ("uploaded_at", "updated_at")


@admin.register(DocumentReadConfirmation)
class DocumentReadConfirmationAdmin(admin.ModelAdmin):
    list_display = ("document", "user", "read_at")
    list_filter = ("document",)
    search_fields = ("user__username", "user__first_name", "user__last_name", "document__title")
    readonly_fields = ("read_at",)

@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("recipient", "title", "priority", "mandatory", "created_at", "read_at")
    list_filter = ("priority", "mandatory", "read_at", "campaign")
    search_fields = ("recipient__username", "recipient__first_name", "recipient__last_name", "title", "message")
    readonly_fields = ("created_at", "read_at")

@admin.register(NotificationBroadcast)
class NotificationBroadcastAdmin(admin.ModelAdmin):
    list_display = ("title", "campaign", "created_at", "dispatched_at")
    list_filter = ("campaign", "priority", "mandatory")
    search_fields = ("title", "message")
    filter_horizontal = ("groups",)
    readonly_fields = ("created_at", "dispatched_at")

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        if not form.instance.dispatched_at:
            count = form.instance.dispatch()
            self.message_user(request, f"{count} notification(s) individuelle(s) creee(s).", messages.SUCCESS)

@admin.register(CommunicationTemplate)
class CommunicationTemplateAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "language", "active", "updated_at")
    list_filter = ("language", "active")
    search_fields = ("code", "name", "subject", "body")
    readonly_fields = ("created_at", "updated_at")


@admin.register(CommunicationDispatch)
class CommunicationDispatchAdmin(admin.ModelAdmin):
    list_display = ("template", "campaign", "recipient_count", "status", "scheduled_at", "sent_at")
    list_filter = ("status", "campaign", "template")
    search_fields = ("subject_snapshot", "body_snapshot")
    filter_horizontal = ("groups", "recipients")
    readonly_fields = ("subject_snapshot", "body_snapshot", "recipient_count", "prepared_at", "sent_at", "created_at")
    actions = ("mark_manual_sent",)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        if not form.instance.prepared_at:
            form.instance.prepare()
            self.message_user(request, f"Communication preparee pour {form.instance.recipient_count} destinataire(s).", messages.SUCCESS)

    @admin.action(description="Marquer comme envoye manuellement")
    def mark_manual_sent(self, request, queryset):
        count = 0
        for dispatch in queryset.filter(status=CommunicationDispatch.Status.PREPARED):
            dispatch.mark_manual_sent()
            count += 1
        self.message_user(request, f"{count} communication(s) marquee(s) comme envoyee(s).", messages.SUCCESS)

@admin.register(PlatformMembership)
class PlatformMembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "active", "assigned_at")
    list_filter = ("role", "active")
    search_fields = ("user__username", "user__first_name", "user__last_name", "user__email")
    readonly_fields = ("assigned_at",)
    autocomplete_fields = ("user",)

    def has_module_permission(self, request):
        return is_platform_admin_request(request)

    def has_add_permission(self, request):
        return is_platform_admin_request(request)

    def has_change_permission(self, request, obj=None):
        return is_platform_admin_request(request)

    def has_delete_permission(self, request, obj=None):
        return is_platform_admin_request(request)

@admin.register(ApplicationSetting)
class ApplicationSettingAdmin(admin.ModelAdmin):
    list_display = ("platform_name", "organization_name", "organization_abbreviation", "default_language", "email_mode", "updated_at", "updated_by")
    readonly_fields = ("updated_at", "updated_by")

    def has_module_permission(self, request):
        return is_platform_admin_request(request)


@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    list_display = ("created_at", "action", "actor", "object_type", "object_id", "campaign")
    list_filter = ("action", "object_type", "created_at")
    search_fields = ("actor__username", "actor__first_name", "actor__last_name", "object_type", "object_id", "action")
    readonly_fields = ("created_at", "actor", "action", "object_type", "object_id", "campaign", "details")
    date_hierarchy = "created_at"
    def has_module_permission(self, request): return is_platform_admin_request(request)
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False
