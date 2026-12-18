from django import template


register = template.Library()


# ============================================================
# VOCABULARY 1–100
#
# Каждый Vocabulary имеет свой собственный визуал.
# main  = крупный символ/текст
# small = маленькая подпись
# variant = цветовая тема карточки
# ============================================================

VOCAB_VISUALS = {

    # MODULE 1 — Первые предложения

    1:  ("Hi!", "HELLO", "communication"),
    2:  ("I", "ME • YOU", "grammar"),
    3:  ("👥", "PEOPLE", "people"),
    4:  ("JOB", "WORK", "work"),
    5:  ("☺", "FEELINGS", "people"),
    6:  ("A/AN", "ARTICLES", "grammar"),
    7:  ("ABC", "CLASS", "school"),
    8:  ("THIS", "THAT", "grammar"),
    9:  ("BIG", "SMALL", "objects"),
    10: ("KIND", "PEOPLE", "people"),
    11: ("...", "SENTENCES", "grammar"),
    12: ("✓", "REVIEW 1", "review"),


    # MODULE 2 — Я и моя семья

    13: ("FAMILY", "HOME", "family"),
    14: ("REL", "RELATIVES", "family"),
    15: ("♥", "CLOSE PEOPLE", "family"),
    16: ("MY?", "WHOSE", "grammar"),
    17: ("BAG", "MY THINGS", "objects"),
    18: ("FACE", "HEAD", "health"),
    19: ("BODY", "PARTS", "health"),
    20: ("+", "HEALTH", "health"),
    21: ("♥", "CHARACTER", "people"),
    22: ("LOOK", "APPEARANCE", "people"),
    23: ("☺", "MOOD", "people"),
    24: ("WE", "FAMILY STORY", "family"),


    # MODULE 3 — Числа, даты и возраст

    25: ("1–10", "NUMBERS", "numbers"),
    26: ("11–20", "NUMBERS", "numbers"),
    27: ("100+", "BIG NUMBERS", "numbers"),
    28: ("1st", "ORDINALS", "numbers"),
    29: ("MON", "WEEK", "calendar"),
    30: ("JAN", "JAN–JUN", "calendar"),
    31: ("JUL", "JUL–DEC", "calendar"),
    32: ("12:00", "DAY TIME", "time"),
    33: ("☀", "SEASONS", "calendar"),
    34: ("NOW", "TODAY", "time"),


    # MODULE 4 — Мой дом и мой город

    35: ("HOME", "FLAT", "home"),
    36: ("ROOM", "HOUSE", "home"),
    37: ("SOFA", "FURNITURE", "home"),
    38: ("KEY", "OBJECTS", "objects"),
    39: ("📍", "WHERE?", "place"),
    40: ("↔", "DISTANCE", "place"),
    41: ("CITY", "PLACES", "city"),
    42: ("BUS", "TRANSPORT", "city"),
    43: ("→", "MOVE", "place"),
    44: ("N↑", "DIRECTIONS", "place"),
    45: ("🌲", "NATURAL PLACES", "nature"),
    46: ("MAP", "CITY TRIP", "travel"),


    # MODULE 5 — Present Simple

    47: ("WAKE", "MORNING", "routine"),
    48: ("DO", "ROUTINE", "routine"),
    49: ("STUDY", "EVERY DAY", "school"),
    50: ("BOOK", "SCHOOL", "school"),
    51: ("JOB", "PROFESSIONS", "work"),
    52: ("TASK", "AT WORK", "work"),
    53: ("R/W", "READ • WRITE", "school"),
    54: ("ABC", "LANGUAGE", "school"),
    55: ("DO", "VERBS I", "grammar"),
    56: ("MAKE", "VERBS II", "grammar"),
    57: ("NOT?", "NEG • Q", "grammar"),
    58: ("WHY?", "WH-WORDS", "grammar"),
    59: ("TALK", "WORK • STUDY", "communication"),
    60: ("MSG", "MESSAGES", "communication"),
    61: ("@", "INTERNET", "tech"),
    62: ("INFO", "KNOWLEDGE", "tech"),
    63: ("✓", "DAILY TASKS", "routine"),
    64: ("PS", "REVIEW", "grammar"),


    # MODULE 6 — Время и свободное время

    65: ("★", "HOBBIES", "hobby"),
    66: ("RUN", "SPORT", "sport"),
    67: ("GAME", "TEAM", "sport"),
    68: ("♪", "MUSIC", "music"),
    69: ("FILM", "THEATRE", "art"),
    70: ("ART", "HOLIDAY", "art"),
    71: ("WEEK", "REST", "hobby"),
    72: ("OFTEN", "FREQUENCY", "time"),


    # MODULE 7 — Что я умею делать

    73: ("CAN", "ABILITY", "action"),
    74: ("MOVE", "ACTIONS", "action"),
    75: ("↔", "MOVEMENT", "action"),
    76: ("GO!", "INSTRUCTIONS", "action"),
    77: ("MAKE", "CHANGE", "action"),
    78: ("HELP", "PLEASE", "communication"),
    79: ("FIX", "PROBLEMS", "action"),
    80: ("TASK", "ACTIONS", "action"),
    81: ("CAN✓", "REVIEW", "review"),


    # MODULE 8 — Еда, покупки и количество

    82: ("🍎", "FRUIT • VEG", "food"),
    83: ("MEAL", "HOME FOOD", "food"),
    84: ("CUP", "DRINKS", "food"),
    85: ("B/L/D", "MEALS", "food"),
    86: ("COOK", "KITCHEN", "food"),
    87: ("CAFE", "ORDER", "food"),
    88: ("SHOP", "BUY", "shop"),
    89: ("₸", "MONEY", "shop"),
    90: ("HOW?", "QUANTITY", "quantity"),


    # MODULE 9 — Present Continuous

    91: ("NOW?", "HAPPENING", "continuous"),
    92: ("▶", "ACTION SCENE", "continuous"),
    93: ("TEE", "CLOTHES I", "clothes"),
    94: ("SHOE", "CLOTHES II", "clothes"),
    95: ("RED", "LOOK • COLOR", "clothes"),
    96: ("☁", "WEATHER", "weather"),
    97: ("CAT", "ANIMALS", "nature"),
    98: ("TREE", "NATURE", "nature"),
    99: ("✈", "TRAVEL NOW", "travel"),
    100: ("WOW!", "DESCRIBE", "continuous"),
}


# ============================================================
# HELPERS
# ============================================================

def _value(
    step,
    name,
    default=None,
):
    if step is None:
        return default

    if isinstance(
        step,
        dict,
    ):
        return step.get(
            name,
            default,
        )

    return getattr(
        step,
        name,
        default,
    )


def _pack(
    main,
    small,
    variant,
):

    return {
        "main":
            main,

        "small":
            small,

        "variant":
            variant,

        # Длинные надписи автоматически
        # получают меньший шрифт.
        "compact":
            len(
                str(main)
            )
            >=
            5,
    }


# ============================================================
# GRAMMAR
#
# Grammar определяется по названию темы,
# а НЕ по номеру.
#
# Поэтому если Grammar перенумеровать или разделить,
# визуал всё равно останется правильным.
# ============================================================

def _grammar_visual(
    title,
    module_id=0,
):

    t = (
        title
        or
        ""
    ).lower().replace(
        "ё",
        "е",
    )


    # --------------------------------------------------------
    # Pronouns
    # --------------------------------------------------------

    if (
        "местоимен" in t
        and
        (
            "личн" in t
            or
            "объект" in t
            or
            "притяж" in t
        )
    ):
        return _pack(
            "I/ME",
            "MY • YOUR",
            "grammar",
        )


    if (
        "object" in t
        and
        "pronoun" in t
    ):
        return _pack(
            "I/ME",
            "MY • YOUR",
            "grammar",
        )


    # --------------------------------------------------------
    # TO BE
    # --------------------------------------------------------

    if (
        "to be" in t
        or
        (
            "am" in t
            and
            "is" in t
            and
            "are" in t
        )
    ):
        return _pack(
            "AM",
            "IS • ARE",
            "grammar",
        )


    # --------------------------------------------------------
    # A / AN
    # --------------------------------------------------------

    if (
        "a и an" in t
        or
        "a / an" in t
        or
        "a/an" in t
        or
        "articles a" in t
    ):
        return _pack(
            "A/AN",
            "ARTICLES",
            "grammar",
        )


    # --------------------------------------------------------
    # THIS / THAT
    # --------------------------------------------------------

    if (
        "this" in t
        and
        "that" in t
    ):
        return _pack(
            "THIS",
            "THAT",
            "grammar",
        )


    # --------------------------------------------------------
    # THE / ZERO ARTICLE
    # --------------------------------------------------------

    if (
        "the" in t
        and
        (
            "article" in t
            or
            "артик" in t
            or
            "no article" in t
        )
    ):
        return _pack(
            "THE",
            "ARTICLE • Ø",
            "grammar",
        )


    # --------------------------------------------------------
    # POSSESSIVE
    # --------------------------------------------------------

    if (
        "притяжательн" in t
        or
        "possessive case" in t
        or
        "possessives" in t
    ):
        return _pack(
            "'S",
            "POSSESSIVE",
            "grammar",
        )


    # --------------------------------------------------------
    # HAVE / HAS
    # --------------------------------------------------------

    if (
        "have" in t
        and
        "has" in t
    ):
        return _pack(
            "HAVE",
            "HAS • GOT",
            "grammar",
        )


    # --------------------------------------------------------
    # CARDINAL NUMBERS
    # --------------------------------------------------------

    if (
        "количествен" in t
        or
        "cardinal" in t
    ):
        return _pack(
            "123",
            "CARDINAL",
            "numbers",
        )


    # --------------------------------------------------------
    # ORDINAL NUMBERS / DATES
    # --------------------------------------------------------

    if (
        "порядков" in t
        or
        "ordinal" in t
    ):
        return _pack(
            "1st",
            "ORDINAL • DATE",
            "numbers",
        )


    # --------------------------------------------------------
    # THERE IS / THERE ARE
    # --------------------------------------------------------

    if (
        "there is" in t
        or
        "there are" in t
    ):
        return _pack(
            "THERE",
            "IS • ARE",
            "home",
        )


    # --------------------------------------------------------
    # PREPOSITIONS OF PLACE
    # --------------------------------------------------------

    if (
        (
            "предлог" in t
            and
            "мест" in t
        )
        or
        "prepositions of place" in t
    ):
        return _pack(
            "IN",
            "ON • UNDER",
            "place",
        )


    # --------------------------------------------------------
    # PRESENT SIMPLE vs PRESENT CONTINUOUS
    # --------------------------------------------------------

    if (
        "present simple" in t
        and
        "continuous" in t
    ):
        return _pack(
            "PS/PC",
            "USUALLY • NOW",
            "continuous",
        )


    # --------------------------------------------------------
    # PRESENT SIMPLE AFFIRMATIVE
    # --------------------------------------------------------

    if (
        "present simple" in t
        and
        (
            "утверж" in t
            or
            "affirm" in t
        )
    ):
        return _pack(
            "PS",
            "I WORK",
            "grammar",
        )


    # --------------------------------------------------------
    # PRESENT SIMPLE NEGATIVE
    # --------------------------------------------------------

    if (
        "present simple" in t
        and
        (
            "отриц" in t
            or
            "negative" in t
        )
    ):
        return _pack(
            "DON'T",
            "DOESN'T",
            "grammar",
        )


    # --------------------------------------------------------
    # PRESENT SIMPLE QUESTIONS
    # --------------------------------------------------------

    if (
        "present simple" in t
        and
        (
            "do / does" in t
            or
            "do/does" in t
            or
            "вопрос" in t
        )
    ):
        return _pack(
            "DO?",
            "DOES?",
            "grammar",
        )


    # --------------------------------------------------------
    # WH QUESTIONS
    # --------------------------------------------------------

    if (
        "wh" in t
        and
        (
            "question" in t
            or
            "вопрос" in t
        )
    ):
        return _pack(
            "WH?",
            "WHAT • WHERE",
            "grammar",
        )


    # --------------------------------------------------------
    # FREQUENCY
    # --------------------------------------------------------

    if (
        "frequency" in t
        or
        "частот" in t
    ):
        return _pack(
            "OFTEN",
            "ALWAYS • NEVER",
            "time",
        )


    # --------------------------------------------------------
    # TIME PREPOSITIONS
    # --------------------------------------------------------

    if (
        (
            "at" in t
            and
            "on" in t
            and
            "in" in t
        )
        or
        "time preposition" in t
        or
        (
            "предлог" in t
            and
            "врем" in t
        )
    ):
        return _pack(
            "AT",
            "ON • IN",
            "time",
        )


    # --------------------------------------------------------
    # IMPERATIVE
    # --------------------------------------------------------

    if (
        "imperative" in t
        or
        "повелитель" in t
        or
        "команд" in t
    ):
        return _pack(
            "GO!",
            "DON'T",
            "action",
        )


    # --------------------------------------------------------
    # CAN / COULD / BE ABLE TO
    # --------------------------------------------------------

    if (
        "can" in t
        and
        (
            "could" in t
            or
            "able" in t
        )
    ):
        return _pack(
            "CAN",
            "COULD • ABLE",
            "action",
        )


    if (
        "can" in t
        and
        "can't" in t
    ):
        return _pack(
            "CAN",
            "CAN'T",
            "action",
        )


    # --------------------------------------------------------
    # SOME / ANY / NO
    # --------------------------------------------------------

    if (
        "some" in t
        and
        "any" in t
        and
        "no" in t
    ):
        return _pack(
            "SOME",
            "ANY • NO",
            "quantity",
        )


    # --------------------------------------------------------
    # COUNTABLE / UNCOUNTABLE
    # --------------------------------------------------------

    if (
        "countable" in t
        or
        "uncountable" in t
        or
        "исчисляем" in t
    ):
        return _pack(
            "C/U",
            "COUNT • MASS",
            "quantity",
        )


    # --------------------------------------------------------
    # HOW MUCH / HOW MANY
    # --------------------------------------------------------

    if (
        "how much" in t
        or
        "how many" in t
    ):
        return _pack(
            "HOW?",
            "MUCH • MANY",
            "quantity",
        )


    # --------------------------------------------------------
    # PRESENT CONTINUOUS — AFFIRMATIVE
    # --------------------------------------------------------

    if (
        "present continuous" in t
        and
        (
            "утверж" in t
            or
            "affirm" in t
        )
    ):
        return _pack(
            "ING",
            "NOW",
            "continuous",
        )


    # --------------------------------------------------------
    # PRESENT CONTINUOUS — QUESTIONS / NEGATIVE
    # --------------------------------------------------------

    if (
        "present continuous" in t
        and
        (
            "вопрос" in t
            or
            "отриц" in t
            or
            "сравнен" in t
        )
    ):
        return _pack(
            "NOW?",
            "ING • NOT",
            "continuous",
        )


    # Generic Present Simple fallback

    if "present simple" in t:
        return _pack(
            "PS",
            "PRESENT SIMPLE",
            "grammar",
        )


    # Generic Present Continuous fallback

    if "present continuous" in t:
        return _pack(
            "ING",
            "PRESENT CONT.",
            "continuous",
        )


    # ========================================================
    # FALLBACK BY MODULE
    # ========================================================

    fallbacks = {

        1:
            (
                "Aa",
                "FIRST SENTENCES",
                "grammar",
            ),

        2:
            (
                "MY",
                "FAMILY",
                "family",
            ),

        3:
            (
                "123",
                "NUMBERS • DATES",
                "numbers",
            ),

        4:
            (
                "HOME",
                "PLACE",
                "home",
            ),

        5:
            (
                "PS",
                "PRESENT SIMPLE",
                "grammar",
            ),

        6:
            (
                "TIME",
                "FREE TIME",
                "time",
            ),

        7:
            (
                "CAN",
                "ABILITIES",
                "action",
            ),

        8:
            (
                "HOW?",
                "FOOD • QUANTITY",
                "food",
            ),

        9:
            (
                "NOW",
                "PRESENT CONT.",
                "continuous",
            ),
    }


    return _pack(
        *fallbacks.get(
            module_id,
            (
                "A1",
                "GRAMMAR",
                "grammar",
            ),
        )
    )


# ============================================================
# TEMPLATE TAG
# ============================================================

@register.simple_tag
def a1_topic_visual(
    step,
):

    if not step:

        return _pack(
            "A1",
            "ENGLISH",
            "default",
        )


    kind = str(
        _value(
            step,
            "kind",
            "",
        )
        or
        ""
    ).lower()


    title = str(
        _value(
            step,
            "title",
            "",
        )
        or
        ""
    )


    try:

        number = int(
            _value(
                step,
                "number",
                0,
            )
            or
            0
        )

    except (
        TypeError,
        ValueError,
    ):

        number = 0


    try:

        module_id = int(
            _value(
                step,
                "module_id",
                0,
            )
            or
            0
        )

    except (
        TypeError,
        ValueError,
    ):

        module_id = 0


    if _value(step, "group_practice", False):
        return _pack("PRACTICE", "REVIEW", "default")

    # A2 lesson numbers are not A1 topics. Do not use the A1 artwork by number.
    if _value(step, "track", "") == "vocabulary_a2":
        return _pack("WORDS", "A2", "default")

    # Vocabulary имеет точную карту 1–100.

    if (
        kind
        ==
        "vocabulary"
        and
        number
        in
        VOCAB_VISUALS
    ):

        return _pack(
            *VOCAB_VISUALS[
                number
            ]
        )


    # Grammar определяется по названию темы.

    if kind == "grammar":

        return _grammar_visual(
            title,
            module_id,
        )


    # Запасной вариант:
    # если kind по какой-то причине отсутствует,
    # но номер Vocabulary известен.

    if (
        number
        in
        VOCAB_VISUALS
    ):

        return _pack(
            *VOCAB_VISUALS[
                number
            ]
        )


    return _grammar_visual(
        title,
        module_id,
    )
