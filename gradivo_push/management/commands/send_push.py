import time
from datetime import datetime

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from pywebpush import WebPushException

from gradivo_push.models import PushSubscription
from gradivo_push.services import send_notification, private_key


class Command(BaseCommand):

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)
        parser.add_argument("--device", type=int)
        parser.add_argument("--title", default="Gradivo")
        parser.add_argument(
            "--body",
            default="Пора выполнить сегодняшний план!",
        )
        parser.add_argument("--at")

    def handle(self, *args, **options):

        if not private_key():
            raise CommandError("VAPID key not configured")

        subscriptions = PushSubscription.objects.filter(
            user__username=options["username"]
        )

        if options["device"]:
            subscriptions = subscriptions.filter(
                pk=options["device"]
            )

        if not subscriptions.exists():
            raise CommandError("No subscribed devices")

        if options["at"]:
            now = timezone.localtime()

            try:
                target = datetime.strptime(
                    options["at"], "%H:%M"
                ).time()
            except ValueError:
                raise CommandError("Use HH:MM format")

            scheduled = now.replace(
                hour=target.hour,
                minute=target.minute,
                second=0,
                microsecond=0,
            )

            seconds = (scheduled - now).total_seconds()

            if seconds <= 0:
                raise CommandError("Scheduled time has already passed")

            self.stdout.write(
                f"Scheduled: {scheduled:%Y-%m-%d %H:%M %Z}"
            )

            time.sleep(seconds)

        sent = 0

        for subscription in subscriptions:
            try:
                response = send_notification(
                    subscription,
                    options["title"],
                    options["body"],
                )

                if not 200 <= response.status_code < 300:
                    self.stdout.write(
                        f"Rejected: device {subscription.pk}"
                    )
                    continue

                sent += 1

                self.stdout.write(
                    self.style.SUCCESS(
                        f"Accepted: device {subscription.pk}"
                    )
                )

            except WebPushException as error:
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
                self.stdout.write(
                    f"Push failed: {type(error).__name__}"
                )

        if not sent:
            raise CommandError("No notifications accepted")

        self.stdout.write(f"Accepted notifications: {sent}")
