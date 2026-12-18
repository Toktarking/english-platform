from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse

from grammar.a1_vocab_classic import (
    _item,
    _words,
)

from vocabulary.models import (
    VocabularyGroup,
    VocabularyLevel,
)

from vocabulary.unified_practice import (
    get_or_create_unified_practice,
    initialize_unified_practice,
)


# ============================================================
# A1 MODULE VOCABULARY RANGES
# ============================================================

A1_MODULE_VOCABULARY = {

    1:
        tuple(
            range(
                1,
                13,
            )
        ),

    2:
        tuple(
            range(
                13,
                25,
            )
        ),



    # A1_MODULE3_VOCABULARY_V1
    3:
        tuple(
            range(
                25,
                35,
            )
        ),


    # A1_MODULE4_VOCABULARY_V1
    4:
        tuple(
            range(
                35,
                47,
            )
        ),


    # A1_MODULE5_VOCABULARY_V1
    5:
        tuple(
            range(
                47,
                65,
            )
        ),


    # A1_MODULE6_VOCABULARY_V1
    6:
        tuple(
            range(
                65,
                73,
            )
        ),


    # A1_MODULE7_VOCABULARY_V1
    7:
        tuple(
            range(
                73,
                82,
            )
        ),


    # A1_MODULE8_VOCABULARY_V1
    8:
        tuple(
            range(
                82,
                91,
            )
        ),


    # A1_MODULE9_VOCABULARY_V1
    9:
        tuple(
            range(
                91,
                101,
            )
        ),
}


# ============================================================
# MODULE WORDS
# ============================================================

def get_a1_module_words(
    module_number,
):

    lesson_numbers = (
        A1_MODULE_VOCABULARY.get(
            module_number
        )
    )


    if not lesson_numbers:
        raise Http404(
            "A1 module practice not found."
        )


    words = []
    seen_ids = set()


    for number in lesson_numbers:

        item, _ = _item(
            number
        )

        lesson_words = list(
            _words(
                item
            )
        )


        if not lesson_words:

            raise RuntimeError(
                f"Vocabulary {number} "
                "не содержит слов."
            )


        for word in lesson_words:

            if word.id in seen_ids:
                continue

            seen_ids.add(
                word.id
            )

            words.append(
                word
            )


    return words


# ============================================================
# CARRIER GROUP
# ============================================================

def get_a1_module_carrier_group(
    module_number,
):

    level = (
        VocabularyLevel.objects
        .filter(
            code__iexact="A1",
            is_active=True,
        )
        .first()
    )


    if level is None:
        raise RuntimeError(
            "A1 VocabularyLevel не найден."
        )


    groups = list(
        VocabularyGroup.objects
        .filter(
            level=level,
        )
        .order_by(
            "order",
            "id",
        )
    )


    if (
        module_number < 1
        or
        len(groups) < module_number
    ):
        raise RuntimeError(
            f"Для Module {module_number} "
            "не найден отдельный carrier group."
        )


    return groups[
        module_number - 1
    ]


# ============================================================
# MODULE PRACTICE PAGE
# ============================================================

@login_required
def module_vocabulary_practice(
    request,
    module_number,
):
    from grammar.independent_courses import TRACKS, group_practice_blocked
    if module_number in A1_MODULE_VOCABULARY and group_practice_blocked(request.user, TRACKS.VOCABULARY_A1, module_number):
        return redirect("a1_app_home")

    if (
        module_number
        not in
        A1_MODULE_VOCABULARY
    ):
        raise Http404(
            "Module Practice пока не создан."
        )


    group = (
        get_a1_module_carrier_group(
            module_number
        )
    )


    words = (
        get_a1_module_words(
            module_number
        )
    )


    expected_word_ids = {
        word.id
        for word in words
    }


    # Используем существующий Unified Practice engine.
    #
    # Module 1 -> первый carrier group
    # Module 2 -> второй carrier group
    #
    # Поэтому это две независимые session.

    session = (
        get_or_create_unified_practice(
            user=request.user,
            group=group,
        )
    )


    current_word_ids = set(
        session.word_states
        .values_list(
            "word_id",
            flat=True,
        )
    )


    # Если carrier раньше использовался
    # для другой практики, перестраиваем
    # его строго под слова этого Module.

    if (
        current_word_ids
        !=
        expected_word_ids
    ):

        initialize_unified_practice(
            session,
            words,
        )


    url = reverse(
        "vocabulary:unified_group_practice",
        kwargs={
            "level_code":
                group.level.code,

            "group_id":
                group.id,
        },
    )


    return redirect(
        f"{url}"
        f"?a1_module={module_number}"
    )
