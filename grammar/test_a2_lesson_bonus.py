from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from grammar.bonus_context import get_bonus_popup_payload
from grammar.models import BonusLedger, BonusWallet
from vocabulary.models import (
    VocabularyLevel, VocabularyGroup, VocabularyLesson, VocabularyWord,
    LessonStudyProgress, LessonPracticeProgress,
)


class A2LessonBonusTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="a2-bonus-user")
        cls.other = get_user_model().objects.create_user(username="a2-bonus-other")
        for code, sid in (("A2", 200001), ("A1", 100001)):
            level = VocabularyLevel.objects.create(code=code, name=code)
            group = VocabularyGroup.objects.create(level=level, name=code, code="bonus-" + code)
            lesson = VocabularyLesson.objects.create(group=group, number=1, global_number=1)
            VocabularyWord.objects.create(lesson=lesson, source_id=sid, word="test",
                translation_ru="тест", translation_kz="сынақ")
            if code == "A2":
                cls.lesson = lesson
            else:
                cls.a1 = lesson

    def finish_cards(self, lesson=None):
        return LessonStudyProgress.objects.create(user=self.user, lesson=lesson or self.lesson,
            is_finished=True, finished_at=timezone.now())

    def finish_practice(self, lesson=None):
        return LessonPracticeProgress.objects.create(user=self.user, lesson=lesson or self.lesson,
            current_stage=LessonPracticeProgress.Stage.COMPLETED,
            stage1_completed=True, stage2_completed=True, stage3_completed=True,
            stage4_completed=True, completed_at=timezone.now())

    def assert_reward(self):
        key = f"a2:vocabulary:{self.lesson.pk}"
        entry = BonusLedger.objects.get(wallet__user=self.user, source_key=key)
        self.assertEqual(entry.amount, 20)
        self.assertEqual(BonusWallet.objects.get(user=self.user).balance, 20)
        payload = get_bonus_popup_payload(self.user, key)
        self.assertEqual(payload["title"], "Урок пройден!")
        self.assertEqual(payload["amount"], 20)
        self.assertEqual(payload["balance_after"], 20)
        self.assertFalse(BonusLedger.objects.filter(wallet__user=self.other).exists())
        return entry

    def test_cards_then_practice_awards_once(self):
        cards = self.finish_cards()
        self.assertFalse(BonusLedger.objects.exists())
        practice = self.finish_practice()
        entry = self.assert_reward()
        entry.is_seen = True
        entry.save(update_fields=["is_seen"])
        cards.save()
        practice.save()
        self.assertEqual(BonusLedger.objects.count(), 1)
        self.assertEqual(BonusWallet.objects.get(user=self.user).balance, 20)
        self.assertIsNone(get_bonus_popup_payload(self.user))

    def test_practice_then_cards_awards_once(self):
        self.finish_practice()
        self.assertFalse(BonusLedger.objects.exists())
        self.finish_cards()
        self.assert_reward()

    def test_incomplete_practice_has_no_bonus(self):
        self.finish_cards()
        LessonPracticeProgress.objects.create(user=self.user, lesson=self.lesson,
            stage1_completed=True, stage2_completed=True, stage3_completed=True)
        self.assertFalse(BonusLedger.objects.exists())

    def test_old_completed_lesson_is_not_retroactively_rewarded_on_save(self):
        cards = self.finish_cards()
        LessonPracticeProgress.objects.bulk_create([LessonPracticeProgress(
            user=self.user, lesson=self.lesson, current_stage=LessonPracticeProgress.Stage.COMPLETED,
            stage1_completed=True, stage2_completed=True, stage3_completed=True,
            stage4_completed=True, completed_at=timezone.now())])
        cards.save()
        LessonPracticeProgress.objects.get(user=self.user, lesson=self.lesson).save()
        self.assertFalse(BonusLedger.objects.exists())

    def test_a1_legacy_progress_does_not_get_a2_bonus(self):
        self.finish_cards(self.a1)
        self.finish_practice(self.a1)
        self.assertFalse(BonusLedger.objects.exists())
