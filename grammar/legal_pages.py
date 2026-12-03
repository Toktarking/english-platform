from django.conf import settings
from django.shortcuts import render


def _context(request):
    site_url = (
        getattr(
            settings,
            "GRADIVO_SITE_URL",
            "",
        ).strip()
        or
        request.build_absolute_uri(
            "/"
        ).rstrip("/")
    )

    return {
        "brand_name":
            getattr(
                settings,
                "GRADIVO_BRAND_NAME",
                "Gradivo",
            ),

        "legal_name":
            getattr(
                settings,
                "GRADIVO_LEGAL_NAME",
                "",
            ),

        "iin_bin":
            getattr(
                settings,
                "GRADIVO_IIN_BIN",
                "",
            ),

        "legal_address":
            getattr(
                settings,
                "GRADIVO_LEGAL_ADDRESS",
                "",
            ),

        "support_email":
            getattr(
                settings,
                "GRADIVO_SUPPORT_EMAIL",
                "",
            ),

        "support_phone":
            getattr(
                settings,
                "GRADIVO_SUPPORT_PHONE",
                "",
            ),

        "bank_details":
            getattr(
                settings,
                "GRADIVO_BANK_DETAILS",
                "",
            ),

        "data_storage_location":
            getattr(
                settings,
                "GRADIVO_DATA_STORAGE_LOCATION",
                "",
            ),

        "site_url":
            site_url,

        "effective_date":
            getattr(
                settings,
                "GRADIVO_LEGAL_EFFECTIVE_DATE",
                "03.12.2026",
            ),
    }


def offer(request):
    return render(
        request,
        "grammar/legal_offer.html",
        _context(request),
    )


def privacy(request):
    return render(
        request,
        "grammar/legal_privacy.html",
        _context(request),
    )


def contacts(request):
    return render(
        request,
        "grammar/legal_contacts.html",
        _context(request),
    )


def payment_and_access(request):
    return render(
        request,
        "grammar/legal_payment.html",
        _context(request),
    )
