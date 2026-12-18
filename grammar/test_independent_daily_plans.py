from datetime import timedelta
import re
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from grammar.a1_course_view import curriculum
from grammar.a1_streak import completed_plan_maps, current_streak
from grammar.independent_courses import TRACKS, is_independent_pilot, selected_track
from grammar.independent_daily import daily_state, credited_dates
from grammar.models import (
    A1DailyPlanSnapshot, A1VocabularyPracticeProgress, GrammarLessonProgress,
    IndependentDailyPlan, IndependentCoursePreference,
)
from grammar.test_independent_courses import IndependentCoursesTests as CourseFixtures
from vocabulary.models import (
    VocabularyLevel, VocabularyGroup, VocabularyLesson, VocabularyWord,
    LessonStudyProgress, LessonPracticeProgress,
    UnifiedGroupPracticeSession,
)
from gradivo_push.management.commands.send_reminders import remaining_steps


@override_settings(
    GRADIVO_INDEPENDENT_FOR_ALL=False,
    GRADIVO_INDEPENDENT_PILOT_USERS="pilot",
    GRADIVO_PAYWALL_ENABLED=False,
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    },
)
class DailyPlanTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="pilot")
        cls.other = get_user_model().objects.create_user(username="ordinary")
        cls.g1, _ = CourseFixtures.make_grammar(7, "First grammar")
        cls.g2, _ = CourseFixtures.make_grammar(10, "Second grammar")
        cls.g3, _ = CourseFixtures.make_grammar(1, "Third grammar")
        for code in ("A1", "A2"):
            level = VocabularyLevel.objects.create(code=code, name=code)
            group = VocabularyGroup.objects.create(level=level, name="Words", code="test-" + code)
            lesson = VocabularyLesson.objects.create(group=group, number=1, global_number=1, title=code + " words")
            ids = curriculum()["vocabulary"][0]["source_ids"] if code == "A1" else [200000]
            for sid in ids:
                VocabularyWord.objects.create(lesson=lesson, source_id=sid, word=f"word{sid}",
                                              translation_ru=f"слово{sid}", translation_kz=f"сөз{sid}")
            if code == "A2":
                cls.v2 = lesson
                cls.v2_next = VocabularyLesson.objects.create(group=group, number=2, global_number=2, title="Next A2")
                VocabularyWord.objects.create(lesson=cls.v2_next, source_id=200001, word="next",
                                              translation_ru="следующий", translation_kz="келесі")

    def setUp(self):
        self.client.force_login(self.user)
        self.today = timezone.localdate()

    def select(self, track):
        response = self.client.post(reverse("independent_course_select"), {"track": track})
        self.assertRedirects(response, reverse("a1_app_home"), fetch_redirect_response=False)
        return self.client.get(reverse("a1_app_home"))

    def finish(self, lesson):
        return GrammarLessonProgress.objects.create(user=self.user, lesson=lesson,
            status=GrammarLessonProgress.Status.COMPLETED, completed_at=timezone.now())

    @override_settings(DEBUG=True, GRADIVO_INDEPENDENT_PILOT_USERS="")
    def test_ordinary_local_user_defaults_to_grammar_and_can_switch(self):
        self.client.force_login(self.other)
        home = self.client.get(reverse("a1_app_home"))
        self.assertEqual(home.status_code, 200)
        self.assertTemplateUsed(home, "grammar/a1_portal_home.html")
        self.assertEqual(home.context["plan"].track, TRACKS.GRAMMAR)
        self.assertContains(home, "First grammar")
        self.assertNotContains(home, "Приветствия и вежливость")
        self.assertRedirects(self.client.get(reverse("a1_course")), reverse("independent_courses"))
        for track, expected in (
            (TRACKS.VOCABULARY_A1, "Приветствия и вежливость"),
            (TRACKS.VOCABULARY_A2, "A2 words"),
        ):
            home = self.select(track)
            self.assertEqual(home.context["plan"].track, track)
            self.assertContains(home, expected)
            self.assertNotContains(home, "First grammar")
        self.assertEqual(IndependentDailyPlan.objects.filter(user=self.other).count(), 3)
        self.assertFalse(A1DailyPlanSnapshot.objects.filter(user=self.other).exists())
        self.assertEqual(selected_track(self.other), TRACKS.VOCABULARY_A2)
        self.client.post(reverse("independent_course_select"), {"track": TRACKS.LEGACY})
        self.assertIsNone(selected_track(self.other))

    @override_settings(DEBUG=True, GRADIVO_INDEPENDENT_PILOT_USERS="")
    def test_local_gate_does_not_enable_postgres_or_inactive_accounts(self):
        self.assertTrue(is_independent_pilot(self.other))
        with patch("grammar.independent_courses.connection") as db:
            db.vendor = "postgresql"
            self.assertFalse(is_independent_pilot(self.other))
            self.assertIsNone(selected_track(self.other))
        self.other.is_active = False
        self.assertFalse(is_independent_pilot(self.other))

    def test_selection_and_home_no_mixed_plan(self):
        response = self.select(TRACKS.GRAMMAR)
        self.assertContains(response, "First grammar")
        self.assertNotContains(response, "Изучить слова")
        self.assertEqual(response.context["total"], 60)
        self.assertEqual(response.context["plan"].lesson_key, 7)
        self.assertEqual(IndependentCoursePreference.objects.get(user=self.user).track, TRACKS.GRAMMAR)
        self.assertRedirects(self.client.get(reverse("a1_course")), reverse("independent_courses"))
        response = self.select(TRACKS.VOCABULARY_A2)
        self.assertContains(response, "A2 words")
        self.assertNotContains(response, "First grammar")
        self.assertEqual(response.context["plan"].lesson_key, self.v2.pk)
        self.assertEqual(IndependentDailyPlan.objects.filter(user=self.user).count(), 2)
        self.assertEqual(self.select(TRACKS.GRAMMAR).context["plan"].lesson_key, 7)
        self.assertFalse(A1DailyPlanSnapshot.objects.filter(user=self.user).exists())

    def test_course_buttons_save_choice_and_existing_dashboard_filters_both_layouts(self):
        # These are the real POST buttons on the study plan, not GET previews.
        for track, expected_total, expected_kind, topic, unexpected in (
            (TRACKS.GRAMMAR, 60, "grammar", "First grammar", "Приветствия и вежливость"),
            (TRACKS.VOCABULARY_A1, 109, "vocabulary", "Приветствия и вежливость", "First grammar"),
            (TRACKS.VOCABULARY_A2, 3, "vocabulary", "A2 words", "First grammar"),
        ):
            response = self.client.post(reverse("independent_course_select"),
                                        {"track": track, "return_to": "plan"}, follow=True)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.context["selected_track"], track)
            self.assertContains(response, f'name="track" value="{track}" aria-current="page"')
            # Plan is already pinned, including when starting from the map.
            self.assertTrue(IndependentDailyPlan.objects.filter(user=self.user, track=track,
                                                               date=self.today).exists())
            home = self.client.get(reverse("a1_app_home"))
            self.assertTemplateUsed(home, "grammar/a1_portal_home.html")
            self.assertContains(home, "gd-current-title")
            self.assertContains(home, "gm4-current-title")
            self.assertContains(home, topic)
            self.assertNotContains(home, unexpected)
            self.assertEqual(home.context["learning_days_total"], expected_total)
            self.assertEqual(home.context["first_step"]["kind"], expected_kind)
            self.assertTrue(home.context["upcoming_steps"])
            self.assertTrue(all(item["track"] == track for item in home.context["upcoming_steps"]))
            allowed_kinds = (
                {"grammar"} if track == TRACKS.GRAMMAR
                else {"vocabulary", "practice"}
            )
            self.assertTrue(all(
                item["kind"] in allowed_kinds
                for item in home.context["upcoming_steps"]
            ))
            self.assertContains(home, "Ближайшие уроки")
            self.assertNotContains(home, "Один урок Grammar и все Vocabulary до следующей темы")
        self.assertFalse(A1DailyPlanSnapshot.objects.filter(user=self.user).exists())

    def test_plan_grammar_only_completed_lessons_can_be_reopened(self):
        self.select(TRACKS.GRAMMAR)
        self.finish(self.g1)
        GrammarLessonProgress.objects.create(user=self.user, lesson=self.g2,
            status=GrammarLessonProgress.Status.IN_PROGRESS)
        response = self.client.get(reverse("independent_courses"))
        self.assertContains(response, f'href="{reverse("independent_grammar_open", args=[7])}"')
        for order in (10, 1):
            self.assertNotContains(response, f'href="{reverse("independent_grammar_open", args=[order])}"')
        self.assertContains(response, "Повторить")
        self.assertContains(response, "С главной")
        self.assertContains(response, "Закрыто")
        self.assertEqual(len(re.findall(r"<main(?:\s|>)", response.content.decode())), 1)
        home = self.client.get(reverse("a1_app_home"))
        self.assertEqual(home.context["hero_step"]["url"], reverse("independent_grammar_open", args=[10]))

    def test_plan_vocabulary_a1_requires_full_completion_for_repeat_links(self):
        lesson = VocabularyLesson.objects.get(group__level__code="A1", number=1)
        for row in curriculum()["vocabulary"][1:3]:
            for sid in row["source_ids"]:
                VocabularyWord.objects.create(lesson=lesson, source_id=sid,
                    word=f"word{sid}", translation_ru=f"слово{sid}", translation_kz=f"сөз{sid}")
        self.select(TRACKS.VOCABULARY_A1)
        A1VocabularyPracticeProgress.objects.create(user=self.user, lesson_number=1,
            passed={"__classic_cards__": {"is_finished": True}, "__classic__": {"completed": True}},
            completed_at=timezone.now())
        A1VocabularyPracticeProgress.objects.create(user=self.user, lesson_number=2,
            passed={"__classic_cards__": {"is_finished": True}})
        plan = self.client.get(reverse("independent_courses"))
        for route in ("a1_vocab_study", "a1_vocab_practice"):
            self.assertContains(plan, f'href="{reverse(route, args=[1])}"')
            for key in (2, 3):
                self.assertNotContains(plan, f'href="{reverse(route, args=[key])}"')
        self.assertContains(plan, "Карточки пройдены")
        home = self.client.get(reverse("a1_app_home"))
        self.assertEqual(home.context["hero_step"]["url"], reverse("a1_vocab_practice", args=[2]))

    def test_plan_vocabulary_a2_requires_full_completion_for_repeat_links(self):
        self.select(TRACKS.VOCABULARY_A2)
        LessonStudyProgress.objects.create(user=self.user, lesson=self.v2, is_finished=True)
        LessonPracticeProgress.objects.create(user=self.user, lesson=self.v2,
            stage1_completed=True, stage2_completed=True, stage3_completed=True, stage4_completed=True,
            completed_at=timezone.now())
        LessonStudyProgress.objects.create(user=self.user, lesson=self.v2_next, is_finished=True)
        response = self.client.get(reverse("independent_courses"))
        for route in ("vocabulary:lesson_detail", "vocabulary:lesson_practice"):
            self.assertContains(response, f'href="{reverse(route, args=["A2", self.v2.pk])}"')
            self.assertNotContains(response, f'href="{reverse(route, args=["A2", self.v2_next.pk])}"')
        self.assertNotContains(response, f'href="{reverse("vocabulary:unified_group_practice", args=["A2", self.v2.group_id])}"')
        home = self.client.get(reverse("a1_app_home"))
        self.assertEqual(home.context["hero_step"]["url"],
            reverse("vocabulary:lesson_practice", args=["A2", self.v2_next.pk]))

    def test_vocabulary_progress_shows_cards_and_practice_separately(self):
        home = self.select(TRACKS.VOCABULARY_A1)
        self.assertEqual(home.context["day_total"], 2)
        self.assertEqual(home.context["day_percent"], 0)
        progress = A1VocabularyPracticeProgress.objects.create(user=self.user, lesson_number=1,
            passed={"__classic_cards__": {"is_finished": True}})
        home = self.client.get(reverse("a1_app_home"))
        self.assertEqual(home.context["day_percent"], 50)
        self.assertEqual(home.context["first_step"]["url"], reverse("a1_vocab_practice", args=[1]))
        progress.passed["__classic__"] = {"completed": True}
        progress.completed_at = timezone.now()
        progress.save()
        home = self.client.get(reverse("a1_app_home"))
        self.assertEqual(home.context["day_percent"], 100)
        self.assertContains(home, "План выполнен")
        self.assertEqual(home.context["first_step"]["number"], 1)

    def test_grammar_dashboard_nearby_window_does_not_shift_daily_target(self):
        response = self.select(TRACKS.GRAMMAR)
        self.assertEqual(response.context["day_total"], 1)
        self.assertEqual(response.context["first_step"]["number"], 1)
        self.assertEqual(len(response.context["upcoming_steps"]), 5)
        self.finish(self.g1)
        response = self.client.get(reverse("a1_app_home"))
        self.assertEqual(response.context["day_percent"], 100)
        self.assertEqual(response.context["first_step"]["number"], 1)
        self.assertContains(response, "План выполнен")
        self.assertFalse(A1DailyPlanSnapshot.objects.filter(user=self.user).exists())

    def test_hero_switches_title_and_artwork_but_not_daily_assignment(self):
        self.g1.title = "Pronouns — personal and object"
        self.g1.save(update_fields=["title"])
        self.g2.title = "TO BE — AM, IS, ARE"
        self.g2.save(update_fields=["title"])
        response = self.select(TRACKS.GRAMMAR)
        self.assertEqual(response.context["hero_step"]["key"], 7)
        self.finish(self.g1)
        response = self.client.get(reverse("a1_app_home"))
        html = response.content.decode()
        for css in ("gd", "gm4"):
            title = re.search(r'<h2 class="' + css + r'-current-title">(.*?)</h2>',
                              html, flags=re.S).group(1)
            self.assertIn("TO BE — AM, IS, ARE", title)
            self.assertNotIn("Pronouns", title)
            visual = re.search(r'<span class="' + css + r'-picture-main">(.*?)</span>',
                               html, flags=re.S).group(1).strip()
            self.assertEqual(visual, "AM")
        self.assertEqual(response.context["hero_step"]["key"], 10)
        self.assertEqual(response.context["first_step"]["key"], 7)
        self.assertEqual(response.context["plan"].lesson_key, 7)
        self.assertEqual(response.context["learning_day"], 1)
        self.assertEqual(response.context["day_percent"], 100)
        self.assertContains(response, "Пройти следующий урок", count=2)
        self.assertContains(response, "Pronouns — personal and object")
        self.finish(self.g2)
        response = self.client.get(reverse("a1_app_home"))
        self.assertEqual(response.context["hero_step"]["key"], 1)
        self.assertEqual(response.context["day_percent"], 100)

    def test_next_grammar_button_advances_without_replacing_today_plan(self):
        self.select(TRACKS.GRAMMAR)
        self.finish(self.g1)
        response = self.client.get(reverse("a1_app_home"))
        plan_id = response.context["plan"].pk
        self.assertEqual(response.context["next_step"]["key"], 10)
        self.assertEqual(response.context["next_step"]["url"], reverse("independent_grammar_open", args=[10]))
        self.assertContains(response, "Пройти следующий урок", count=2)
        self.assertNotContains(response, "Другие уроки курса")
        self.assertContains(response, "Следующий урок")
        self.finish(self.g2)
        response = self.client.get(reverse("a1_app_home"))
        self.assertEqual(response.context["next_step"]["key"], 1)
        self.assertEqual(response.context["day_percent"], 100)
        self.assertEqual(response.context["plan"].pk, plan_id)
        self.assertEqual(response.context["plan"].lesson_key, 7)
        self.assertEqual(IndependentDailyPlan.objects.filter(user=self.user, date=self.today).count(), 1)
        self.assertEqual(credited_dates(self.user, self.today), {self.today})

    def test_next_vocabulary_a1_button_opens_correct_cards_or_practice(self):
        first_legacy_lesson = VocabularyLesson.objects.get(group__level__code="A1", number=1)
        for sid in curriculum()["vocabulary"][1]["source_ids"]:
            VocabularyWord.objects.create(lesson=first_legacy_lesson, source_id=sid,
                word=f"word{sid}", translation_ru=f"слово{sid}", translation_kz=f"сөз{sid}")
        self.select(TRACKS.VOCABULARY_A1)
        A1VocabularyPracticeProgress.objects.create(user=self.user, lesson_number=1,
            passed={"__classic_cards__": {"is_finished": True}, "__classic__": {"completed": True}},
            completed_at=timezone.now())
        response = self.client.get(reverse("a1_app_home"))
        self.assertEqual(response.context["next_step"]["url"], reverse("a1_vocab_study", args=[2]))
        self.assertEqual(response.context["hero_step"]["key"], 2)
        self.assertContains(response, "Пройти следующий урок", count=2)
        A1VocabularyPracticeProgress.objects.create(user=self.user, lesson_number=2,
            passed={"__classic_cards__": {"is_finished": True}})
        response = self.client.get(reverse("a1_app_home"))
        self.assertEqual(response.context["next_step"]["url"], reverse("a1_vocab_practice", args=[2]))
        self.assertEqual(response.context["day_percent"], 100)
        self.assertEqual(response.context["plan"].lesson_key, 1)

    def test_next_vocabulary_a2_button_stops_when_course_completed(self):
        self.select(TRACKS.VOCABULARY_A2)
        for lesson in (self.v2, self.v2_next):
            LessonStudyProgress.objects.create(user=self.user, lesson=lesson, is_finished=True)
            LessonPracticeProgress.objects.create(user=self.user, lesson=lesson,
                completed_at=timezone.now(), stage1_completed=True, stage2_completed=True,
                stage3_completed=True, stage4_completed=True)
            response = self.client.get(reverse("a1_app_home"))
            if lesson == self.v2:
                self.assertEqual(response.context["next_step"]["url"],
                                 reverse("vocabulary:lesson_detail", args=["A2", self.v2_next.pk]))
                self.assertEqual(response.context["hero_step"]["key"], self.v2_next.pk)
                self.assertContains(response, "Пройти следующий урок", count=2)
        self.assertEqual(response.context["next_step"]["kind"], "practice")
        self.assertEqual(
            response.context["next_step"]["url"],
            reverse("vocabulary:unified_group_practice",
                    args=["A2", self.v2.group_id]),
        )
        self.assertEqual(response.context["day_percent"], 100)
        UnifiedGroupPracticeSession.objects.create(
            user=self.user, group=self.v2.group,
            phase="completed", is_completed=True,
            completed_at=timezone.now(),
        )
        response = self.client.get(reverse("a1_app_home"))
        self.assertIsNone(response.context["next_step"])
        self.assertContains(response, "Все уроки курса пройдены!")
        self.assertNotContains(response, "Пройти следующий урок")
        self.assertEqual(response.context["day_percent"], 100)
        self.assertEqual(IndependentDailyPlan.objects.filter(user=self.user, date=self.today).count(), 1)

    def test_next_grammar_unavailable_not_skipped(self):
        self.select(TRACKS.GRAMMAR)
        self.finish(self.g1)
        self.g2.is_published = False
        self.g2.save()
        response = self.client.get(reverse("a1_app_home"))
        self.assertEqual(response.context["next_step"]["key"], 10)
        self.assertFalse(response.context["next_step"]["url"])
        self.assertContains(response, "Следующий урок ещё готовится.")
        self.assertNotContains(response, "Пройти следующий урок")
        self.assertEqual(response.context["day_percent"], 100)

    def test_first_unavailable_not_skipped(self):
        self.g1.is_published = False
        self.g1.save()
        response = self.select(TRACKS.GRAMMAR)
        self.assertEqual(response.context["row"]["key"], 7)
        self.assertIsNone(response.context["plan"])
        self.assertContains(response, "ещё готовится")

    def test_next_day_not_same_day_after_completion(self):
        self.select(TRACKS.GRAMMAR)
        self.finish(self.g1)
        response = self.client.get(reverse("a1_app_home"))
        self.assertTrue(response.context["plan_done"])
        self.assertEqual(response.context["streak"], 1)
        tomorrow = self.today + timedelta(days=1)
        _, next_plan, _ = daily_state(self.user, TRACKS.GRAMMAR, tomorrow, create=True)
        self.assertEqual(next_plan.lesson_key, 10)
        _, missed, _ = daily_state(self.user, TRACKS.GRAMMAR, tomorrow + timedelta(days=1), create=True)
        self.assertEqual(missed.lesson_key, 10)

    def test_common_streak_and_reminder_suppression(self):
        self.select(TRACKS.GRAMMAR)
        self.finish(self.g2)  # an extra lesson must not count for today
        self.assertFalse(credited_dates(self.user, self.today))
        self.assertEqual(len(remaining_steps(self.user, self.today)), 1)
        self.finish(self.g1)
        self.select(TRACKS.VOCABULARY_A2)
        self.assertEqual(remaining_steps(self.user, self.today), [])
        LessonStudyProgress.objects.create(user=self.user, lesson=self.v2, is_finished=True)
        LessonPracticeProgress.objects.create(user=self.user, lesson=self.v2, completed_at=timezone.now(),
            stage1_completed=True, stage2_completed=True, stage3_completed=True, stage4_completed=True)
        self.assertEqual(IndependentDailyPlan.objects.filter(user=self.user, completed_at__isnull=False).count(), 2)
        maps, _ = completed_plan_maps([self.user.pk], self.today)
        self.assertEqual(maps[self.user.pk], {self.today})
        self.assertEqual(current_streak(maps[self.user.pk], self.today), 1)
        self.assertContains(self.client.get(reverse("a1_app_profile")), "дней подряд с выполненным планом")
        self.assertFalse(A1DailyPlanSnapshot.objects.filter(user=self.user).exists())

    def test_a1_cards_and_practice_separate(self):
        response = self.select(TRACKS.VOCABULARY_A1)
        self.assertEqual(response.context["total"], 100)
        self.assertEqual(response.context["plan"].lesson_key, 1)
        self.assertContains(response, "Приветствия и вежливость")
        progress = A1VocabularyPracticeProgress.objects.create(user=self.user, lesson_number=1,
            passed={"__classic_cards__": {"is_finished": True}})
        self.assertFalse(credited_dates(self.user, self.today))
        progress.passed["__classic__"] = {"completed": True}
        progress.completed_at = timezone.now()
        progress.save()
        self.assertTrue(self.client.get(reverse("a1_app_home")).context["plan_done"])

    def test_a2_practice_without_cards_not_yet_complete(self):
        self.select(TRACKS.VOCABULARY_A2)
        LessonPracticeProgress.objects.create(user=self.user, lesson=self.v2, completed_at=timezone.now(),
            stage1_completed=True, stage2_completed=True, stage3_completed=True, stage4_completed=True)
        self.assertFalse(credited_dates(self.user, self.today))
        LessonStudyProgress.objects.create(user=self.user, lesson=self.v2, is_finished=True)
        self.assertTrue(self.client.get(reverse("a1_app_home")).context["plan_done"])

    def test_no_write_reminder_and_no_pilot_for_other(self):
        IndependentCoursePreference.objects.create(user=self.user, track=TRACKS.GRAMMAR)
        self.assertEqual(remaining_steps(self.user, self.today), ["grammar:7"])
        self.assertFalse(IndependentDailyPlan.objects.exists())
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(reverse("independent_course_select"), {"track": "grammar"}).status_code, 404)
        self.assertFalse(IndependentCoursePreference.objects.filter(user=self.other).exists())

    def test_switch_back_keeps_progress(self):
        self.select(TRACKS.GRAMMAR)
        self.finish(self.g1)
        self.client.post(reverse("independent_course_select"), {"track": TRACKS.LEGACY})
        self.assertEqual(IndependentCoursePreference.objects.get(user=self.user).track, TRACKS.LEGACY)
        self.assertTrue(IndependentDailyPlan.objects.get(user=self.user).completed_at)
        self.assertTrue(self.select(TRACKS.GRAMMAR).context["plan_done"])

    def test_after_midnight_carries_unfinished_target(self):
        yesterday = self.today - timedelta(days=1)
        IndependentCoursePreference.objects.create(user=self.user, track=TRACKS.GRAMMAR)
        _, plan, _ = daily_state(self.user, TRACKS.GRAMMAR, yesterday, create=True)
        self.finish(self.g1)
        plan.refresh_from_db()
        self.assertIsNone(plan.completed_at)
        self.assertEqual(credited_dates(self.user, self.today), {self.today})
        self.assertTrue(IndependentDailyPlan.objects.get(user=self.user, date=self.today).completed_at)
