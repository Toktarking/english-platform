"""Unified A1 course: NEW vocabulary composition, EXISTING Grammar lessons only.

The Grammar part is a read-only itinerary. All original videos, sections,
questions, IDs, completion and payouts remain in their original tables.
Vocabulary uses the 899-word re-grouped plan and independent local A1 pilot.
"""

import json
from functools import lru_cache
from pathlib import Path

from django.contrib.auth.decorators import login_required
from django.conf import settings
from django.http import Http404
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse

from grammar.models import GrammarLesson, GrammarLessonProgress, A1VocabularyPracticeProgress
from vocabulary.models import UserWordProgress, VocabularyWord

DATA_FILE = Path(__file__).with_name("a1_curriculum.json")


@lru_cache(maxsize=1)
def curriculum():
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    modules, vocabulary, grammar = data["modules"], data["vocabulary"], data["grammar"]
    source_ids = [sid for row in vocabulary for sid in row["source_ids"]]
    original_orders = [row["original_order"] for row in grammar]
    if not (
        len(modules) == 9
        and len(vocabulary) == 100
        and len(grammar) == 25
        and len(source_ids) == len(set(source_ids)) == 899
        and sorted(row["number"] for row in vocabulary) == list(range(1, 101))
        and sorted(row["number"] for row in grammar) == list(range(1, 26))
        and len(set(original_orders)) == 25
        and all(1 <= row["original_order"] <= 60 for row in grammar)
        and all(0 <= row["after"] <= sum(v["module"] == row["module"] for v in vocabulary) for row in grammar)
    ):
        raise ValueError("Некорректная карта A1: проверь 899 слов и 25 оригинальных уроков Grammar")
    return data


def _progress(user, data):
    source_ids = [sid for row in data["vocabulary"] for sid in row["source_ids"]]
    source_to_word = dict(
        VocabularyWord.objects.filter(source_id__in=source_ids, is_active=True)
        .values_list("source_id", "id")
    )
    statuses = dict(
        UserWordProgress.objects.filter(user=user, word_id__in=source_to_word.values())
        .values_list("word_id", "status")
    )
    studied = {sid for sid, wid in source_to_word.items() if statuses.get(wid) in ("learning", "review", "mastered")}
    mastered = {sid for sid, wid in source_to_word.items() if statuses.get(wid) == "mastered"}
    required = [item["original_order"] for item in data["grammar"]]
    original_lessons = {
        lesson.order: lesson
        for lesson in GrammarLesson.objects.filter(
            level="A1", is_published=True, order__in=required
        )
    }
    completed_grammar_ids = set(
        GrammarLessonProgress.objects.filter(
            user=user,
            lesson_id__in=[lesson.id for lesson in original_lessons.values()],
            status=GrammarLessonProgress.Status.COMPLETED,
        ).values_list("lesson_id", flat=True)
    )
    # A1_CLASSIC_VOCAB_REUSE_20261123: only the ORIGINAL four-stage
    # practice marks a newly regrouped Vocabulary lesson as completed.
    # Old experimental Stage-2 completions are retained but not counted.
    completed_vocabulary_numbers = {
        number for number, passed in
        A1VocabularyPracticeProgress.objects.filter(
            user=user, completed_at__isnull=False
        ).values_list("lesson_number", "passed")
        if isinstance(passed, dict)
        and isinstance(passed.get("__classic__"), dict)
        and passed["__classic__"].get("completed") is True
    }
    return studied, mastered, original_lessons, completed_grammar_ids, completed_vocabulary_numbers


def _module_steps(vocab, grammar, studied, mastered, lessons, done_grammar, vocab_completed):
    ordered = []
    grammar_at = {}
    for item in grammar:
        grammar_at.setdefault(item["after"], []).append(item)

    for slot in range(len(vocab) + 1):
        for item in grammar_at.get(slot, []):
            original_number = item["original_order"]
            original = lessons.get(original_number)
            ordered.append({
                "kind": "grammar",
                # A1_GRAMMAR_DISPLAY_NUMBERS_20261123: only the course-facing sequence number changes.
                "number": item["number"],
                "original_order": original_number,
                # No fabricated title: use the ACTUAL title from the database.
                "title": original.title if original else "Урок Grammar не найден / не опубликован",
                "completed": bool(original and original.id in done_grammar),
                "url": reverse("a1_local_grammar_open", kwargs={"original_order": original_number}) if original else None,
                "note": "Исходные видео и задания сохранены" if original else "Урок временно недоступен",
            })
        if slot < len(vocab):
            item = vocab[slot]
            words = set(item["source_ids"])
            ordered.append({
                "kind": "vocabulary",
                "number": item["number"],
                "title": item["title"],
                "count": len(words),
                "studied": len(words & studied),
                "mastered": len(words & mastered),
                "completed": item["number"] in vocab_completed,
                "url": reverse("a1_vocab_study", kwargs={"number": item["number"]}),
                "note": f"{len(words)} слов · карточки и 4 старых этапа практики",
            })
    return ordered


@login_required
def a1_course(request):
    data = curriculum()
    studied, mastered, originals, done_grammar, vocab_completed = _progress(request.user, data)

    # Только тестовый аккаунт может открывать
    # любой Grammar Lesson прямо из карты курса.
    tester_mode = (
        request.user.username
        ==
        "toktar343"
    )
    grammar_by_mod, vocab_by_mod = {}, {}
    for item in data["grammar"]:
        grammar_by_mod.setdefault(item["module"], []).append(item)
    for item in data["vocabulary"]:
        vocab_by_mod.setdefault(item["module"], []).append(item)

    modules = []
    for mod in data["modules"]:
        mid = mod["id"]
        vocabulary = vocab_by_mod.get(mid, [])
        words = {sid for row in vocabulary for sid in row["source_ids"]}
        steps = _module_steps(vocabulary, grammar_by_mod.get(mid, []),
                              studied, mastered, originals, done_grammar, vocab_completed)
        done = sum(bool(step["completed"]) for step in steps)
        modules.append({
            **mod, "steps": steps, "total_steps": len(steps),
            "words_total": len(words), "words_studied": len(words & studied),
            "words_mastered": len(words & mastered),
            "progress_percent": round(100 * done / len(steps)) if steps else 0,
            "vocabulary_completed": sum(step["kind"] == "vocabulary" and step["completed"] for step in steps),
            "vocabulary_total": len(vocabulary),
            "grammar_total": sum(step["kind"] == "grammar" for step in steps),
            "steps_completed": done,
        })

    all_steps = [step for module in modules for step in module["steps"]]
    pending = next((step for step in all_steps if not step["completed"]), None)
    if pending and pending["url"]:
        recommended_url = pending["url"]
        recommended_label = f"Продолжить {pending['kind'].capitalize()} · {pending['title']}"
    elif pending:
        recommended_url = reverse("a1_course")
        recommended_label = "Следующий урок Grammar пока недоступен"
    else:
        recommended_url = reverse("a1_course")
        recommended_label = "Все уроки A1 завершены!"
    return render(request, "grammar/a1_course.html", {
        "tester_mode": tester_mode,
        "modules": modules,
        "word_studied": len(studied),
        "word_mastered": len(mastered),
        "grammar_count": len(done_grammar),
        "recommended_url": recommended_url,
        "recommended_label": recommended_label,
        "vocabulary_completed_count": len(vocab_completed),
        "total_steps": len(all_steps),
        "grammar_total": len(data["grammar"]),
        "curriculum_preview": True,
    })


@login_required
def a1_vocabulary_preview(request, number):
    data = curriculum()
    if not 1 <= number <= len(data["vocabulary"]):
        raise Http404("Урок не найден")
    item = data["vocabulary"][number - 1]
    by_id = {word.source_id: word for word in VocabularyWord.objects.filter(
        source_id__in=item["source_ids"], is_active=True
    )}
    words = [by_id[sid] for sid in item["source_ids"] if sid in by_id]
    return render(request, "grammar/a1_vocabulary_preview.html", {
        "item": item, "words": words,
        "missing_count": len(item["source_ids"]) - len(words),
        "lesson_order": number,
    })


# A1_LOCAL_GRAMMAR_NAV_FIX_20261123
@login_required
def a1_local_grammar_open(request, original_order):
    """Enter an EXISTING Grammar lesson from the new local learning itinerary.

    Original GrammarLesson IDs, content, videos, answers and progress are untouched.
    Only the old next-lesson redirect is bypassed for the selected slug and
    only while running the development SQLite server on localhost.
    """
    is_local_pilot = (
        settings.DEBUG
        and settings.DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3"
        and request.get_host().split(":", 1)[0] in ("localhost", "127.0.0.1")
    )
    if not is_local_pilot:
        raise Http404("Предпросмотр выбора Grammar доступен только локально")
    original_orders = {row["original_order"] for row in curriculum()["grammar"]}
    if original_order not in original_orders:
        raise Http404("Урок не включён в новый курс A1")
    lesson = get_object_or_404(
        GrammarLesson,
        level="A1", order=original_order, is_published=True,
    )
    request.session["a1_local_selected_grammar_slug"] = lesson.slug
    return redirect("grammar:lesson", slug=lesson.slug)
