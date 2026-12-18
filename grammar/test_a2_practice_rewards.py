from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from grammar.bonus import sync_a2_practice_bonuses
from grammar.bonus_context import get_bonus_popup_payload
from grammar.models import BonusLedger, BonusWallet
from vocabulary.models import VocabularyLevel, VocabularyGroup, UnifiedGroupPracticeSession
from vocabulary.views import get_unlocked_lesson_stage_count


@override_settings(GRADIVO_PAYWALL_ENABLED=False, STORAGES={
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
})
class A2PracticeRewardsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="a2-practice-user")
        cls.other = get_user_model().objects.create_user(username="a2-practice-other")
        cls.a1 = VocabularyLevel.objects.create(code="A1", name="A1")
        cls.a2 = VocabularyLevel.objects.create(code="A2", name="A2")
        cls.a1_group = VocabularyGroup.objects.create(level=cls.a1, name="A1 group", code="a1-reward", order=1)
        cls.groups = [VocabularyGroup.objects.create(level=cls.a2, name=f"A2 group {i}", code=f"a2-reward-{i}", order=i) for i in (4, 1, 2, 3)]

    def finish(self, group):
        return UnifiedGroupPracticeSession.objects.create(user=self.user, group=group,
            phase=UnifiedGroupPracticeSession.Phase.COMPLETED, is_completed=True, completed_at=timezone.now())

    def payload(self, group):
        return get_bonus_popup_payload(self.user, f"a2:practice:{group.pk}")

    def test_first_completion_rewards_once_and_opens_spelling(self):
        session = self.finish(self.groups[0])
        self.assertEqual(self.payload(session.group)["amount"], 100)
        self.assertEqual(self.payload(session.group)["unlock"]["title"], "Spelling")
        session.save()
        sync_a2_practice_bonuses(self.user)
        self.assertEqual(BonusLedger.objects.filter(wallet__user=self.user).count(), 1)
        self.assertEqual(BonusWallet.objects.get(user=self.user).balance, 100)
        self.assertEqual(get_unlocked_lesson_stage_count(self.user, self.a2), 2)
        self.assertEqual(get_unlocked_lesson_stage_count(self.user, self.a1), 1)
        self.assertFalse(BonusLedger.objects.filter(wallet__user=self.other).exists())

    def test_unlocks_by_completion_count_not_group_order(self):
        for i, group in enumerate(self.groups):
            self.finish(group)
            payload = self.payload(group)
            self.assertEqual(payload["amount"], 100)
            if i < 3:
                self.assertEqual(payload["unlock"]["title"], ("Spelling", "Context", "Listening")[i])
            else:
                self.assertIsNone(payload["unlock"])
        self.assertEqual(BonusWallet.objects.get(user=self.user).balance, 400)

    def test_incomplete_group_has_no_reward(self):
        UnifiedGroupPracticeSession.objects.create(user=self.user, group=self.groups[0])
        self.assertFalse(BonusLedger.objects.exists())

    def test_previous_completion_reconciles_only_once(self):
        UnifiedGroupPracticeSession.objects.bulk_create([UnifiedGroupPracticeSession(
            user=self.user, group=self.groups[0], is_completed=True, completed_at=timezone.now())])
        self.assertFalse(BonusLedger.objects.exists())
        sync_a2_practice_bonuses(self.user)
        sync_a2_practice_bonuses(self.user)
        self.assertEqual(self.payload(self.groups[0])["unlock"]["title"], "Spelling")
        self.assertEqual(BonusWallet.objects.get(user=self.user).balance, 100)

    def test_rewards_page_shows_separate_actual_level_counts(self):
        self.finish(self.groups[0])
        self.client.force_login(self.user)
        response = self.client.get(reverse("a1_app_rewards"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["reward_tracks"], [{"code": "A1", "count": 1}, {"code": "A2", "count": 2}])
        self.assertContains(response, 'data-reward-level="A2"')

    def test_rewards_page_follows_selected_vocabulary_course(self):
        from grammar.independent_courses import TRACKS
        from grammar.models import IndependentCoursePreference

        self.finish(self.groups[0])
        self.client.force_login(self.user)
        for track, code, count, hidden in (
            (TRACKS.VOCABULARY_A2, "A2", 2, "A1"),
            (TRACKS.VOCABULARY_A1, "A1", 1, "A2"),
        ):
            IndependentCoursePreference.objects.update_or_create(
                user=self.user, defaults={"track": track},
            )
            response = self.client.get(reverse("a1_app_rewards"))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.context["reward_tracks"], [{"code": code, "count": count}])
            self.assertContains(response, f'data-reward-level="{code}"')
            self.assertNotContains(response, f'data-reward-level="{hidden}"')

    def test_a1_practice_reward_unchanged(self):
        self.finish(self.a1_group)
        entry = BonusLedger.objects.get(wallet__user=self.user)
        self.assertEqual(entry.source_key, "a1:practice:1")
        self.assertEqual(entry.amount, 100)
        self.assertEqual(get_unlocked_lesson_stage_count(self.user, self.a2), 1)
