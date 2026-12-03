"""Local-only pilot of the NEW Vocabulary A1 lesson order.

Does not change VocabularyWord.lesson, UserWordProgress, the legacy planner,
commitment, payouts, or Grammar completion. All learning progress is stored
separately in A1VocabularyPracticeProgress.
"""

import random
import re

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from grammar.models import A1VocabularyPracticeProgress
from grammar.a1_course_view import curriculum
from vocabulary.models import VocabularyWord


def _lesson(number):
    items = curriculum()["vocabulary"]
    if not 1 <= number <= len(items):
        raise Http404("Урок не найден")
    lesson = items[number - 1]
    if lesson["number"] != number:
        raise Http404("Неверный порядок уроков")
    return lesson


def _words(lesson):
    qs = VocabularyWord.objects.filter(
        source_id__in=lesson["source_ids"], is_active=True,
    ).select_related("lesson")
    by_id = {word.source_id: word for word in qs}
    missing = [sid for sid in lesson["source_ids"] if sid not in by_id]
    return [by_id[sid] for sid in lesson["source_ids"] if sid in by_id], missing


def _followup(word):
    # Content-specific follow-up, never an arbitrary change between requests.
    mode = ["spelling", "context", "listening"][word.source_id % 3]
    if mode == "listening" and not bool(word.audio_file):
        return "spelling"
    if mode == "context" and not (word.context_sentence or word.example_en):
        return "spelling"
    return mode


def _normalize(answer):
    return " ".join((answer or "").strip().lower().split())


def _next_task(words, passed):
    for word in words:
        modes = passed.get(str(word.source_id), [])
        if "translation" not in modes:
            return word, "translation"
        if "followup" not in modes:
            return word, _followup(word)
    return None, None


def _choices(word, words, mode):
    distractors = []
    if mode == "context" and isinstance(word.context_wrong_options, list):
        distractors = [str(x) for x in word.context_wrong_options]
    pool = distractors + [w.word for w in words if w.source_id != word.source_id]
    picks = [word.word]
    for option in pool:
        if _normalize(option) not in {_normalize(p) for p in picks}:
            picks.append(option)
        if len(picks) == 4:
            break
    random.Random(word.source_id + (10000 if mode == "context" else 0)).shuffle(picks)
    return picks


def _context(word):
    line = (word.context_sentence or "").strip()
    if "___" in line:
        return line
    line = (word.example_en or "").strip()
    return re.sub(r"\b" + re.escape(word.word) + r"\b", "___", line, count=1, flags=re.I)


def _question(word, mode, words):
    """Return display material; correct answer is verified server-side."""
    if mode == "translation":
        return {"prompt": "Выбери английское слово", "cue": word.translation_ru,
                "options": _choices(word, words, mode), "input_kind": "choice"}
    if mode == "context":
        return {"prompt": "Вставь подходящее слово", "cue": _context(word),
                "options": _choices(word, words, mode), "input_kind": "choice"}
    if mode == "listening":
        return {"prompt": "Прослушай и напиши слово", "cue": "",
                "audio_url": word.audio_file.url if word.audio_file else "",
                "options": [], "input_kind": "text"}
    return {"prompt": "Напиши слово по переводу", "cue": word.translation_ru,
            "options": [], "input_kind": "text"}


@login_required
@require_http_methods(["GET", "POST"])
def a1_vocabulary_study(request, number):
    lesson = _lesson(number)
    words, missing = _words(lesson)
    if missing:
        # Never silently mark lessons complete when imported words are missing.
        if request.method == "POST":
            return JsonResponse({"error": "Не все слова импортированы", "missing": len(missing)}, status=409)
        return render(request, "grammar/a1_vocabulary_study.html", {
            "lesson": lesson, "missing_count": len(missing), "current_question": None,
        })

    progress = A1VocabularyPracticeProgress.objects.filter(
        user=request.user, lesson_number=number,
    ).first()
    passed = progress.passed if progress and isinstance(progress.passed, dict) else {}
    current_word, mode = _next_task(words, passed)

    if request.method == "POST":
        if not current_word:
            return JsonResponse({"correct": True, "completed": True,
                                 "next_url": reverse("a1_course")})
        submitted_sid = request.POST.get("source_id", "")
        submitted_mode = request.POST.get("mode", "")
        if submitted_sid != str(current_word.source_id) or submitted_mode != mode:
            return JsonResponse({"error": "Задание изменилось. Обнови страницу."}, status=409)
        response = request.POST.get("answer", "")
        if _normalize(response) != _normalize(current_word.word):
            return JsonResponse({"correct": False, "message": "Пока неверно. Попробуй ещё раз."})
        with transaction.atomic():
            record, _ = A1VocabularyPracticeProgress.objects.select_for_update().get_or_create(
                user=request.user, lesson_number=number,
                defaults={"passed": {}},
            )
            active = record.passed if isinstance(record.passed, dict) else {}
            # Idempotent acknowledgements are safe; no legacy records changed.
            done = set(active.get(str(current_word.source_id), []))
            done.add("translation" if mode == "translation" else "followup")
            active[str(current_word.source_id)] = sorted(done)
            record.passed = active
            from django.utils import timezone
            if all("followup" in active.get(str(word.source_id), []) for word in words):
                record.completed_at = record.completed_at or timezone.now()
            record.save(update_fields=["passed", "completed_at", "updated_at"])
        next_word, _ = _next_task(words, active)
        return JsonResponse({"correct": True, "completed": next_word is None,
                             "next_url": reverse("a1_course")})

    finished = len([word for word in words if "followup" in passed.get(str(word.source_id), [])])
    question = _question(current_word, mode, words) if current_word else None
    if question:
        question.update({"source_id": current_word.source_id, "mode": mode})

    return render(request, "grammar/a1_vocabulary_study.html", {
        "lesson": lesson, "question": question,
        "finished": finished, "total": len(words),
        "progress_percent": round(100 * finished / len(words)) if words else 0,
        "is_completed": current_word is None,
        "missing_count": 0,
    })
