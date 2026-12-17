"""TPAS Form 6 - Student Evaluation of Teachers.

Holds the form content (verbatim from the TPAS Form 6 document), the rating
scale, the qualitative description and the scoring logic. No Streamlit or
database code lives here so it can be tested on its own.
"""
from __future__ import annotations

import re
from datetime import date

# ---------------------------------------------------------------- scale ----
SCALE = [
    (5, "Consistently"),
    (4, "Frequently"),
    (3, "Occasionally"),
    (2, "Rarely"),
    (1, "Very Rarely"),
]
SCALE_LABELS = dict(SCALE)

# Rating equivalent -> qualitative description of a mean (official DBES table).
# (lowest mean in the band, text shown for the rating equivalent, description)
INTERPRETATION = [
    (4.50, "4.50 - 5.00", "OUTSTANDING"),
    (4.00, "4.00 - 4.49", "VERY SATISFACTORY"),
    (3.50, "3.50 - 3.99", "SATISFACTORY"),
    (3.00, "3.00 - 3.49", "NEEDS IMPROVEMENT"),
    (0.00, "2.99 and below", "POOR"),
]


def interpret(mean):
    """Qualitative description for a mean score (None -> dash)."""
    if mean is None:
        return "-"
    r = round(mean + 1e-9, 2)  # means are read to two decimals
    for low, _text, label in INTERPRETATION:
        if r >= low:
            return label
    return INTERPRETATION[-1][2]


# -------------------------------------------------------------- content ----
SECTIONS = [
    {
        "code": "A",
        "title": "KNOWLEDGE OF SUBJECT & TEACHING STYLE",
        "items": [
            "has very good knowledge of the subject he/she teaches.",
            "is organized and prepared for class.",
            "uses learning materials like power point presentations, pictures, "
            "charts, illustrations, etc. to help students understand the lesson.",
            "presents the lesson in an understandable way.",
            "uses clear examples and emphasizes important points in the lesson.",
            "adjusts her ways of teaching to the students’ learning abilities.",
        ],
    },
    {
        "code": "B",
        "title": "INTEREST AND STIMULATION",
        "items": [
            "shows enthusiasm about the subject he teaches.",
            "helps student to think independently.",
            "uses a variety of teaching styles and techniques.",
            "makes sure that class lessons and discussions are interesting, "
            "enjoyable, worthwhile and challenging.",
            "lets students tell him/her what they think or feel about the lesson.",
            "gives favorable and encouraging comments when students give correct "
            "answers or good ideas.",
        ],
    },
    {
        "code": "C",
        "title": "CLASS MANAGEMENT AND ORGANIZATION",
        "items": [
            "speaks fluently and clearly.",
            "starts and ends classes on time.",
            "establishes clear guidelines for quizzes, tests and papers.",
            "promptly informs the students of the results of tests and assignments.",
            "grades students fairly, based on how much they have actually learned "
            "or done.",
            "sees to it that all students obey school rules and regulations.",
            "maintains a reasonable level of order and discipline in class.",
            "makes sure that the classroom is always clean and orderly, shows "
            "proper care for school property.",
        ],
    },
    {
        "code": "D",
        "title": "TEACHER-STUDENT RELATIONS",
        "items": [
            "makes the students feel free to ask questions.",
            "is fair in dealing with students.",
            "is available to students for guidance and assistance even outside "
            "class time.",
            "shows a personal interest in students’ progress and success.",
            "reminds students about proper behavior at all times.",
            "is pleasant, patient, amiable and mild tempered.",
            "reminds students to show respect and care for other people.",
            "reminds students of their responsibilities as good and worthy "
            "members of the community.",
        ],
    },
]

COMMENT_HEADING = (
    "E. Comments and Suggestions for the professional development of the "
    "teacher’s…"
)
COMMENT_FIELDS = [
    ("comment_strategy", "Teaching Strategy"),
    ("comment_classroom", "Classroom Management"),
]

N_ITEMS = sum(len(s["items"]) for s in SECTIONS)  # 28


def numbered_items():
    """Yield (item_no, section_code, text) for all items, numbered 1..28."""
    no = 0
    for sec in SECTIONS:
        for text in sec["items"]:
            no += 1
            yield no, sec["code"], text


# -------------------------------------------------------------- scoring ----
def valid_scores(scores):
    return (
        isinstance(scores, (list, tuple))
        and len(scores) == N_ITEMS
        and all(isinstance(s, int) and not isinstance(s, bool) and 1 <= s <= 5
                for s in scores)
    )


def compute_results(responses):
    """Aggregate a list of responses.

    Each response is a dict with ``scores`` (list of 28 ints) and the two
    comment fields. Returns means per item, per section (A-D) and overall,
    each with its qualitative description, plus every comment verbatim.
    """
    n = len(responses)
    sums = [0] * N_ITEMS
    for r in responses:
        for i, s in enumerate(r["scores"]):
            sums[i] += s

    items = []
    for no, code, text in numbered_items():
        mean = sums[no - 1] / n if n else None
        items.append({"no": no, "section": code, "text": text,
                      "mean": mean, "interpretation": interpret(mean)})

    sections = []
    start = 0
    for sec in SECTIONS:
        k = len(sec["items"])
        mean = sum(sums[start:start + k]) / (n * k) if n else None
        sections.append({"code": sec["code"], "title": sec["title"],
                         "mean": mean, "interpretation": interpret(mean)})
        start += k

    overall = sum(sums) / (n * N_ITEMS) if n else None

    comments = {
        field: [r[field].strip() for r in responses if (r.get(field) or "").strip()]
        for field, _label in COMMENT_FIELDS
    }
    return {
        "n": n,
        "items": items,
        "sections": sections,
        "overall_mean": overall,
        "overall_interpretation": interpret(overall),
        "comments": comments,
    }


# ------------------------------------------------------ comment quality ----
COMMENT_MIN_WORDS = 5
COMMENT_MIN_CHARS = 25
COMMENT_HELP = ("Please write a complete sentence that makes sense "
                f"(at least {COMMENT_MIN_WORDS} words), for example: "
                "\"The teacher explains the lessons clearly and gives good examples.\"")

_WORD_RE = re.compile(r"[^\W\d_]+(?:['\u2019-][^\W\d_]+)*")
_KEYBOARD_ROWS = ("qwertyuiop", "asdfghjkl", "zxcvbnm")
_MASH_4 = ("asdf", "qwer", "zxcv", "hjkl", "uiop", "fghj")


def _keyboard_mash(word):
    w = word.lower()
    if any(m in w for m in _MASH_4):
        return True
    for row in _KEYBOARD_ROWS:
        for r in (row, row[::-1]):
            for i in range(len(r) - 4):
                if r[i:i + 5] in w:
                    return True
    return False


def check_comment(text):
    """Is this comment a real attempt at a sentence? Returns (ok, message).

    It cannot judge meaning, but it rejects one-word answers, repeated words
    or letters, keyboard mashing, numbers/symbols and vowel-less gibberish.
    """
    text = " ".join((text or "").split())
    words = _WORD_RE.findall(text)
    if len(text) < COMMENT_MIN_CHARS or len(words) < COMMENT_MIN_WORDS:
        return False, COMMENT_HELP
    letters = sum(ch.isalpha() for ch in text)
    if letters < 0.7 * len(text.replace(" ", "")):
        return False, "Please use words, not numbers or symbols. " + COMMENT_HELP
    if len({w.lower() for w in words}) < 4:
        return False, "Please do not repeat the same words. " + COMMENT_HELP
    if re.search(r"(.)\1{3,}", text.lower()):
        return False, "Please check your typing. " + COMMENT_HELP
    vowelless = 0
    for w in words:
        lw = w.lower()
        if _keyboard_mash(lw) or re.search(r"[^aeiouy\W\d_]{6,}", lw):
            return False, "Some words do not look like real words. " + COMMENT_HELP
        if len(lw) >= 3 and not re.search(r"[aeiouy]", lw):
            vowelless += 1
    if vowelless > 0.25 * len(words):
        return False, "Some words do not look like real words. " + COMMENT_HELP
    return True, ""


NAME_HELP = ("Please type your full name (first name and last name), "
             "for example: Juan Dela Cruz")
_NAME_RE = re.compile(r"^[^\W\d_]+(?:[ .'\u2019-]+[^\W\d_]+)*\.?$")


def check_student_name(name):
    """Returns (ok, cleaned_name_or_message)."""
    cleaned = " ".join((name or "").split())
    words = cleaned.replace(".", " ").split()
    if len(cleaned) < 5 or len(words) < 2 or not _NAME_RE.match(cleaned):
        return False, NAME_HELP
    if re.search(r"(.)\1{3,}", cleaned.lower()):
        return False, NAME_HELP
    return True, cleaned


def default_sy(today=None):
    """School year such as '2026-2027' (a new SY starts in June)."""
    today = today or date.today()
    start = today.year if today.month >= 6 else today.year - 1
    return f"{start}-{start + 1}"


LEVELS = ["Junior High School", "Senior High School", "College"]

DBES_SCHOOLS = [
    "Saint Louis College of Solano, Inc.",
    "Saint Mary's School of Dupax, Inc.",
    "St. Catherine's School of Bambang, Inc.",
    "St. Jerome's Academy, Inc.",
    "St. Teresita's Academy of Aritao, Inc.",
    "Our Lady of Fatima School of Villaverde, Inc.",
    "Saint Mary's Academy, Inc.",
    "Saint Vincent School, Inc.",
    "Saint Mark's School, Inc.",
    "Saint Joseph School, Inc.",
    "Our Lady of Lourdes School, Inc.",
    "Immaculate Conception Academy, Inc.",
]