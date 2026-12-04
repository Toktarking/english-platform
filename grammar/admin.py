from django.contrib import admin

from .models import (
    GrammarExercise,
    GrammarLesson,
    GrammarLessonProgress,
    GrammarLessonSection,
)


class GrammarLessonSectionInline(
    admin.StackedInline
):
    model = GrammarLessonSection
    extra = 0


class GrammarExerciseInline(
    admin.StackedInline
):
    model = GrammarExercise
    extra = 0


@admin.register(GrammarLesson)
class GrammarLessonAdmin(admin.ModelAdmin):

    list_display = (
        "order",
        "title",
        "level",
        "pass_score",
        "xp_reward",
        "is_published",
    )

    list_filter = (
        "level",
        "is_published",
    )

    search_fields = (
        "title",
        "slug",
    )

    prepopulated_fields = {
        "slug": (
            "title",
        ),
    }

    inlines = [
        GrammarLessonSectionInline,
        GrammarExerciseInline,
    ]


@admin.register(GrammarLessonSection)
class GrammarLessonSectionAdmin(
    admin.ModelAdmin
):
    list_display = (
        "lesson",
        "order",
        "title",
    )


@admin.register(GrammarExercise)
class GrammarExerciseAdmin(
    admin.ModelAdmin
):
    list_display = (
        "lesson",
        "order",
        "exercise_type",
        "is_published",
    )

    list_filter = (
        "exercise_type",
        "is_published",
    )


@admin.register(GrammarLessonProgress)
class GrammarLessonProgressAdmin(
    admin.ModelAdmin
):
    list_display = (
        "user",
        "lesson",
        "status",
        "score",
        "xp_earned",
        "completed_at",
    )

    list_filter = (
        "status",
        "lesson__level",
    )

    search_fields = (
        "user__username",
        "lesson__title",
    )



# GRADIVO_COMMERCE_ADMIN_V1
from .models import (
    CourseAccess,
    CourseProduct,
    Purchase,
)


@admin.register(CourseProduct)
class CourseProductAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "title",
        "level",
        "price",
        "currency",
        "is_active",
    )

    list_filter = (
        "level",
        "is_active",
    )

    search_fields = (
        "code",
        "title",
    )


@admin.register(Purchase)
class PurchaseAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "product",
        "amount",
        "currency",
        "provider",
        "status",
        "created_at",
        "paid_at",
    )

    list_filter = (
        "status",
        "provider",
        "product",
    )

    search_fields = (
        "user__username",
        "provider_payment_id",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
        "paid_at",
        "provider_payload",
    )


@admin.register(CourseAccess)
class CourseAccessAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "product",
        "is_active",
        "granted_at",
        "expires_at",
    )

    list_filter = (
        "is_active",
        "product",
    )

    search_fields = (
        "user__username",
        "product__code",
    )

    readonly_fields = (
        "granted_at",
    )



# ============================================================
# GRADIVO_BONUS_ADMIN_V1
# ============================================================

from .models import (
    BonusLedger,
    BonusWallet,
)


@admin.register(BonusWallet)
class BonusWalletAdmin(
    admin.ModelAdmin
):
    list_display = (
        "user",
        "balance",
        "updated_at",
    )

    search_fields = (
        "user__username",
        "user__email",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
    )


@admin.register(BonusLedger)
class BonusLedgerAdmin(
    admin.ModelAdmin
):
    list_display = (
        "user_name",
        "entry_type",
        "amount",
        "source_type",
        "source_key",
        "created_at",
    )

    list_filter = (
        "entry_type",
        "source_type",
    )

    search_fields = (
        "wallet__user__username",
        "wallet__user__email",
        "source_key",
        "description",
    )

    readonly_fields = (
        "created_at",
    )

    def user_name(
        self,
        obj,
    ):
        return obj.wallet.user.username

    user_name.short_description = (
        "User"
    )
