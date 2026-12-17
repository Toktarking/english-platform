from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from pywebpush import WebPushException

from gradivo_push.models import (
    PushSubscription,
    ReminderDelivery,
)
from gradivo_push.services import (
    send_notification,
    private_key,
)

from grammar import a1_week_history
from grammar.a1_portal import _all_steps, _grammar_study_days
from grammar.models import A1DailyPlanSnapshot


MESSAGES = {
    9: (
        "☀️ Доброе утро!",
        "Начни день с английского. Твой учебный план уже ждёт тебя!",
    ),
    12: (
        "📚 Время для английского!",
        "Сделай ещё один шаг к своей цели. Продолжи обучение в Gradivo.",
    ),
    19: (
        "🎯 Не забудь про сегодняшний план!",
        "Найди время для английского и продолжай двигаться вперёд.",
    ),
    22: (
        "🔥 День почти закончился!",
        "Успей выполнить сегодняшний план и сохрани свой Streak!",
    ),
}


def remaining_steps(user, today):
    from grammar import independent_daily
    track = independent_daily.selected_track(user)
    if track:
        return independent_daily.remaining_steps(user, track, today)
    if today in independent_daily.credited_dates(user, today):
        return []

    snapshot = A1DailyPlanSnapshot.objects.filter(
        user=user,
        date=today,
    ).first()

    if snapshot:
        required = list(snapshot.required_steps or [])

    else:
        progress = _all_steps(user)
        days = _grammar_study_days(progress["steps"])

        assigned = a1_week_history.calendar_assignment(
            user, days, today
        )

        if not assigned:
            return []

        required = [
            a1_week_history.step_key(step)
            for step in assigned["steps"]
        ]

    completed = {
        event["key"]
        for event in a1_week_history.completion_events(user)
        if event["day"] <= today
    }

    return [
        key for key in required
        if key not in completed
    ]


class Command(BaseCommand):

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument(
            "--slot",
            type=int,
            choices=list(MESSAGES),
        )

    def handle(self, *args, **options):

        now = timezone.localtime()
        today = now.date()
        hour = now.hour
        dry_run = options["dry_run"]

        if options["slot"] is not None:
            if not dry_run:
                raise CommandError(
                    "--slot requires --dry-run"
                )
            hour = options["slot"]

        elif hour not in MESSAGES or now.minute >= 5:
            return

        if not dry_run and not private_key():
            raise CommandError("VAPID key unavailable")

        title, body = MESSAGES[hour]

        # All active users with push subscriptions.
        subscriptions = PushSubscription.objects.filter(
            user__is_active=True,
        ).select_related("user")

        self.stdout.write(
            f"Reminder slot: {today} {hour:02d}:00"
        )

        accepted = 0
        skipped = 0
        failed = 0

        for subscription in subscriptions:

            user = subscription.user
            remaining = remaining_steps(user, today)

            if not remaining:
                skipped += 1
                self.stdout.write(
                    f"{user.username}: no unfinished plan"
                )
                continue

            lookup = {
                "endpoint_hash": subscription.endpoint_hash,
                "date": today,
                "hour": hour,
            }

            if dry_run:
                already_sent = ReminderDelivery.objects.filter(
                    **lookup
                ).exists()

                self.stdout.write(
                    f"{user.username}: "
                    f"{len(remaining)} unfinished steps; "
                    f"already processed={already_sent}"
                )
                continue

            delivery, created = (
                ReminderDelivery.objects.get_or_create(
                    **lookup,
                    defaults={
                        "user": user,
                        "status": "claimed",
                    },
                )
            )

            if not created:
                skipped += 1
                continue

            try:
                response = send_notification(
                    subscription,
                    title,
                    body,
                )

                if 200 <= response.status_code < 300:
                    delivery.status = "accepted"
                    accepted += 1
                else:
                    delivery.status = "failed"
                    failed += 1

            except WebPushException as error:

                delivery.status = "failed"
                failed += 1

                status = (
                    error.response.status_code
                    if error.response is not None
                    else None
                )

                if status in (404, 410):
                    subscription.delete()

                self.stdout.write(
                    f"Push failed: HTTP {status}"
                )

            except Exception as error:
                delivery.status = "failed"
                failed += 1

                self.stdout.write(
                    f"Push failed: {type(error).__name__}"
                )

            delivery.save(update_fields=["status"])

        self.stdout.write(
            f"Accepted={accepted}; "
            f"Skipped={skipped}; Failed={failed}"
        )

        if failed:
            raise CommandError("Some reminders failed")
