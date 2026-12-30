from .models import AuditEvent

def record_audit(actor, action, obj=None, campaign=None, **details):
    if obj is not None:
        object_type = obj.__class__.__name__
        object_id = str(obj.pk or "")
        campaign = campaign or getattr(obj, "campaign", None)
    else:
        object_type = ""
        object_id = ""
    return AuditEvent.objects.create(actor=actor if getattr(actor, "is_authenticated", False) else None, action=action, object_type=object_type, object_id=object_id, campaign=campaign, details=details)
