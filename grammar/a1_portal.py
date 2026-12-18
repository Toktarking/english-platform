"""Local A1 portal UI: today, blank balance/rewards, and unified learner profile.

Read-only aggregation of existing progress, with no change to course scheduling,
legacy lesson mechanics, subscriptions, rewards or commitment ledger.
"""
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.http import Http404
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from grammar.a1_course_view import curriculum, _progress, _module_steps
from grammar.bonus import sync_a1_bonuses
from grammar import a1_week_history  # A1_WEEK_INTERACTIVE_V1
from grammar.models import (
    A1VocabularyPracticeProgress,
    BonusLedger,
    GrammarLesson,
    GrammarLessonProgress,
)
from vocabulary.models import (
    UnifiedGroupPracticeSession,
    UserWordProgress,
)


WEEKDAYS = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")




# ============================================================
# A1_MODULE_COMPLETION_POPUP_CONTEXT_V1
# ============================================================

def _module_completion_popup_context(
    request,
):
    """
    A1_MODULE_COMPLETION_POPUP_AUTO_V2

    Показываем поздравление автоматически,
    если существует завершённый Module Practice,
    который пользователь ещё не подтвердил.

    ?module_complete=N остаётся только
    как удобный explicit/test вариант.
    """

    base_qs = (
        UnifiedGroupPracticeSession.objects
        .filter(
            user=request.user,
            group__level__code__iexact="A1",
            group__order__gte=1,
            group__order__lte=9,
            is_completed=True,
            module_completion_popup_seen_at__isnull=True,
        )
        .select_related(
            "group",
            "group__level",
        )
    )


    # --------------------------------------------------------
    # Если Module явно передан в URL —
    # пытаемся показать именно его.
    # --------------------------------------------------------

    session = None

    raw_module = (
        request.GET.get(
            "module_complete"
        )
        or
        ""
    )


    if raw_module:

        try:
            explicit_module = int(
                raw_module
            )
        except (
            TypeError,
            ValueError,
        ):
            explicit_module = None


        if (
            explicit_module
            and
            1
            <=
            explicit_module
            <=
            9
        ):

            session = (
                base_qs
                .filter(
                    group__order=
                        explicit_module,
                )
                .first()
            )


    # --------------------------------------------------------
    # Обычный сценарий:
    # просто открыли /learn/
    #
    # Берём последний завершённый Practice,
    # поздравление которого ещё не просмотрено.
    # --------------------------------------------------------

    if session is None:

        session = (
            base_qs
            .order_by(
                "-completed_at",
                "-group__order",
                "-id",
            )
            .first()
        )


    if session is None:
        return None


    module_number = int(
        session.group.order
    )


    data = curriculum()


    current_module = next(
        (
            row
            for row
            in data["modules"]
            if int(row["id"])
            ==
            module_number
        ),
        None,
    )


    if current_module is None:
        return None


    result = {
        "session_id":
            session.id,

        "completed_module":
            module_number,

        "completed_title":
            current_module.get(
                "title",
                f"Module {module_number}",
            ),

        "level_percent":
            round(
                module_number
                /
                9
                *
                100
            ),

        "remaining_modules":
            9
            -
            module_number,

        "is_final":
            module_number
            ==
            9,
    }


    # ========================================================
    # MODULE 9
    # ========================================================

    if module_number == 9:

        result.update({
            "next_module":
                None,

            "next_title":
                "",

            "next_goal":
                "",

            "grammar_count":
                0,

            "grammar_titles":
                [],

            "vocabulary_count":
                0,

            "word_count":
                0,
        })

        return result


    # ========================================================
    # NEXT MODULE PREVIEW
    # ========================================================

    next_number = (
        module_number
        +
        1
    )


    next_module = next(
        (
            row
            for row
            in data["modules"]
            if int(row["id"])
            ==
            next_number
        ),
        None,
    )


    grammar_rows = [
        row
        for row
        in data["grammar"]
        if int(
            row["module"]
        )
        ==
        next_number
    ]


    vocabulary_rows = [
        row
        for row
        in data["vocabulary"]
        if int(
            row["module"]
        )
        ==
        next_number
    ]


    original_orders = [
        int(
            row[
                "original_order"
            ]
        )
        for row
        in grammar_rows
    ]


    actual_titles = dict(
        GrammarLesson.objects
        .filter(
            level="A1",
            order__in=
                original_orders,
            is_published=True,
        )
        .values_list(
            "order",
            "title",
        )
    )


    grammar_titles = []

    for row in grammar_rows:

        original_order = int(
            row[
                "original_order"
            ]
        )

        grammar_titles.append(
            actual_titles.get(
                original_order
            )
            or
            row.get(
                "title"
            )
            or
            f"Grammar {row['number']}"
        )


    result.update({
        "next_module":
            next_number,

        "next_title":
            (
                next_module.get(
                    "title",
                    f"Module {next_number}",
                )
                if next_module
                else
                f"Module {next_number}"
            ),

        "next_goal":
            (
                next_module.get(
                    "goal",
                    "",
                )
                if next_module
                else
                ""
            ),

        "grammar_count":
            len(
                grammar_rows
            ),

        "grammar_titles":
            grammar_titles,

        "vocabulary_count":
            len(
                vocabulary_rows
            ),

        "word_count":
            sum(
                len(
                    row.get(
                        "source_ids",
                        [],
                    )
                )
                for row
                in vocabulary_rows
            ),
    })


    return result



def _all_steps(user):
    data = curriculum()
    studied, mastered, originals, done_grammar, vocab_done = _progress(user, data)
    steps = []
    module_finished = 0
    for mod in data["modules"]:
        vocab = [v for v in data["vocabulary"] if v["module"] == mod["id"]]
        gram = [g for g in data["grammar"] if g["module"] == mod["id"]]
        own_steps = _module_steps(
            vocab, gram, studied, mastered, originals, done_grammar, vocab_done,
        )
        for item in own_steps:
            steps.append({**item, "module_title": mod["title"], "module_id": mod["id"]})
        if own_steps and all(s["completed"] for s in own_steps):
            module_finished += 1
    return {
        "steps": steps,
        "words_studied": len(studied),
        "words_mastered": len(mastered),
        "grammar_done": len(done_grammar),
        "vocab_done": len(vocab_done),
        "modules_done": module_finished,
        "total_grammar": len(data["grammar"]),
        "total_modules": len(data["modules"]),
        "total_vocab": len(data["vocabulary"]),
        "total_words": len({sid for v in data["vocabulary"] for sid in v["source_ids"]}),
    }


def _week_activity(user):
    """Flames are full plans; partial learning remains visible separately."""
    from grammar.a1_streak import current_streak

    today = timezone.localdate()
    from grammar.independent_daily import credited_dates
    dates = credited_dates(user, today)
    learning_dates = set(dates)
    recent_start = timezone.now() - timedelta(days=90)
    for model, field, extra in (
        (A1VocabularyPracticeProgress, 'updated_at', {}),
        (GrammarLessonProgress, 'updated_at', {'lesson__level': 'A1'}),
        (UserWordProgress, 'last_reviewed_at', {}),
    ):
        for moment in model.objects.filter(
            user=user, **extra, **{field + '__gte': recent_start}
        ).values_list(field, flat=True):
            if moment:
                learning_dates.add(timezone.localtime(moment).date())
    monday = today - timedelta(days=today.weekday())
    week = [
        {
            'short': WEEKDAYS[i],
            'date': monday + timedelta(days=i),
            'is_today': monday + timedelta(days=i) == today,
            'active': monday + timedelta(days=i) in dates,
            'learning_active': monday + timedelta(days=i) in learning_dates,
        }
        for i in range(7)
    ]
    return week, current_streak(dates, today)


def _grammar_study_days(steps):
    """Each study day starts with 1 existing Grammar lesson and its following words."""
    days = []
    active = None
    for step in steps:
        if step["kind"] == "grammar":
            active = {
                "number": len(days) + 1,
                "steps": [step],
                "module_id": step["module_id"],
                "module_title": step["module_title"],
            }
            days.append(active)
        elif step["kind"] == "vocabulary":
            if active is None:
                raise ValueError("В новом A1 есть Vocabulary без предшествующего Grammar")
            active["steps"].append(step)
        else:
            raise ValueError("Неизвестный тип шага A1: " + str(step["kind"]))

    for day in days:
        if len(day["steps"]) < 2:
            raise ValueError("Учебный день %s не содержит Vocabulary" % day["number"])
        day["completed"] = all(step["completed"] for step in day["steps"])
    return days


# GRADIVO_EMBEDDED_PAYWALL_V1
def _embedded_upgrade_context(
    user,
    module1_gate,
):
    """
    Keep Gradivo navigation available after the free Module 1,
    while locking paid A1 learning content.
    """

    from grammar.course_access import (
        A1_FULL,
        get_product,
        has_course_access,
    )

    from grammar.models import (
        Purchase,
    )

    paywall_enabled = bool(
        getattr(
            settings,
            "GRADIVO_PAYWALL_ENABLED",
            False,
        )
    )

    practice_completed = bool(
        module1_gate.get(
            "practice_completed"
        )
    )

    has_access = has_course_access(
        user,
        A1_FULL,
    )

    locked = (
        paywall_enabled
        and
        practice_completed
        and
        not has_access
    )

    product = get_product(
        A1_FULL
    )

    kaspi_url = (
        getattr(
            settings,
            "KASPI_PAYMENT_URL",
            "",
        )
        or
        ""
    ).strip()

    kaspi_ready = bool(
        kaspi_url
    )

    freedompay_ready = bool(
        getattr(
            settings,
            "FREEDOMPAY_MERCHANT_ID",
            "",
        )
        and
        getattr(
            settings,
            "FREEDOMPAY_SECRET_KEY",
            "",
        )
    )

    pending = (
        Purchase.objects
        .filter(
            user=user,
            product=product,
            provider="kaspi_manual",
            status=Purchase.Status.PENDING,
        )
        .order_by(
            "-created_at"
        )
        .first()
    )

    pending_submitted = False

    if pending:
        payload = (
            pending.provider_payload
            if isinstance(
                pending.provider_payload,
                dict,
            )
            else {}
        )

        pending_submitted = (
            payload.get(
                "manual_submitted"
            )
            is True
        )

    bonus_balance = 0

    try:
        from grammar.models import (
            BonusWallet,
        )

        wallet = (
            BonusWallet.objects
            .filter(
                user=user
            )
            .first()
        )

        if wallet:
            bonus_balance = (
                wallet.balance
            )

    except Exception:
        # Bonus migration may not exist during development/deploy.
        bonus_balance = 0

    return {
        "locked":
            locked,

        "product":
            product,

        "kaspi_ready":
            kaspi_ready,

        "freedompay_ready":
            freedompay_ready,

        "testing_mode":
            getattr(
                settings,
                "FREEDOMPAY_TESTING_MODE",
                True,
            ),

        "pending":
            pending,

        "pending_submitted":
            pending_submitted,

        "bonus_balance":
            bonus_balance,
    }


# A1_WEEK_SCHEDULE_V2: calendar day is independent of advance completion.
@login_required
def home(request):
    from grammar import independent_daily
    track = independent_daily.selected_track(request.user)
    if track:
        return independent_daily.home(request, track)
    progress = _all_steps(request.user)
    days = _grammar_study_days(progress["steps"])
    today = timezone.localdate()

    # Текущий streak для карточки на главной.
    _, streak = _week_activity(request.user)

    # A calendar day gets one fixed minimum. Completing tomorrow's lessons
    # early must NOT move tomorrow's assigned minimum to the next day.
    scheduled = a1_week_history.calendar_assignment(request.user, days, today)
    a1_week_history.ensure_day_snapshot(request.user, scheduled, today)

    session_key = "a1_pinned_learning_day_v2_calendar_fix"
    previous = request.session.get(session_key, {})
    current_day = scheduled
    if (current_day and isinstance(previous, dict)
            and previous.get("date") == today.isoformat()
            and previous.get("user_id") == request.user.pk):
        try:
            pinned_number = int(previous.get("number"))
        except (ValueError, TypeError):
            pinned_number = -1
        if current_day["number"] <= pinned_number <= len(days):
            # Only a previously selected extra day may remain visible today.
            current_day = days[pinned_number - 1]

    # Optional early study is explicit; it never changes this date's snapshot.
    # A1_MODULE1_PRACTICE_BEFORE_NEXT_DAY_V1
    #
    # Нельзя перейти к следующему учебному дню,
    # если обычные уроки Module 1 закончены,
    # а Vocabulary Practice 1 ещё не пройден.
    from grammar.a1_module_gate import (
        get_module1_practice_gate,
    )

    module1_gate = (
        get_module1_practice_gate(
            request.user
        )
    )

    a1_upgrade = (
        _embedded_upgrade_context(
            request.user,
            module1_gate,
        )
    )

    # A1_MODULE2_BEFORE_NEXT_DAY_V4
    #
    # Module 2:
    # после Vocabulary 13–24 нельзя переходить
    # на следующий учебный день до Practice 2.
    from grammar.a1_module2_gate import (
        get_module2_practice_gate,
    )

    module2_gate = (
        get_module2_practice_gate(
            request.user
        )
    )

    if (
        request.GET.get(
            "next_day"
        )
        ==
        "1"
        and
        module2_gate[
            "practice_pending"
        ]
    ):
        from django.shortcuts import redirect

        return redirect(
            module2_gate[
                "practice_url"
            ]
        )


    if (
        request.GET.get("next_day")
        ==
        "1"
        and
        module1_gate[
            "practice_pending"
        ]
    ):
        from django.shortcuts import redirect

        return redirect(
            module1_gate[
                "practice_url"
            ]
        )


    # A1_EMBEDDED_PAYWALL_NEXT_DAY_V2
    if (
        a1_upgrade["locked"]
        and
        request.GET.get("next_day")
        ==
        "1"
    ):
        # Не переходим в Module 2.
        # Остаёмся на Home:
        # шаблон покажет встроенный экран оплаты.
        pass

    elif current_day and request.GET.get("next_day") == "1" and current_day["completed"]:
        later = next((d for d in days if d["number"] > current_day["number"]
                      and not d["completed"]), None)
        if later is not None:
            current_day = later

    if current_day:
        pin = {"date": today.isoformat(), "user_id": request.user.pk,
               "number": current_day["number"]}
        if previous != pin:
            request.session[session_key] = pin

    daily_steps = current_day["steps"] if current_day else []
    first_step = next((s for s in daily_steps if not s["completed"]), None)
    daily_done = sum(bool(s["completed"]) for s in daily_steps)
    total_done = sum(bool(s["completed"]) for s in progress["steps"])
    day_is_complete = bool(current_day and current_day["completed"])
    next_day_available = bool(day_is_complete and any(
        d["number"] > current_day["number"] and not d["completed"]
        for d in days))
    advance_mode = bool(scheduled and current_day
                        and current_day["number"] > scheduled["number"])

    # A1_DAY_GAUGE_V2
    #
    # Длина полукруга:
    # radius = 50
    # pi * 50 ≈ 157.08
    #
    # SVG получает уже готовую длину прогресса,
    # поэтому 67% визуально всегда равно 67%.
    day_percent = (
        round(
            100
            *
            daily_done
            /
            len(daily_steps)
        )
        if daily_steps
        else 100
    )

    DAY_GAUGE_ARC_TOTAL = 157.08

    day_arc_value = round(
        DAY_GAUGE_ARC_TOTAL
        *
        day_percent
        /
        100,
        2,
    )

    day_arc_remaining = round(
        DAY_GAUGE_ARC_TOTAL
        -
        day_arc_value,
        2,
    )


    # GRADIVO_PAYMENT_SUCCESS_POPUP_CONTEXT_V1
    #
    # После ручного подтверждения Kaspi показываем
    # пользователю одноразовое окно об успешной оплате.
    from grammar.models import Purchase

    payment_success_purchase = (
        Purchase.objects
        .filter(
            user=request.user,
            provider="kaspi_manual",
            status=Purchase.Status.PAID,
        )
        .order_by(
            "-paid_at",
            "-id",
        )
        .first()
    )

    if payment_success_purchase:
        payment_payload = (
            payment_success_purchase.provider_payload
            if isinstance(
                payment_success_purchase.provider_payload,
                dict,
            )
            else {}
        )

        if payment_payload.get(
            "success_popup_seen"
        ) is True:
            payment_success_purchase = None


    return render(request, "grammar/a1_portal_home.html", {
        "nav_active": "home", "today": today,
        "streak": streak,
        "daily_steps": daily_steps,
        "learning_day": current_day["number"] if current_day else len(days),
        "learning_days_total": len(days),
        "done_in_day": daily_done,
        "day_total": len(daily_steps),
        "day_percent": day_percent,
        "day_arc_total": DAY_GAUGE_ARC_TOTAL,
        "day_arc_value": day_arc_value,
        "day_arc_remaining": day_arc_remaining,

        "day_is_complete": day_is_complete,
        "next_day_available": next_day_available,
        "advance_mode": advance_mode,
        "total_steps": len(progress["steps"]),
        "completed_steps": total_done,
        "percent": round(100 * total_done / len(progress["steps"])) if progress["steps"] else 100,
        "first_step": first_step,
        "module_total": progress["total_modules"],
        "grammar_total": progress["total_grammar"],
        "vocabulary_total": progress["total_vocab"],
        "a1_upgrade": a1_upgrade,
        "module_completion_popup":
            _module_completion_popup_context(
                request
            ),
        "payment_success_purchase": payment_success_purchase,
    })



# ============================================================
# A1_MODULE_COMPLETION_POPUP_SEEN_V1
# ============================================================

@login_required
@require_POST
def module_completion_popup_seen(
    request,
    module_number,
):

    if not (
        1
        <=
        module_number
        <=
        9
    ):
        raise Http404(
            "A1 module not found."
        )


    session = get_object_or_404(
        UnifiedGroupPracticeSession.objects
        .select_related(
            "group",
        ),
        user=request.user,
        group__level__code__iexact="A1",
        group__order=module_number,
        is_completed=True,
    )


    now = timezone.now()


    # Текущий Module считается просмотренным.
    #
    # Все более ранние завершённые Module
    # тоже отмечаем просмотренными:
    # это убирает старые popup у тестовых аккаунтов.
    (
        UnifiedGroupPracticeSession.objects
        .filter(
            user=request.user,
            group__level__code__iexact="A1",
            group__order__lte=module_number,
            is_completed=True,
            module_completion_popup_seen_at__isnull=True,
        )
        .update(
            module_completion_popup_seen_at=now,
            updated_at=now,
        )
    )


    if module_number >= 9:

        return redirect(
            "a1_app_home"
        )


    return redirect(
        "/learn/?next_day=1"
    )



@login_required
def balance(request):
    # Reconcile historical completions as well.
    wallet = sync_a1_bonuses(
        request.user
    )

    entries_qs = (
        BonusLedger.objects
        .filter(
            wallet=wallet,
        )
    )

    earned = (
        entries_qs
        .filter(
            entry_type=BonusLedger.Type.EARN,
        )
        .aggregate(
            total=Sum("amount")
        )
        .get("total")
        or
        Decimal("0.00")
    )

    spent_signed = (
        entries_qs
        .filter(
            entry_type=BonusLedger.Type.SPEND,
        )
        .aggregate(
            total=Sum("amount")
        )
        .get("total")
        or
        Decimal("0.00")
    )

    spent = abs(
        spent_signed
    )

    entries = list(
        entries_qs[:100]
    )

    return render(
        request,
        "grammar/a1_portal_balance.html",
        {
            "nav_active":
                "balance",

            "page_title":
                "Бонусы",

            "bonus_balance":
                wallet.balance,

            "bonus_earned":
                earned,

            "bonus_spent":
                spent,

            "bonus_entries":
                entries,

            "grammar_bonus":
                20,

            "vocabulary_bonus":
                20,

            "practice_bonus":
                100,

            "a1_max_bonus":
                3400,
        },
    )


@login_required
def rewards(request):
    from grammar.bonus import sync_a2_practice_bonuses
    from grammar.templatetags.a1_rewards import a1_reward_stage_count
    from vocabulary.models import VocabularyLevel
    from vocabulary.views import get_unlocked_lesson_stage_count

    # Reconcile previously completed A2 groups for this user only.
    sync_a2_practice_bonuses(request.user)
    level = VocabularyLevel.objects.filter(code__iexact="A2", is_active=True).first()
    a2_count = get_unlocked_lesson_stage_count(request.user, level) if level else 1
    from grammar.independent_courses import TRACKS, selected_track

    track = selected_track(request.user)
    reward_tracks = [
        {"code": "A1", "count": a1_reward_stage_count(request.user)},
        {"code": "A2", "count": a2_count},
    ]
    if track == TRACKS.VOCABULARY_A1:
        reward_tracks = [reward_tracks[0]]
    elif track == TRACKS.VOCABULARY_A2:
        reward_tracks = [reward_tracks[1]]

    return render(request, "grammar/a1_portal_empty.html", {
        "nav_active": "rewards", "page_title": "Награды",
        "reward_tracks": reward_tracks,
    })


@login_required
def profile(request):
    from grammar import independent_daily
    track = independent_daily.selected_track(request.user)
    if track or independent_daily.IndependentDailyPlan.objects.filter(user=request.user).exists():
        return independent_daily.profile(request)
    progress = _all_steps(request.user)
    study_days = _grammar_study_days(progress["steps"])
    today = timezone.localdate()
    # Save the original task minimum even when a user opens Profile first.
    a1_week_history.ensure_profile_snapshot(request, study_days, today)
    days, streak = _week_activity(request.user)
    shown_week, dialogs = a1_week_history.week_details(request.user, days, today, study_days)
    return render(request, "grammar/a1_portal_profile.html", {
        **progress,
        "nav_active": "profile",
        "today": today,
        "week_days": shown_week,
        "week_dialogs": dialogs,
        "week_done": sum(day["status"] in ("complete", "energy") for day in shown_week),
        "streak": streak,
    })
