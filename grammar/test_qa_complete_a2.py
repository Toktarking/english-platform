from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from grammar.models import IndependentDailyPlan
from grammar.independent_courses import TRACKS
from vocabulary.models import (
    VocabularyLevel, VocabularyGroup, VocabularyLesson, VocabularyWord,
    LessonStudyProgress, LessonPracticeProgress,
)


@override_settings(GRADIVO_PAYWALL_ENABLED=False)
class QAVocabularyA2Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.qa = User.objects.create_user(username="toktar343")
        cls.other = User.objects.create_user(username="ordinary")
        for code, sid in (("A2", 200001), ("A1", 100001)):
            level = VocabularyLevel.objects.create(code=code, name=code)
            group = VocabularyGroup.objects.create(level=level, name=code, code="qa-" + code)
            lesson = VocabularyLesson.objects.create(group=group, number=1, global_number=1)
            VocabularyWord.objects.create(lesson=lesson, source_id=sid, word="test",
                translation_ru="тест", translation_kz="сынақ")
            if code == "A2":
                cls.lesson = lesson
            else:
                cls.a1 = lesson

    def test_qa_completes_only_own_a2_and_credits_today(self):
        self.client.force_login(self.qa)
        plan = IndependentDailyPlan.objects.create(
            user=self.qa, track=TRACKS.VOCABULARY_A2, date=timezone.localdate(),
            lesson_key=self.lesson.pk, sequence_number=1, title="QA A2",
        )
        url = reverse("qa_complete_vocabulary_a2", args=[self.lesson.pk])
        for _ in range(2):
            self.assertRedirects(self.client.post(url), reverse("a1_app_home"),
                fetch_redirect_response=False)
        self.assertTrue(LessonStudyProgress.objects.get(user=self.qa, lesson=self.lesson).is_finished)
        practice = LessonPracticeProgress.objects.get(user=self.qa, lesson=self.lesson)
        self.assertEqual(practice.current_stage, LessonPracticeProgress.Stage.COMPLETED)
        self.assertTrue(all(getattr(practice, f"stage{i}_completed") for i in range(1, 5)))
        self.assertIsNotNone(practice.completed_at)
        plan.refresh_from_db()
        self.assertIsNotNone(plan.completed_at)
        self.assertFalse(LessonStudyProgress.objects.filter(user=self.other).exists())
        self.assertFalse(LessonPracticeProgress.objects.filter(user=self.other).exists())

    def test_regular_users_cannot_use_shortcut(self):
        self.client.force_login(self.other)
        url = reverse("qa_complete_vocabulary_a2", args=[self.lesson.pk])
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertFalse(LessonStudyProgress.objects.exists())
        self.assertFalse(LessonPracticeProgress.objects.exists())

    def test_get_and_other_level_cannot_complete(self):
        self.client.force_login(self.qa)
        self.assertEqual(self.client.get(reverse("qa_complete_vocabulary_a2", args=[self.lesson.pk])).status_code, 405)
        self.assertEqual(self.client.post(reverse("qa_complete_vocabulary_a2", args=[self.a1.pk])).status_code, 404)
        self.assertFalse(LessonStudyProgress.objects.exists())
        self.assertFalse(LessonPracticeProgress.objects.exists())
