"""GRADIVO_FULL_PLAN_STREAK_V1: use the existing calendar plan rules."""
from collections import defaultdict
from datetime import timedelta
from grammar import a1_week_history


def completed_plan_maps(user_ids, today):
    """Use the exact same credited dates as the existing learner calendar."""
    plan_dates = defaultdict(set)
    completion_dates = {}
    for uid in user_ids:
        # Django foreign-key filters accept a user primary key.
        events = a1_week_history.completion_events(uid)
        for event in events:
            completion_dates[(uid, event['key'])] = event['day']
        plan_dates[uid] = a1_week_history.credited_dates(uid, today, events=events)
    from grammar.models import IndependentDailyPlan
    for uid, date in IndependentDailyPlan.objects.filter(
        user_id__in=user_ids, date__lte=today, completed_at__isnull=False,
    ).values_list("user_id", "date"):
        plan_dates[uid].add(date)
    return plan_dates, completion_dates


def current_streak(completed_days, today):
    cursor = today if today in completed_days else today - timedelta(days=1)
    streak = 0
    while cursor in completed_days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak
