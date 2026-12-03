from collections import defaultdict
from datetime import date, timedelta

from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from grammar.a1_course_view import curriculum
from grammar.course_access import grant_course_access
from grammar.models import (
    A1DailyPlanSnapshot,
    A1VocabularyPracticeProgress,
    GrammarLessonProgress,
    Purchase,
    UserActivityDay,
)
from vocabulary.models import UserWordProgress


def _local_date(value):
    if value is None:
        return None

    return timezone.localtime(value).date()


def _streak_maps(user_ids, today):
    """
    Batch version of the learner-profile streak logic.

    Uses the same underlying learning activity:
    Grammar, Vocabulary, word review and completed daily plans.
    """

    dates = defaultdict(set)

    if not user_ids:
        return {}, {}, {}

    recent_start = timezone.now() - timedelta(days=90)

    for user_id, moment in (
        A1VocabularyPracticeProgress.objects
        .filter(
            user_id__in=user_ids,
            updated_at__gte=recent_start,
        )
        .values_list("user_id", "updated_at")
    ):
        if moment:
            dates[user_id].add(
                _local_date(moment)
            )

    for user_id, moment in (
        GrammarLessonProgress.objects
        .filter(
            user_id__in=user_ids,
            lesson__level="A1",
            updated_at__gte=recent_start,
        )
        .values_list("user_id", "updated_at")
    ):
        if moment:
            dates[user_id].add(
                _local_date(moment)
            )

    for user_id, moment in (
        UserWordProgress.objects
        .filter(
            user_id__in=user_ids,
            last_reviewed_at__gte=recent_start,
        )
        .values_list(
            "user_id",
            "last_reviewed_at",
        )
    ):
        if moment:
            dates[user_id].add(
                _local_date(moment)
            )

    # --------------------------------------------------------
    # Completion date for every A1 Grammar/Vocabulary step.
    # Needed to reconstruct completed daily plans.
    # --------------------------------------------------------

    data = curriculum()

    original_to_new = {
        int(row["original_order"]):
        int(row["number"])
        for row in data["grammar"]
    }

    completion_dates = {}

    for user_id, original_order, moment in (
        GrammarLessonProgress.objects
        .filter(
            user_id__in=user_ids,
            lesson__level="A1",
            lesson__order__in=list(
                original_to_new
            ),
            status=GrammarLessonProgress.Status.COMPLETED,
            completed_at__isnull=False,
        )
        .values_list(
            "user_id",
            "lesson__order",
            "completed_at",
        )
    ):
        number = original_to_new.get(
            int(original_order)
        )

        if number and moment:
            completion_dates[
                (user_id, f"g:{number}")
            ] = _local_date(moment)

    for user_id, number, moment in (
        A1VocabularyPracticeProgress.objects
        .filter(
            user_id__in=user_ids,
            completed_at__isnull=False,
        )
        .values_list(
            "user_id",
            "lesson_number",
            "completed_at",
        )
    ):
        if moment:
            completion_dates[
                (user_id, f"v:{int(number)}")
            ] = _local_date(moment)

    # A completed saved daily plan counts as a streak date.
    for snap in (
        A1DailyPlanSnapshot.objects
        .filter(
            user_id__in=user_ids,
            date__lte=today,
        )
        .only(
            "user_id",
            "date",
            "required_steps",
        )
    ):
        required = list(
            snap.required_steps or []
        )

        if not required:
            continue

        complete = all(
            completion_dates.get(
                (snap.user_id, key)
            ) is not None
            and
            completion_dates[
                (snap.user_id, key)
            ] <= snap.date
            for key in required
        )

        if complete:
            dates[snap.user_id].add(
                snap.date
            )

    streaks = {}
    last_activity = {}

    for user_id in user_ids:
        user_dates = dates.get(
            user_id,
            set(),
        )

        if user_dates:
            last_activity[user_id] = max(
                user_dates
            )
        else:
            last_activity[user_id] = None

        cursor = (
            today
            if today in user_dates
            else today - timedelta(days=1)
        )

        streak = 0

        while cursor in user_dates:
            streak += 1
            cursor -= timedelta(days=1)

        streaks[user_id] = streak

    return (
        streaks,
        last_activity,
        completion_dates,
    )


@staff_member_required(
    login_url="/admin/login/"
)
def dashboard(request):
    User = get_user_model()

    today = timezone.localdate()

    selected = today

    raw_date = request.GET.get("date")

    if raw_date:
        try:
            selected = date.fromisoformat(
                raw_date
            )
        except ValueError:
            selected = today

    learners = (
        User.objects
        .filter(
            is_staff=False,
            is_superuser=False,
        )
        .order_by("-date_joined")
    )

    user_ids = list(
        learners.values_list(
            "id",
            flat=True,
        )
    )

    total_users = len(user_ids)

    registered_selected = (
        learners
        .filter(
            date_joined__date=selected
        )
        .count()
    )

    active_selected_ids = set(
        UserActivityDay.objects
        .filter(
            date=selected,
            user_id__in=user_ids,
        )
        .values_list(
            "user_id",
            flat=True,
        )
    )

    grammar_selected = list(
        GrammarLessonProgress.objects
        .filter(
            user_id__in=user_ids,
            lesson__level="A1",
            status=GrammarLessonProgress.Status.COMPLETED,
            completed_at__date=selected,
        )
        .values_list(
            "user_id",
            flat=True,
        )
    )

    vocab_selected = list(
        A1VocabularyPracticeProgress.objects
        .filter(
            user_id__in=user_ids,
            completed_at__date=selected,
        )
        .values_list(
            "user_id",
            flat=True,
        )
    )

    users_with_tasks = (
        set(grammar_selected)
        |
        set(vocab_selected)
    )

    (
        streaks,
        last_activity,
        completion_dates,
    ) = _streak_maps(
        user_ids,
        today,
    )

    # --------------------------------------------------------
    # How many users completed their saved daily plan
    # on the selected calendar date?
    # --------------------------------------------------------

    daily_plan_done = 0

    for snap in (
        A1DailyPlanSnapshot.objects
        .filter(
            user_id__in=user_ids,
            date=selected,
        )
        .only(
            "user_id",
            "date",
            "required_steps",
        )
    ):
        required = list(
            snap.required_steps or []
        )

        if (
            required
            and all(
                completion_dates.get(
                    (snap.user_id, key)
                ) is not None
                and
                completion_dates[
                    (snap.user_id, key)
                ] <= selected
                for key in required
            )
        ):
            daily_plan_done += 1

    # --------------------------------------------------------
    # 30-day DAU chart
    # --------------------------------------------------------

    chart_start = (
        today - timedelta(days=29)
    )

    dau_raw = {
        row["date"]: row["count"]
        for row in (
            UserActivityDay.objects
            .filter(
                date__gte=chart_start,
                date__lte=today,
                user_id__in=user_ids,
            )
            .values("date")
            .annotate(
                count=models_count("user_id")
            )
        )
    }

    maximum = max(
        dau_raw.values(),
        default=1,
    )

    activity_chart = []

    for offset in range(30):
        day = (
            chart_start
            + timedelta(days=offset)
        )

        count = dau_raw.get(
            day,
            0,
        )

        height = (
            max(
                5,
                round(
                    count
                    /
                    maximum
                    *
                    100
                ),
            )
            if count
            else 2
        )

        activity_chart.append({
            "date": day,
            "count": count,
            "height": height,
        })

    tracking_start = (
        UserActivityDay.objects
        .order_by("date")
        .values_list(
            "date",
            flat=True,
        )
        .first()
    )

    # --------------------------------------------------------
    # Total completion counts per learner
    # --------------------------------------------------------

    grammar_totals = defaultdict(int)

    for user_id in (
        GrammarLessonProgress.objects
        .filter(
            user_id__in=user_ids,
            lesson__level="A1",
            status=GrammarLessonProgress.Status.COMPLETED,
        )
        .values_list(
            "user_id",
            flat=True,
        )
    ):
        grammar_totals[user_id] += 1

    vocab_totals = defaultdict(int)

    for user_id in (
        A1VocabularyPracticeProgress.objects
        .filter(
            user_id__in=user_ids,
            completed_at__isnull=False,
        )
        .values_list(
            "user_id",
            flat=True,
        )
    ):
        vocab_totals[user_id] += 1

    selected_task_counts = defaultdict(int)

    for user_id in grammar_selected:
        selected_task_counts[user_id] += 1

    for user_id in vocab_selected:
        selected_task_counts[user_id] += 1

    # Limit table rendering, but KPI calculations still use all learners.
    user_rows = []

    for user in learners[:200]:
        user_rows.append({
            "id": user.id,
            "username": user.username,
            "date_joined": user.date_joined,
            "last_login": user.last_login,
            "active_selected":
                user.id in active_selected_ids,
            "selected_tasks":
                selected_task_counts[user.id],
            "grammar_done":
                grammar_totals[user.id],
            "vocab_done":
                vocab_totals[user.id],
            "streak":
                streaks.get(user.id, 0),
            "last_activity":
                last_activity.get(user.id),
        })

    # GRADIVO_ADMIN_KASPI_PENDING_V1
    kaspi_pending = []

    for purchase in (
        Purchase.objects
        .filter(
            provider="kaspi_manual",
            status=Purchase.Status.PENDING,
        )
        .select_related(
            "user",
            "product",
        )
        .order_by("-updated_at")[:100]
    ):
        payload = (
            purchase.provider_payload
            if isinstance(
                purchase.provider_payload,
                dict,
            )
            else {}
        )

        if (
            payload.get(
                "manual_submitted"
            )
            is not True
        ):
            continue

        kaspi_pending.append({
            "purchase": purchase,
            "order_code":
                f"GR-{purchase.pk:06d}",
        })

    return render(
        request,
        "grammar/gradivo_admin_dashboard.html",
        {
            "selected": selected,
            "selected_iso":
                selected.isoformat(),

            "today": today,

            "total_users":
                total_users,

            "registered_selected":
                registered_selected,

            "active_selected":
                len(active_selected_ids),

            "users_with_tasks":
                len(users_with_tasks),

            "grammar_completed":
                len(grammar_selected),

            "vocab_completed":
                len(vocab_selected),

            "daily_plan_done":
                daily_plan_done,

            "streak_1":
                sum(
                    value >= 1
                    for value
                    in streaks.values()
                ),

            "streak_3":
                sum(
                    value >= 3
                    for value
                    in streaks.values()
                ),

            "streak_7":
                sum(
                    value >= 7
                    for value
                    in streaks.values()
                ),

            "streak_14":
                sum(
                    value >= 14
                    for value
                    in streaks.values()
                ),

            "activity_chart":
                activity_chart,

            "tracking_start":
                tracking_start,

            "user_rows":
                user_rows,

            "kaspi_pending":
                kaspi_pending,

            "kaspi_pending_count":
                len(kaspi_pending),
        },
    )


# Kept at the bottom to make the ORM expression easy to spot.
from django.db.models import Count


def models_count(field):
    return Count(
        field,
        distinct=True,
    )



# ============================================================
# GRADIVO_ADMIN_KASPI_ACTIONS_V1
# ============================================================

@staff_member_required(
    login_url="/admin/login/"
)
@require_POST
@transaction.atomic
def kaspi_approve(
    request,
    purchase_id,
):
    purchase = get_object_or_404(
        Purchase.objects.select_for_update(),
        pk=purchase_id,
        provider="kaspi_manual",
    )

    if (
        purchase.status
        ==
        Purchase.Status.PAID
    ):
        return redirect(
            "gradivo_admin_dashboard"
        )

    payload = (
        purchase.provider_payload
        if isinstance(
            purchase.provider_payload,
            dict,
        )
        else {}
    )

    if (
        payload.get(
            "manual_submitted"
        )
        is not True
    ):
        return redirect(
            "gradivo_admin_dashboard"
        )

    purchase.status = (
        Purchase.Status.PAID
    )

    purchase.paid_at = (
        timezone.now()
    )

    purchase.error_message = ""

    payload.update({
        "approved_by":
            request.user.username,
        "approved_at":
            timezone.now().isoformat(),
    })

    purchase.provider_payload = payload

    purchase.save()

    grant_course_access(
        purchase.user,
        purchase.product,
        source_purchase=purchase,
    )

    return redirect(
        "gradivo_admin_dashboard"
    )


@staff_member_required(
    login_url="/admin/login/"
)
@require_POST
@transaction.atomic
def kaspi_reject(
    request,
    purchase_id,
):
    purchase = get_object_or_404(
        Purchase.objects.select_for_update(),
        pk=purchase_id,
        provider="kaspi_manual",
    )

    if (
        purchase.status
        !=
        Purchase.Status.PENDING
    ):
        return redirect(
            "gradivo_admin_dashboard"
        )

    payload = (
        purchase.provider_payload
        if isinstance(
            purchase.provider_payload,
            dict,
        )
        else {}
    )

    payload.update({
        "rejected_by":
            request.user.username,
        "rejected_at":
            timezone.now().isoformat(),
    })

    purchase.provider_payload = payload

    purchase.status = (
        Purchase.Status.FAILED
    )

    purchase.error_message = (
        "Отклонено администратором после ручной проверки Kaspi."
    )

    purchase.save()

    return redirect(
        "gradivo_admin_dashboard"
    )
