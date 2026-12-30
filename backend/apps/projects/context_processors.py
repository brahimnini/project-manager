from .models import (
    ApplicationSetting,
    CampaignMembership,
    DefenseJuryMember,
    PlatformMembership,
)


def platform(request):
    setting = ApplicationSetting.current()
    user = request.user
    is_authenticated = bool(getattr(user, "is_authenticated", False))
    memberships = (
        CampaignMembership.objects.filter(user=user)
        if is_authenticated
        else CampaignMembership.objects.none()
    )
    is_platform_admin = bool(
        is_authenticated
        and (
            user.is_superuser
            or PlatformMembership.objects.filter(
                user=user,
                role=PlatformMembership.Role.PLATFORM_ADMIN,
                active=True,
            ).exists()
        )
    )
    return {
        "platform_name": setting.platform_name,
        "organization_name": setting.organization_name,
        "organization_abbreviation": setting.organization_abbreviation,
        "organization_mark_url": setting.organization_mark.url if setting.organization_mark else "",
        "is_root": bool(is_authenticated and user.is_superuser),
        "is_platform_admin": is_platform_admin,
        "is_pilot": memberships.filter(role=CampaignMembership.Role.PILOT).exists(),
        "is_student": memberships.filter(role=CampaignMembership.Role.STUDENT).exists(),
        "is_tutor": memberships.filter(role=CampaignMembership.Role.TUTOR).exists(),
        "is_jury_member": memberships.filter(role=CampaignMembership.Role.JURY_MEMBER).exists()
        or (is_authenticated and DefenseJuryMember.objects.filter(user=user).exists()),
        "is_assistant": memberships.filter(role=CampaignMembership.Role.ASSISTANT).exists(),
    }
