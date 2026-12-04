import hashlib
import hmac
import secrets
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from grammar.course_access import (
    A1_FULL,
    get_product,
    grant_course_access,
    has_course_access,
)
from grammar.models import (
    CourseAccess,
    Purchase,
)


def _configured():
    return bool(
        getattr(
            settings,
            "FREEDOMPAY_MERCHANT_ID",
            "",
        )
        and
        getattr(
            settings,
            "FREEDOMPAY_SECRET_KEY",
            "",
        )
    )


def _make_sig(
    script,
    params,
    secret_key,
):
    values = [
        str(params[key])
        for key in sorted(params)
        if key != "pg_sig"
    ]

    raw = ";".join(
        [script]
        + values
        + [secret_key]
    )

    return hashlib.md5(
        raw.encode("utf-8")
    ).hexdigest()


def _valid_sig(
    script,
    params,
    secret_key,
):
    received = params.get(
        "pg_sig",
        "",
    )

    if not received:
        return False

    expected = _make_sig(
        script,
        params,
        secret_key,
    )

    return hmac.compare_digest(
        received,
        expected,
    )


def _xml_dict(body):
    root = ET.fromstring(body)

    return {
        child.tag:
            child.text or ""
        for child in root
    }


def _callback_response(
    status,
    description,
):
    secret_key = (
        settings.FREEDOMPAY_SECRET_KEY
    )

    params = {
        "pg_status": status,
        "pg_description": description,
        "pg_salt": secrets.token_hex(8),
    }

    params["pg_sig"] = _make_sig(
        "result",
        params,
        secret_key,
    )

    root = ET.Element("response")

    for key in (
        "pg_status",
        "pg_description",
        "pg_salt",
        "pg_sig",
    ):
        node = ET.SubElement(
            root,
            key,
        )
        node.text = str(
            params[key]
        )

    xml = ET.tostring(
        root,
        encoding="utf-8",
        xml_declaration=True,
    )

    return HttpResponse(
        xml,
        content_type="application/xml",
        status=200,
    )


# GRADIVO_TELEGRAM_PAYMENT_NOTIFICATION_V1

def _telegram_payment_notification(
    request,
    purchase,
):
    """
    Notify Gradivo admin when a user clicks «Я оплатил».

    Important:
    - never blocks the payment flow;
    - one successful notification per Purchase;
    - uses certifi CA bundle for local macOS/Python SSL.
    """

    import json
    import ssl

    import certifi

    token = (
        getattr(
            settings,
            "TELEGRAM_BOT_TOKEN",
            "",
        )
        or ""
    ).strip()

    chat_id = (
        getattr(
            settings,
            "TELEGRAM_ADMIN_CHAT_ID",
            "",
        )
        or ""
    ).strip()

    if not token or not chat_id:
        return False

    payload = (
        purchase.provider_payload
        if isinstance(
            purchase.provider_payload,
            dict,
        )
        else {}
    )

    # Only submitted Kaspi payments should notify admin.
    if (
        payload.get(
            "manual_submitted"
        )
        is not True
    ):
        return False

    # Do not send twice after a successful notification.
    if (
        payload.get(
            "telegram_admin_notified"
        )
        is True
    ):
        return True

    username = (
        purchase.user.username
        or
        f"user_{purchase.user_id}"
    )

    email = (
        getattr(
            purchase.user,
            "email",
            "",
        )
        or ""
    ).strip()

    order_code = _order_code(
        purchase
    )

    lines = [
        "🔔 НОВАЯ ОПЛАТА GRADIVO",
        "",
        f"👤 Пользователь: {username}",
    ]

    if email:
        lines.append(
            f"📧 Email: {email}"
        )

    lines += [
        f"💳 Сумма: {purchase.amount:.0f} ₸",
        f"🧾 Заказ: {order_code}",
        f"📚 Курс: {purchase.product.title}",
        "",
        "Пользователь нажал «Я оплатил».",
        "Проверь поступление в Kaspi и подтверди оплату.",
    ]

    text = "\n".join(
        lines
    )

    admin_url = (
        request.build_absolute_uri(
            "/admin/gradivo/"
        )
    )

    reply_markup = json.dumps(
        {
            "inline_keyboard": [
                [
                    {
                        "text":
                            "Открыть Gradivo Admin",
                        "url":
                            admin_url,
                    }
                ]
            ]
        },
        ensure_ascii=False,
    )

    data = urllib.parse.urlencode(
        {
            "chat_id":
                chat_id,

            "text":
                text,

            "reply_markup":
                reply_markup,

            "disable_web_page_preview":
                "true",
        }
    ).encode(
        "utf-8"
    )

    base = (
        "https://"
        +
        "api.telegram.org"
    )

    telegram_request = (
        urllib.request.Request(
            (
                f"{base}/bot"
                f"{token}/sendMessage"
            ),
            data=data,
            headers={
                "Content-Type":
                    "application/x-www-form-urlencoded",
            },
            method="POST",
        )
    )

    ssl_context = (
        ssl.create_default_context(
            cafile=certifi.where()
        )
    )

    try:

        with urllib.request.urlopen(
            telegram_request,
            timeout=6,
            context=ssl_context,
        ) as response:

            result = json.loads(
                response.read().decode(
                    "utf-8"
                )
            )

        if not result.get("ok"):
            print(
                "Telegram notification rejected:",
                result,
            )
            return False

    except Exception as exc:

        # Payment submission must NEVER fail because
        # Telegram is temporarily unavailable.
        print(
            "Telegram payment notification failed:",
            repr(exc),
        )

        return False


    payload[
        "telegram_admin_notified"
    ] = True

    payload[
        "telegram_admin_notified_at"
    ] = (
        timezone.now().isoformat()
    )

    message = (
        result.get("result")
        or {}
    )

    if message.get(
        "message_id"
    ):
        payload[
            "telegram_admin_message_id"
        ] = message[
            "message_id"
        ]

    purchase.provider_payload = (
        payload
    )

    purchase.save(
        update_fields=[
            "provider_payload",
            "updated_at",
        ]
    )

    print(
        "✅ Telegram payment notification:",
        order_code,
    )

    return True



# GRADIVO_KASPI_MANUAL_HELPERS_V1

KASPI_MANUAL_PROVIDER = "kaspi_manual"


def _kaspi_payment_url():
    return (
        getattr(
            settings,
            "KASPI_PAYMENT_URL",
            "",
        )
        or ""
    ).strip()


def _kaspi_ready():
    return bool(
        _kaspi_payment_url()
    )


def _order_code(purchase):
    return f"GR-{purchase.pk:06d}"


def _manual_submitted(purchase):
    payload = (
        purchase.provider_payload
        if isinstance(
            purchase.provider_payload,
            dict,
        )
        else {}
    )

    return (
        payload.get(
            "manual_submitted"
        )
        is True
    )


def _latest_kaspi_purchase(
    user,
    product,
):
    return (
        Purchase.objects
        .filter(
            user=user,
            product=product,
            provider=KASPI_MANUAL_PROVIDER,
            status=Purchase.Status.PENDING,
        )
        .order_by("-created_at")
        .first()
    )


@login_required
def a1_paywall(request):

    if has_course_access(
        request.user,
        A1_FULL,
    ):
        return redirect(
            "a1_app_home"
        )

    product = get_product(
        A1_FULL
    )

    kaspi_pending = (
        _latest_kaspi_purchase(
            request.user,
            product,
        )
    )

    return render(
        request,
        "grammar/a1_paywall.html",
        {
            "product": product,

            "kaspi_ready":
                _kaspi_ready(),

            "kaspi_pending_purchase":
                kaspi_pending,

            "kaspi_pending_submitted":
                bool(
                    kaspi_pending
                    and
                    _manual_submitted(
                        kaspi_pending
                    )
                ),

            "freedompay_ready":
                _configured(),

            "paywall_enabled":
                getattr(
                    settings,
                    "GRADIVO_PAYWALL_ENABLED",
                    False,
                ),

            "testing_mode":
                getattr(
                    settings,
                    "FREEDOMPAY_TESTING_MODE",
                    True,
                ),
        },
    )


@login_required
@require_POST
def freedompay_start_a1(request):

    if has_course_access(
        request.user,
        A1_FULL,
    ):
        return redirect(
            "a1_app_home"
        )

    if not _configured():
        product = get_product(
            A1_FULL
        )

        return render(
            request,
            "grammar/a1_paywall.html",
            {
                "product": product,
                "freedompay_ready": False,
                "payment_error":
                    "Freedom Pay ещё не настроен.",
            },
            status=503,
        )

    product = get_product(
        A1_FULL
    )

    purchase = Purchase.objects.create(
        user=request.user,
        product=product,
        amount=product.price,
        currency=product.currency,
        provider="freedompay",
        status=Purchase.Status.PENDING,
    )

    order_id = (
        f"gradivo_{purchase.pk}"
    )

    result_url = (
        request.build_absolute_uri(
            reverse(
                "freedompay_result"
            )
        )
    )

    success_url = (
        request.build_absolute_uri(
            reverse(
                "freedompay_success"
            )
        )
    )

    failure_url = (
        request.build_absolute_uri(
            reverse(
                "freedompay_failure"
            )
        )
    )

    params = {
        "pg_merchant_id":
            str(
                settings
                .FREEDOMPAY_MERCHANT_ID
            ),

        "pg_order_id":
            order_id,

        "pg_amount":
            f"{product.price:.2f}",

        "pg_currency":
            product.currency,

        "pg_description":
            product.title,

        "pg_salt":
            secrets.token_hex(8),

        "pg_user_id":
            f"user_{request.user.pk}",

        "pg_result_url":
            result_url,

        "pg_request_method":
            "POST",

        "pg_success_url":
            success_url,

        "pg_success_url_method":
            "GET",

        "pg_failure_url":
            failure_url,

        "pg_failure_url_method":
            "GET",

        "pg_language":
            "ru",

        # One-step payment:
        # successful authorization captures the payment.
        "pg_auto_clearing":
            "1",
    }

    if getattr(
        settings,
        "FREEDOMPAY_TESTING_MODE",
        True,
    ):
        params[
            "pg_testing_mode"
        ] = "1"

    params["pg_sig"] = _make_sig(
        "init_payment",
        params,
        settings.FREEDOMPAY_SECRET_KEY,
    )

    endpoint = (
        getattr(
            settings,
            "FREEDOMPAY_API_URL",
            "https://api.freedompay.kz",
        ).rstrip("/")
        +
        "/init_payment"
    )

    body = urllib.parse.urlencode(
        params
    ).encode("utf-8")

    req = urllib.request.Request(
        endpoint,
        data=body,
        headers={
            "Content-Type":
                "application/x-www-form-urlencoded",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(
            req,
            timeout=20,
        ) as response:
            response_body = (
                response.read()
            )

        data = _xml_dict(
            response_body
        )

    except (
        urllib.error.URLError,
        TimeoutError,
        ET.ParseError,
    ) as exc:

        purchase.status = (
            Purchase.Status.FAILED
        )

        purchase.error_message = (
            f"Freedom Pay connection error: {exc}"
        )

        purchase.save(
            update_fields=[
                "status",
                "error_message",
                "updated_at",
            ]
        )

        return render(
            request,
            "grammar/payment_result.html",
            {
                "success": False,
                "title":
                    "Не удалось открыть оплату",
                "message":
                    "Попробуй ещё раз через несколько минут.",
            },
            status=502,
        )

    # Successful Freedom Pay API responses are signed.
    if not _valid_sig(
        "init_payment",
        data,
        settings.FREEDOMPAY_SECRET_KEY,
    ):
        purchase.status = (
            Purchase.Status.FAILED
        )

        purchase.error_message = (
            "Freedom Pay response signature is invalid"
        )

        purchase.provider_payload = (
            data
        )

        purchase.save()

        return render(
            request,
            "grammar/payment_result.html",
            {
                "success": False,
                "title":
                    "Ошибка проверки оплаты",
                "message":
                    "Ответ платёжной системы не прошёл проверку.",
            },
            status=502,
        )

    purchase.provider_payload = data

    if data.get(
        "pg_payment_id"
    ):
        purchase.provider_payment_id = (
            str(
                data[
                    "pg_payment_id"
                ]
            )
        )

    purchase.save(
        update_fields=[
            "provider_payload",
            "provider_payment_id",
            "updated_at",
        ]
    )

    if (
        data.get("pg_status")
        ==
        "ok"
        and
        data.get(
            "pg_redirect_url"
        )
    ):
        return redirect(
            data["pg_redirect_url"]
        )

    purchase.status = (
        Purchase.Status.FAILED
    )

    purchase.error_message = (
        data.get(
            "pg_error_description",
            "Freedom Pay rejected payment creation",
        )
    )

    purchase.save(
        update_fields=[
            "status",
            "error_message",
            "updated_at",
        ]
    )

    return render(
        request,
        "grammar/payment_result.html",
        {
            "success": False,
            "title":
                "Не удалось создать оплату",
            "message":
                purchase.error_message,
        },
        status=400,
    )


@csrf_exempt
@require_POST
def freedompay_result(request):
    """
    Public Freedom Pay Result URL.

    Access is granted ONLY here after:
    - callback signature verification;
    - order verification;
    - amount verification;
    - currency verification.

    Browser success redirect never grants access.
    """

    if not _configured():
        return HttpResponse(
            "Freedom Pay is not configured",
            status=503,
        )

    params = {
        key:
            request.POST.get(
                key,
                "",
            )
        for key in request.POST.keys()
    }

    if not _valid_sig(
        "result",
        params,
        settings.FREEDOMPAY_SECRET_KEY,
    ):
        return _callback_response(
            "error",
            "Invalid signature",
        )

    if (
        str(
            params.get(
                "pg_merchant_id",
                "",
            )
        )
        !=
        str(
            settings
            .FREEDOMPAY_MERCHANT_ID
        )
    ):
        return _callback_response(
            "error",
            "Invalid merchant",
        )

    order_id = params.get(
        "pg_order_id",
        "",
    )

    if not order_id.startswith(
        "gradivo_"
    ):
        return _callback_response(
            "error",
            "Unknown order",
        )

    try:
        purchase_id = int(
            order_id.split(
                "_",
                1,
            )[1]
        )

    except (
        TypeError,
        ValueError,
        IndexError,
    ):
        return _callback_response(
            "error",
            "Invalid order",
        )

    with transaction.atomic():

        purchase = (
            Purchase.objects
            .select_for_update()
            .filter(
                pk=purchase_id,
                provider="freedompay",
            )
            .select_related(
                "product",
            )
            .first()
        )

        if purchase is None:
            return _callback_response(
                "error",
                "Order not found",
            )

        # Idempotency: Freedom Pay may call result URL repeatedly.
        if (
            purchase.status
            ==
            Purchase.Status.PAID
        ):
            return _callback_response(
                "ok",
                "Order already paid",
            )

        raw_amount = (
            params.get("pg_amount")
            or
            params.get(
                "pg_payment_amount"
            )
        )

        raw_currency = (
            params.get(
                "pg_currency"
            )
            or
            purchase.currency
        )

        try:
            callback_amount = (
                Decimal(
                    str(raw_amount)
                )
                if raw_amount
                else None
            )

        except InvalidOperation:
            callback_amount = None

        if (
            callback_amount is None
            or
            callback_amount
            != purchase.amount
        ):
            return _callback_response(
                "error",
                "Amount mismatch",
            )

        if (
            str(raw_currency).upper()
            !=
            purchase.currency.upper()
        ):
            return _callback_response(
                "error",
                "Currency mismatch",
            )

        payment_id = params.get(
            "pg_payment_id",
            "",
        )

        if payment_id:
            purchase.provider_payment_id = (
                str(payment_id)
            )

        purchase.provider_payload = (
            params
        )

        payment_success = (
            params.get("pg_result")
            ==
            "1"
            or
            params.get(
                "pg_payment_status"
            )
            ==
            "success"
        )

        if payment_success:

            purchase.status = (
                Purchase.Status.PAID
            )

            purchase.paid_at = (
                purchase.paid_at
                or
                timezone.now()
            )

            purchase.error_message = ""

            purchase.save()

            access, _ = (
                CourseAccess.objects
                .get_or_create(
                    user=purchase.user,
                    product=purchase.product,
                    defaults={
                        "source_purchase":
                            purchase,
                        "is_active":
                            True,
                    },
                )
            )

            changed = False

            if not access.is_active:
                access.is_active = True
                changed = True

            if (
                access.source_purchase_id
                !=
                purchase.id
            ):
                access.source_purchase = (
                    purchase
                )
                changed = True

            if changed:
                access.save()

            return _callback_response(
                "ok",
                "Order paid",
            )

        purchase.status = (
            Purchase.Status.FAILED
        )

        purchase.error_message = (
            params.get(
                "pg_failure_description",
                "Payment failed",
            )
        )

        purchase.save()

        return _callback_response(
            "ok",
            "Payment result received",
        )


@login_required
def freedompay_success(request):

    success = has_course_access(
        request.user,
        A1_FULL,
    )

    return render(
        request,
        "grammar/payment_result.html",
        {
            "success": success,
            "title":
                (
                    "Полный A1 открыт!"
                    if success
                    else
                    "Платёж подтверждается"
                ),
            "message":
                (
                    "Теперь тебе доступны Modules 2–9."
                    if success
                    else
                    "Мы ещё ждём подтверждение от Freedom Pay. "
                    "Обнови страницу через несколько секунд."
                ),
        },
    )


@login_required
def freedompay_failure(request):

    return render(
        request,
        "grammar/payment_result.html",
        {
            "success": False,
            "title":
                "Оплата не завершена",
            "message":
                "Доступ не был списан. Можно попробовать оплатить ещё раз.",
        },
    )



# ============================================================
# GRADIVO_KASPI_MANUAL_VIEWS_V1
# ============================================================

@login_required
@require_POST
def kaspi_start_a1(request):

    if has_course_access(
        request.user,
        A1_FULL,
    ):
        return redirect(
            "a1_app_home"
        )

    product = get_product(
        A1_FULL
    )

    if not _kaspi_ready():
        return render(
            request,
            "grammar/a1_paywall.html",
            {
                "product": product,
                "kaspi_ready": False,
                "freedompay_ready":
                    _configured(),
                "payment_error":
                    "Ссылка Kaspi Pay ещё не настроена.",
            },
            status=503,
        )

    purchase = (
        _latest_kaspi_purchase(
            request.user,
            product,
        )
    )

    if (
        purchase
        and
        _manual_submitted(
            purchase
        )
    ):
        return redirect(
            "kaspi_payment_pending"
        )

    if purchase is None:
        purchase = Purchase.objects.create(
            user=request.user,
            product=product,
            amount=product.price,
            currency=product.currency,
            provider=KASPI_MANUAL_PROVIDER,
            status=Purchase.Status.PENDING,
        )

    return render(
        request,
        "grammar/kaspi_checkout.html",
        {
            "purchase": purchase,
            "product": product,
            "order_code":
                _order_code(
                    purchase
                ),
            "kaspi_payment_url":
                _kaspi_payment_url(),
        },
    )


@login_required
@require_POST
def kaspi_mark_paid(
    request,
    purchase_id,
):
    purchase = get_object_or_404(
        Purchase,
        pk=purchase_id,
        user=request.user,
        provider=KASPI_MANUAL_PROVIDER,
    )

    if (
        purchase.status
        ==
        Purchase.Status.PAID
    ):
        return redirect(
            "a1_app_home"
        )

    if (
        purchase.status
        !=
        Purchase.Status.PENDING
    ):
        return render(
            request,
            "grammar/payment_result.html",
            {
                "success": False,
                "title":
                    "Заявка уже закрыта",
                "message":
                    "Создай новую заявку на оплату.",
            },
            status=409,
        )

    payload = (
        purchase.provider_payload
        if isinstance(
            purchase.provider_payload,
            dict,
        )
        else {}
    )

    payload.update({
        "manual_submitted": True,
        "manual_submitted_at":
            timezone.now().isoformat(),
        "order_code":
            _order_code(
                purchase
            ),
    })

    purchase.provider_payload = payload

    purchase.save(
        update_fields=[
            "provider_payload",
            "updated_at",
        ]
    )

    # User has now officially submitted the payment.
    # Telegram failure must not interrupt this flow.
    _telegram_payment_notification(
        request,
        purchase,
    )

    return redirect(
        "kaspi_payment_pending"
    )


@login_required
def kaspi_payment_pending(request):

    product = get_product(
        A1_FULL
    )

    purchase = (
        _latest_kaspi_purchase(
            request.user,
            product,
        )
    )

    if purchase is None:
        return redirect(
            "a1_paywall"
        )

    if (
        purchase.status
        ==
        Purchase.Status.PAID
    ):
        return redirect(
            "a1_app_home"
        )

    # Retry only when the notification was not successfully
    # delivered before. The helper itself prevents duplicates.
    if _manual_submitted(
        purchase
    ):
        _telegram_payment_notification(
            request,
            purchase,
        )

    return render(
        request,
        "grammar/kaspi_pending.html",
        {
            "purchase": purchase,
            "product": product,
            "order_code":
                _order_code(
                    purchase
                ),
        },
    )
