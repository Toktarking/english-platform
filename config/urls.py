from config import pwa
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.shortcuts import redirect
from django.urls import include, path, re_path
from django.views.static import serve

from vocabulary import views as vocabulary_views
from grammar import a1_vocab_classic
from grammar import a1_module_practice
from grammar import a1_portal
from grammar import bonus_views
from grammar import gradivo_admin
from grammar import payments as gradivo_payments
from grammar import legal_pages as gradivo_legal
from grammar import a1_course_view, a1_learning
from grammar import dev_tools, independent_courses



urlpatterns = [
    path("push/", include("gradivo_push.urls")),

    # GRADIVO PWA V1

    path(
        "manifest.webmanifest",
        pwa.manifest,
        name="gradivo_manifest",
    ),

    path(
        "service-worker.js",
        pwa.service_worker,
        name="gradivo_service_worker",
    ),


    # TEMP_QA_COMPLETE_ROUTES_V1
    # Только для toktar343.

    path(
        "_qa/complete/grammar/<slug:slug>/",
        dev_tools.complete_grammar,
        name="qa_complete_grammar",
    ),

    path(
        "_qa/complete/vocabulary/<int:number>/",
        dev_tools.complete_vocabulary,
        name="qa_complete_vocabulary",
    ),

    path(
        "_qa/complete/practice/<int:group_id>/",
        dev_tools.complete_practice,
        name="qa_complete_practice",
    ),

    path(
        "_qa/complete/vocabulary-a2/<int:lesson_id>/",
        dev_tools.complete_vocabulary_a2,
        name="qa_complete_vocabulary_a2",
    ),

    # GRADIVO_BONUS_POPUP_V1
    path(
        "bonus/<int:entry_id>/seen/",
        bonus_views.bonus_seen,
        name="gradivo_bonus_seen",
    ),

    # GRADIVO_LEGAL_ROUTES_V1

    path(
        "legal/offer/",
        gradivo_legal.offer,
        name="gradivo_offer",
    ),

    path(
        "legal/privacy/",
        gradivo_legal.privacy,
        name="gradivo_privacy",
    ),

    path(
        "legal/contacts/",
        gradivo_legal.contacts,
        name="gradivo_contacts",
    ),

    path(
        "legal/payment/",
        gradivo_legal.payment_and_access,
        name="gradivo_payment_info",
    ),

    # GRADIVO_KASPI_MANUAL_ROUTES_V1

    path(
        "payments/kaspi/a1/start/",
        gradivo_payments.kaspi_start_a1,
        name="kaspi_start_a1",
    ),

    path(
        "payments/kaspi/<int:purchase_id>/paid/",
        gradivo_payments.kaspi_mark_paid,
        name="kaspi_mark_paid",
    ),

    path(
        "payments/kaspi/pending/",
        gradivo_payments.kaspi_payment_pending,
        name="kaspi_payment_pending",
    ),

    path(
        "admin/gradivo/payments/kaspi/<int:purchase_id>/approve/",
        gradivo_admin.kaspi_approve,
        name="gradivo_kaspi_approve",
    ),

    path(
        "admin/gradivo/payments/kaspi/<int:purchase_id>/reject/",
        gradivo_admin.kaspi_reject,
        name="gradivo_kaspi_reject",
    ),

    # GRADIVO_PAYMENT_SUCCESS_POPUP_ROUTE_V1
    path(
        "payments/kaspi/<int:purchase_id>/success-seen/",
        gradivo_payments.kaspi_success_seen,
        name="kaspi_success_seen",
    ),

    # GRADIVO_COMMERCE_ROUTES_V1

    path(
        "learn/a1/upgrade/",
        lambda request: redirect("a1_app_home"),
        name="a1_paywall",
    ),

    path(
        "payments/freedompay/a1/start/",
        gradivo_payments.freedompay_start_a1,
        name="freedompay_start_a1",
    ),

    # No trailing slash intentionally:
    # Freedom Pay callback signature uses script name "result".
    path(
        "payments/freedompay/result",
        gradivo_payments.freedompay_result,
        name="freedompay_result",
    ),

    path(
        "payments/freedompay/success/",
        gradivo_payments.freedompay_success,
        name="freedompay_success",
    ),

    path(
        "payments/freedompay/failure/",
        gradivo_payments.freedompay_failure,
        name="freedompay_failure",
    ),

    # A1_PORTAL_ROUTES_20261123 (LOCAL ONLY; old routes unchanged)
    path("learn/", a1_portal.home, name="a1_app_home"),
    path("learn/courses/", independent_courses.independent_courses, name="independent_courses"),
    path("learn/courses/select/", independent_courses.independent_course_select, name="independent_course_select"),
    path("learn/courses/grammar/<int:original_order>/", independent_courses.independent_grammar_open,
         name="independent_grammar_open"),

    # A1_MODULE_COMPLETION_POPUP_ROUTE_V1
    path(
        "learn/module-completion/<int:module_number>/seen/",
        a1_portal.module_completion_popup_seen,
        name="a1_module_completion_seen",
    ),
    path("learn/balance/", a1_portal.balance, name="a1_app_balance"),
    path("learn/rewards/", a1_portal.rewards, name="a1_app_rewards"),
    path("learn/profile/", a1_portal.profile, name="a1_app_profile"),

    # A1_CLASSIC_VOCAB_REUSE_20261123: new content, original UI & JS.
    path("learn/a1/vocabulary/<int:number>/practice/", a1_vocab_classic.vocabulary_practice, name="a1_vocab_practice"),
    path("learn/a1/vocabulary/<int:number>/card-progress/", a1_vocab_classic.vocabulary_cards_progress, name="a1_vocab_card_progress"),
    path("learn/a1/vocabulary/<int:number>/practice-progress/", a1_vocab_classic.vocabulary_practice_progress, name="a1_vocab_practice_progress"),

    # A1_LOCAL_GRAMMAR_NAV_FIX_20261123
    path(
        "learn/a1/grammar/<int:original_order>/",
        a1_course_view.a1_local_grammar_open,
        name="a1_local_grammar_open",
    ),
    # Separate A1 vocabulary pilot; old Vocabulary views remain unchanged.
    path("learn/a1/vocabulary/<int:number>/study/", a1_vocab_classic.vocabulary_cards, name="a1_vocab_study"),
    # New A1 learning path (read-only pilot; legacy routes stay intact).
    path(
        "learn/a1/module/<int:module_number>/vocabulary-practice/",
        a1_module_practice.module_vocabulary_practice,
        name="a1_module_vocabulary_practice",
    ),
    path("learn/a1/", a1_course_view.a1_course, name="a1_course"),
    path("learn/a1/vocabulary/<int:number>/", a1_course_view.a1_vocabulary_preview, name="a1_vocabulary_preview"),

    path(
        "admin/gradivo/",
        gradivo_admin.dashboard,
        name="gradivo_admin_dashboard",
    ),

    path(
        "admin/",
        admin.site.urls,
    ),


    # ==========================================
    # AUTH
    # ==========================================

    path(
        "accounts/register/",
        vocabulary_views.register_view,
        name="register",
    ),

    path(
        "accounts/",
        include(
            "django.contrib.auth.urls"
        ),
    ),


    # ==========================================
    # VOCABULARY
    # ==========================================

    path(
        "vocabulary/",
        include(
            "vocabulary.urls"
        ),
    ),


    # ==========================================
    # GRAMMAR
    # ==========================================

    path(
        "grammar/",
        include("grammar.urls"),
    ),



    # ==========================================
    # HOME REDIRECT
    # ==========================================

    path(
        "",
        lambda request:
            redirect(
                "a1_app_home"
            ),
    ),


]


# ==============================================
# MEDIA FILES
# ==============================================

if settings.DEBUG:

    # Локальная разработка
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )

else:

    # Временное решение для тестовой
    # версии на Railway.
    # Наши MP3 уже находятся в репозитории.
    urlpatterns += [
        re_path(
            r"^media/(?P<path>.*)$",
            serve,
            {
                "document_root":
                    settings.MEDIA_ROOT,
            },
        ),
    ]