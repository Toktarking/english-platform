from decimal import Decimal

from django.db.models import Sum
from django.urls import reverse

from grammar.models import (
    BonusLedger,
)


# GRADIVO_PRACTICE_UNLOCKS_V1
PRACTICE_UNLOCKS = {

    1: {
        "icon": "🔤",
        "gif": "vocabulary/gifs/night-spelling.gif",
        "title": "Spelling",
        "text": (
            "Теперь в следующих Vocabulary "
            "доступен режим Spelling."
        ),
    },

    2: {
        "icon": "🧩",
        "gif": "vocabulary/gifs/october-context.gif",
        "title": "Context",
        "text": (
            "Теперь доступны задания "
            "на выбор слова по контексту."
        ),
    },

    3: {
        "icon": "🎧",
        "gif": "vocabulary/gifs/baby-listening.gif",
        "title": "Listening",
        "text": (
            "Теперь доступны задания "
            "на аудирование."
        ),
    },

}



def get_bonus_popup_payload(
    user,
    source_key=None,
):
    if not user.is_authenticated:
        return None

    qs = (
        BonusLedger.objects
        .filter(
            wallet__user=user,
            entry_type=BonusLedger.Type.EARN,
            is_seen=False,
        )
        .select_related(
            "wallet",
        )
        .order_by(
            "created_at",
            "id",
        )
    )

    if source_key:
        qs = qs.filter(
            source_key=source_key,
        )

    entry = qs.first()

    if not entry:
        return None

    balance_after = (
        BonusLedger.objects
        .filter(
            wallet=entry.wallet,
            id__lte=entry.id,
        )
        .aggregate(
            total=Sum("amount")
        )
        .get("total")
        or
        Decimal("0.00")
    )

    balance_before = (
        balance_after
        -
        entry.amount
    )

    unlock = None

    if entry.source_type == "practice":
        icon = "🏆"
        eyebrow = "PRACTICE ЗАВЕРШЁН"
        title = "Отличная работа!"

        try:
            practice_number = int(
                entry.source_key.rsplit(
                    ":",
                    1,
                )[1]
            )
        except (
            ValueError,
            TypeError,
            IndexError,
        ):
            practice_number = None

        if entry.source_key.startswith("a2:practice:"):
            eyebrow = "PRACTICE A2 ЗАВЕРШЁН"
            # A2 unlocks by the count of completed groups, not group ID/order.
            practice_number = BonusLedger.objects.filter(
                wallet=entry.wallet, entry_type=BonusLedger.Type.EARN,
                source_key__startswith="a2:practice:", id__lte=entry.id,
            ).count()
        if practice_number:
            unlock = PRACTICE_UNLOCKS.get(practice_number)
            if unlock and entry.source_key.startswith("a2:practice:"):
                unlock = {**unlock, "text": {
                    1: "Теперь в Vocabulary A2 доступен режим Spelling.",
                    2: "Теперь в Vocabulary A2 доступен режим Context.",
                    3: "Теперь в Vocabulary A2 доступен режим Listening.",
                }[practice_number]}
    elif entry.source_type == "grammar":
        icon = "✓"
        eyebrow = "GRAMMAR ЗАВЕРШЁН"
        title = "Урок пройден!"
    else:
        icon = "✓"
        eyebrow = "VOCABULARY ЗАВЕРШЁН"
        title = "Урок пройден!"

    return {
        "id":
            entry.id,

        "amount":
            int(entry.amount),

        "source_type":
            entry.source_type,

        "description":
            entry.description,

        "icon":
            icon,

        "eyebrow":
            eyebrow,

        "title":
            title,

        "balance_before":
            int(balance_before),

        "balance_after":
            int(balance_after),

        "seen_url":
            reverse(
                "gradivo_bonus_seen",
                args=[entry.id],
            ),

        "unlock":
            unlock,
    }


# GRADIVO_BONUS_DAY_PROGRESS_V1
def _get_a1_day_progress(
    request,
):
    """
    Возвращает тот же прогресс учебного дня,
    который используется на /learn/.

    Это важно:
    popup не создаёт отдельную логику прогресса,
    а использует текущий A1 learning day.
    """

    try:

        from django.utils import timezone
        from grammar import independent_daily

        track = independent_daily.selected_track(request.user)
        if track:
            _, plan, row = independent_daily.daily_state(request.user, track)
            completed, total = independent_daily.daily_step_counts(track, plan, row)
            return {
                "day_progress_percent": round(100 * completed / total) if total else 0,
                "day_completed_steps": completed,
                "day_total_steps": total,
                "learning_day": row["sequence_number"] if row else 0,
            }

        from grammar import (
            a1_week_history,
        )

        from grammar.a1_portal import (
            _all_steps,
            _grammar_study_days,
        )


        progress = _all_steps(
            request.user
        )


        days = _grammar_study_days(
            progress["steps"]
        )


        today = (
            timezone.localdate()
        )


        scheduled = (
            a1_week_history
            .calendar_assignment(
                request.user,
                days,
                today,
            )
        )


        current_day = scheduled


        # -----------------------------------------
        # Если пользователь уже перешёл вперёд
        # через "Следующий день",
        # сохраняем именно этот день.
        #
        # Та же логика используется в a1_portal.
        # -----------------------------------------

        session_key = (
            "a1_pinned_learning_day_v2_calendar_fix"
        )


        previous = (
            request.session.get(
                session_key,
                {},
            )
        )


        if (
            current_day
            and
            isinstance(
                previous,
                dict,
            )
            and
            previous.get(
                "date"
            )
            ==
            today.isoformat()
            and
            previous.get(
                "user_id"
            )
            ==
            request.user.pk
        ):

            try:

                pinned_number = int(
                    previous.get(
                        "number"
                    )
                )

            except (
                ValueError,
                TypeError,
            ):

                pinned_number = -1


            if (
                current_day["number"]
                <=
                pinned_number
                <=
                len(days)
            ):

                current_day = (
                    days[
                        pinned_number
                        -
                        1
                    ]
                )


        if not current_day:

            return {
                "day_progress_percent":
                    0,

                "day_completed_steps":
                    0,

                "day_total_steps":
                    0,

                "learning_day":
                    0,
            }


        daily_steps = (
            current_day[
                "steps"
            ]
        )


        completed = sum(
            bool(
                step[
                    "completed"
                ]
            )

            for step
            in daily_steps
        )


        total = len(
            daily_steps
        )


        percent = (
            round(
                100
                *
                completed
                /
                total
            )

            if total

            else 100
        )


        return {
            "day_progress_percent":
                percent,

            "day_completed_steps":
                completed,

            "day_total_steps":
                total,

            "learning_day":
                current_day[
                    "number"
                ],
        }


    except Exception as error:

        # Popup с бонусом должен продолжать работать,
        # даже если расчёт дневного прогресса
        # по какой-то причине недоступен.

        print(
            "Gradivo day progress error:",
            error,
        )

        return {
            "day_progress_percent":
                0,

            "day_completed_steps":
                0,

            "day_total_steps":
                0,

            "learning_day":
                0,
        }



def bonus_popup(
    request,
):
    if not request.user.is_authenticated:
        return {}


    payload = (
        get_bonus_popup_payload(
            request.user
        )
    )


    if payload:

        payload.update(
            _get_a1_day_progress(
                request
            )
        )


    return {
        "gradivo_bonus_popup":
            payload,
    }
