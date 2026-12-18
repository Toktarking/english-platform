from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from grammar.a1_course_view import curriculum
from grammar.independent_courses import SESSION_GRAMMAR, _grammar_blocks
from grammar.models import GrammarExercise, GrammarLesson, GrammarLessonProgress, GrammarLessonSection
from vocabulary.models import (
    LessonPracticeProgress, LessonStudyProgress, UserWordProgress, VocabularyGroup,
    VocabularyLesson, VocabularyLevel, VocabularyWord,
    UnifiedGroupPracticeSession,
)


@override_settings(
    GRADIVO_INDEPENDENT_FOR_ALL=False,
    GRADIVO_INDEPENDENT_PILOT_USERS="pilot",
    GRADIVO_PAYWALL_ENABLED=False,
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    },
)
class IndependentCoursesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.pilot = User.objects.create_user(username="pilot")
        cls.other = User.objects.create_user(username="ordinary")
        cls.staff = User.objects.create_user(username="staff", is_staff=True)

        cls.grammar, cls.final = cls.make_grammar(24, "past-test")
        cls.base_grammar, _ = cls.make_grammar(57, "paid-test")
        GrammarLessonProgress.objects.create(
            user=cls.pilot, lesson=cls.base_grammar,
            status=GrammarLessonProgress.Status.COMPLETED,
        )
        cls.level = VocabularyLevel.objects.create(code="A2", name="Elementary")
        cls.group = VocabularyGroup.objects.create(level=cls.level, name="Travel", code="travel")
        cls.lesson = VocabularyLesson.objects.create(
            group=cls.group, number=1, global_number=1, title="Travel words",
        )
        cls.word = VocabularyWord.objects.create(
            lesson=cls.lesson, source_id=200001, word="aboard",
            translation_ru="на борту", translation_kz="бортта",
            example_en="We are aboard.", example_ru="Мы на борту.", example_kz="Біз борттамыз.",
        )
        UserWordProgress.objects.create(user=cls.pilot, word=cls.word, status="learning")
        LessonStudyProgress.objects.create(user=cls.pilot, lesson=cls.lesson, is_finished=True)
        cls.empty_lesson = VocabularyLesson.objects.create(group=cls.group, number=2, global_number=2)

    @classmethod
    def make_grammar(cls, order, slug):
        lesson = GrammarLesson.objects.create(
            level="A1", order=order, title=slug, slug=slug, is_published=True,
        )
        GrammarLessonSection.objects.create(lesson=lesson, order=1, title="Theory", body="An example.")
        final = GrammarExercise.objects.create(
            lesson=lesson, order=1, prompt="I ___ here.", options=["was", "were"],
            correct_answer="was", is_published=True, exercise_type="choice",
        )
        return lesson, final

    def test_grammar_sequence_keeps_original_a1_order_and_all_60(self):
        orders = [n for _, nums in _grammar_blocks() for n in nums]
        self.assertEqual(orders[:25], [row["original_order"] for row in curriculum()["grammar"]])
        self.assertEqual(len(orders), 60)
        self.assertEqual(set(orders), set(range(1, 61)))

    def test_opt_in_gate(self):
        url = reverse("independent_courses")
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(reverse("independent_grammar_open", args=[24])).status_code, 404)
        for user in (self.staff, self.pilot):
            self.client.force_login(user)
            self.assertEqual(self.client.get(url).status_code, 200)

    def test_grammar_map_counts_real_content_and_saved_completion(self):
        self.client.force_login(self.pilot)
        response = self.client.get(reverse("independent_courses"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total"], 60)
        self.assertEqual(response.context["ready"], 2)
        self.assertEqual(response.context["done"], 1)
        self.assertEqual(response.context["next_row"]["title"], "past-test")
        self.assertContains(response, "past-test")
        self.assertEqual(self.client.get(reverse("independent_grammar_open", args=[25])).status_code, 404)

    def test_vocabulary_catalog_is_independent_and_preserves_original_ids(self):
        self.client.force_login(self.pilot)
        response = self.client.get(reverse("independent_courses") + "?tab=vocabulary")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total"], 1)
        self.assertEqual(response.context["word_total"], 1)
        self.assertEqual(response.context["word_studied"], 1)
        self.assertTrue(response.context["next_row"]["cards_done"])
        self.assertEqual(response.context["next_row"]["practice_url"],
                         reverse("vocabulary:lesson_practice", args=["A2", self.lesson.pk]))
        LessonPracticeProgress.objects.create(
            user=self.pilot, lesson=self.lesson, stage1_completed=True, stage2_completed=True,
            stage3_completed=True, stage4_completed=True,
        )
        response = self.client.get(reverse("independent_courses") + "?tab=vocabulary")
        self.assertEqual(response.context["done"], 1)
        self.assertTrue(response.context["next_row"]["group_practice"])
        UnifiedGroupPracticeSession.objects.create(
            user=self.pilot, group=self.group,
            phase="completed", is_completed=True,
        )
        response = self.client.get(reverse("independent_courses") + "?tab=vocabulary")
        self.assertIsNone(response.context["next_row"])
        self.assertContains(response, reverse("vocabulary:unified_group_practice", args=["A2", self.group.pk]))
        self.assertEqual(VocabularyWord.objects.get(pk=self.word.pk).lesson_id, self.lesson.pk)

    def test_a2_existing_lesson_and_group_views_keep_return_links(self):
        self.client.force_login(self.pilot)
        target = reverse("independent_courses") + "?tab=vocabulary"
        for route, args in [
            ("vocabulary:lesson_detail", ["A2", self.lesson.pk]),
            ("vocabulary:lesson_practice", ["A2", self.lesson.pk]),
        ]:
            response = self.client.get(reverse(route, args=args))
            self.assertEqual(response.status_code, 200, route)
            self.assertTrue(response.context["independent_vocab"])
            self.assertContains(response, target)

        practice_url = reverse(
            "vocabulary:unified_group_practice",
            args=["A2", self.group.pk],
        )
        self.assertEqual(self.client.get(practice_url).status_code, 302)

        LessonPracticeProgress.objects.update_or_create(
            user=self.pilot, lesson=self.lesson,
            defaults={
                "stage1_completed": True,
                "stage2_completed": True,
                "stage3_completed": True,
                "stage4_completed": True,
            },
        )
        response = self.client.get(practice_url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["independent_vocab"])

    def test_grammar_open_and_completion_return_to_independent_map(self):
        self.client.force_login(self.pilot)
        lesson_url = reverse("grammar:lesson", args=[self.grammar.slug])
        response = self.client.get(reverse("independent_grammar_open", args=[24]))
        self.assertRedirects(response, lesson_url, fetch_redirect_response=False)
        self.assertEqual(self.client.session[SESSION_GRAMMAR], self.grammar.slug)
        response = self.client.get(lesson_url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["independent_grammar_selected"])
        self.assertEqual(response.context["independent_lesson_number"], 26)
        with patch("grammar.views.update_grammar_daily_progress") as legacy_sync:
            response = self.client.post(reverse("grammar:complete", args=[self.grammar.slug]),
                                        {f"answer_{self.final.pk}": "was"})
            legacy_sync.assert_not_called()
        self.assertRedirects(response, reverse("independent_courses") + "?tab=grammar",
                             fetch_redirect_response=False)
        self.assertEqual(
            GrammarLessonProgress.objects.get(user=self.pilot, lesson=self.grammar).status,
            GrammarLessonProgress.Status.COMPLETED,
        )
        self.assertEqual(
            GrammarLessonProgress.objects.get(user=self.pilot, lesson=self.base_grammar).status,
            GrammarLessonProgress.Status.COMPLETED,
        )

    @override_settings(GRADIVO_PAYWALL_ENABLED=True)
    def test_independent_route_does_not_unlock_paid_a1(self):
        self.client.force_login(self.pilot)
        response = self.client.get(reverse("independent_grammar_open", args=[57]))
        self.assertRedirects(response, reverse("a1_paywall"), fetch_redirect_response=False)
        self.assertNotEqual(self.client.session.get(SESSION_GRAMMAR), self.base_grammar.slug)
