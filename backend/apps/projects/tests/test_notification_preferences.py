from datetime import date

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings

from apps.projects.models import ApplicationSetting, Campaign, UserProfile
from apps.projects.views import _notify_users


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class NotificationEmailPreferenceTests(TestCase):
    def setUp(self):
        self.campaign = Campaign.objects.create(
            name="Campagne notifications",
            programme=Campaign.Programme.BACHELOR,
            academic_year="2099",
            promotion="TEST",
            start_date=date.today(),
            min_group_size=1,
            max_group_size=3,
        )
        self.user = User.objects.create_user(
            username="recipient",
            first_name="Test",
            email="recipient@example.test",
        )
        self.profile = UserProfile.objects.create(user=self.user)
        ApplicationSetting.objects.create(platform_name="Gestion Projets")

    def notify(self, **kwargs):
        return _notify_users(
            [self.user.pk],
            self.campaign,
            "Événement de test",
            "Message de test",
            "/test/",
            **kwargs,
        )

    def test_internal_only_is_the_default(self):
        self.notify(priority="HIGH", mandatory=True)
        self.assertEqual(len(mail.outbox), 0)

    def test_important_preference_receives_important_events(self):
        self.profile.notification_email_preference = UserProfile.NotificationEmailPreference.IMPORTANT
        self.profile.save()
        self.notify(priority="HIGH", mandatory=True)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Événement de test", mail.outbox[0].subject)

    def test_important_preference_does_not_receive_normal_events(self):
        self.profile.notification_email_preference = UserProfile.NotificationEmailPreference.IMPORTANT
        self.profile.save()
        self.notify(priority="NORMAL", mandatory=False)
        self.assertEqual(len(mail.outbox), 0)

    def test_all_preference_receives_normal_events(self):
        self.profile.notification_email_preference = UserProfile.NotificationEmailPreference.ALL
        self.profile.save()
        self.notify(priority="NORMAL", mandatory=False)
        self.assertEqual(len(mail.outbox), 1)
