"""Local A1 curriculum: legacy Vocabulary cards/practice with virtual word grouping.

The live VocabularyLesson/Word associations are NEVER changed. This module
renders COPIES of the project's existing card and four-stage-practice templates,
so it shares their presentation, JS mechanics and audio. A1 progress is stored
in the existing isolated grammar.A1VocabularyPracticeProgress JSON field.
"""
import json
import random
from types import SimpleNamespace

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from grammar.a1_course_view import curriculum
from grammar.models import A1VocabularyPracticeProgress
from vocabulary.models import VocabularyWord
from vocabulary.views import clean_context_wrong_options

STAGES = ("choice", "spelling", "context", "listening")
LEGACY_KEY = "__classic__"
CARDS_KEY = "__classic_cards__"


from vocabulary.unified_practice import get_unified_available_stage_count


def _item(number):
    source = curriculum()
    if not (1 <= number <= 100):
        raise Http404("Урок A1 не найден")
    item = source["vocabulary"][number - 1]
    if item["number"] != number:
        raise Http404("Неверная карта уроков A1")
    return item, source


def _words(item):
    ids = item["source_ids"]
    found = {
        w.source_id: w for w in VocabularyWord.objects.filter(
            source_id__in=ids, lesson__group__level__code="A1", is_active=True
        )
    }
    missing = [sid for sid in ids if sid not in found]
    if missing:
        raise Http404("Не импортированы слова: " + ", ".join(map(str, missing[:10])))
    return [found[sid] for sid in ids]


def _info(item, source):
    module = source["modules"][item["module"] - 1]
    lesson = SimpleNamespace(id=item["number"], number=item["number"], title=item["title"])
    group = SimpleNamespace(name=module["title"], order=item["module"])
    level = SimpleNamespace(code="A1")
    return lesson, group, level


def _saved(user, number):
    progress = A1VocabularyPracticeProgress.objects.filter(
        user=user, lesson_number=number
    ).first()
    state = progress.passed if progress and isinstance(progress.passed, dict) else {}
    return progress, state


def _classic(state):
    data = state.get(LEGACY_KEY, {})
    if not isinstance(data, dict):
        data = {}
    return {
        "current_stage": data.get("current_stage", "choice"),
        "practice_state": data.get("practice_state", {}),
        "stage1_completed": bool(data.get("stage1_completed", False)),
        "stage2_completed": bool(data.get("stage2_completed", False)),
        "stage3_completed": bool(data.get("stage3_completed", False)),
        "stage4_completed": bool(data.get("stage4_completed", False)),
        "stage1_mistakes": int(data.get("stage1_mistakes", 0)),
        "stage2_mistakes": int(data.get("stage2_mistakes", 0)),
        "stage3_mistakes": int(data.get("stage3_mistakes", 0)),
        "stage4_mistakes": int(data.get("stage4_mistakes", 0)),
        "stage1_seconds": int(data.get("stage1_seconds", 0)),
        "stage2_seconds": int(data.get("stage2_seconds", 0)),
        "stage3_seconds": int(data.get("stage3_seconds", 0)),
        "stage4_seconds": int(data.get("stage4_seconds", 0)),
        "completed": bool(data.get("completed", False)),
    }


def _payload(p):
    all_mistakes = sum(p[f"stage{i}_mistakes"] for i in range(1, 5))
    all_seconds = sum(p[f"stage{i}_seconds"] for i in range(1, 5))
    return {
        "success": True,
        "current_stage": p["current_stage"],
        "practice_state": p["practice_state"],
        "completed": p["completed"],
        "perfect": p["completed"] and all_mistakes == 0,
        "total_mistakes": all_mistakes,
        "total_seconds": all_seconds,
        "stages": {f"stage{i}": {
            "completed": p[f"stage{i}_completed"],
            "mistakes": p[f"stage{i}_mistakes"],
            "seconds": p[f"stage{i}_seconds"],
        } for i in range(1, 5)},
    }


def _sanitize_practice_state(raw, allowed_ids):
    """Same queue/learned/index schema as Vocabulary's original engine."""
    if not isinstance(raw, dict):
        return {}
    out = {}
    for name in STAGES:
        stage = raw.get(name, {})
        if not isinstance(stage, dict):
            continue
        queue = []
        for x in stage.get("queue", []) or []:
            try:
                v = int(x)
            except (TypeError, ValueError):
                continue
            if v in allowed_ids:
                queue.append(v)  # Repeated items ARE allowed after mistakes.
        learned = []
        for x in stage.get("learned", []) or []:
            try:
                v = int(x)
            except (TypeError, ValueError):
                continue
            if v in allowed_ids and v not in learned:
                learned.append(v)
        def nonnegative(val):
            try:
                return max(0, int(val))
            except (TypeError, ValueError):
                return 0
        out[name] = {
            "queue": queue,
            "learned": learned,
            "index": min(nonnegative(stage.get("index", 0)), len(queue)),
            "mistakes": nonnegative(stage.get("mistakes", 0)),
            "elapsed_seconds": nonnegative(stage.get("elapsed_seconds", 0)),
        }
    return out


@login_required
def vocabulary_cards(request, number):
    from grammar.independent_courses import TRACKS, lesson_blocked_by_group_practice
    from django.shortcuts import redirect
    if lesson_blocked_by_group_practice(request.user, TRACKS.VOCABULARY_A1, number):
        return redirect("a1_app_home")
    item, source = _item(number)
    words = _words(item)
    lesson, group, level = _info(item, source)
    _, raw = _saved(request.user, number)
    cards = raw.get(CARDS_KEY, {})
    saved_index = min(max(int(cards.get("current_index", 0)), 0), len(words) - 1)
    return render(request, "grammar/a1_classic_cards.html", {
        "lesson": lesson, "group": group, "level": level,
        "words": words, "word_count": len(words),
        "saved_lesson_index": saved_index, "a1_lesson_number": number,
    })


@login_required
@require_POST
def vocabulary_cards_progress(request, number):
    from grammar.independent_courses import TRACKS, lesson_blocked_by_group_practice
    from django.shortcuts import redirect
    if lesson_blocked_by_group_practice(request.user, TRACKS.VOCABULARY_A1, number):
        return JsonResponse({"success": False, "error": "Сначала заверши Practice предыдущей группы"}, status=403)
    item, _ = _item(number)
    words = _words(item)
    try:
        body = json.loads(request.body)
        index = max(0, min(len(words), int(body.get("current_index", 0))))
        finished = body.get("is_finished", False) is True
    except (TypeError, ValueError, json.JSONDecodeError):
        return JsonResponse({"success": False, "error": "Неверные данные"}, status=400)
    with transaction.atomic():
        record, _ = A1VocabularyPracticeProgress.objects.select_for_update().get_or_create(
            user=request.user, lesson_number=number, defaults={"passed": {}}
        )
        state = record.passed if isinstance(record.passed, dict) else {}
        old = state.get(CARDS_KEY, {})
        state[CARDS_KEY] = {
            "current_index": max(int(old.get("current_index", 0)), index),
            "is_finished": bool(old.get("is_finished") or finished),
        }
        record.passed = state
        record.save(update_fields=["passed", "updated_at"])
    return JsonResponse({"success": True})


def _questions(words):
    # The same data contract that vocabulary/practice.html already expects.
    result = []
    lesson_ids = {w.id for w in words}
    all_level_words = list(VocabularyWord.objects.filter(
        lesson__group__level__code="A1", is_active=True
    ).exclude(id__in=lesson_ids))
    for word in words:
        correct = (word.translation_ru or "").strip()
        same = [w for w in all_level_words if w.part_of_speech == word.part_of_speech]
        other = [w for w in all_level_words if w.part_of_speech != word.part_of_speech]
        random.shuffle(same)
        random.shuffle(other)
        wrong, used = [], {correct.lower()}
        for candidate in same + other:
            translation = (candidate.translation_ru or "").strip()
            if translation and translation.lower() not in used:
                used.add(translation.lower())
                wrong.append(translation)
            if len(wrong) == 3:
                break
        options = [correct] + wrong
        random.shuffle(options)
        try:
            audio_url = word.audio_file.url if word.audio_file else None
        except ValueError:
            audio_url = None
        result.append({
            "word_id": word.id,
            "word": word.word,
            "part_of_speech": word.part_of_speech,
            "correct": correct,
            "options": options,
            "example": word.example_en,
            "context_sentence": (word.context_sentence or "").strip(),
            "context_wrong_options": clean_context_wrong_options(word),
            "audio_url": audio_url,
        })
    return result


def _get_a1_reward_stage_count(user):

    """
    1 = Multiple Choice
    2 = + Spelling
    3 = + Context
    4 = + Listening

    Использует тот же backend,
    что экран «Награды».
    """

    from vocabulary.models import (
        VocabularyGroup,
        VocabularyLevel,
    )


    level = (
        VocabularyLevel.objects
        .filter(
            code__iexact="A1",
            is_active=True,
        )
        .first()
    )


    if level is None:
        return 1


    group = (
        VocabularyGroup.objects
        .filter(
            level=level,
        )
        .order_by(
            "order",
            "id",
        )
        .first()
    )


    if group is None:
        return 1


    return max(
        1,
        min(
            4,
            get_unified_available_stage_count(
                user,
                group,
            ),
        ),
    )


@login_required

def vocabulary_practice(request, number):
    from grammar.independent_courses import TRACKS, lesson_blocked_by_group_practice
    from django.shortcuts import redirect
    if lesson_blocked_by_group_practice(request.user, TRACKS.VOCABULARY_A1, number):
        return redirect("a1_app_home")
    item, source = _item(number)
    words = _words(item)
    lesson, group, level = _info(item, source)
    _, raw = _saved(request.user, number)
    p = _classic(raw)
    return render(request, "grammar/a1_classic_practice.html", {
        "lesson": lesson, "group": group, "level": level,
        "questions": _questions(words), "question_count": len(words),
        # The new course has all four stages regardless of old group-practice unlocks.
        "unlocked_stage_count": _get_a1_reward_stage_count(request.user),
        "saved_current_stage": p["current_stage"],
        "saved_practice_state": p["practice_state"],
        "lesson_progress": {
            "stage1_completed": p["stage1_completed"],
            "stage2_completed": p["stage2_completed"],
            "stage3_completed": p["stage3_completed"],
            "stage4_completed": p["stage4_completed"],
            "completed": p["completed"],
        },
        "a1_lesson_number": number,
    })


@login_required
@require_POST
@transaction.atomic
def vocabulary_practice_progress(request, number):
    from grammar.independent_courses import TRACKS, lesson_blocked_by_group_practice
    from django.shortcuts import redirect
    if lesson_blocked_by_group_practice(request.user, TRACKS.VOCABULARY_A1, number):
        return JsonResponse({"success": False, "error": "Сначала заверши Practice предыдущей группы"}, status=403)
    item, _ = _item(number)
    words = _words(item)
    valid_ids = {w.id for w in words}
    try:
        body = json.loads(request.body)
    except (TypeError, ValueError, json.JSONDecodeError):
        return JsonResponse({"success": False, "error": "Неверный JSON"}, status=400)
    action = body.get("action")
    record, _ = A1VocabularyPracticeProgress.objects.select_for_update().get_or_create(
        user=request.user, lesson_number=number, defaults={"passed": {}}
    )
    raw = record.passed if isinstance(record.passed, dict) else {}
    p = _classic(raw)

    # A1_REAL_UNLOCK_COUNT_V8
    unlocked_stage_count = (
        _get_a1_reward_stage_count(
            request.user
        )
    )
    if action == "open":
        return JsonResponse(_payload(p))
    if action == "restart":
        p = _classic({})
        record.completed_at = None
    elif action == "save_state":
        stage = body.get("current_stage", p["current_stage"])
        if stage not in (*STAGES, "completed"):
            return JsonResponse({"success": False, "error": "Неверный этап"}, status=400)

        # A1_SAVE_STATE_UNLOCK_GUARD_V8
        if (
            stage != "completed"
            and
            STAGES.index(stage) + 1 > unlocked_stage_count
        ):
            return JsonResponse(
                {
                    "success": False,
                    "error": "Этот режим Practice пока не открыт",
                },
                status=403,
            )

        p["current_stage"] = stage
        p["practice_state"] = _sanitize_practice_state(body.get("state", {}), valid_ids)
    elif action == "stage_complete":
        try:
            stage = int(body.get("stage", 0))
            mistakes = max(0, int(body.get("mistakes", 0)))
            seconds = max(0, int(body.get("seconds", 0)))
        except (TypeError, ValueError):
            return JsonResponse({"success": False, "error": "Неверные данные этапа"}, status=400)
        if stage not in (1, 2, 3, 4):
            return JsonResponse({"success": False, "error": "Этап не существует"}, status=400)

        # A1_STAGE_UNLOCK_GUARD_V8
        if stage > unlocked_stage_count:
            return JsonResponse(
                {
                    "success": False,
                    "error": "Этот режим Practice пока не открыт",
                },
                status=403,
            )

        if stage > 1 and not p[f"stage{stage-1}_completed"]:
            return JsonResponse({"success": False, "error": "Сначала пройди предыдущий этап"}, status=409)
        if "state" in body:
            p["practice_state"] = _sanitize_practice_state(body["state"], valid_ids)
        p[f"stage{stage}_completed"] = True
        p[f"stage{stage}_mistakes"] = mistakes
        p[f"stage{stage}_seconds"] = seconds
        p["current_stage"] = (*STAGES, "completed")[stage]

        # A1_COMPLETE_LAST_AVAILABLE_STAGE_V8
        #
        # Последний доступный через Награды режим
        # завершает обычный Vocabulary Lesson.
        if stage == unlocked_stage_count:

            for hidden_stage in range(
                stage + 1,
                5,
            ):
                p[
                    f"stage{hidden_stage}_completed"
                ] = True

                p[
                    f"stage{hidden_stage}_mistakes"
                ] = 0

                p[
                    f"stage{hidden_stage}_seconds"
                ] = 0

            p["current_stage"] = "completed"

        if all(p[f"stage{i}_completed"] for i in (1, 2, 3, 4)):
            p["completed"] = True
            p["current_stage"] = "completed"
            record.completed_at = record.completed_at or timezone.now()
    else:
        return JsonResponse({"success": False, "error": "Неизвестное действие"}, status=400)
    raw[LEGACY_KEY] = p
    record.passed = raw
    record.save(update_fields=["passed", "completed_at", "updated_at"])
    if action == "save_state":
        return JsonResponse({"success": True,
                             "current_stage": p["current_stage"],
                             "practice_state": p["practice_state"]})
    response = _payload(p)

    if action == "stage_complete":
        response["stage"] = stage

        if p.get("completed"):
            from grammar.bonus_context import (
                get_bonus_popup_payload,
            )

            bonus = get_bonus_popup_payload(
                request.user,
                source_key=(
                    f"a1:vocabulary:{number}"
                ),
            )

            if bonus:
                response["bonus"] = bonus

    return JsonResponse(response)
