from datetime import timedelta
from decimal import Decimal
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models
from django.db.models import Max
from django.utils import timezone


class Campaign(models.Model):
    class Programme(models.TextChoices):
        BACHELOR_2 = "BACHELOR_2", "Bachelor 2"
        BACHELOR = "BACHELOR", "Bachelor 3"
        MSC = "MSC", "MSc"
    class Language(models.TextChoices):
        FRENCH = "fr", "Français"
        ENGLISH = "en", "English"
    name = models.CharField(max_length=150, verbose_name="Nom de la campagne")
    programme = models.CharField(max_length=100, verbose_name="Programme / formation")

    def get_programme_display(self):
        """Compatibility helper for templates and existing callers."""
        if isinstance(self.programme, self.Programme):
            return self.programme.label
        return dict(self.Programme.choices).get(self.programme, self.programme)
    academic_year = models.CharField(max_length=20, verbose_name="Année universitaire")
    promotion = models.CharField(max_length=100, verbose_name="Promotion")
    start_date = models.DateField(null=True, verbose_name="Date de début de la campagne")
    default_language = models.CharField(max_length=2, choices=Language.choices, default=Language.FRENCH)
    min_group_size = models.PositiveSmallIntegerField(verbose_name="Effectif minimal des groupes")
    max_group_size = models.PositiveSmallIntegerField(verbose_name="Effectif maximal des groupes")
    required_meetings = models.PositiveSmallIntegerField(default=3, verbose_name="Nombre de réunions obligatoires")
    defense_duration_minutes = models.PositiveSmallIntegerField(default=40, verbose_name="Durée de soutenance (minutes)")
    report_deadline_hours = models.PositiveSmallIntegerField(default=48, verbose_name="Rapport avant soutenance (heures)")
    retake_passing_mark = models.DecimalField(max_digits=4, decimal_places=2, default=10, verbose_name="Seuil de réussite (sur 20)")
    group_creation_deadline = models.DateTimeField(null=True, blank=True, verbose_name="Date limite de création des groupes")
    subject_deadline = models.DateTimeField(null=True, blank=True, verbose_name="Date limite de définition des sujets")
    publication_deadline = models.DateTimeField(null=True, blank=True, verbose_name="Date de publication des résultats")
    archived_at = models.DateTimeField(null=True, blank=True, verbose_name="Date d’archivage")
    defense_period_start = models.DateTimeField(null=True, blank=True, verbose_name="Début de la période des soutenances")
    defense_period_end = models.DateTimeField(null=True, blank=True, verbose_name="Fin de la période des soutenances")
    oral_a_weight = models.PositiveSmallIntegerField(default=1, verbose_name="Pondération oral A")
    oral_b_weight = models.PositiveSmallIntegerField(default=1, verbose_name="Pondération oral B")
    report_a_weight = models.PositiveSmallIntegerField(default=1, verbose_name="Pondération rapport A")
    report_b_weight = models.PositiveSmallIntegerField(default=1, verbose_name="Pondération rapport B")
    technique_a_weight = models.PositiveSmallIntegerField(default=1, verbose_name="Pondération technique A")
    technique_b_weight = models.PositiveSmallIntegerField(default=3, verbose_name="Pondération technique B")
    final_oral_weight = models.PositiveSmallIntegerField(default=1, verbose_name="Pondération finale oral")
    final_report_weight = models.PositiveSmallIntegerField(default=1, verbose_name="Pondération finale rapport")
    final_technical_weight = models.PositiveSmallIntegerField(default=2, verbose_name="Pondération finale technique")
    class Meta:
        ordering = ["-academic_year", "name"]
        constraints = [models.UniqueConstraint(fields=["name", "academic_year", "promotion"], name="unique_campaign_period")]
    def clean(self):
        if self.min_group_size > self.max_group_size:
            raise ValidationError({"max_group_size": "La taille maximale doit etre au moins egale au minimum."})
        if self.start_date and self.group_creation_deadline and self.start_date > self.group_creation_deadline.date():
            raise ValidationError({"group_creation_deadline": "La creation des groupes doit commencer apres le debut de la campagne."})
        if self.group_creation_deadline and self.subject_deadline and self.group_creation_deadline > self.subject_deadline:
            raise ValidationError({"subject_deadline": "La date limite des sujets doit être postérieure ou égale à celle des groupes."})
        if self.defense_period_start and self.defense_period_end and self.defense_period_start >= self.defense_period_end:
            raise ValidationError({"defense_period_end": "La fin de la période doit être postérieure au début."})
        for field in ("oral_a_weight", "oral_b_weight", "report_a_weight", "report_b_weight", "technique_a_weight", "technique_b_weight", "final_oral_weight", "final_report_weight", "final_technical_weight"):
            if getattr(self, field) < 1:
                raise ValidationError({field: "La pondération doit être supérieure ou égale à 1."})
    @property
    def is_archived(self): return bool(self.archived_at and self.archived_at <= timezone.now())
    def __str__(self): return f"{self.name} - {self.academic_year}"


class CampaignMembership(models.Model):
    class Role(models.TextChoices):
        PILOT = "PILOT", "Pilote"
        TUTOR = "TUTOR", "Tuteur"
        JURY_MEMBER = "JURY_MEMBER", "Membre du jury"
        ASSISTANT = "ASSISTANT", "Assistant(e)"
        STUDENT = "STUDENT", "Étudiant"
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=20, choices=Role.choices)
    tutor_capacity_limited = models.BooleanField(default=False, verbose_name="Limiter le nombre de groupes encadres")
    tutor_capacity = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="Nombre maximal de groupes encadres")
    jury_capacity_limited = models.BooleanField(default=False, verbose_name="Limiter le nombre de jurys")
    jury_capacity = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="Nombre maximal de jurys")
    class Meta:
        ordering = ["campaign", "role", "user__last_name", "user__first_name"]
        constraints = [models.UniqueConstraint(fields=["user", "campaign", "role"], name="unique_user_campaign_role")]
    def clean(self):
        if self.role == self.Role.PILOT and self.campaign_id and CampaignMembership.objects.filter(campaign_id=self.campaign_id, role=self.Role.PILOT).exclude(pk=self.pk).exists():
            raise ValidationError({"campaign": "Une campagne ne peut avoir qu’un seul pilote."})
        if self.role == self.Role.TUTOR:
            if self.tutor_capacity_limited and (self.tutor_capacity is None or self.tutor_capacity < 1):
                raise ValidationError({"tutor_capacity": "Saisissez une capacite tuteur d au moins 1, ou desactivez la limite."})
            if not self.tutor_capacity_limited: self.tutor_capacity = None
            self.jury_capacity_limited = False; self.jury_capacity = None
        elif self.role == self.Role.JURY_MEMBER:
            if self.jury_capacity_limited and (self.jury_capacity is None or self.jury_capacity < 1):
                raise ValidationError({"jury_capacity": "Saisissez une capacite jury d au moins 1, ou desactivez la limite."})
            if not self.jury_capacity_limited: self.jury_capacity = None
            self.tutor_capacity_limited = False; self.tutor_capacity = None
        else:
            self.tutor_capacity_limited = False; self.tutor_capacity = None
            self.jury_capacity_limited = False; self.jury_capacity = None
    def __str__(self): return f"{self.user} - {self.get_role_display()} - {self.campaign}"


class ProjectGroup(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.PROTECT, related_name="groups")
    identifier = models.PositiveIntegerField(null=True, blank=True, editable=False, verbose_name="Numéro automatique")
    name = models.CharField(max_length=150, blank=True, verbose_name="Nom de l’équipe (facultatif)")
    responsible = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="responsible_project_groups", verbose_name="Responsable facultatif")
    finalized_at = models.DateTimeField(null=True, blank=True, editable=False, verbose_name="Groupe finalisé le")
    pedagogically_validated_at = models.DateTimeField(null=True, blank=True, editable=False, verbose_name="Validation pédagogique le")
    class Meta:
        ordering = ["campaign", "identifier"]
        constraints = [models.UniqueConstraint(fields=["campaign", "identifier"], name="unique_group_identifier_per_campaign")]
    def clean(self):
        if self.name and ProjectGroup.objects.filter(
            campaign=self.campaign,
            name__iexact=self.name.strip(),
        ).exclude(pk=self.pk).exists():
            raise ValidationError({"name": "Un autre groupe porte déjà ce nom dans cette campagne."})
    def save(self, *args, **kwargs):
        if self._state.adding and not self.identifier:
            self.identifier = (ProjectGroup.objects.filter(campaign=self.campaign).aggregate(max_identifier=Max("identifier"))["max_identifier"] or 0) + 1
        super().save(*args, **kwargs)
    @property
    def member_count(self): return self.members.count()
    @property
    def is_complete(self): return self.member_count >= self.campaign.min_group_size
    @property
    def is_unanimously_confirmed(self): return self.member_count > 0 and self.members.filter(confirmed=True).count() == self.member_count
    @property
    def defense_session(self):
        return self.defense_sessions.filter(kind=DefenseSession.Kind.NORMAL).first()
    @property
    def evaluation(self):
        return self.evaluations.filter(session__kind=DefenseSession.Kind.NORMAL).first()
    def finalize_if_confirmed(self):
        self.synchronize_lifecycle()

    def synchronize_lifecycle(self):
        if not self.pk:
            return
        has_assignment = TopicAssignment.objects.filter(group=self).exists()
        updates = {}
        if self.is_complete and self.is_unanimously_confirmed and self.finalized_at is None:
            self.finalized_at = timezone.now()
            updates["finalized_at"] = self.finalized_at
        elif not self.is_complete or not self.is_unanimously_confirmed:
            if not has_assignment and self.finalized_at is not None:
                self.finalized_at = None
                updates["finalized_at"] = None
        if has_assignment and self.pedagogically_validated_at is None:
            self.pedagogically_validated_at = timezone.now()
            updates["pedagogically_validated_at"] = self.pedagogically_validated_at
        elif not has_assignment and self.pedagogically_validated_at is not None:
            self.pedagogically_validated_at = None
            updates["pedagogically_validated_at"] = None
        if updates:
            type(self).objects.filter(pk=self.pk).update(**updates)
    def __str__(self):
        label = f"G{self.identifier}" if self.identifier is not None else "Groupe"
        if self.name:
            label += f" - {self.name}"
        return f"{label} - {self.campaign}"


class GroupMembership(models.Model):
    group = models.ForeignKey(ProjectGroup, on_delete=models.CASCADE, related_name="members")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    joined_at = models.DateTimeField(auto_now_add=True)
    confirmed = models.BooleanField(default=False, verbose_name="Confirme la finalisation")
    class Meta:
        ordering = ["group", "joined_at"]
        constraints = [models.UniqueConstraint(fields=["group", "user"], name="unique_group_member")]
    def clean(self):
        if not self.group_id: raise ValidationError({"group": "Selectionnez un groupe."})
        if not self.user_id: raise ValidationError({"user": "Selectionnez l etudiant a ajouter au groupe."})
        if not CampaignMembership.objects.filter(user=self.user, campaign=self.group.campaign, role=CampaignMembership.Role.STUDENT).exists():
            raise ValidationError("Seuls les etudiants de la campagne peuvent rejoindre un groupe.")
        if GroupMembership.objects.filter(user=self.user, group__campaign=self.group.campaign).exclude(pk=self.pk).exists():
            raise ValidationError("Un etudiant ne peut appartenir qu a un groupe par campagne.")
        if not self.pk and self.group.member_count >= self.group.campaign.max_group_size: raise ValidationError("Le groupe a atteint sa capacite maximale.")
    def save(self, *args, **kwargs):
        self.full_clean()
        result = super().save(*args, **kwargs)
        self.group.synchronize_lifecycle()
        return result

    def delete(self, *args, **kwargs):
        group = self.group
        result = super().delete(*args, **kwargs)
        group.synchronize_lifecycle()
        return result

    def __str__(self): return f"{self.user} dans {self.group}"


class MeetingDefinition(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="meeting_definitions")
    sequence = models.PositiveSmallIntegerField(verbose_name="Numéro de réunion")
    title = models.CharField(max_length=150, verbose_name="Intitulé")
    objective = models.TextField(blank=True, verbose_name="Objectif")
    due_at = models.DateTimeField(null=True, blank=True, verbose_name="Échéance")
    class Meta:
        ordering = ["campaign", "sequence"]
        constraints = [models.UniqueConstraint(fields=["campaign", "sequence"], name="unique_meeting_definition_sequence")]
    def __str__(self): return f"R{self.sequence} - {self.title} - {self.campaign}"


class ProjectMeeting(models.Model):
    class Status(models.TextChoices):
        PROPOSED = "PROPOSED", "Créneau proposé"
        ACCEPTED = "ACCEPTED", "Créneau accepté"
        ALTERNATIVE_PROPOSED = "ALTERNATIVE_PROPOSED", "Autre créneau proposé"
        REPORT_SUBMITTED = "REPORT_SUBMITTED", "Compte rendu soumis"
        REPORT_TO_CORRECT = "REPORT_TO_CORRECT", "Compte rendu à corriger"
        VALIDATED = "VALIDATED", "Validée par le tuteur"
        CANCELLED = "CANCELLED", "Annulée / réunion non tenue"

    ACTIVE_STATUSES = (
        Status.PROPOSED,
        Status.ACCEPTED,
        Status.ALTERNATIVE_PROPOSED,
        Status.REPORT_SUBMITTED,
        Status.REPORT_TO_CORRECT,
    )
    group = models.ForeignKey(ProjectGroup, on_delete=models.PROTECT, related_name="meetings")
    definition = models.ForeignKey(MeetingDefinition, on_delete=models.PROTECT, null=True, blank=True, related_name="meetings", verbose_name="Réunion paramétrée")
    proposed_start = models.DateTimeField(verbose_name="Créneau proposé par les étudiants")
    proposed_end = models.DateTimeField(null=True, blank=True, verbose_name="Fin du créneau proposé")
    confirmed_start = models.DateTimeField(null=True, blank=True, verbose_name="Créneau confirmé")
    confirmed_end = models.DateTimeField(null=True, blank=True, verbose_name="Fin du créneau confirmé")
    agenda = models.TextField(verbose_name="Ordre du jour")
    status = models.CharField(max_length=25, choices=Status.choices, default=Status.PROPOSED)
    work_completed = models.TextField(blank=True, verbose_name="Travaux réalisés")
    difficulties = models.TextField(blank=True, verbose_name="Difficultés")
    decisions = models.TextField(blank=True, verbose_name="Décisions")
    next_actions = models.TextField(blank=True, verbose_name="Prochaines actions")
    documents = models.TextField(blank=True, verbose_name="Documents associés")
    tutor_observations = models.TextField(blank=True, verbose_name="Observations du tuteur")
    pilot_review_notes = models.TextField(blank=True, verbose_name="Remarques du pilote")
    cancellation_reason = models.TextField(blank=True, verbose_name="Motif d’annulation")
    validated_at = models.DateTimeField(null=True, blank=True, editable=False, verbose_name="Validée le")
    cancelled_at = models.DateTimeField(null=True, blank=True, editable=False, verbose_name="Annulée le")
    class Meta: ordering = ["group", "proposed_start"]
    def clean(self):
        if self.definition_id and self.definition.campaign_id != self.group.campaign_id: raise ValidationError({"definition": "La reunion parametree doit appartenir a la campagne du groupe."})
        if self.proposed_end and self.proposed_end <= self.proposed_start: raise ValidationError({"proposed_end": "La fin doit etre posterieure au debut propose."})
        if self.confirmed_start and self.confirmed_end and self.confirmed_end <= self.confirmed_start: raise ValidationError({"confirmed_end": "La fin doit etre posterieure au debut confirme."})
        if self.status == self.Status.CANCELLED and not self.cancellation_reason.strip():
            raise ValidationError({"cancellation_reason": "Un motif est obligatoire pour annuler une réunion."})
        if self.status in self.ACTIVE_STATUSES and self.group_id:
            active_exists = type(self).objects.filter(
                group_id=self.group_id,
                status__in=self.ACTIVE_STATUSES,
            ).exclude(pk=self.pk).exists()
            if active_exists:
                raise ValidationError("Une autre réunion est encore active pour ce groupe. Finalisez-la ou annulez-la avant d’en proposer une nouvelle.")
        if self.status == self.Status.VALIDATED and not self.validated_at: self.validated_at = timezone.now()
        if self.status == self.Status.CANCELLED and not self.cancelled_at: self.cancelled_at = timezone.now()

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.get(pk=self.pk)
            allowed = {
                self.Status.PROPOSED: {self.Status.PROPOSED, self.Status.ACCEPTED, self.Status.ALTERNATIVE_PROPOSED, self.Status.CANCELLED},
                self.Status.ALTERNATIVE_PROPOSED: {self.Status.ALTERNATIVE_PROPOSED, self.Status.ACCEPTED, self.Status.PROPOSED, self.Status.CANCELLED},
                self.Status.ACCEPTED: {self.Status.ACCEPTED, self.Status.REPORT_SUBMITTED, self.Status.CANCELLED},
                self.Status.REPORT_SUBMITTED: {self.Status.REPORT_SUBMITTED, self.Status.REPORT_TO_CORRECT, self.Status.VALIDATED},
                self.Status.REPORT_TO_CORRECT: {self.Status.REPORT_TO_CORRECT, self.Status.REPORT_SUBMITTED},
                self.Status.VALIDATED: {self.Status.VALIDATED},
                self.Status.CANCELLED: {self.Status.CANCELLED},
            }
            if self.status == self.Status.CANCELLED and previous.status not in {
                self.Status.PROPOSED,
                self.Status.ALTERNATIVE_PROPOSED,
                self.Status.ACCEPTED,
                self.Status.CANCELLED,
            }:
                raise ValidationError("Une réunion ayant déjà fait l’objet d’un compte rendu ne peut pas être annulée.")
            if self.status not in allowed.get(previous.status, {previous.status}):
                raise ValidationError(f"Transition de réunion interdite : {previous.get_status_display()} → {self.get_status_display()}.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self): return f"{self.definition.title if self.definition_id else 'Reunion supplementaire'} - {self.group} - {self.proposed_start:%d/%m/%Y %H:%M}"


class MeetingAttendance(models.Model):
    meeting = models.ForeignKey(ProjectMeeting, on_delete=models.CASCADE, related_name="attendances")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, verbose_name="Étudiant")
    present = models.BooleanField(default=True, verbose_name="Présent")
    justified_absence = models.BooleanField(default=False, verbose_name="Absence justifiée")
    observation = models.TextField(blank=True, verbose_name="Observation confidentielle")
    class Meta: constraints = [models.UniqueConstraint(fields=["meeting", "user"], name="unique_meeting_attendance")]
    def clean(self):
        if self.meeting_id and not GroupMembership.objects.filter(group=self.meeting.group, user=self.user).exists(): raise ValidationError({"user": "L etudiant doit appartenir au groupe de la reunion."})
        if self.present and self.justified_absence: raise ValidationError({"justified_absence": "Une personne presente ne peut pas avoir une absence justifiee."})
    def save(self, *args, **kwargs): self.full_clean(); return super().save(*args, **kwargs)
    def __str__(self): return f"{self.user} - {self.meeting}"


class DeliverableDefinition(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="deliverable_definitions")
    title = models.CharField(max_length=150, verbose_name="Intitulé")
    description = models.TextField(blank=True, verbose_name="Consignes")
    due_at = models.DateTimeField(null=True, blank=True, verbose_name="Échéance")
    required = models.BooleanField(default=True, verbose_name="Obligatoire")
    format_hint = models.CharField(max_length=100, blank=True, verbose_name="Format attendu")
    max_size_mb = models.PositiveIntegerField(null=True, blank=True, verbose_name="Taille maximale (Mo)")
    meeting_definition = models.ForeignKey(MeetingDefinition, on_delete=models.SET_NULL, null=True, blank=True, related_name="deliverable_definitions", verbose_name="Reunion associee")
    class Meta: ordering = ["campaign", "due_at", "title"]
    def clean(self):
        if self.meeting_definition_id and self.meeting_definition.campaign_id != self.campaign_id: raise ValidationError({"meeting_definition": "La reunion doit appartenir a la meme campagne."})
    def __str__(self): return f"{self.title} - {self.campaign}"


class DeliverableSubmission(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Brouillon"
        SUBMITTED = "SUBMITTED", "Déposé"
        ACCEPTED = "ACCEPTED", "Accepté"
        REFUSED = "REFUSED", "À corriger"
    definition = models.ForeignKey(DeliverableDefinition, on_delete=models.PROTECT, related_name="submissions")
    group = models.ForeignKey(ProjectGroup, on_delete=models.PROTECT, related_name="deliverable_submissions")
    version = models.PositiveSmallIntegerField(default=1)
    submitted_at = models.DateTimeField(null=True, blank=True, verbose_name="Déposé le")
    file = models.FileField(upload_to="deliverables/%Y/%m/", blank=True, verbose_name="Fichier")
    external_url = models.URLField(blank=True, verbose_name="Lien GED")
    comments = models.TextField(blank=True, verbose_name="Commentaires")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    class Meta:
        ordering = ["definition", "group", "-version"]
        constraints = [models.UniqueConstraint(fields=["definition", "group", "version"], name="unique_deliverable_group_version")]
    @property
    def is_late(self): return bool(self.submitted_at and self.definition.due_at and self.submitted_at > self.definition.due_at)
    def clean(self):
        if self.definition.campaign_id != self.group.campaign_id: raise ValidationError("Le livrable et le groupe doivent appartenir a la meme campagne.")
        if not self.file and not self.external_url and self.status != self.Status.DRAFT: raise ValidationError({"external_url": "Deposez un fichier ou indiquez un lien GED."})
        if self.submitted_at and self.status == self.Status.DRAFT: raise ValidationError({"status": "Un livrable depose ne peut plus etre au statut Brouillon."})
    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.get(pk=self.pk)
            allowed = {
                self.Status.DRAFT: {self.Status.DRAFT, self.Status.SUBMITTED},
                self.Status.SUBMITTED: {self.Status.SUBMITTED, self.Status.ACCEPTED, self.Status.REFUSED},
                self.Status.REFUSED: {self.Status.REFUSED, self.Status.SUBMITTED},
                self.Status.ACCEPTED: {self.Status.ACCEPTED},
            }
            if self.status not in allowed.get(previous.status, {previous.status}):
                raise ValidationError(f"Transition de livrable interdite : {previous.get_status_display()} → {self.get_status_display()}.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self): return f"{self.definition.title} v{self.version} - {self.group}"


class DefenseSession(models.Model):
    class Kind(models.TextChoices):
        NORMAL = "NORMAL", "Soutenance"
        RETAKE = "RETAKE", "Soutenance de rattrapage"
    class Mode(models.TextChoices):
        ONSITE = "ONSITE", "Présentiel"
        REMOTE = "REMOTE", "Distanciel"
        HYBRID = "HYBRID", "Hybride"
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Brouillon"
        SCHEDULED = "SCHEDULED", "Planifiée"
        PUBLISHED = "PUBLISHED", "Publiée"
        COMPLETED = "COMPLETED", "Terminée"
    group = models.ForeignKey(ProjectGroup, on_delete=models.PROTECT, related_name="defense_sessions")
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.NORMAL, verbose_name="Type de soutenance")
    starts_at = models.DateTimeField(verbose_name="Début")
    ends_at = models.DateTimeField(verbose_name="Fin")
    mode = models.CharField(max_length=10, choices=Mode.choices, default=Mode.ONSITE)
    room = models.CharField(max_length=150, blank=True, verbose_name="Salle")
    meeting_url = models.URLField(blank=True, verbose_name="Lien de visioconférence")
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.DRAFT)
    locked = models.BooleanField(default=False, verbose_name="Planning verrouillé")
    published_at = models.DateTimeField(null=True, blank=True, editable=False, verbose_name="Publiée le")
    class Meta:
        ordering = ["starts_at", "group"]
        constraints = [models.UniqueConstraint(fields=["group", "kind"], name="unique_group_defense_kind")]
    def clean(self):
        if self.ends_at <= self.starts_at: raise ValidationError({"ends_at": "La fin doit etre posterieure au debut."})
        if self.mode == self.Mode.ONSITE and not self.room: raise ValidationError({"room": "Indiquez une salle pour une soutenance en presentiel."})
        if self.mode == self.Mode.REMOTE and not self.meeting_url: raise ValidationError({"meeting_url": "Indiquez un lien pour une soutenance à distance."})
        if self.group.campaign.defense_period_start and self.starts_at < self.group.campaign.defense_period_start:
            raise ValidationError({"starts_at": "La soutenance doit commencer dans la période prévue par la campagne."})
        if (not self.is_retake) and self.group.campaign.defense_period_end and self.ends_at > self.group.campaign.defense_period_end:
            raise ValidationError({"ends_at": "La soutenance doit se terminer dans la période prévue par la campagne."})
        conflicts = DefenseSession.objects.filter(starts_at__lt=self.ends_at, ends_at__gt=self.starts_at).exclude(pk=self.pk)
        if self.room and conflicts.filter(room=self.room).exists(): raise ValidationError({"room": "Cette salle est deja utilisee sur ce creneau."})
        assignment = self.group.topic_assignments.select_related("topic").first()
        tutor_id = assignment.topic.tutor_id if assignment else None
        if tutor_id and conflicts.filter(group__topic_assignments__topic__tutor_id=tutor_id).exists(): raise ValidationError({"starts_at": "Le tuteur affecte a deja une soutenance sur ce creneau."})
    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.get(pk=self.pk)
            if previous.locked and self.__dict__ != previous.__dict__:
                raise ValidationError("Une soutenance verrouillée ne peut plus être modifiée.")
            allowed = {
                self.Status.DRAFT: {self.Status.DRAFT, self.Status.SCHEDULED, self.Status.PUBLISHED},
                self.Status.SCHEDULED: {self.Status.SCHEDULED, self.Status.PUBLISHED},
                self.Status.PUBLISHED: {self.Status.PUBLISHED},
                self.Status.COMPLETED: {self.Status.COMPLETED},
            }
            if self.status not in allowed.get(previous.status, {previous.status}):
                raise ValidationError(f"Transition de soutenance interdite : {previous.get_status_display()} → {self.get_status_display()}.")
        self.full_clean()
        result = super().save(*args, **kwargs)
        assignment = self.group.topic_assignments.select_related("topic__tutor").first()
        tutor = assignment.topic.tutor if assignment else None
        if tutor: DefenseJuryMember.objects.get_or_create(session=self, user=tutor, defaults={"role": DefenseJuryMember.Role.TUTOR})
        return result
    @property
    def is_retake(self): return self.kind == self.Kind.RETAKE
    def participant_memberships(self):
        if self.is_retake:
            return self.participants.select_related("membership__user").order_by("membership__joined_at")
        return self.group.members.select_related("user").order_by("joined_at")
    def participant_users(self):
        if self.is_retake:
            return get_user_model().objects.filter(groupmembership__defense_session_participations__session=self).distinct()
        return get_user_model().objects.filter(groupmembership__group=self.group).distinct()
    def __str__(self):
        label = "Soutenance de rattrapage" if self.is_retake else "Soutenance"
        return f"{label} - {self.group} - {self.starts_at:%d/%m/%Y %H:%M}"


class DefenseSessionParticipant(models.Model):
    session = models.ForeignKey(DefenseSession, on_delete=models.CASCADE, related_name="participants")
    membership = models.ForeignKey(GroupMembership, on_delete=models.PROTECT, related_name="defense_session_participations")
    class Meta:
        ordering = ["session", "membership__joined_at"]
        constraints = [models.UniqueConstraint(fields=["session", "membership"], name="unique_defense_session_participant")]
    def clean(self):
        if self.session_id and self.session.kind != DefenseSession.Kind.RETAKE:
            raise ValidationError("Seuls les étudiants d’une soutenance de rattrapage doivent être listés comme participants.")
        if self.session_id and self.membership_id and self.session.group_id != self.membership.group_id:
            raise ValidationError("Le participant doit appartenir au groupe de la soutenance.")
    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)
    def __str__(self): return f"{self.membership.user} - {self.session}"


class DefenseJuryMember(models.Model):
    class Role(models.TextChoices):
        TUTOR = "TUTOR", "Tuteur"
        JURY_MEMBER = "JURY_MEMBER", "Membre du jury"
        EXTERNAL = "EXTERNAL", "Membre extérieur"
    session = models.ForeignKey(DefenseSession, on_delete=models.CASCADE, related_name="jury_members")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="defense_juries")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.JURY_MEMBER)
    is_evaluation_responsible = models.BooleanField(default=False, verbose_name="Responsable de l’évaluation")
    class Meta:
        ordering = ["session", "role", "user__last_name", "user__first_name"]
        constraints = [models.UniqueConstraint(fields=["session", "user"], name="unique_defense_jury_member")]
    def clean(self):
        campaign = self.session.group.campaign
        if self.role == self.Role.TUTOR:
            assignment = self.session.group.topic_assignments.select_related("topic").first()
            topic = assignment.topic if assignment else None
            if not topic or topic.tutor_id != self.user_id: raise ValidationError({"user": "Le membre Tuteur doit etre le tuteur affecte au groupe."})
        elif self.role == self.Role.JURY_MEMBER:
            membership = CampaignMembership.objects.filter(user=self.user, campaign=campaign, role=CampaignMembership.Role.JURY_MEMBER).first()
            if not membership: raise ValidationError({"user": "Cette personne n est pas declaree Membre du jury pour cette campagne."})
            if membership.jury_capacity_limited and membership.jury_capacity is not None:
                count = DefenseJuryMember.objects.filter(user=self.user, session__group__campaign=campaign, role=self.Role.JURY_MEMBER).exclude(pk=self.pk).count()
                if count >= membership.jury_capacity: raise ValidationError({"user": "La capacite maximale de jurys de cette personne est atteinte."})
        overlapping = DefenseJuryMember.objects.filter(
            user=self.user,
            session__starts_at__lt=self.session.ends_at,
            session__ends_at__gt=self.session.starts_at,
        ).exclude(pk=self.pk)
        if overlapping.exists():
            raise ValidationError({"user": "Cette personne est deja membre d une soutenance sur ce creneau."})
        if self.is_evaluation_responsible and DefenseJuryMember.objects.filter(session=self.session, is_evaluation_responsible=True).exclude(pk=self.pk).exists():
            raise ValidationError({"is_evaluation_responsible": "Une seule personne peut etre responsable de l evaluation."})
    def save(self, *args, **kwargs): self.full_clean(); return super().save(*args, **kwargs)
    def __str__(self): return f"{self.user} - {self.session}"


class EvaluationSheet(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Brouillon"
        SUBMITTED = "SUBMITTED", "Soumise"
        VALIDATED = "VALIDATED", "Validée définitivement"

    group = models.ForeignKey(ProjectGroup, on_delete=models.PROTECT, related_name="evaluations", verbose_name="Groupe")
    session = models.ForeignKey(DefenseSession, on_delete=models.PROTECT, related_name="evaluation_sheets", null=True, blank=True, verbose_name="Soutenance")
    oral_a = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True, verbose_name="Oral A")
    oral_b = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True, verbose_name="Oral B")
    report_a = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True, verbose_name="Rapport A")
    report_b = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True, verbose_name="Rapport B")
    technical_a = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True, verbose_name="Technique A")
    technical_b = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True, verbose_name="Technique B")
    conformity_confirmed = models.BooleanField(default=False, verbose_name="Conformité confirmée")
    comments = models.TextField(blank=True, verbose_name="Commentaires")
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.DRAFT)
    submitted_at = models.DateTimeField(null=True, blank=True, editable=False, verbose_name="Soumise le")
    validated_at = models.DateTimeField(null=True, blank=True, editable=False, verbose_name="Validée le")
    published_at = models.DateTimeField(null=True, blank=True, editable=False, verbose_name="Publiée le")

    class Meta:
        ordering = ["group", "session"]
        constraints = [models.UniqueConstraint(fields=["session"], condition=models.Q(session__isnull=False), name="unique_evaluation_per_defense_session")]

    @property
    def collective_grade(self):
        values = (self.oral_a, self.oral_b, self.report_a, self.report_b, self.technical_a, self.technical_b)
        if any(value is None for value in values): return None
        campaign = self.group.campaign
        oral_denominator = campaign.oral_a_weight + campaign.oral_b_weight
        report_denominator = campaign.report_a_weight + campaign.report_b_weight
        technical_denominator = campaign.technique_a_weight + campaign.technique_b_weight
        final_denominator = campaign.final_oral_weight + campaign.final_report_weight + campaign.final_technical_weight
        oral = (self.oral_a * campaign.oral_a_weight + self.oral_b * campaign.oral_b_weight) / Decimal(oral_denominator)
        report = (self.report_a * campaign.report_a_weight + self.report_b * campaign.report_b_weight) / Decimal(report_denominator)
        technical = (self.technical_a * campaign.technique_a_weight + self.technical_b * campaign.technique_b_weight) / Decimal(technical_denominator)
        return (oral * campaign.final_oral_weight + report * campaign.final_report_weight + technical * campaign.final_technical_weight) / Decimal(final_denominator)

    def clean(self):
        if self.group_id and self.session_id and self.session.group_id != self.group_id:
            raise ValidationError({"session": "La fiche doit correspondre au même groupe que la soutenance."})
        if self.group_id and not self.session_id:
            self.session = self.group.defense_session
        grades = (self.oral_a, self.oral_b, self.report_a, self.report_b, self.technical_a, self.technical_b)
        for field_name, value in zip(("oral_a", "oral_b", "report_a", "report_b", "technical_a", "technical_b"), grades):
            if value is not None and not (Decimal("0") <= value <= Decimal("20")):
                raise ValidationError({field_name: "La note doit etre comprise entre 0 et 20."})
        if self.status in {self.Status.SUBMITTED, self.Status.VALIDATED}:
            if any(value is None for value in grades): raise ValidationError("Toutes les notes doivent etre saisies avant la soumission.")
            if not self.conformity_confirmed: raise ValidationError({"conformity_confirmed": "La conformite doit etre confirmee avant la soumission."})
        if self.status == self.Status.VALIDATED and not self.validated_at: self.validated_at = timezone.now()
        if self.status == self.Status.SUBMITTED and not self.submitted_at: self.submitted_at = timezone.now()
        if self.group_id and self.group.campaign.is_archived: raise ValidationError("Une campagne archivee est en lecture seule.")

    @property
    def is_published(self): return self.published_at is not None

    def publish(self):
        if self.status != self.Status.VALIDATED:
            raise ValidationError("Seule une fiche validee definitivement peut etre publiee.")
        if self.group.campaign.is_archived:
            raise ValidationError("Une campagne archivee ne peut pas publier de nouveaux resultats.")
        if self.published_at:
            return self
        self.published_at = timezone.now()
        type(self).objects.filter(pk=self.pk).update(published_at=self.published_at)
        session = self.session or self.group.defense_session
        if session:
            DefenseSession.objects.filter(pk=session.pk).update(
                status=DefenseSession.Status.COMPLETED,
                locked=True,
            )
        recipients = self.session.participant_users() if self.session else get_user_model().objects.filter(groupmembership__group=self.group).distinct()
        Notification.objects.bulk_create([
            Notification(
                recipient=user,
                campaign=self.group.campaign,
                title="Resultats publies",
                message="Les resultats de votre groupe sont maintenant disponibles.",
                priority=Notification.Priority.HIGH,
                link="/results/",
            ) for user in recipients
        ])
        self.refresh_from_db()
        return self

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.get(pk=self.pk)
            if previous.status == self.Status.VALIDATED and self.__dict__ != previous.__dict__:
                raise ValidationError("Une fiche validee definitivement est verrouillee.")
            allowed = {
                self.Status.DRAFT: {self.Status.DRAFT, self.Status.SUBMITTED},
                self.Status.SUBMITTED: {self.Status.SUBMITTED, self.Status.DRAFT, self.Status.VALIDATED},
                self.Status.VALIDATED: {self.Status.VALIDATED},
            }
            if self.status not in allowed.get(previous.status, {previous.status}):
                raise ValidationError(f"Transition de fiche interdite : {previous.get_status_display()} → {self.get_status_display()}.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self): return f"Evaluation - {self.group}"


class EvaluationDocument(models.Model):
    class Kind(models.TextChoices):
        GENERATED = "GENERATED", "Fiche générée"
        SIGNED = "SIGNED", "Fiche signée"

    evaluation = models.ForeignKey(
        EvaluationSheet,
        on_delete=models.CASCADE,
        related_name="documents",
        verbose_name="Fiche d'évaluation",
    )
    kind = models.CharField(max_length=20, choices=Kind.choices, verbose_name="Type de document")
    file = models.FileField(upload_to="evaluation-sheets/%Y/%m/", verbose_name="Fichier PDF")
    version = models.PositiveIntegerField(default=1, verbose_name="Version")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uploaded_evaluation_documents",
        verbose_name="Déposé par",
    )
    note = models.TextField(blank=True, verbose_name="Note")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Créé le")

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.get_kind_display()} - {self.evaluation}"


class EvaluationSignature(models.Model):
    evaluation = models.ForeignKey(
        EvaluationSheet,
        on_delete=models.CASCADE,
        related_name="signatures",
        verbose_name="Fiche d'évaluation",
    )
    signer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="evaluation_signatures",
        verbose_name="Signataire",
    )
    signed_at = models.DateTimeField(auto_now_add=True, verbose_name="Signé le")
    ip_address = models.GenericIPAddressField(null=True, blank=True, verbose_name="Adresse IP")

    class Meta:
        ordering = ["-signed_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["evaluation", "signer"],
                name="unique_evaluation_signature",
            )
        ]

    def clean(self):
        if self.evaluation_id and self.signer_id:
            # La fiche doit être signée par un membre du jury de la
            # soutenance à laquelle elle est rattachée. Il ne faut pas prendre
            # la première soutenance du groupe : un rattrapage possède son
            # propre jury, distinct de celui de la soutenance normale.
            session = self.evaluation.session
            if not session or not DefenseJuryMember.objects.filter(
                session=session, user_id=self.signer_id
            ).exists():
                raise ValidationError("Seul un membre du jury de cette soutenance peut signer la fiche.")

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.signer} - {self.evaluation}"


class EvaluationAdjustment(models.Model):
    evaluation = models.ForeignKey(EvaluationSheet, on_delete=models.CASCADE, related_name="adjustments")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, verbose_name="Étudiant")
    adjustment = models.DecimalField(max_digits=4, decimal_places=2, verbose_name="Ajustement individuel")
    justification = models.TextField(verbose_name="Justification")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["evaluation", "student"], name="unique_evaluation_student_adjustment")]

    @property
    def individual_grade(self):
        if self.evaluation.collective_grade is None: return None
        return self.evaluation.collective_grade + self.adjustment

    def clean(self):
        if self.student_id and self.evaluation_id and not GroupMembership.objects.filter(group=self.evaluation.group, user=self.student).exists():
            raise ValidationError({"student": "L etudiant doit appartenir au groupe evalue."})
        if self.adjustment != Decimal("0") and not self.justification.strip(): raise ValidationError({"justification": "Une justification est obligatoire si un ajustement est saisi."})
        if not Decimal("-20") <= self.adjustment <= Decimal("20"):
            raise ValidationError({"adjustment": "L ajustement doit etre compris entre -20 et 20."})
        grade = self.individual_grade
        if grade is not None and not (Decimal("0") <= grade <= Decimal("20")):
            raise ValidationError({"adjustment": "La note individuelle finale doit rester comprise entre 0 et 20."})

    def save(self, *args, **kwargs):
        if self.pk and self.evaluation.status == EvaluationSheet.Status.VALIDATED:
            previous = type(self).objects.get(pk=self.pk)
            if self.adjustment != previous.adjustment or self.justification != previous.justification or self.student_id != previous.student_id:
                raise ValidationError("Une fiche validee definitivement est verrouillee.")
        self.full_clean(); return super().save(*args, **kwargs)

    def __str__(self): return f"{self.student} - {self.adjustment:+}"


class PedagogicalDocument(models.Model):
    AUDIENCE_CHOICES = (
        (CampaignMembership.Role.STUDENT, "Étudiants"),
        (CampaignMembership.Role.TUTOR, "Tuteurs"),
        (CampaignMembership.Role.JURY_MEMBER, "Membres du jury"),
        (CampaignMembership.Role.ASSISTANT, "Assistants"),
        (CampaignMembership.Role.PILOT, "Pilotes"),
    )
    class Kind(models.TextChoices):
        GUIDE = "GUIDE", "Guide"
        PRESENTATION = "PRESENTATION", "Présentation"
        INSTRUCTION = "INSTRUCTION", "Consigne"
        TEMPLATE = "TEMPLATE", "Modèle"
        OTHER = "OTHER", "Autre"
    title = models.CharField(max_length=200, verbose_name="Titre")
    kind = models.CharField(max_length=20, choices=Kind.choices, verbose_name="Type")
    language = models.CharField(max_length=2, choices=Campaign.Language.choices, default=Campaign.Language.FRENCH, verbose_name="Langue")
    description = models.TextField(blank=True, verbose_name="Description")
    version = models.PositiveIntegerField(default=1, verbose_name="Version")
    file = models.FileField(upload_to="pedagogical-library/%Y/%m/", verbose_name="Document")
    campaigns = models.ManyToManyField(Campaign, blank=True, related_name="pedagogical_documents", verbose_name="Campagnes concernées")
    audience_roles = models.JSONField(default=list, blank=True, verbose_name="Rôles destinataires")
    active = models.BooleanField(default=True, verbose_name="Document actif")
    uploaded_at = models.DateTimeField(auto_now_add=True, verbose_name="Déposé le")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Mis à jour le")
    class Meta:
        ordering = ["title", "-version"]
        constraints = [models.UniqueConstraint(fields=["title", "version"], name="unique_pedagogical_document_version")]
    def clean(self):
        if self.version < 1: raise ValidationError({"version": "La version doit etre au moins egale a 1."})
        if not self.file: raise ValidationError({"file": "Le fichier pedagogique est obligatoire."})
    def save(self, *args, **kwargs):
        self.full_clean(); return super().save(*args, **kwargs)
    @property
    def audience_roles_label(self):
        if not self.audience_roles:
            return "Tous les rôles"
        labels = dict(CampaignMembership.Role.choices)
        return ", ".join(labels.get(role, role) for role in self.audience_roles)
    def __str__(self): return f"{self.title} v{self.version} ({self.get_language_display()})"


class DocumentReadConfirmation(models.Model):
    document = models.ForeignKey(PedagogicalDocument, on_delete=models.CASCADE, related_name="read_confirmations")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="document_read_confirmations")
    read_at = models.DateTimeField(auto_now_add=True, verbose_name="Lu le")
    class Meta:
        constraints = [models.UniqueConstraint(fields=["document", "user"], name="unique_document_read_confirmation")]
        ordering = ["-read_at"]
    def __str__(self): return f"{self.user} - {self.document}"


class Notification(models.Model):
    class Priority(models.TextChoices):
        LOW = "LOW", "Faible"
        NORMAL = "NORMAL", "Normale"
        HIGH = "HIGH", "Haute"
        URGENT = "URGENT", "Urgente"

    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications", verbose_name="Destinataire")
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, null=True, blank=True, related_name="notifications", verbose_name="Campagne")
    title = models.CharField(max_length=200, verbose_name="Titre")
    message = models.TextField(verbose_name="Message")
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.NORMAL, verbose_name="Priorité")
    mandatory = models.BooleanField(default=False, verbose_name="Notification obligatoire")
    link = models.URLField(blank=True, verbose_name="Lien")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Créée le")
    read_at = models.DateTimeField(null=True, blank=True, verbose_name="Lue le")

    class Meta:
        ordering = ["-created_at", "-pk"]

    @property
    def is_read(self): return self.read_at is not None

    @property
    def has_actionable_link(self):
        if not self.link:
            return False
        path = self.link.split("?", 1)[0].split("#", 1)[0]
        generic_links = {"/tutor/", "/student/", "/pilot/", "/jury/", "/my-space/"}
        return path not in generic_links or "?" in self.link or "#" in self.link

    def mark_read(self):
        if self.read_at is None:
            self.read_at = timezone.now()
            type(self).objects.filter(pk=self.pk).update(read_at=self.read_at)
        return self

    def __str__(self): return f"{self.title} - {self.recipient}"


class NotificationBroadcast(models.Model):
    title = models.CharField(max_length=200, verbose_name="Titre")
    message = models.TextField(verbose_name="Message")
    priority = models.CharField(max_length=10, choices=Notification.Priority.choices, default=Notification.Priority.NORMAL, verbose_name="Priorité")
    mandatory = models.BooleanField(default=False, verbose_name="Notification obligatoire")
    link = models.URLField(blank=True, verbose_name="Lien")
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="notification_broadcasts", verbose_name="Campagne")
    groups = models.ManyToManyField(ProjectGroup, related_name="notification_broadcasts", verbose_name="Groupes destinataires")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Créée le")
    dispatched_at = models.DateTimeField(null=True, blank=True, editable=False, verbose_name="Diffusee le")

    class Meta:
        ordering = ["-created_at"]

    def clean(self):
        if self.pk and self.groups.exists() and self.groups.exclude(campaign=self.campaign).exists():
            raise ValidationError({"groups": "Tous les groupes doivent appartenir a la campagne choisie."})

    def dispatch(self):
        users = get_user_model().objects.filter(groupmembership__group__notification_broadcasts=self).distinct()
        notifications = []
        for user in users:
            notifications.append(Notification(
                recipient=user, campaign=self.campaign, title=self.title, message=self.message,
                priority=self.priority, mandatory=self.mandatory, link=self.link,
            ))
        Notification.objects.bulk_create(notifications)

        # Les broadcasts suivent la préférence de courriel du profil, sans
        # remplacer la notification interne qui vient d’être créée.
        from django.core.mail import send_mail
        setting = ApplicationSetting.current()
        sender = getattr(setting, "smtp_sender", "") or None
        profiles = dict(
            UserProfile.objects.filter(user_id__in=[user.pk for user in users]).values_list(
                "user_id", "notification_email_preference"
            )
        )
        for notification in notifications:
            user = next((item for item in users if item.pk == notification.recipient_id), None)
            preference = profiles.get(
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
            if user and user.email and allowed:
                send_mail(
                    f"{notification.title} - {setting.platform_name}",
                    f"Bonjour {user.first_name or user.username},\\n\\n"
                    f"{notification.message}\\n\\n"
                    f"Ouvrir dans l’application : {notification.link or 'consultez votre espace personnel'}\\n\\n"
                    f"{setting.platform_name}",
                    sender,
                    [user.email],
                    fail_silently=True,
                )
        self.dispatched_at = timezone.now()
        type(self).objects.filter(pk=self.pk).update(dispatched_at=self.dispatched_at)
        return len(notifications)

    def __str__(self): return f"{self.title} - {self.campaign}"


class CommunicationTemplate(models.Model):
    class Language(models.TextChoices):
        FRENCH = "fr", "Français"
        ENGLISH = "en", "English"

    code = models.SlugField(max_length=80, unique=True, verbose_name="Code")
    name = models.CharField(max_length=150, verbose_name="Nom")
    language = models.CharField(max_length=2, choices=Language.choices, default=Language.FRENCH, verbose_name="Langue")
    subject = models.CharField(max_length=200, verbose_name="Objet")
    body = models.TextField(verbose_name="Contenu")
    active = models.BooleanField(default=True, verbose_name="Modèle actif")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Créé le")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Mis à jour le")

    class Meta:
        ordering = ["name", "language"]

    def __str__(self): return f"{self.name} ({self.get_language_display()})"


class CommunicationDispatch(models.Model):
    class Status(models.TextChoices):
        PREPARED = "PREPARED", "Préparé"
        MANUAL_SENT = "MANUAL_SENT", "Envoyé manuellement"
        EMAIL_SENT = "EMAIL_SENT", "Envoyé par courriel"

    template = models.ForeignKey(CommunicationTemplate, on_delete=models.PROTECT, related_name="dispatches", verbose_name="Modèle")
    campaign = models.ForeignKey(Campaign, on_delete=models.PROTECT, null=True, blank=True, related_name="communication_dispatches", verbose_name="Campagne")
    groups = models.ManyToManyField(ProjectGroup, blank=True, related_name="communication_dispatches", verbose_name="Groupes")
    recipients = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="communication_dispatches", verbose_name="Destinataires directs")
    subject_snapshot = models.CharField(max_length=200, blank=True, verbose_name="Objet préparé")
    body_snapshot = models.TextField(blank=True, verbose_name="Contenu préparé")
    recipient_count = models.PositiveIntegerField(default=0, verbose_name="Nombre de destinataires")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PREPARED)
    scheduled_at = models.DateTimeField(null=True, blank=True, verbose_name="Programmée le")
    prepared_at = models.DateTimeField(null=True, blank=True, editable=False, verbose_name="Préparée le")
    sent_at = models.DateTimeField(null=True, blank=True, editable=False, verbose_name="Envoyée le")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Créée le")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_communication_dispatches", null=True, blank=True, editable=False)

    class Meta:
        ordering = ["-created_at"]

    def selected_recipients(self):
        group_users = get_user_model().objects.filter(groupmembership__group__communication_dispatches=self)
        return get_user_model().objects.filter(models.Q(pk__in=group_users.values("pk")) | models.Q(communication_dispatches=self.recipients.model)).distinct()

    def prepare(self):
        if not self.template.active: raise ValidationError("Le modele de communication est desactive.")
        ids = set(self.groups.values_list("members__user_id", flat=True)) | set(self.recipients.values_list("id", flat=True))
        ids.discard(None)
        if not ids: raise ValidationError("Selectionnez au moins un groupe ou un destinataire.")
        self.subject_snapshot = self.template.subject
        self.body_snapshot = self.template.body
        self.recipient_count = len(ids)
        self.prepared_at = timezone.now()
        type(self).objects.filter(pk=self.pk).update(subject_snapshot=self.subject_snapshot, body_snapshot=self.body_snapshot, recipient_count=self.recipient_count, prepared_at=self.prepared_at)
        return self.recipient_count

    def mark_manual_sent(self):
        if not self.prepared_at: raise ValidationError("Preparez la communication avant de la marquer comme envoyee.")
        self.status = self.Status.MANUAL_SENT
        self.sent_at = timezone.now()
        type(self).objects.filter(pk=self.pk).update(status=self.status, sent_at=self.sent_at)
        return self

    def __str__(self): return f"{self.template.name} - {self.recipient_count} destinataire(s)"


class PlatformMembership(models.Model):
    class Role(models.TextChoices):
        PLATFORM_ADMIN = "PLATFORM_ADMIN", "Administrateur de plateforme"
        TECHNICAL_ADMIN = "TECHNICAL_ADMIN", "Administrateur technique"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="platform_membership", verbose_name="Utilisateur")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.PLATFORM_ADMIN, verbose_name="Rôle système")
    active = models.BooleanField(default=True, verbose_name="Accès actif")
    assigned_at = models.DateTimeField(auto_now_add=True, verbose_name="Attribué le")

    @property
    def can_manage_application_settings(self):
        return self.active and self.role == self.Role.PLATFORM_ADMIN

    def __str__(self): return f"{self.user} - {self.get_role_display()}"



class UserRoleDeclaration(models.Model):
    class Role(models.TextChoices):
        STUDENT = "STUDENT", "Étudiant"
        TUTOR = "TUTOR", "Tuteur"
        JURY_MEMBER = "JURY_MEMBER", "Membre du jury"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="role_declarations", verbose_name="Utilisateur")
    declared_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="declared_user_roles", verbose_name="Déclaré par")
    role = models.CharField(max_length=20, choices=Role.choices, verbose_name="Rôle de base")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "role"], name="unique_user_declared_role")]
        ordering = ["user", "role"]

    def clean(self):
        if self.role == self.Role.STUDENT and UserRoleDeclaration.objects.filter(user=self.user).exclude(pk=self.pk).exclude(role=self.Role.STUDENT).exists():
            raise ValidationError("Un étudiant ne peut pas être déclaré tuteur ou membre du jury.")
        if self.role in {self.Role.TUTOR, self.Role.JURY_MEMBER} and UserRoleDeclaration.objects.filter(user=self.user, role=self.Role.STUDENT).exclude(pk=self.pk).exists():
            raise ValidationError("Un étudiant ne peut pas être déclaré tuteur ou membre du jury.")

    def __str__(self):
        return f"{self.user} - {self.get_role_display()}"


class UserProfile(models.Model):
    class NotificationEmailPreference(models.TextChoices):
        INTERNAL_ONLY = "INTERNAL_ONLY", "Notifications internes uniquement"
        IMPORTANT = "IMPORTANT", "Événements importants par courriel"
        ALL = "ALL", "Tous les événements par courriel"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile", verbose_name="Utilisateur")
    phone = models.CharField(max_length=40, blank=True, verbose_name="Téléphone")
    address = models.TextField(blank=True, verbose_name="Adresse")
    notification_email_preference = models.CharField(
        max_length=20,
        choices=NotificationEmailPreference.choices,
        default=NotificationEmailPreference.INTERNAL_ONLY,
        verbose_name="Courriels de notification",
        help_text="Les notifications restent toujours visibles dans l’application. Ce réglage ajoute éventuellement un courriel.",
    )
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Mis à jour le")

    def __str__(self):
        return f"Profil de {self.user}"


class ApplicationSetting(models.Model):
    class EmailMode(models.TextChoices):
        DISABLED = "DISABLED", "Désactivé"
        MANUAL = "MANUAL", "Préparation manuelle"
        SMTP = "SMTP", "SMTP automatique"

    platform_name = models.CharField(max_length=150, default="ESAIP Projets", verbose_name="Nom de la plateforme")
    organization_name = models.CharField(max_length=150, default="ESAIP", verbose_name="Nom de l organisme", help_text="Nom complet utilisé dans les documents officiels et les exports.")
    organization_abbreviation = models.CharField(max_length=30, default="ESAIP", blank=True, verbose_name="Abréviation de l organisme", help_text="Abréviation affichée dans les interfaces.")
    organization_mark = models.FileField(upload_to="branding/", blank=True, null=True, verbose_name="Sigle de l organisme", help_text="Image utilisée comme sigle dans les interfaces et les documents.", validators=[FileExtensionValidator(allowed_extensions=["png", "jpg", "jpeg", "webp"])])
    default_language = models.CharField(max_length=2, choices=Campaign.Language.choices, default=Campaign.Language.FRENCH, verbose_name="Langue par défaut")
    email_mode = models.CharField(max_length=10, choices=EmailMode.choices, default=EmailMode.MANUAL, verbose_name="Mode courriel")
    smtp_host = models.CharField(max_length=200, blank=True, verbose_name="Serveur SMTP")
    smtp_port = models.PositiveIntegerField(default=587, verbose_name="Port SMTP")
    smtp_sender = models.EmailField(blank=True, verbose_name="Adresse expéditeur")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Mis à jour le")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="updated_application_settings", editable=False)

    class Meta:
        verbose_name = "Paramètre de l’application"
        verbose_name_plural = "Paramètres de l’application"

    @classmethod
    def current(cls):
        setting, _ = cls.objects.get_or_create(pk=1)
        return setting

    def clean(self):
        if self.email_mode == self.EmailMode.SMTP:
            errors = {}
            if not self.smtp_host: errors["smtp_host"] = "Le serveur SMTP est obligatoire en mode SMTP."
            if not self.smtp_sender: errors["smtp_sender"] = "L adresse expediteur est obligatoire en mode SMTP."
            if errors: raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.pk = 1
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self): return self.platform_name


class Topic(models.Model):
    class Kind(models.TextChoices):
        STUDENT_PROPOSAL = "STUDENT_PROPOSAL", "Proposition étudiante"
        TUTOR_CATALOG = "TUTOR_CATALOG", "Catalogue tuteur"
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Brouillon"
        AVAILABLE = "AVAILABLE", "Disponible"
        TO_CORRECT = "TO_CORRECT", "À corriger"
        REFUSED = "REFUSED", "Refusé"
        RESERVED = "RESERVED", "Réservé"
        VALIDATED = "VALIDATED", "Validé"
        ASSIGNED = "ASSIGNED", "Attribué"
    campaign = models.ForeignKey(Campaign, on_delete=models.PROTECT, related_name="topics")
    kind = models.CharField(max_length=20, choices=Kind.choices, verbose_name="Type de sujet")
    title = models.CharField(max_length=200, verbose_name="Titre")
    description = models.TextField(verbose_name="Description")
    proposed_by_group = models.ForeignKey(ProjectGroup, on_delete=models.PROTECT, null=True, blank=True, related_name="proposed_topics", verbose_name="Groupe proposant")
    requested_tutor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="requested_student_topics", verbose_name="Tuteur souhaité")
    tutor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="published_topics", verbose_name="Tuteur auteur")
    max_groups = models.PositiveSmallIntegerField(default=1, editable=False, verbose_name="Nombre maximal de groupes")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    review_notes = models.TextField(blank=True, verbose_name="Remarques du pilote")
    tutor_revision_pending = models.BooleanField(default=False, verbose_name="Modification du tuteur à relire")
    tutor_revision_at = models.DateTimeField(null=True, blank=True, verbose_name="Dernière modification du tuteur")
    student_revision_pending = models.BooleanField(default=False, verbose_name="Nouvelle version étudiante à relire")
    student_revision_at = models.DateTimeField(null=True, blank=True, verbose_name="Dernière version étudiante")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta: ordering = ["campaign", "status", "title"]
    @property
    def assignment_count(self): return self.assignments.count()
    @property
    def active_reservation(self): return self.reservations.filter(expires_at__gt=timezone.now()).first()
    @property
    def tutor_capacity_available(self):
        if not self.tutor_id: return True
        assigned = TopicAssignment.objects.filter(topic__tutor=self.tutor)
        membership = CampaignMembership.objects.filter(user=self.tutor, campaign=self.campaign, role=CampaignMembership.Role.TUTOR).first()
        return not membership or membership.tutor_capacity is None or assigned.filter(topic__campaign=self.campaign).count() < membership.tutor_capacity
    @property
    def available_slots(self):
        if not self.tutor_capacity_available: return 0
        return max(self.max_groups - self.assignment_count - self.reservations.filter(expires_at__gt=timezone.now()).count(), 0)
    def validate_tutor(self, tutor):
        if not tutor: raise ValidationError("Un tuteur doit etre confirme pour affecter une proposition etudiante.")
        membership = CampaignMembership.objects.filter(user=tutor, campaign=self.campaign, role=CampaignMembership.Role.TUTOR).first()
        if not membership: raise ValidationError("Le tuteur doit etre membre Tuteur de la campagne.")
        if membership.tutor_capacity_limited and membership.tutor_capacity is not None and TopicAssignment.objects.filter(topic__campaign=self.campaign, topic__tutor=tutor).exclude(topic=self).count() >= membership.tutor_capacity:
            raise ValidationError("La capacite du tuteur est atteinte pour cette campagne.")
    def clean(self):
        if self.max_groups < 1: raise ValidationError({"max_groups": "Le nombre maximal de groupes doit etre au moins egal a 1."})
        if self.proposed_by_group_id and self.proposed_by_group.campaign_id != self.campaign_id: raise ValidationError({"proposed_by_group": "Le groupe doit appartenir a la meme campagne que le sujet."})
        if self.tutor_id and not CampaignMembership.objects.filter(user=self.tutor, campaign=self.campaign, role=CampaignMembership.Role.TUTOR).exists(): raise ValidationError({"tutor": "Le tuteur doit etre membre de la campagne."})
        if self.requested_tutor_id and not CampaignMembership.objects.filter(user=self.requested_tutor, campaign=self.campaign, role=CampaignMembership.Role.TUTOR).exists(): raise ValidationError({"requested_tutor": "Le tuteur souhaite doit etre membre Tuteur de la campagne."})
        if self.kind == self.Kind.STUDENT_PROPOSAL:
            allowed = {self.Status.DRAFT, self.Status.TO_CORRECT, self.Status.REFUSED, self.Status.VALIDATED, self.Status.ASSIGNED}
            if not self.proposed_by_group_id: raise ValidationError({"proposed_by_group": "Une proposition etudiante doit etre liee a un groupe."})
            if not self.proposed_by_group.finalized_at: raise ValidationError({"proposed_by_group": "Le groupe doit etre finalise avant de proposer un sujet."})
            if TopicReservation.objects.filter(group=self.proposed_by_group, expires_at__gt=timezone.now()).exists(): raise ValidationError({"proposed_by_group": "Le groupe a une reservation active. Annulez-la ou attendez son expiration avant de proposer un sujet."})
            if self.status == self.Status.VALIDATED and not self.tutor_id: raise ValidationError({"tutor": "Un tuteur doit etre confirme avant de valider la proposition etudiante."})
            if self.status not in allowed: raise ValidationError({"status": "Cet etat n est pas disponible pour une proposition etudiante."})
        else:
            if self.requested_tutor_id: raise ValidationError({"requested_tutor": "Le tuteur souhaite concerne uniquement une proposition etudiante."})
            allowed = {self.Status.DRAFT, self.Status.AVAILABLE, self.Status.TO_CORRECT, self.Status.REFUSED, self.Status.RESERVED, self.Status.ASSIGNED}
            if not self.tutor_id: raise ValidationError({"tutor": "Un sujet du catalogue doit avoir un tuteur auteur."})
            if self.status not in allowed: raise ValidationError({"status": "Cet etat n est pas disponible pour un sujet du catalogue tuteur."})

    def validate_reservation(self, group):
        if self.campaign.is_archived:
            raise ValidationError("Une campagne archivee est en lecture seule.")
        if self.campaign.subject_deadline and self.campaign.subject_deadline <= timezone.now():
            raise ValidationError("La date limite de définition des sujets est dépassée.")
        if group.campaign_id != self.campaign_id:
            raise ValidationError("Le groupe doit appartenir a la meme campagne que le sujet.")
        if not group.finalized_at:
            raise ValidationError("Le groupe doit etre finalise avant de reserver un sujet.")
        if self.kind == self.Kind.STUDENT_PROPOSAL:
            raise ValidationError("Une proposition etudiante ne peut pas etre reservee.")
        if Topic.objects.filter(proposed_by_group=group).exclude(pk=self.pk).exists():
            raise ValidationError("Le groupe a deja propose un sujet et ne peut pas reserver.")
        if TopicAssignment.objects.filter(group=group, topic__campaign=self.campaign).exclude(topic=self).exists():
            raise ValidationError("Le groupe a deja un sujet attribue.")
        if TopicReservation.objects.filter(group=group, expires_at__gt=timezone.now()).exclude(topic=self).exists():
            raise ValidationError("Le groupe a deja une reservation active.")
        if TopicReservation.objects.filter(topic=self, expires_at__gt=timezone.now()).exclude(group=group).exists():
            raise ValidationError("Le sujet est deja reserve par un autre groupe.")

    def reserve(self, group, expires_at=None):
        self.validate_reservation(group)
        reservation_expiry = expires_at or (timezone.now() + timedelta(hours=24))
        if self.campaign.subject_deadline and reservation_expiry > self.campaign.subject_deadline:
            reservation_expiry = self.campaign.subject_deadline
        reservation, _ = TopicReservation.objects.update_or_create(
            topic=self, group=group,
            defaults={"expires_at": reservation_expiry},
        )
        self.status = self.Status.RESERVED
        self.save(update_fields=["status", "updated_at"])
        return reservation

    def release_reservation(self, group=None):
        qs = self.reservations.all()
        if group is not None: qs = qs.filter(group=group)
        deleted, _ = qs.delete()
        if deleted and not self.reservations.filter(expires_at__gt=timezone.now()).exists() and self.kind == self.Kind.TUTOR_CATALOG:
            self.status = self.Status.AVAILABLE
            self.save(update_fields=["status", "updated_at"])
        return deleted

    def validate_assignment(self, group):
        if group.campaign_id != self.campaign_id:
            raise ValidationError("Le groupe doit appartenir a la meme campagne que le sujet.")
        if TopicAssignment.objects.filter(group=group, topic__campaign=self.campaign).exclude(topic=self).exists():
            raise ValidationError("Le groupe a deja un sujet attribue.")
        if TopicReservation.objects.filter(group=group, expires_at__gt=timezone.now()).exclude(topic=self).exists():
            raise ValidationError("Le groupe a deja une reservation active.")
        if TopicReservation.objects.filter(topic=self, expires_at__gt=timezone.now()).exclude(group=group).exists():
            raise ValidationError("Le sujet est reserve par un autre groupe.")
        if self.tutor_id and not self.tutor_capacity_available:
            raise ValidationError("La capacite du tuteur est atteinte pour cette campagne.")

    def confirm_student_proposal(self, group, tutor=None):
        if self.kind != self.Kind.STUDENT_PROPOSAL or self.proposed_by_group_id != group.id:
            raise ValidationError("Ce sujet n est pas la proposition de ce groupe.")
        if not group.finalized_at:
            raise ValidationError("Le groupe doit être finalisé à l’unanimité avant la validation du sujet.")
        if tutor is not None: self.tutor = tutor
        self.validate_tutor(self.tutor)
        self.status = self.Status.VALIDATED
        self.save()
        return self.assign(group)

    def assign(self, group):
        self.validate_assignment(group)
        assignment, _ = TopicAssignment.objects.update_or_create(topic=self, group=group)
        self.reservations.filter(group=group).delete()
        if group.pedagogically_validated_at is None:
            group.pedagogically_validated_at = timezone.now()
            group.save(update_fields=["pedagogically_validated_at"])
        self.status = self.Status.ASSIGNED
        self.save(update_fields=["status", "updated_at"])
        return assignment

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.get(pk=self.pk)
            allowed = {
                self.Status.DRAFT: {self.Status.DRAFT, self.Status.TO_CORRECT, self.Status.AVAILABLE, self.Status.REFUSED, self.Status.VALIDATED, self.Status.RESERVED, self.Status.ASSIGNED},
                self.Status.TO_CORRECT: {self.Status.TO_CORRECT, self.Status.DRAFT, self.Status.AVAILABLE, self.Status.REFUSED, self.Status.VALIDATED, self.Status.ASSIGNED},
                self.Status.AVAILABLE: {self.Status.AVAILABLE, self.Status.RESERVED, self.Status.ASSIGNED, self.Status.TO_CORRECT, self.Status.REFUSED},
                self.Status.RESERVED: {self.Status.RESERVED, self.Status.AVAILABLE, self.Status.ASSIGNED},
                self.Status.VALIDATED: {self.Status.VALIDATED, self.Status.ASSIGNED},
                self.Status.ASSIGNED: {self.Status.ASSIGNED},
                self.Status.REFUSED: {self.Status.REFUSED},
            }
            if self.status not in allowed.get(previous.status, {previous.status}):
                raise ValidationError(f"Transition de sujet interdite : {previous.get_status_display()} → {self.get_status_display()}.")
        self.full_clean()
        if self.status == self.Status.ASSIGNED and not TopicAssignment.objects.filter(topic=self).exists():
            raise ValidationError("Un sujet ne peut être attribué sans affectation à un groupe.")
        if self.status == self.Status.RESERVED and not self.reservations.filter(expires_at__gt=timezone.now()).exists():
            raise ValidationError("Un sujet ne peut être réservé sans réservation active.")
        return super().save(*args, **kwargs)


class TopicReservation(models.Model):
    topic = models.ForeignKey(Topic, on_delete=models.CASCADE, related_name="reservations")
    group = models.ForeignKey(ProjectGroup, on_delete=models.CASCADE, related_name="topic_reservations")
    reserved_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["topic", "group"], name="unique_topic_group_reservation")]

    def clean(self):
        if self.topic_id and self.group_id: self.topic.validate_reservation(self.group)

    def save(self, *args, **kwargs):
        self.full_clean()
        result = super().save(*args, **kwargs)
        if self.expires_at > timezone.now() and self.topic.kind == Topic.Kind.TUTOR_CATALOG and self.topic.status == Topic.Status.AVAILABLE:
            self.topic.status = Topic.Status.RESERVED
            self.topic.save(update_fields=["status", "updated_at"])
        return result

    def delete(self, *args, **kwargs):
        topic = self.topic
        result = super().delete(*args, **kwargs)
        if (
            topic.kind == Topic.Kind.TUTOR_CATALOG
            and topic.status == Topic.Status.RESERVED
            and not topic.reservations.filter(expires_at__gt=timezone.now()).exists()
        ):
            topic.status = Topic.Status.AVAILABLE
            topic.save(update_fields=["status", "updated_at"])
        return result

    def confirm(self, user):
        if self.expires_at <= timezone.now():
            raise ValidationError("La réservation a expiré.")
        if not self.group.members.filter(user=user).exists():
            raise ValidationError("Seul un membre du groupe peut confirmer la sélection.")
        confirmation, _ = TopicSelectionConfirmation.objects.get_or_create(
            reservation=self,
            user=user,
        )
        member_ids = set(self.group.members.values_list("user_id", flat=True))
        confirmed_ids = set(self.confirmations.values_list("user_id", flat=True))
        if member_ids and member_ids.issubset(confirmed_ids):
            self.topic.assign(self.group)
            return True
        return False


class TopicSelectionConfirmation(models.Model):
    reservation = models.ForeignKey(TopicReservation, on_delete=models.CASCADE, related_name="confirmations")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="topic_selection_confirmations")
    confirmed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["reservation", "user"],
                name="unique_topic_selection_confirmation",
            )
        ]

    def clean(self):
        if self.reservation_id and self.user_id and not GroupMembership.objects.filter(
            group=self.reservation.group,
            user=self.user,
        ).exists():
            raise ValidationError("Seuls les membres du groupe peuvent confirmer la sélection.")

class TopicAssignment(models.Model):
    topic = models.ForeignKey(Topic, on_delete=models.CASCADE, related_name="assignments")
    group = models.ForeignKey(ProjectGroup, on_delete=models.CASCADE, related_name="topic_assignments")
    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["topic", "group"], name="unique_topic_group_assignment")]

    def clean(self):
        if self.topic_id and self.group_id: self.topic.validate_assignment(self.group)


    def save(self, *args, **kwargs):
        self.full_clean()
        result = super().save(*args, **kwargs)
        self.group.synchronize_lifecycle()
        return result

    def delete(self, *args, **kwargs):
        group = self.group
        result = super().delete(*args, **kwargs)
        group.synchronize_lifecycle()
        return result


class AuditEvent(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="audit_events")
    action = models.CharField(max_length=80, verbose_name="Action")
    object_type = models.CharField(max_length=100, blank=True, verbose_name="Type d objet")
    object_id = models.CharField(max_length=100, blank=True, verbose_name="Identifiant objet")
    campaign = models.ForeignKey(Campaign, on_delete=models.SET_NULL, null=True, blank=True, related_name="audit_events")
    details = models.JSONField(default=dict, blank=True, verbose_name="Details")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Date")

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Evenement de journalisation"
        verbose_name_plural = "Journalisation des actions"

    def __str__(self):
        return f"{self.action} - {self.actor or 'Systeme'} - {self.created_at:%d/%m/%Y %H:%M}"
