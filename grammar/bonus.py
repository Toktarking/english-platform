from decimal import Decimal

from django.db import transaction

from grammar.models import (
    BonusLedger,
    BonusWallet,
)


GRAMMAR_BONUS = Decimal("20.00")
VOCABULARY_BONUS = Decimal("20.00")
PRACTICE_BONUS = Decimal("100.00")


@transaction.atomic
def award_bonus(
    user,
    amount,
    source_type,
    source_key,
    description="",
    notify=True,
):
    """
    Add one Gradivo bonus reward.

    source_key makes the reward idempotent:
    the same lesson or practice can never pay twice.

    notify=False is used for historical reconciliation,
    so old completed lessons do not produce old popups.
    """

    amount = Decimal(str(amount))

    if amount <= 0:
        raise ValueError(
            "Bonus award must be positive."
        )

    wallet, _ = (
        BonusWallet.objects
        .get_or_create(
            user=user,
        )
    )

    wallet = (
        BonusWallet.objects
        .select_for_update()
        .get(pk=wallet.pk)
    )

    entry, created = (
        BonusLedger.objects
        .get_or_create(
            wallet=wallet,
            source_key=source_key,
            defaults={
                "entry_type":
                    BonusLedger.Type.EARN,

                "amount":
                    amount,

                "source_type":
                    source_type,

                "description":
                    description,

                "is_seen":
                    not notify,
            },
        )
    )

    if not created:
        return (
            wallet,
            entry,
            False,
        )

    wallet.balance += amount

    wallet.save(
        update_fields=[
            "balance",
            "updated_at",
        ]
    )

    return (
        wallet,
        entry,
        True,
    )


@transaction.atomic
def spend_bonus(
    user,
    amount,
    source_key,
    description="",
):
    """
    Future checkout discount engine.
    """

    amount = Decimal(str(amount))

    if amount <= 0:
        raise ValueError(
            "Bonus spend amount must be positive."
        )

    wallet, _ = (
        BonusWallet.objects
        .get_or_create(
            user=user,
        )
    )

    wallet = (
        BonusWallet.objects
        .select_for_update()
        .get(pk=wallet.pk)
    )

    existing = (
        BonusLedger.objects
        .filter(
            wallet=wallet,
            source_key=source_key,
        )
        .first()
    )

    if existing:
        return (
            wallet,
            existing,
            False,
        )

    if wallet.balance < amount:
        raise ValueError(
            "Not enough Gradivo bonuses."
        )

    entry = BonusLedger.objects.create(
        wallet=wallet,
        entry_type=BonusLedger.Type.SPEND,
        amount=-amount,
        source_type="purchase",
        source_key=source_key,
        description=description,
        is_seen=True,
    )

    wallet.balance -= amount

    wallet.save(
        update_fields=[
            "balance",
            "updated_at",
        ]
    )

    return (
        wallet,
        entry,
        True,
    )


def _classic_vocabulary_completed(
    record,
):
    raw = (
        record.passed
        if isinstance(
            record.passed,
            dict,
        )
        else {}
    )

    classic = raw.get(
        "__classic__",
        {},
    )

    return (
        isinstance(
            classic,
            dict,
        )
        and
        classic.get("completed")
        is True
    )


def sync_a1_bonuses(
    user,
):
    """
    Add bonuses for progress completed before the bonus system existed.

    Historical rewards are immediately marked seen,
    so the user does not receive dozens of old popups.
    """

    from grammar.a1_course_view import curriculum

    from grammar.models import (
        A1VocabularyPracticeProgress,
        GrammarLessonProgress,
    )

    from vocabulary.models import (
        UnifiedGroupPracticeSession,
    )

    data = curriculum()

    grammar_by_original = {
        int(item["original_order"]):
            item
        for item in data["grammar"]
    }

    # --------------------------------------------------------
    # GRAMMAR
    # --------------------------------------------------------

    for progress in (
        GrammarLessonProgress.objects
        .filter(
            user=user,
            lesson__level="A1",
            status=(
                GrammarLessonProgress
                .Status
                .COMPLETED
            ),
            lesson__order__in=list(
                grammar_by_original
            ),
        )
        .select_related(
            "lesson",
        )
    ):

        item = grammar_by_original.get(
            int(progress.lesson.order)
        )

        if not item:
            continue

        number = int(
            item["number"]
        )

        award_bonus(
            user=user,
            amount=GRAMMAR_BONUS,
            source_type="grammar",
            source_key=(
                f"a1:grammar:{number}"
            ),
            description=(
                f"Grammar {number} · "
                f"{progress.lesson.title}"
            ),
            notify=False,
        )

    # --------------------------------------------------------
    # VOCABULARY
    # --------------------------------------------------------

    for progress in (
        A1VocabularyPracticeProgress.objects
        .filter(
            user=user,
            lesson_number__gte=1,
            lesson_number__lte=100,
            completed_at__isnull=False,
        )
    ):

        if not _classic_vocabulary_completed(
            progress
        ):
            continue

        number = int(
            progress.lesson_number
        )

        award_bonus(
            user=user,
            amount=VOCABULARY_BONUS,
            source_type="vocabulary",
            source_key=(
                f"a1:vocabulary:{number}"
            ),
            description=(
                f"Vocabulary {number}"
            ),
            notify=False,
        )

    # --------------------------------------------------------
    # MODULE PRACTICE 1–9
    # --------------------------------------------------------

    for session in (
        UnifiedGroupPracticeSession.objects
        .filter(
            user=user,
            is_completed=True,
            group__level__code__iexact="A1",
            group__order__gte=1,
            group__order__lte=9,
        )
        .select_related(
            "group",
            "group__level",
        )
    ):

        number = int(
            session.group.order
        )

        award_bonus(
            user=user,
            amount=PRACTICE_BONUS,
            source_type="practice",
            source_key=(
                f"a1:practice:{number}"
            ),
            description=(
                f"Practice {number}"
            ),
            notify=False,
        )

    wallet, _ = (
        BonusWallet.objects
        .get_or_create(
            user=user,
        )
    )

    return wallet

@transaction.atomic
def sync_a2_practice_bonuses(user):
    """Credit finished A2 groups once, including previously missed rewards."""
    from vocabulary.models import UnifiedGroupPracticeSession

    wallet, _ = BonusWallet.objects.get_or_create(user=user)
    BonusWallet.objects.select_for_update().get(pk=wallet.pk)
    sessions = UnifiedGroupPracticeSession.objects.filter(
        user=user, group__level__code__iexact="A2", is_completed=True,
    ).select_related("group").order_by("completed_at", "pk")
    existing = set(BonusLedger.objects.filter(
        wallet=wallet, source_key__startswith="a2:practice:",
    ).values_list("source_key", flat=True))
    for session in sessions:
        key = f"a2:practice:{session.group_id}"
        if key in existing:
            continue
        award_bonus(
            user=user, amount=PRACTICE_BONUS, source_type="practice",
            source_key=key,
            description=f"Practice A2 · {session.group.name}",
        )
        existing.add(key)
