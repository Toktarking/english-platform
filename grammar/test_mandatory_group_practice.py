from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta

from grammar.independent_courses import (
    TRACKS, track_data, track_rows, group_practice_key,
    group_practice_blocked, lesson_blocked_by_group_practice,
)
from grammar.independent_daily import daily_state, daily_step_counts
from grammar.models import IndependentCoursePreference, IndependentDailyPlan, A1VocabularyPracticeProgress
from vocabulary.models import (
    VocabularyLevel, VocabularyGroup, VocabularyLesson, VocabularyWord,
    LessonStudyProgress, LessonPracticeProgress, UnifiedGroupPracticeSession,
)
from grammar.a1_course_view import curriculum


@override_settings(GRADIVO_INDEPENDENT_FOR_ALL=True, GRADIVO_PAYWALL_ENABLED=False,
    STORAGES={"default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
              "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
class MandatoryGroupPracticeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="mandatory-test")
        cls.a2 = VocabularyLevel.objects.create(code="A2", name="A2")
        cls.g1 = VocabularyGroup.objects.create(level=cls.a2, order=1, name="First", code="first")
        cls.g2 = VocabularyGroup.objects.create(level=cls.a2, order=2, name="Second", code="second")
        cls.l1 = VocabularyLesson.objects.create(group=cls.g1, number=1, global_number=1)
        cls.l2 = VocabularyLesson.objects.create(group=cls.g2, number=1, global_number=2)
        for sid, lesson in enumerate((cls.l1, cls.l2), 200010):
            VocabularyWord.objects.create(lesson=lesson, source_id=sid, word="test",
                                          translation_ru="тест", translation_kz="сынақ")
        cls.a1 = VocabularyLevel.objects.create(code="A1", name="A1")
        cls.carrier = VocabularyGroup.objects.create(level=cls.a1, order=1, name="Module 1", code="carrier")
        source = VocabularyLesson.objects.create(group=cls.carrier, number=1, global_number=1)
        for row in curriculum()["vocabulary"]:
            if row["module"] == 1:
                for sid in row["source_ids"]:
                    VocabularyWord.objects.get_or_create(source_id=sid, defaults={"lesson": source,
                        "word": f"word{sid}", "translation_ru": "слово", "translation_kz": "сөз"})

    def setUp(self):
        self.track = TRACKS.VOCABULARY_A2
        self.today = timezone.localdate()
        self.client.force_login(self.user)
        IndependentCoursePreference.objects.create(user=self.user, track=self.track)

    def finish_lesson(self, lesson):
        LessonStudyProgress.objects.create(user=self.user, lesson=lesson, is_finished=True,
                                          finished_at=timezone.now())
        LessonPracticeProgress.objects.create(user=self.user, lesson=lesson, current_stage="completed",
            stage1_completed=True, stage2_completed=True, stage3_completed=True,
            stage4_completed=True, completed_at=timezone.now())

    def finish_group(self, group):
        return UnifiedGroupPracticeSession.objects.create(user=self.user, group=group,
            phase="completed", is_completed=True, completed_at=timezone.now())

    def test_group_practice_is_next_after_last_lesson_and_preserves_today(self):
        _, plan, _ = daily_state(self.user, self.track, create=True)
        self.assertTrue(lesson_blocked_by_group_practice(self.user, self.track, self.l2.pk))
        self.assertTrue(group_practice_blocked(self.user, self.track, self.g1.pk))
        self.finish_lesson(self.l1)
        response = self.client.get(reverse("a1_app_home"))
        self.assertEqual(response.context["hero_step"]["key"], group_practice_key(self.g1.pk))
        self.assertEqual(response.context["hero_step"]["kind"], "practice")
        self.assertContains(response, "Пройти Practice")
        self.assertEqual(response.context["day_percent"], 100)
        self.assertEqual(response.context["plan"].pk, plan.pk)
        self.assertFalse(group_practice_blocked(self.user, self.track, self.g1.pk))
        self.assertEqual(self.client.get(reverse("vocabulary:lesson_detail", args=["A2", self.l2.pk])).status_code, 302)
        self.finish_group(self.g1)
        self.assertFalse(lesson_blocked_by_group_practice(self.user, self.track, self.l2.pk))
        response = self.client.get(reverse("a1_app_home"))
        self.assertEqual(response.context["hero_step"]["key"], self.l2.pk)
        self.assertEqual(response.context["day_percent"], 100)

    def test_practice_is_one_step_for_new_daily_plan(self):
        self.finish_lesson(self.l1)
        _, plan, row = daily_state(self.user, self.track, create=True)
        self.assertEqual(plan.lesson_key, group_practice_key(self.g1.pk))
        self.assertEqual(daily_step_counts(self.track, plan, row), (0, 1))
        self.finish_group(self.g1)
        plan.refresh_from_db()
        self.assertIsNotNone(plan.completed_at)
        self.assertEqual(daily_step_counts(self.track, plan, row), (1, 1))

    def test_final_group_is_required_for_course_completion(self):
        self.finish_lesson(self.l1)
        self.finish_group(self.g1)
        self.finish_lesson(self.l2)
        data = track_data(self.user, self.track)
        self.assertEqual(data["next_row"]["key"], group_practice_key(self.g2.pk))
        self.assertEqual(data["task_done"], 3)
        self.finish_group(self.g2)
        data = track_data(self.user, self.track)
        self.assertIsNone(data["next_row"])
        self.assertEqual(data["task_done"], data["task_total"])

    def test_old_unfinished_plan_is_corrected_not_completed_plan(self):
        self.finish_lesson(self.l1)
        plan = IndependentDailyPlan.objects.create(user=self.user, track=self.track, date=self.today,
            lesson_key=self.l2.pk, sequence_number=2, title="Old next lesson")
        _, changed, row = daily_state(self.user, self.track, create=True)
        self.assertEqual(changed.pk, plan.pk)
        self.assertEqual(changed.lesson_key, group_practice_key(self.g1.pk))
        self.assertTrue(row["group_practice"])

    def test_a1_module_practice_is_mandatory_and_credited(self):
        track = TRACKS.VOCABULARY_A1
        for row in curriculum()["vocabulary"]:
            if row["module"] == 1:
                A1VocabularyPracticeProgress.objects.create(user=self.user, lesson_number=row["number"],
                    passed={"__classic_cards__": {"is_finished": True}, "__classic__": {"completed": True}},
                    completed_at=timezone.now())
        _, plan, row = daily_state(self.user, track, create=True)
        self.assertEqual(plan.lesson_key, group_practice_key(1))
        self.assertTrue(lesson_blocked_by_group_practice(self.user, track, 13))
        self.finish_group(self.carrier)
        plan.refresh_from_db()
        self.assertIsNotNone(plan.completed_at)
        self.assertFalse(lesson_blocked_by_group_practice(self.user, track, 13))
