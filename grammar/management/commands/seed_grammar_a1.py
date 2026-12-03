from django.core.management.base import BaseCommand

from grammar.models import (
    GrammarExercise,
    GrammarLesson,
    GrammarLessonSection,
)


class Command(BaseCommand):

    help = "Create/update the first A1 grammar lesson."

    def handle(self, *args, **options):

        lesson, _ = (
            GrammarLesson.objects.update_or_create(
                slug="articles-a-an",
                defaults={
                    "title": "Артикли A и AN",
                    "level": "A1",
                    "order": 1,
                    "theory_text": (
                        "Артикли A и AN."
                    ),
                    "estimated_minutes": 15,
                    "pass_score": 70,
                    "xp_reward": 100,
                    "is_published": True,
                },
            )
        )

        sections = [

            {
                "order": 1,
                "title": "Что такое артикль",
                "body": """В русском языке артиклей нет.

Мы говорим:
книга;
яблоко;
учитель.

В английском языке перед исчисляемым предметом в единственном числе часто нужно поставить маленькое слово:

a book — книга;
an apple — яблоко;
a teacher — учитель.

Слова a и an называются артиклями.

Самостоятельно они обычно не переводятся. Они показывают, что речь идёт об одном предмете.""",
            },

            {
                "order": 2,
                "title": "Когда используется A",
                "body": """Артикль a ставится перед словом, которое начинается с согласного звука.

a book — книга;
a cat — кошка;
a dog — собака;
a teacher — учитель;
a student — студент.

Обратите внимание:

a book

Когда мы говорим об одном обычном исчисляемом предмете, существительному обычно нужен определитель.

Правильно:

This is a book. — Это книга.
I have a cat. — У меня есть кошка.
He is a teacher. — Он учитель.""",
            },

            {
                "order": 3,
                "title": "Когда используется AN",
                "body": """Артикль an ставится перед словом, которое начинается с гласного звука.

Основные гласные буквы:
a, e, i, o, u

Примеры:

an apple — яблоко;
an egg — яйцо;
an orange — апельсин;
an umbrella — зонтик;
an idea — идея.

Предложения:

This is an apple. — Это яблоко.
She has an umbrella. — У неё есть зонтик.
It is an interesting book. — Это интересная книга.""",
            },

            {
                "order": 4,
                "title": "A или AN зависит от звука",
                "body": """Важно смотреть не только на букву, но и на первый звук.

A university

Слово university начинается с буквы U, но произносится примерно как «юниверсити».

Первый звук — «й», то есть согласный.

Поэтому:

a university;
a university student.

An hour

В слове hour буква H не произносится.

Слово начинается со звука «ау».

Поэтому:

an hour;
an honest person.""",
            },

            {
                "order": 5,
                "title": "Артикль перед прилагательным",
                "body": """Посмотрите:

a car — машина;
a new car — новая машина;
an expensive car — дорогая машина.

Артикль ставится перед всей группой слов:

артикль + прилагательное + существительное

Примеры:

a good teacher — хороший учитель;
a small house — маленький дом;
an old house — старый дом;
an interesting story — интересная история.

Выбор a или an зависит от слова, которое идёт сразу после артикля:

a useful book;
an interesting book.""",
            },

            {
                "order": 6,
                "title": "Когда A и AN не используются",
                "body": """Артикли a/an означают один предмет. Поэтому их нельзя использовать непосредственно перед существительными во множественном числе.

Неправильно:

a books;
an apples;
a students.

Правильно:

a book — одна книга;
books — книги;
an apple — одно яблоко;
apples — яблоки.

Также a/an обычно не используются с неисчисляемыми существительными:

water — вода;
money — деньги;
information — информация;
happiness — счастье.

Неправильно:

a water;
a money;
an information.

Правильно:

some water;
some money;
some information.""",
            },

            {
                "order": 7,
                "title": "Сравним A и AN",
                "body": """A:

a book
a teacher
a cat
a house
a university

AN:

an apple
an engineer
an animal
an old house
an umbrella""",
            },

            {
                "order": 8,
                "title": "Простые задания",
                "body": """Теперь применим основные правила A и AN.

Перед согласным звуком:

a

Перед гласным звуком:

an

Помните:

a university

an hour

Если есть прилагательное, смотрим на первый звук слова после артикля:

a useful book

an interesting book.""",
            },

        ]

        section_objects = {}

        for data in sections:

            section, _ = (
                GrammarLessonSection
                .objects
                .update_or_create(
                    lesson=lesson,
                    order=data["order"],
                    defaults={
                        "title": data["title"],
                        "body": data["body"],
                    },
                )
            )

            section_objects[
                data["order"]
            ] = section


        # =================================================
        # TRAINING EXERCISES
        # После каждого микро-правила.
        # =================================================

        training = [

            # VIDEO 1
            {
                "order": 1,
                "section": 1,
                "prompt":
                    "He is ___ teacher.",
                "options": [
                    "a",
                    "an",
                    "some",
                    "—",
                ],
                "answer":
                    "a",
                "explanation":
                    "Teacher — один исчисляемый предмет.",
            },


            # VIDEO 2
            {
                "order": 2,
                "section": 2,
                "prompt":
                    "This is ___ book.",
                "options": [
                    "a",
                    "an",
                    "the",
                    "—",
                ],
                "answer":
                    "a",
                "explanation":
                    "Book начинается с согласного звука.",
            },


            # VIDEO 3
            {
                "order": 3,
                "section": 3,
                "prompt":
                    "She has ___ apple.",
                "options": [
                    "a",
                    "an",
                    "some",
                    "—",
                ],
                "answer":
                    "an",
                "explanation":
                    "Apple начинается с гласного звука.",
            },


            # VIDEO 4
            {
                "order": 4,
                "section": 4,
                "prompt":
                    "She studies at ___ university.",
                "options": [
                    "a",
                    "an",
                    "some",
                    "—",
                ],
                "answer":
                    "a",
                "explanation":
                    "University начинается со звука /j/.",
            },


            # VIDEO 5
            {
                "order": 5,
                "section": 5,
                "prompt":
                    "It is ___ interesting film.",
                "options": [
                    "a",
                    "an",
                    "some",
                    "—",
                ],
                "answer":
                    "an",
                "explanation":
                    "Interesting начинается с гласного звука.",
            },


            # VIDEO 6
            {
                "order": 6,
                "section": 6,
                "prompt":
                    "Choose the correct phrase.",
                "options": [
                    "an information",
                    "a information",
                    "some information",
                    "an informations",
                ],
                "answer":
                    "some information",
                "explanation":
                    "Information — неисчисляемое существительное.",
            },


            # VIDEO 7
            {
                "order": 7,
                "section": 7,
                "prompt":
                    "Choose the correct phrase.",
                "options": [
                    "a European country",
                    "an European country",
                    "a European countries",
                    "an European countries",
                ],
                "answer":
                    "a European country",
                "explanation":
                    "European начинается со звука /j/.",
            },


            # VIDEO 8
            {
                "order": 8,
                "section": 8,
                "prompt":
                    "Choose the correct pair.",
                "options": [
                    "a useful app / an old house",
                    "an useful app / a old house",
                    "a useful app / a old house",
                    "an useful app / an old house",
                ],
                "answer":
                    "a useful app / an old house",
                "explanation":
                    "Useful начинается со звука /j/, "
                    "old — с гласного звука.",
            },


            # A1_ARTICLES_24_TRAINING_20261126

            # =================================================
            # VIDEO 1 — Что такое артикль
            # =================================================

            {
                "order": 21,
                "section": 1,
                "type": GrammarExercise.Type.BUILD,
                "prompt": "Собери предложение: «Это книга».",
                "options": [
                    "This",
                    "is",
                    "a",
                    "book",
                ],
                "answer": "This is a book",
                "explanation":
                    "Book — один исчисляемый предмет. "
                    "Перед ним используется артикль a.",
            },

            {
                "order": 22,
                "section": 1,
                "type": GrammarExercise.Type.FILL,
                "prompt": "She is ___ student.",
                "options": [],
                "answer": "a",
                "explanation":
                    "Student — исчисляемое существительное "
                    "в единственном числе.",
            },


            # =================================================
            # VIDEO 2 — Когда используется A
            # =================================================

            {
                "order": 23,
                "section": 2,
                "type": GrammarExercise.Type.BUILD,
                "prompt": "Собери предложение: «У меня есть кошка».",
                "options": [
                    "I",
                    "have",
                    "a",
                    "cat",
                ],
                "answer": "I have a cat",
                "explanation":
                    "Cat начинается с согласного звука, "
                    "поэтому используем a.",
            },

            {
                "order": 24,
                "section": 2,
                "type": GrammarExercise.Type.FILL,
                "prompt": "He has ___ dog.",
                "options": [],
                "answer": "a",
                "explanation":
                    "Dog начинается с согласного звука.",
            },


            # =================================================
            # VIDEO 3 — Когда используется AN
            # =================================================

            {
                "order": 25,
                "section": 3,
                "type": GrammarExercise.Type.BUILD,
                "prompt": "Собери предложение: «Это апельсин».",
                "options": [
                    "It",
                    "is",
                    "an",
                    "orange",
                ],
                "answer": "It is an orange",
                "explanation":
                    "Orange начинается с гласного звука, "
                    "поэтому используем an.",
            },

            {
                "order": 26,
                "section": 3,
                "type": GrammarExercise.Type.FILL,
                "prompt": "She has ___ umbrella.",
                "options": [],
                "answer": "an",
                "explanation":
                    "Umbrella начинается с гласного звука.",
            },


            # =================================================
            # VIDEO 4 — A / AN зависит от звука
            # =================================================

            {
                "order": 27,
                "section": 4,
                "type": GrammarExercise.Type.BUILD,
                "prompt":
                    "Собери правильное предложение со словом hour.",
                "options": [
                    "It",
                    "takes",
                    "an",
                    "hour",
                ],
                "answer": "It takes an hour",
                "explanation":
                    "В hour буква h не произносится. "
                    "Первый звук гласный, поэтому используем an.",
            },

            {
                "order": 28,
                "section": 4,
                "type": GrammarExercise.Type.FILL,
                "prompt": "He is ___ honest person.",
                "options": [],
                "answer": "an",
                "explanation":
                    "В honest буква h не произносится, "
                    "поэтому нужен an.",
            },


            # =================================================
            # VIDEO 5 — Артикль перед прилагательным
            # =================================================

            {
                "order": 29,
                "section": 5,
                "type": GrammarExercise.Type.BUILD,
                "prompt":
                    "Собери предложение: «Она хороший учитель».",
                "options": [
                    "She",
                    "is",
                    "a",
                    "good",
                    "teacher",
                ],
                "answer": "She is a good teacher",
                "explanation":
                    "Артикль ставится перед всей группой: "
                    "a good teacher.",
            },

            {
                "order": 30,
                "section": 5,
                "type": GrammarExercise.Type.FILL,
                "prompt": "It is ___ old house.",
                "options": [],
                "answer": "an",
                "explanation":
                    "Old начинается с гласного звука, "
                    "поэтому используем an.",
            },


            # =================================================
            # VIDEO 6 — Когда A / AN не используются
            # =================================================

            {
                "order": 31,
                "section": 6,
                "type": GrammarExercise.Type.BUILD,
                "prompt":
                    "Собери правильное предложение с water.",
                "options": [
                    "We",
                    "need",
                    "some",
                    "water",
                ],
                "answer": "We need some water",
                "explanation":
                    "Water — неисчисляемое существительное. "
                    "A/an здесь не используются.",
            },

            {
                "order": 32,
                "section": 6,
                "type": GrammarExercise.Type.FILL,
                "prompt": "I need ___ information.",
                "options": [],
                "answer": "some",
                "explanation":
                    "Information — неисчисляемое существительное. "
                    "Используем some.",
            },


            # =================================================
            # VIDEO 7 — Сравниваем A и AN
            # =================================================

            {
                "order": 33,
                "section": 7,
                "type": GrammarExercise.Type.BUILD,
                "prompt": "Собери правильное предложение.",
                "options": [
                    "He",
                    "is",
                    "an",
                    "engineer",
                ],
                "answer": "He is an engineer",
                "explanation":
                    "Engineer начинается с гласного звука, "
                    "поэтому используем an.",
            },

            {
                "order": 34,
                "section": 7,
                "type": GrammarExercise.Type.FILL,
                "prompt": "This is ___ useful app.",
                "options": [],
                "answer": "a",
                "explanation":
                    "Useful начинается со звука /j/, "
                    "поэтому используем a.",
            },


            # =================================================
            # VIDEO 8 — Закрепление
            # =================================================

            {
                "order": 35,
                "section": 8,
                "type": GrammarExercise.Type.BUILD,
                "prompt": "Собери правильное предложение.",
                "options": [
                    "She",
                    "is",
                    "an",
                    "English",
                    "teacher",
                ],
                "answer":
                    "She is an English teacher",
                "explanation":
                    "English начинается с гласного звука, "
                    "поэтому используется an.",
            },

            {
                "order": 36,
                "section": 8,
                "type": GrammarExercise.Type.FILL,
                "prompt": "It was ___ unusual idea.",
                "options": [],
                "answer": "an",
                "explanation":
                    "Unusual начинается с гласного звука.",
            },

        ]


        # =================================================
        # FINAL TEST
        # 10 новых вопросов по всему уроку.
        # =================================================

        final_test = [

            {
                "order": 11,
                "prompt":
                    "I bought ___ new phone yesterday.",
                "options": ["a", "an", "some", "—"],
                "answer": "a",
                "explanation":
                    "New начинается с согласного звука.",
            },

            {
                "order": 12,
                "prompt":
                    "She ate ___ orange after lunch.",
                "options": ["a", "an", "some", "—"],
                "answer": "an",
                "explanation":
                    "Orange начинается с гласного звука.",
            },

            {
                "order": 13,
                "prompt":
                    "He is ___ honest person.",
                "options": ["a", "an", "some", "—"],
                "answer": "an",
                "explanation":
                    "В honest буква h не произносится.",
            },

            {
                "order": 14,
                "prompt":
                    "She studies at ___ European university.",
                "options": ["a", "an", "some", "—"],
                "answer": "a",
                "explanation":
                    "European начинается со звука /j/.",
            },

            {
                "order": 15,
                "prompt":
                    "We need ___ information about the course.",
                "options": [
                    "a",
                    "an",
                    "some",
                    "an information",
                ],
                "answer": "some",
                "explanation":
                    "Information неисчисляемое.",
            },

            {
                "order": 16,
                "prompt":
                    "She is ___ excellent doctor.",
                "options": ["a", "an", "some", "—"],
                "answer": "an",
                "explanation":
                    "Excellent начинается с гласного звука.",
            },

            {
                "order": 17,
                "prompt":
                    "I saw ___ small dog near the house.",
                "options": ["a", "an", "some", "—"],
                "answer": "a",
                "explanation":
                    "Small начинается с согласного звука.",
            },

            {
                "order": 18,
                "prompt":
                    "It was ___ unusual idea.",
                "options": ["a", "an", "some", "—"],
                "answer": "an",
                "explanation":
                    "Unusual начинается с гласного звука.",
            },

            {
                "order": 19,
                "prompt":
                    "He waited for ___ hour.",
                "options": ["a", "an", "some", "—"],
                "answer": "an",
                "explanation":
                    "Hour начинается с гласного звука.",
            },

            {
                "order": 20,
                "prompt":
                    "Choose the correct phrase.",
                "options": [
                    "a useful app",
                    "an useful app",
                    "a useful apps",
                    "an useful apps",
                ],
                "answer": "a useful app",
                "explanation":
                    "Useful начинается со звука /j/.",
            },

        ]


        all_exercises = (
            training
            +
            final_test
        )


        for data in all_exercises:

            if data.get("section") is not None:

                section = (
                    section_objects[
                        data["section"]
                    ]
                )

            else:

                section = None


            GrammarExercise.objects.update_or_create(
                lesson=lesson,
                order=data["order"],
                defaults={
                    "section":
                        section,

                    "exercise_type":
                        data.get(
                            "type",
                            GrammarExercise.Type.CHOICE,
                        ),

                    "prompt":
                        data["prompt"],

                    "options":
                        data["options"],

                    "correct_answer":
                        data["answer"],

                    "explanation":
                        data["explanation"],

                    "is_published":
                        True,
                },
            )


        training_orders = [
            data["order"]
            for data in training
        ]

        final_test_orders = [
            data["order"]
            for data in final_test
        ]

        GrammarExercise.objects.filter(
            lesson=lesson,
            section__isnull=False,
        ).exclude(
            order__in=training_orders,
        ).delete()

        GrammarExercise.objects.filter(
            lesson=lesson,
            section__isnull=True,
        ).exclude(
            order__in=final_test_orders,
        ).delete()

        self.stdout.write(
            self.style.SUCCESS(
                "✅ A1 Lesson 1 seeded: "
                "Артикли A и AN"
            )
        )

        self.stdout.write(
            f"Sections: "
            f"{lesson.sections.count()}"
        )

        self.stdout.write(
            f"Exercises: "
            f"{lesson.exercises.count()}"
        )
