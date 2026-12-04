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

        if practice_number:
            unlock = PRACTICE_UNLOCKS.get(
                practice_number
            )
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


def bonus_popup(
    request,
):
    if not request.user.is_authenticated:
        return {}

    return {
        "gradivo_bonus_popup":
            get_bonus_popup_payload(
                request.user
            ),
    }
