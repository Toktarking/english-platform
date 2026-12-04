from django.apps import AppConfig


class CommitmentsConfig(AppConfig):
    """
    Legacy Commitment models are temporarily retained only
    for database compatibility.

    The old refundable-deposit reward engine is disabled.
    """

    default_auto_field = (
        "django.db.models.BigAutoField"
    )

    name = "commitments"

    def ready(self):
        # IMPORTANT:
        # Do NOT import commitments.signals.
        # Old financial payouts are disabled.
        return
