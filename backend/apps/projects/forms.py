from datetime import datetime
from django import forms
from django.contrib.auth import get_user_model
from django.forms import DateInput, DateTimeInput, NumberInput, TimeInput
from django.db.models import Q
from django.utils import timezone

from .models import ApplicationSetting, Campaign, CampaignMembership, GroupMembership, DefenseSession, DeliverableDefinition, EvaluationAdjustment, EvaluationSheet, MeetingDefinition, PedagogicalDocument, PlatformMembership, ProjectGroup, Topic, UserProfile, UserRoleDeclaration

def _configure_limit_pair(form, checkbox_name, value_name):
    form.fields[checkbox_name].widget.attrs.update({
        'class': 'limit-toggle',
        'data-limit-target': f'id_{value_name}',
    })
    form.fields[value_name].widget.attrs.update({
        'class': 'limit-value',
        'data-limit-checkbox': f'id_{checkbox_name}',
        'inputmode': 'numeric',
    })

class ApplicationSettingForm(forms.ModelForm):
    class Meta:
        model = ApplicationSetting
        fields = ("platform_name", "organization_name", "organization_abbreviation", "organization_mark", "default_language", "email_mode", "smtp_host", "smtp_port", "smtp_sender")
        widgets = {
            "platform_name": forms.TextInput(attrs={"class": "field-input"}),
            "organization_mark": forms.ClearableFileInput(attrs={"accept": "image/png,image/jpeg,image/webp"}),
            "smtp_host": forms.TextInput(attrs={"class": "field-input"}),
            "smtp_sender": forms.EmailInput(attrs={"class": "field-input"}),
        }


class PilotPedagogicalDocumentForm(forms.ModelForm):
    class Meta:
        model = PedagogicalDocument
        fields = ("title", "kind", "language", "description", "version", "file", "campaigns", "audience_roles", "active")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "campaigns": forms.CheckboxSelectMultiple,
            "file": forms.ClearableFileInput(attrs={"accept": ".pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.odt,.ods,.odp"}),
        }

    def __init__(self, *args, campaigns=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["campaigns"].queryset = campaigns if campaigns is not None else Campaign.objects.none()
        self.fields["campaigns"].help_text = "Laissez vide pour rendre le document disponible dans toutes les campagnes."
        self.fields["audience_roles"] = forms.MultipleChoiceField(
            label="Rôles destinataires",
            required=False,
            choices=PedagogicalDocument.AUDIENCE_CHOICES,
            widget=forms.CheckboxSelectMultiple,
            help_text="Laissez vide pour rendre le document visible par tous les rôles.",
        )
        if self.instance and self.instance.pk:
            self.fields["audience_roles"].initial = self.instance.audience_roles or []


class CampaignForm(forms.ModelForm):
    class Meta:
        model = Campaign
        fields = ("name", "programme", "academic_year", "promotion", "default_language", "min_group_size", "max_group_size", "required_meetings", "defense_duration_minutes", "report_deadline_hours", "retake_passing_mark", "oral_a_weight", "oral_b_weight", "report_a_weight", "report_b_weight", "technique_a_weight", "technique_b_weight", "final_oral_weight", "final_report_weight", "final_technical_weight", "start_date", "group_creation_deadline", "subject_deadline", "defense_period_start", "defense_period_end", "publication_deadline", "archived_at")
        widgets = {"start_date": DateInput(attrs={"type": "date"}, format="%Y-%m-%d"), "group_creation_deadline": DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"), "subject_deadline": DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"), "defense_period_start": DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"), "defense_period_end": DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"), "publication_deadline": DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"), "archived_at": DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"), "programme": forms.TextInput(attrs={"placeholder": "Ex. Bachelor 1, MSc Cybersécurité, Formation continue"}), "promotion": forms.TextInput(attrs={"placeholder": "Ex. Alternants 2027, Promotion septembre"})}
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if isinstance(field, forms.IntegerField): field.widget = NumberInput(attrs={"type": "number", "min": "1"})
        self.fields["start_date"].input_formats = ["%Y-%m-%d", "%d/%m/%Y"]
        for name in ("group_creation_deadline", "subject_deadline", "defense_period_start", "defense_period_end", "publication_deadline", "archived_at"):
            self.fields[name].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M"]



class PilotMeetingDefinitionForm(forms.ModelForm):
    class Meta:
        model = MeetingDefinition
        fields = ("sequence", "title", "objective", "due_at")
        widgets = {
            "sequence": NumberInput(attrs={"type": "number", "min": "1", "inputmode": "numeric"}),
            "title": forms.TextInput(attrs={"placeholder": "Ex. Réunion de lancement"}),
            "objective": forms.Textarea(attrs={"rows": 3, "placeholder": "Objectif et points à préparer"}),
            "due_at": DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["due_at"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M"]


class PilotDeliverableDefinitionForm(forms.ModelForm):
    class Meta:
        model = DeliverableDefinition
        fields = ("title", "description", "due_at", "required", "format_hint", "max_size_mb", "meeting_definition")
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "Ex. Compte rendu de réunion"}),
            "description": forms.Textarea(attrs={"rows": 3, "placeholder": "Consignes données aux étudiants"}),
            "due_at": DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "format_hint": forms.TextInput(attrs={"placeholder": "Ex. PDF, 10 pages maximum"}),
            "max_size_mb": NumberInput(attrs={"type": "number", "min": "1", "inputmode": "numeric"}),
        }

    def __init__(self, *args, meeting_definitions=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["due_at"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M"]
        self.fields["meeting_definition"].queryset = meeting_definitions if meeting_definitions is not None else MeetingDefinition.objects.none()
        self.fields["meeting_definition"].required = False



class TutorMeetingRecordForm(forms.Form):
    tutor_observations = forms.CharField(
        label="Observations du tuteur",
        required=False,
        widget=forms.Textarea(attrs={"rows": 5, "placeholder": "Bilan de la réunion, points d’attention et remarques du tuteur."}),
    )


class TutorTopicForm(forms.Form):
    campaign = forms.ModelChoiceField(queryset=Campaign.objects.none(), label="Campagne")
    title = forms.CharField(
        label="Titre du sujet",
        max_length=200,
        widget=forms.TextInput(attrs={"placeholder": "Ex. Mise en place d’une solution de supervision"}),
    )
    description = forms.CharField(
        label="Description du sujet",
        widget=forms.Textarea(attrs={"rows": 5, "placeholder": "Présentez le contexte, les objectifs et les livrables attendus."}),
    )

    def __init__(self, *args, campaigns=None, tutor=None, allow_after_deadline=False, **kwargs):
        self.tutor = tutor
        self.allow_after_deadline = allow_after_deadline
        super().__init__(*args, **kwargs)
        self.fields["campaign"].queryset = campaigns if campaigns is not None else Campaign.objects.none()

    def clean(self):
        cleaned = super().clean()
        campaign = cleaned.get("campaign")
        if campaign:
            if campaign.is_archived:
                self.add_error("campaign", "Une campagne archivee est en lecture seule.")
            elif (
                campaign.subject_deadline
                and campaign.subject_deadline <= timezone.now()
                and not self.allow_after_deadline
            ):
                self.add_error("campaign", "La date limite de definition des sujets est depassee pour cette campagne.")
        return cleaned


class StudentGroupCreationForm(forms.Form):
    campaign = forms.ModelChoiceField(queryset=Campaign.objects.none(), label="Campagne")
    name = forms.CharField(
        label="Nom de l’équipe (facultatif)",
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Ex. Équipe projet innovation"}),
    )

    def __init__(self, *args, campaigns=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["campaign"].queryset = campaigns if campaigns is not None else Campaign.objects.none()

    def clean_campaign(self):
        campaign = self.cleaned_data["campaign"]
        if campaign.is_archived:
            raise forms.ValidationError("Une campagne archivee est en lecture seule.")
        if campaign.group_creation_deadline and campaign.group_creation_deadline <= timezone.now():
            raise forms.ValidationError("La date limite de création des groupes est dépassée.")
        return campaign


def _user_choice_label(user):
    full_name = user.get_full_name().strip()
    return f"{full_name} ({user.username})" if full_name else user.username


class StudentTopicProposalForm(forms.Form):
    group = forms.ModelChoiceField(queryset=ProjectGroup.objects.none(), label="Groupe")
    title = forms.CharField(label="Titre du sujet", max_length=200)
    description = forms.CharField(
        label="Description du sujet",
        widget=forms.Textarea(attrs={"rows": 5, "placeholder": "Présentez le contexte, les objectifs et les livrables attendus."}),
    )
    requested_tutor = forms.ModelChoiceField(
        queryset=get_user_model().objects.none(),
        label="Tuteur souhaité (facultatif)",
        required=False,
    )

    def __init__(self, *args, groups=None, tutors=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["group"].queryset = groups if groups is not None else ProjectGroup.objects.none()
        self.fields["requested_tutor"].queryset = tutors if tutors is not None else get_user_model().objects.none()
        self.fields["requested_tutor"].label_from_instance = _user_choice_label

    def clean(self):
        cleaned = super().clean()
        group = cleaned.get("group")
        if group:
            if not group.finalized_at:
                self.add_error("group", "Le groupe doit être finalisé à l’unanimité avant de proposer un sujet.")
            campaign = group.campaign
            if campaign.is_archived:
                self.add_error("group", "Une campagne archivee est en lecture seule.")
            elif campaign.subject_deadline and campaign.subject_deadline <= timezone.now():
                self.add_error("group", "La date limite de définition des sujets est dépassée.")
            tutor = cleaned.get("requested_tutor")
            if tutor and not CampaignMembership.objects.filter(
                user=tutor,
                campaign=campaign,
                role=CampaignMembership.Role.TUTOR,
            ).exists():
                self.add_error("requested_tutor", "Ce tuteur n’est pas affecté à la campagne.")
        return cleaned


class StudentTopicEditForm(forms.Form):
    title = forms.CharField(label="Titre du sujet", max_length=200)
    description = forms.CharField(
        label="Description du sujet",
        widget=forms.Textarea(attrs={"rows": 5}),
    )
    requested_tutor = forms.ModelChoiceField(
        queryset=get_user_model().objects.none(),
        label="Tuteur souhaité (facultatif)",
        required=False,
    )

    def __init__(self, *args, tutors=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["requested_tutor"].queryset = tutors if tutors is not None else get_user_model().objects.none()
        self.fields["requested_tutor"].label_from_instance = _user_choice_label


class StudentMeetingProposalForm(forms.Form):
    group = forms.ModelChoiceField(queryset=ProjectGroup.objects.none(), label="Groupe")
    definition = forms.ModelChoiceField(queryset=MeetingDefinition.objects.none(), label="Rencontre du guide (facultative)", required=False, empty_label="Réunion supplémentaire (hors guide)")
    meeting_date = forms.DateField(label="Date", widget=DateInput(attrs={"type": "date"}))
    meeting_start_time = forms.TimeField(label="Heure de début", input_formats=["%H:%M", "%H:%M:%S"], widget=TimeInput(attrs={"type": "time"}))
    meeting_end_time = forms.TimeField(label="Heure de fin", input_formats=["%H:%M", "%H:%M:%S"], widget=TimeInput(attrs={"type": "time"}))
    agenda = forms.CharField(label="Ordre du jour", widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Indiquez les points à traiter."}))

    def __init__(self, *args, groups=None, definitions=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["group"].queryset = groups if groups is not None else ProjectGroup.objects.none()
        self.fields["definition"].queryset = definitions if definitions is not None else MeetingDefinition.objects.none()

    def clean(self):
        cleaned = super().clean()
        group = cleaned.get("group")
        definition = cleaned.get("definition")
        if group and definition and group.campaign_id != definition.campaign_id:
            self.add_error("definition", "La rencontre doit appartenir à la campagne du groupe.")
        start = cleaned.get("meeting_start_time")
        end = cleaned.get("meeting_end_time")
        if start and end and end <= start:
            self.add_error("meeting_end_time", "L’heure de fin doit être postérieure à l’heure de début.")
        return cleaned


class StudentMeetingReportForm(forms.Form):
    work_completed = forms.CharField(label="Travaux réalisés", required=False, widget=forms.Textarea(attrs={"rows": 3}))
    difficulties = forms.CharField(label="Difficultés rencontrées", required=False, widget=forms.Textarea(attrs={"rows": 3}))
    decisions = forms.CharField(label="Décisions prises", required=False, widget=forms.Textarea(attrs={"rows": 3}))
    next_actions = forms.CharField(label="Prochaines actions", required=False, widget=forms.Textarea(attrs={"rows": 3}))
    documents = forms.CharField(label="Documents associés", required=False, widget=forms.Textarea(attrs={"rows": 2}))



class PilotMeetingReportForm(forms.Form):
    work_completed = forms.CharField(label="Travaux réalisés", required=False, widget=forms.Textarea(attrs={"rows": 4}))
    difficulties = forms.CharField(label="Difficultés rencontrées", required=False, widget=forms.Textarea(attrs={"rows": 4}))
    decisions = forms.CharField(label="Décisions prises", required=False, widget=forms.Textarea(attrs={"rows": 4}))
    next_actions = forms.CharField(label="Prochaines actions", required=False, widget=forms.Textarea(attrs={"rows": 4}))
    documents = forms.CharField(label="Documents associés", required=False, widget=forms.Textarea(attrs={"rows": 3}))
    pilot_review_notes = forms.CharField(label="Remarque du pilote", required=False, widget=forms.Textarea(attrs={"rows": 3}))


class StudentDeliverableSubmissionForm(forms.Form):
    group = forms.ModelChoiceField(queryset=ProjectGroup.objects.none(), label="Groupe")
    definition = forms.ChoiceField(label="Document attendu")
    file = forms.FileField(label="Fichier", required=False)
    external_url = forms.URLField(label="Lien externe", required=False)
    comments = forms.CharField(label="Commentaire", required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, groups=None, definitions=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["group"].queryset = groups if groups is not None else ProjectGroup.objects.none()
        self._definitions = definitions if definitions is not None else DeliverableDefinition.objects.none()
        definition_choices = [("", "---------")]
        definition_choices.extend(
            (str(definition.pk), str(definition))
            for definition in self._definitions
            if definition.title.strip().casefold() != "autre"
        )
        definition_choices.append(("other", "Autre"))
        self.fields["definition"].choices = definition_choices

    def clean(self):
        cleaned = super().clean()
        group = cleaned.get("group")
        definition_value = cleaned.get("definition")
        if definition_value == "other":
            cleaned["definition"] = None
            cleaned["is_other_definition"] = True
        else:
            cleaned["is_other_definition"] = False
            try:
                definition = self._definitions.get(pk=definition_value)
            except (DeliverableDefinition.DoesNotExist, TypeError, ValueError):
                definition = None
                if definition_value:
                    self.add_error("definition", "Sélectionnez un document attendu valide.")
            cleaned["definition"] = definition
        definition = cleaned.get("definition")
        if group and definition and group.campaign_id != definition.campaign_id:
            self.add_error("definition", "Le document doit appartenir à la campagne du groupe.")
        if not cleaned.get("file") and not cleaned.get("external_url"):
            self.add_error("file", "Déposez un fichier ou indiquez un lien externe.")
        return cleaned


class JuryEvaluationForm(forms.ModelForm):
    class Meta:
        model = EvaluationSheet
        fields = ("oral_a", "oral_b", "report_a", "report_b", "technical_a", "technical_b", "conformity_confirmed", "comments")
        widgets = {"comments": forms.Textarea(attrs={"rows": 5})}


class JuryEvaluationAdjustmentForm(forms.ModelForm):
    class Meta:
        model = EvaluationAdjustment
        fields = ("adjustment", "justification")
        widgets = {"adjustment": forms.NumberInput(attrs={"step": "0.01", "min": "-20", "max": "20"}), "justification": forms.Textarea(attrs={"rows": 3, "placeholder": "Justification obligatoire si la valeur est différente de 0"})}
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["justification"].required = False


class DefensePlanningForm(forms.Form):
    campaign = forms.ModelChoiceField(queryset=Campaign.objects.none(), label="Campagne")
    starts_at = forms.DateTimeField(label="Début de la plage", input_formats=["%Y-%m-%dT%H:%M", "%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S"], widget=DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"))
    ends_at = forms.DateTimeField(label="Fin de la plage", input_formats=["%Y-%m-%dT%H:%M", "%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S"], widget=DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"))
    duration_minutes = forms.IntegerField(label="Durée d’une soutenance (minutes)", min_value=1, initial=40)
    pause_minutes = forms.IntegerField(label="Pause entre deux créneaux (minutes)", min_value=0, initial=10)
    rooms = forms.CharField(label="Salles", help_text="Séparez les salles par des virgules.", widget=forms.Textarea(attrs={"rows": 2, "placeholder": "Salle A, Salle B"}))
    def __init__(self, *args, campaigns=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["campaign"].queryset = campaigns if campaigns is not None else Campaign.objects.none()
    def clean(self):
        cleaned = super().clean()
        if cleaned.get("starts_at") and cleaned.get("ends_at") and cleaned["ends_at"] <= cleaned["starts_at"]: raise forms.ValidationError("La fin de la plage doit être postérieure à son début.")
        rooms = [room.strip() for room in (cleaned.get("rooms") or "").split(",") if room.strip()]
        if not rooms: self.add_error("rooms", "Indiquez au moins une salle.")
        cleaned["rooms_list"] = rooms
        return cleaned


class PilotDefenseSessionForm(forms.ModelForm):
    ends_at = forms.TimeField(
        label="Fin",
        input_formats=["%H:%M", "%H:%M:%S"],
        widget=TimeInput(attrs={"type": "time"}, format="%H:%M"),
    )

    class Meta:
        model = DefenseSession
        fields = ("starts_at", "ends_at", "mode", "room", "meeting_url")
        widgets = {
            "starts_at": DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "ends_at": TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "room": forms.TextInput(attrs={"placeholder": "Salle ou campus"}),
            "meeting_url": forms.URLInput(attrs={"placeholder": "Lien Teams ou visioconférence"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            if self.instance.starts_at:
                local_start = timezone.localtime(self.instance.starts_at)
                self.initial["starts_at"] = local_start.strftime("%Y-%m-%dT%H:%M")
            if self.instance.ends_at:
                self.initial["ends_at"] = timezone.localtime(self.instance.ends_at).strftime("%H:%M")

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
                self.add_error("ends_at", "L’heure de fin doit être postérieure à l’heure de début.")
            cleaned["ends_at"] = combined
        return cleaned


class PilotDefenseCreateForm(PilotDefenseSessionForm):
    group = forms.ModelChoiceField(
        queryset=ProjectGroup.objects.none(),
        label="Groupe",
    )

    class Meta(PilotDefenseSessionForm.Meta):
        fields = ("group", "starts_at", "ends_at", "mode", "room", "meeting_url")

    def __init__(self, *args, campaigns=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["group"].queryset = ProjectGroup.objects.filter(
            campaign__in=campaigns if campaigns is not None else Campaign.objects.none(),
        ).exclude(
            defense_sessions__kind=DefenseSession.Kind.NORMAL,
        ).select_related("campaign").order_by("campaign", "identifier")


class PilotRetakeCreateForm(forms.Form):
    participants = forms.ModelMultipleChoiceField(
        queryset=GroupMembership.objects.none(),
        label="Étudiants concernés",
        widget=forms.CheckboxSelectMultiple(attrs={"class": "retake-participant-list"}),
    )
    starts_at = forms.DateTimeField(
        label="Début",
        input_formats=["%Y-%m-%dT%H:%M", "%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S"],
        widget=DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
    )
    ends_at = forms.TimeField(
        label="Fin",
        input_formats=["%H:%M", "%H:%M:%S"],
        widget=TimeInput(attrs={"type": "time"}, format="%H:%M"),
    )
    mode = forms.ChoiceField(label="Mode", choices=DefenseSession.Mode.choices)
    room = forms.CharField(label="Salle", required=False, widget=forms.TextInput(attrs={"placeholder": "Salle ou campus"}))
    meeting_url = forms.URLField(label="Lien de visioconférence", required=False, widget=forms.URLInput(attrs={"placeholder": "Lien Teams ou visioconférence"}))

    def __init__(self, *args, eligible_members=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["participants"].queryset = eligible_members if eligible_members is not None else GroupMembership.objects.none()

        def participant_label(membership):
            full_name = membership.user.get_full_name().strip()
            username = membership.user.username
            return f"{full_name} ({username})" if full_name else username

        self.fields["participants"].label_from_instance = participant_label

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
                self.add_error("ends_at", "L’heure de fin doit être postérieure à l’heure de début.")
            cleaned["ends_at"] = combined
        if cleaned.get("mode") == DefenseSession.Mode.ONSITE and not (cleaned.get("room") or "").strip():
            self.add_error("room", "Indiquez une salle pour une soutenance en présentiel.")
        if cleaned.get("mode") == DefenseSession.Mode.REMOTE and not cleaned.get("meeting_url"):
            self.add_error("meeting_url", "Indiquez un lien pour une soutenance à distance.")
        return cleaned


class ProfileUserForm(forms.ModelForm):
    class Meta:
        model = get_user_model()
        fields = ("first_name", "last_name", "email")
        labels = {"first_name": "Prénom", "last_name": "Nom", "email": "Adresse e-mail"}
        widgets = {"email": forms.EmailInput(attrs={"autocomplete": "email"})}


class ProfileForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ("phone", "address", "notification_email_preference")
        widgets = {
            "phone": forms.TextInput(attrs={"autocomplete": "tel"}),
            "address": forms.Textarea(attrs={"rows": 3, "autocomplete": "street-address"}),
            "notification_email_preference": forms.Select(),
        }


class PilotCampaignMembershipForm(forms.ModelForm):
    class Meta:
        model = CampaignMembership
        fields = ("user", "campaign", "role", "tutor_capacity_limited", "tutor_capacity", "jury_capacity_limited", "jury_capacity")

    def __init__(self, *args, campaigns=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["user"].queryset = get_user_model().objects.filter(is_superuser=False).exclude(pk__in=PlatformMembership.objects.values("user_id")).order_by("last_name", "first_name", "username")
        self.fields["campaign"].queryset = campaigns if campaigns is not None else Campaign.objects.none()
        self.fields["role"].choices = [choice for choice in CampaignMembership.Role.choices if choice[0] not in {CampaignMembership.Role.PILOT, CampaignMembership.Role.ASSISTANT}]
        for name in ("tutor_capacity", "jury_capacity"):
            self.fields[name].required = False
        _configure_limit_pair(self, "tutor_capacity_limited", "tutor_capacity")
        _configure_limit_pair(self, "jury_capacity_limited", "jury_capacity")


class PilotRoleUserCreationForm(forms.Form):
    username = forms.CharField(label="Identifiant", max_length=150)
    first_name = forms.CharField(label="Prénom", max_length=150)
    last_name = forms.CharField(label="Nom", max_length=150)
    email = forms.EmailField(label="Adresse e-mail")

    def clean(self):
        cleaned = super().clean()
        User = get_user_model()
        username = cleaned.get("username")
        email = cleaned.get("email")
        if username and User.objects.filter(username=username).exists():
            self.add_error("username", "Cet identifiant existe déjà. Utilisez l’affectation d’un utilisateur existant.")
        if email and User.objects.filter(email__iexact=email).exists():
            self.add_error("email", "Cette adresse e-mail existe déjà. Utilisez l’affectation d’un utilisateur existant.")
        return cleaned


class PilotRoleAssignmentForm(forms.Form):
    users = forms.ModelMultipleChoiceField(
        label="Utilisateurs existants",
        queryset=get_user_model().objects.none(),
        widget=forms.SelectMultiple(attrs={"size": "8", "class": "multi-select"}),
    )
    campaigns = forms.ModelMultipleChoiceField(
        label="Campagnes à affecter",
        queryset=Campaign.objects.none(),
        widget=forms.CheckboxSelectMultiple,
    )
    tutor_capacity_limited = forms.BooleanField(label="Limiter le nombre de groupes encadrés", required=False)
    tutor_capacity = forms.IntegerField(label="Nombre maximal de groupes encadrés", min_value=1, required=False)
    jury_capacity_limited = forms.BooleanField(label="Limiter le nombre de jurys", required=False)
    jury_capacity = forms.IntegerField(label="Nombre maximal de jurys", min_value=1, required=False)

    def __init__(self, *args, role=None, campaigns=None, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.role = role
        self.actor = actor
        assigned_user_ids = CampaignMembership.objects.filter(
            campaign__in=campaigns if campaigns is not None else Campaign.objects.none(),
            role=role,
        ).values("user_id")
        owned_pending_user_ids = UserRoleDeclaration.objects.filter(
            role=role,
            declared_by=self.actor,
        ).values("user_id") if self.actor is not None else UserRoleDeclaration.objects.none().values("user_id")
        declared_users = UserRoleDeclaration.objects.filter(role=role)
        visible_user_ids = declared_users.filter(
            Q(user_id__in=assigned_user_ids) | Q(user_id__in=owned_pending_user_ids)
        ).values("user_id")
        pilot_user_ids = CampaignMembership.objects.filter(
            campaign__in=campaigns if campaigns is not None else Campaign.objects.none(),
            role=CampaignMembership.Role.PILOT,
        ).values("user_id")
        user_scope = Q(pk__in=visible_user_ids)
        if role in {CampaignMembership.Role.TUTOR, CampaignMembership.Role.JURY_MEMBER}:
            user_scope |= Q(pk__in=pilot_user_ids)
        self.fields["users"].queryset = get_user_model().objects.filter(
            is_superuser=False,
        ).filter(user_scope).exclude(pk__in=PlatformMembership.objects.values("user_id")).order_by("last_name", "first_name", "username")
        self.fields["users"].label_from_instance = (
            lambda user: (
                f"{user.get_full_name().strip()} — {user.username}"
                if user.get_full_name().strip()
                else user.username
            )
        )
        self.fields["campaigns"].queryset = campaigns if campaigns is not None else Campaign.objects.none()
        _configure_limit_pair(self, "tutor_capacity_limited", "tutor_capacity")
        _configure_limit_pair(self, "jury_capacity_limited", "jury_capacity")
        if role != CampaignMembership.Role.TUTOR:
            self.fields["tutor_capacity_limited"].widget = forms.HiddenInput()
            self.fields["tutor_capacity"].widget = forms.HiddenInput()
        if role != CampaignMembership.Role.JURY_MEMBER:
            self.fields["jury_capacity_limited"].widget = forms.HiddenInput()
            self.fields["jury_capacity"].widget = forms.HiddenInput()

    def clean(self):
        cleaned = super().clean()
        role = self.role
        if role not in {CampaignMembership.Role.STUDENT, CampaignMembership.Role.TUTOR, CampaignMembership.Role.JURY_MEMBER}:
            raise forms.ValidationError("Ce rôle n’est pas géré par l’espace pilote.")
        if role == CampaignMembership.Role.TUTOR and cleaned.get("tutor_capacity_limited") and not cleaned.get("tutor_capacity"):
            self.add_error("tutor_capacity", "Saisissez une capacité ou désactivez la limite.")
        if role == CampaignMembership.Role.JURY_MEMBER and cleaned.get("jury_capacity_limited") and not cleaned.get("jury_capacity"):
            self.add_error("jury_capacity", "Saisissez une capacité ou désactivez la limite.")
        if role in {CampaignMembership.Role.TUTOR, CampaignMembership.Role.JURY_MEMBER}:
            selected_users = cleaned.get("users")
            if selected_users and UserRoleDeclaration.objects.filter(
                user__in=selected_users,
                role=UserRoleDeclaration.Role.STUDENT,
            ).exists():
                self.add_error("users", "Un étudiant ne peut pas être affecté comme tuteur ou membre du jury.")
        return cleaned



class PilotExistingRoleAttachmentForm(forms.Form):
    identifier_or_email = forms.CharField(
        label="Compte existant (identifiant ou adresse e-mail)",
        max_length=254,
        help_text="Le compte doit déjà être déclaré dans le rôle source. Aucun doublon de compte ne sera créé.",
        widget=forms.TextInput(attrs={"autocomplete": "off", "placeholder": "Identifiant exact ou adresse e-mail"}),
    )
    campaign = forms.ModelChoiceField(label="Campagne à affecter", queryset=Campaign.objects.none())
    tutor_capacity_limited = forms.BooleanField(label="Limiter le nombre de groupes encadrés", required=False)
    tutor_capacity = forms.IntegerField(label="Nombre maximal de groupes encadrés", min_value=1, required=False)
    jury_capacity_limited = forms.BooleanField(label="Limiter le nombre de jurys", required=False)
    jury_capacity = forms.IntegerField(label="Nombre maximal de jurys", min_value=1, required=False)

    def __init__(self, *args, campaigns=None, source_role=None, target_role=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.source_role = source_role
        self.target_role = target_role
        self.fields["campaign"].queryset = campaigns if campaigns is not None else Campaign.objects.none()
        _configure_limit_pair(self, "tutor_capacity_limited", "tutor_capacity")
        _configure_limit_pair(self, "jury_capacity_limited", "jury_capacity")
        if target_role != CampaignMembership.Role.TUTOR:
            self.fields["tutor_capacity_limited"].widget = forms.HiddenInput()
            self.fields["tutor_capacity"].widget = forms.HiddenInput()
        if target_role != CampaignMembership.Role.JURY_MEMBER:
            self.fields["jury_capacity_limited"].widget = forms.HiddenInput()
            self.fields["jury_capacity"].widget = forms.HiddenInput()

    def clean(self):
        cleaned = super().clean()
        value = (cleaned.get("identifier_or_email") or "").strip()
        if value and self.source_role:
            User = get_user_model()
            matches = User.objects.filter(
                Q(username__iexact=value) | Q(email__iexact=value),
                is_superuser=False,
            ).exclude(pk__in=PlatformMembership.objects.values("user_id"))
            if not matches.exists():
                self.add_error("identifier_or_email", "Aucun compte correspondant n’a été trouvé.")
            elif matches.count() > 1:
                self.add_error("identifier_or_email", "Plusieurs comptes correspondent. Utilisez l’identifiant exact.")
            else:
                user = matches.first()
                if UserRoleDeclaration.objects.filter(
                    user=user,
                    role=UserRoleDeclaration.Role.STUDENT,
                ).exists():
                    self.add_error("identifier_or_email", "Ce compte est déclaré comme étudiant et ne peut pas cumuler ce rôle.")
                elif not (
                    UserRoleDeclaration.objects.filter(user=user, role=self.source_role).exists()
                    or CampaignMembership.objects.filter(user=user, role=self.source_role).exists()
                ):
                    source_label = dict(CampaignMembership.Role.choices).get(self.source_role, self.source_role)
                    self.add_error("identifier_or_email", f"Ce compte n’est pas déclaré comme {source_label.lower()}.")
                else:
                    cleaned["role_user"] = user
        target_role = self.target_role
        if target_role == CampaignMembership.Role.TUTOR and cleaned.get("tutor_capacity_limited") and not cleaned.get("tutor_capacity"):
            self.add_error("tutor_capacity", "Saisissez une capacité ou désactivez la limite.")
        if target_role == CampaignMembership.Role.JURY_MEMBER and cleaned.get("jury_capacity_limited") and not cleaned.get("jury_capacity"):
            self.add_error("jury_capacity", "Saisissez une capacité ou désactivez la limite.")
        return cleaned


class PilotExistingTutorForm(forms.Form):
    identifier_or_email = forms.CharField(
        label="Compte existant (identifiant ou adresse e-mail)",
        max_length=254,
        help_text="Le compte doit déjà exister. S’il n’est pas encore déclaré comme tuteur, ce formulaire lui attribuera explicitement le rôle Tuteur.",
        widget=forms.TextInput(attrs={"autocomplete": "off", "placeholder": "Identifiant exact ou adresse e-mail"}),
    )
    campaign = forms.ModelChoiceField(label="Campagne à affecter", queryset=Campaign.objects.none())
    tutor_capacity_limited = forms.BooleanField(label="Limiter le nombre de groupes encadrés", required=False)
    tutor_capacity = forms.IntegerField(label="Nombre maximal de groupes encadrés", min_value=1, required=False)

    def __init__(self, *args, campaigns=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["campaign"].queryset = campaigns if campaigns is not None else Campaign.objects.none()
        _configure_limit_pair(self, "tutor_capacity_limited", "tutor_capacity")

    def clean(self):
        cleaned = super().clean()
        value = (cleaned.get("identifier_or_email") or "").strip()
        if value:
            User = get_user_model()
            matches = User.objects.filter(
                Q(username__iexact=value) | Q(email__iexact=value),
                is_superuser=False,
            ).exclude(pk__in=PlatformMembership.objects.values("user_id"))
            if not matches.exists():
                self.add_error("identifier_or_email", "Aucun tuteur déclaré ne correspond à cet identifiant ou cette adresse e-mail.")
            elif matches.count() > 1:
                self.add_error("identifier_or_email", "Plusieurs comptes correspondent. Utilisez l’identifiant exact.")
            else:
                user = matches.first()
                if UserRoleDeclaration.objects.filter(
                    user=user,
                    role=UserRoleDeclaration.Role.STUDENT,
                ).exists():
                    self.add_error(
                        "identifier_or_email",
                        "Ce compte est déclaré comme étudiant. Il ne peut pas être transformé en tuteur.",
                    )
                else:
                    cleaned["tutor_user"] = user
                    cleaned["tutor_needs_declaration"] = not UserRoleDeclaration.objects.filter(
                        user=user,
                        role=UserRoleDeclaration.Role.TUTOR,
                    ).exists()
        if cleaned.get("tutor_capacity_limited") and not cleaned.get("tutor_capacity"):
            self.add_error("tutor_capacity", "Saisissez une capacité ou désactivez la limite.")
        return cleaned


class PilotUsersImportForm(forms.Form):
    file = forms.FileField(
        label="Fichier CSV",
        help_text="Colonnes acceptées : Nom, Prénom, E-mail et éventuellement Identifiant. L’identifiant est créé automatiquement s’il manque. Encodage UTF-8.",
        widget=forms.ClearableFileInput(attrs={"accept": ".csv,text/csv"}),
    )



class PilotUserCreationForm(forms.Form):
    username = forms.CharField(label="Identifiant", max_length=150)
    first_name = forms.CharField(label="Prénom", max_length=150)
    last_name = forms.CharField(label="Nom", max_length=150)
    email = forms.EmailField(label="Adresse e-mail")

    def clean(self):
        cleaned = super().clean()
        User = get_user_model()
        username = cleaned.get("username")
        email = cleaned.get("email")
        if username and User.objects.filter(username=username).exists():
            self.add_error("username", "Cet identifiant existe déjà. Utilisez l’affectation d’un utilisateur existant.")
        if email and User.objects.filter(email__iexact=email).exists():
            self.add_error("email", "Cette adresse e-mail existe déjà. Utilisez l’affectation d’un utilisateur existant.")
        return cleaned


class PilotAssignmentForm(forms.Form):
    user = forms.ModelChoiceField(label="Utilisateur existant", queryset=get_user_model().objects.none())
    campaigns = forms.ModelMultipleChoiceField(label="Campagnes à affecter", queryset=Campaign.objects.none(), widget=forms.CheckboxSelectMultiple)

    def __init__(self, *args, campaigns=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["user"].queryset = get_user_model().objects.filter(is_superuser=False).exclude(pk__in=PlatformMembership.objects.values("user_id")).order_by("last_name", "first_name", "username")
        self.fields["campaigns"].queryset = campaigns if campaigns is not None else Campaign.objects.none()

    def clean(self):
        cleaned = super().clean()
        user = cleaned.get("user")
        campaigns = cleaned.get("campaigns")
        if user and campaigns:
            occupied = CampaignMembership.objects.filter(campaign__in=campaigns, role=CampaignMembership.Role.PILOT).exclude(user=user).select_related("campaign", "user")
            if occupied.exists():
                names = ", ".join(str(item.campaign) for item in occupied)
                self.add_error("campaigns", f"Un autre pilote est déjà affecté à : {names}.")
        return cleaned


class PlatformAssistantAssignmentForm(forms.Form):
    user = forms.ModelChoiceField(label="Utilisateur existant", queryset=get_user_model().objects.none())
    campaigns = forms.ModelMultipleChoiceField(
        label="Campagnes à affecter",
        queryset=Campaign.objects.none(),
        widget=forms.CheckboxSelectMultiple,
    )

    def __init__(self, *args, campaigns=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["user"].queryset = (
            get_user_model().objects.filter(is_superuser=False)
            .exclude(pk__in=PlatformMembership.objects.values("user_id"))
            .order_by("last_name", "first_name", "username")
        )
        self.fields["campaigns"].queryset = campaigns if campaigns is not None else Campaign.objects.none()


class PilotReplacementForm(forms.Form):
    user = forms.ModelChoiceField(label="Nouveau pilote", queryset=get_user_model().objects.none())

    def __init__(self, *args, exclude_user=None, **kwargs):
        super().__init__(*args, **kwargs)
        queryset = get_user_model().objects.filter(is_superuser=False).exclude(pk__in=PlatformMembership.objects.values("user_id")).order_by("last_name", "first_name", "username")
        if exclude_user is not None:
            queryset = queryset.exclude(pk=exclude_user.pk)
        self.fields["user"].queryset = queryset
