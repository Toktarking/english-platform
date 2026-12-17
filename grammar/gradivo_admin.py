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
from vocabulary.models import UserWordProgress, LessonPracticeProgress


def _local_date(value):
    if value is None:
        return None

    return timezone.localtime(value).date()


def _streak_maps(user_ids, today):
    """Streak: completed daily plans only. Last activity: any saved learning progress."""
    from grammar.a1_streak import completed_plan_maps, current_streak

    user_ids = list(user_ids)
    if not user_ids:
        return {}, {}, {}

    dates = defaultdict(set)
    recent_start = timezone.now() - timedelta(days=90)
    sources = (
        (A1VocabularyPracticeProgress, 'updated_at', {}),
        (GrammarLessonProgress, 'updated_at', {'lesson__level': 'A1'}),
        (UserWordProgress, 'last_reviewed_at', {}),
        (LessonPracticeProgress, 'updated_at', {'lesson__group__level__code__iexact': 'A2'}),
    )
    for model, field, extra in sources:
        for uid, moment in model.objects.filter(
            user_id__in=user_ids, **extra, **{field + '__gte': recent_start}
        ).values_list('user_id', field):
            if moment:
                dates[uid].add(_local_date(moment))

    plan_dates, completion_dates = completed_plan_maps(user_ids, today)
    streaks = {}
    last_activity = {}
    for uid in user_ids:
        done = plan_dates.get(uid, set())
        dates[uid].update(done)
        streaks[uid] = current_streak(done, today)
        last_activity[uid] = max(dates[uid], default=None)

    return streaks, last_activity, completion_dates


@staff_member_required(
    login_url="/admin/login/"
)
def dashboard(request):
    User = get_user_model()

    today = timezone.localdate()

    # The end date is inclusive. Default: today and six previous days.
    def parse_date(raw, fallback):
        try:
            return min(today, max(date(2000, 1, 1), date.fromisoformat(raw)))
        except (TypeError, ValueError):
            return fallback

    selected = parse_date(request.GET.get("date"), today)
    period = request.GET.get("period", "7")
    if period not in {"1", "7", "30", "all", "custom"}:
        period = "7"

    # Optional, explicit exclusions; no guesses based on user names.
    excluded_ids = sorted({
        int(value.strip())
        for value in request.GET.get("exclude_ids", "").split(",")[:200]
        if value.strip().isascii() and value.strip().isdigit()
        and len(value.strip()) <= 18 and int(value.strip()) > 0
    })
    learners = (
        User.objects.filter(is_staff=False, is_superuser=False)
        .exclude(pk__in=excluded_ids)
        .order_by("-date_joined")
    )
    default_start = selected - timedelta(days=6)
    if period == "all":
        earliest = learners.order_by("date_joined").values_list(
            "date_joined", flat=True
        ).first()
        period_start = min(selected, _local_date(earliest)) if earliest else selected
    elif period == "custom":
        period_start = min(selected, parse_date(request.GET.get("start"), default_start))
    else:
        period_start = selected - timedelta(days=int(period) - 1)
    period_days = (selected - period_start).days + 1
    # Keep calendar and chart readable even for long reports.
    calendar_start = max(period_start, selected - timedelta(days=29))
    calendar_days = [
        calendar_start + timedelta(days=i)
        for i in range((selected - calendar_start).days + 1)
    ]

    user_ids = list(
        learners.values_list(
            "id",
            flat=True,
        )
    )

    total_users = len(user_ids)

    registered_ids = set(learners.filter(
        date_joined__date__range=(period_start, selected)
    ).values_list("id", flat=True))
    registered_selected = len(registered_ids)

    visits = defaultdict(set)
    dau = defaultdict(set)
    for user_id, day in UserActivityDay.objects.filter(
        date__range=(period_start, selected), user_id__in=user_ids,
    ).values_list("user_id", "date"):
        visits[user_id].add(day)
        if day >= calendar_start:
            dau[day].add(user_id)
    active_selected_ids = set(visits)

    # These are completed lessons, not individual interactive exercises.
    grammar_events = list(GrammarLessonProgress.objects.filter(
        user_id__in=user_ids, lesson__level="A1",
        status=GrammarLessonProgress.Status.COMPLETED,
        completed_at__date__range=(period_start, selected),
    ).values_list("user_id", "completed_at"))
    vocab_events = list(A1VocabularyPracticeProgress.objects.filter(
        user_id__in=user_ids,
        completed_at__date__range=(period_start, selected),
    ).values_list("user_id", "completed_at"))
    a2_completed = LessonPracticeProgress.objects.filter(
        user_id__in=user_ids, lesson__group__level__code__iexact="A2",
        stage1_completed=True, stage2_completed=True, stage3_completed=True, stage4_completed=True,
        completed_at__isnull=False,
    )
    vocab_events.extend(a2_completed.filter(completed_at__date__range=(period_start, selected))
                        .values_list("user_id", "completed_at"))
    grammar_selected = [uid for uid, moment in grammar_events]
    vocab_selected = [uid for uid, moment in vocab_events]
    users_with_tasks = set(grammar_selected) | set(vocab_selected)
    grammar_period = defaultdict(int)
    vocab_period = defaultdict(int)
    learning_dates = defaultdict(set)
    completed_on_day = defaultdict(int)
    for events, totals in ((grammar_events, grammar_period), (vocab_events, vocab_period)):
        for uid, moment in events:
            day = _local_date(moment)
            totals[uid] += 1
            learning_dates[uid].add(day)
            completed_on_day[uid, day] += 1

    # Progress rows hold the latest update/review, not a full event history.
    for model, field, extra in (
        (GrammarLessonProgress, "updated_at", {"lesson__level": "A1"}),
        (A1VocabularyPracticeProgress, "updated_at", {}),
        (UserWordProgress, "last_reviewed_at", {}),
        (LessonPracticeProgress, "updated_at", {"lesson__group__level__code__iexact": "A2"}),
    ):
        for uid, moment in model.objects.filter(
            user_id__in=user_ids,
            **extra,
            **{field + "__date__range": (period_start, selected)},
        ).values_list("user_id", field):
            if moment:
                learning_dates[uid].add(_local_date(moment))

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

    plan_dates = defaultdict(set)

    for snap in (
        A1DailyPlanSnapshot.objects
        .filter(
            user_id__in=user_ids,
            date__range=(period_start, selected),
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
                ] <= snap.date
                for key in required
            )
        ):
            plan_dates[snap.user_id].add(snap.date)
            learning_dates[snap.user_id].add(snap.date)

    from grammar.models import IndependentDailyPlan
    for uid, date in IndependentDailyPlan.objects.filter(
        user_id__in=user_ids, date__range=(period_start, selected), completed_at__isnull=False,
    ).values_list("user_id", "date"):
        plan_dates[uid].add(date)
        learning_dates[uid].add(date)

    daily_plan_done = len(plan_dates)
    new_learning = len(registered_ids & set(learning_dates))

    # Daily visits for the visible calendar window (up to 30 days).
    maximum = max((len(ids) for ids in dau.values()), default=1)
    activity_chart = []
    for day in calendar_days:
        count = len(dau.get(day, ()))
        activity_chart.append({
            "date": day, "count": count,
            "height": max(5, round(count / maximum * 100)) if count else 0,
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

    for user_id in a2_completed.values_list("user_id", flat=True):
        vocab_totals[user_id] += 1

    selected_task_counts = defaultdict(int)

    for user_id in grammar_selected:
        selected_task_counts[user_id] += 1

    for user_id in vocab_selected:
        selected_task_counts[user_id] += 1

    # Limit table rendering, but KPI calculations still use all learners.
    user_rows = []

    for user in learners[:200]:
        uid = user.id
        joined = _local_date(user.date_joined)
        visit_dates = visits.get(uid, set())
        study_dates = learning_dates.get(uid, set())
        cells = []
        for day in calendar_days:
            visited = day in visit_dates
            studied = day in study_dates
            completed = completed_on_day.get((uid, day), 0)
            if visited and studied:
                state, mark, note = "both", "●", "Посещение и учебная активность"
            elif studied:
                state, mark, note = "study", "●", "Учебная активность"
            elif visited:
                state, mark, note = "visit", "○", "Посещение"
            elif day < joined:
                state, mark, note = "empty", "—", "До регистрации"
            elif not tracking_start or day < tracking_start:
                state, mark, note = "unknown", "?", "Нет истории посещений"
            else:
                state, mark, note = "empty", "·", "Событий не найдено"
            cells.append({
                "date": day, "state": state, "mark": mark,
                "note": note, "completed": completed,
            })
        user_rows.append({
            "visit_days": len(visit_dates),
            "learning_days": len(study_dates),
            "grammar_period": grammar_period[uid],
            "vocab_period": vocab_period[uid],
            "plan_days": len(plan_dates.get(uid, set())),
            "calendar": cells,
            "is_new": uid in registered_ids,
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
            "period": period,
            "period_start": period_start,
            "period_days": period_days,
            "calendar_start": calendar_start,
            "calendar_days": calendar_days,
            "calendar_count": len(calendar_days),
            "exclude_ids": ",".join(str(uid) for uid in excluded_ids),
            "learning_users": len(learning_dates),
            "new_learning": new_learning,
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
