from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.projects.models import Campaign, CampaignMembership, Notification


class Command(BaseCommand):
    help = "Crée les notifications internes relatives aux échéances proches ou dépassées."

    def handle(self, *args, **options):
        now = timezone.now()
        created = 0
        for campaign in Campaign.objects.filter(archived_at__isnull=True):
            deadlines = [
                ("group_creation_deadline", "Création des groupes", "La date limite de création des groupes"),
                ("subject_deadline", "Définition des sujets", "La date limite de définition des sujets"),
                ("publication_deadline", "Publication des résultats", "La date prévue de publication des résultats"),
            ]
            for field, label, prefix in deadlines:
                deadline = getattr(campaign, field)
                if not deadline:
                    continue
                remaining = deadline - now
                if remaining > timedelta(days=7) or remaining < -timedelta(days=1):
                    continue
                if deadline >= now:
                    message = f"{prefix} de la campagne {campaign} est prévue le {timezone.localtime(deadline):%d/%m/%Y à %H:%M}."
                    title = f"Échéance proche : {label}"
                else:
                    message = f"{prefix} de la campagne {campaign} est dépassée depuis le {timezone.localtime(deadline):%d/%m/%Y à %H:%M}."
                    title = f"Échéance dépassée : {label}"
                for membership in CampaignMembership.objects.filter(campaign=campaign):
                    if membership.role == CampaignMembership.Role.PILOT:
                        link = f"/pilot/campaigns/?campaign={campaign.pk}"
                    elif membership.role == CampaignMembership.Role.ASSISTANT:
                        link = "/assistant/"
                    else:
                        link = f"/calendar/?campaign={campaign.pk}"
                    exists = Notification.objects.filter(recipient=membership.user, campaign=campaign, title=title, link=link, created_at__gte=now - timedelta(days=1)).exists()
                    if not exists:
                        Notification.objects.create(recipient=membership.user, campaign=campaign, title=title, message=message, priority=Notification.Priority.HIGH, mandatory=False, link=link)
                        created += 1
        self.stdout.write(self.style.SUCCESS(f"{created} notification(s) créée(s)."))
