import re

import pytest
from fastapi.testclient import TestClient

from app import ask, main, reader
from app.draft import DraftStep, PlanDraft
from app.generator import build_prompt
from app.intake import CATEGORY_QUESTION, DIRECTIONS, PRODUCT_QUESTION
from app.language import HINDI, WRITE_IN, tr
from app.main import app, get_pipeline
from app.pipeline import FETCH_FAILED_GAP, OutOfScope
from app.planner import HOME_GAP, PRODUCT_GAP, SERVICE_GAP, build_intent
from app.reader import Reading
from app.schemas import DEFAULT_DISCLAIMER, HOME_DISCLAIMER
from app.verifier import (
    DEFAULT_TITLE,
    FRAMEWORK_TITLES,
    STEP_TITLES,
    VerificationReport,
    keep_sentences,
    problems,
    verify,
)
from tests.fakes import REFERENCE, FakeReader, good_draft, pipeline

DEVANAGARI = re.compile(r"[ऀ-ॿ]")

# Every fixed English text a Hindi user can see. A new one must get a Hindi version.
SHOWN = [
    *(o.label for o in DIRECTIONS),
    reader.DECLINED_REASON, reader.OUTSIDE_INDIA_REASON, ask.NO_ANSWER, ask.OFF_TOPIC,
    PRODUCT_QUESTION, CATEGORY_QUESTION, PRODUCT_GAP, SERVICE_GAP, HOME_GAP, FETCH_FAILED_GAP,
    DEFAULT_DISCLAIMER, HOME_DISCLAIMER,
    DEFAULT_TITLE, *STEP_TITLES.values(), *FRAMEWORK_TITLES.values(),
    main.UNAVAILABLE, main.NO_CODE_LISTS, main.PLAN_FAILED,
]


@pytest.mark.parametrize("text", SHOWN)
def test_every_shown_text_has_a_hindi_version(text):
    assert DEVANAGARI.search(tr(text, "hi")), text
    assert tr(text, "en") == text


def test_hindi_texts_carry_no_numbers():
    for english, hindi in HINDI.items():
        assert not re.search(r"\d", hindi), english


def test_unknown_text_stays_as_it_is():
    assert tr("Exports to United Arab Emirates", "hi") == "Exports to United Arab Emirates"


# ---------- the number rule in Hindi ----------

@pytest.mark.parametrize("text", [
    "इसमें दो लाख रुपये लगेंगे।",
    "पाँच हज़ार पैकेट बिकते हैं।",
    "पाँच हजार पैकेट बिकते हैं।",
    "बाज़ार दस करोड़ का है।",
    "बाज़ार दस करोड़ का है।",  # the one-code-point ड़
    "मुनाफ़ा बीस प्रतिशत है।",
    "मुनाफ़ा दस फ़ीसदी है।",
    "५ दुकानों से बात करें।",  # Devanagari digit
])
def test_hindi_amounts_are_caught(text):
    assert any("number not backed by a fact" in r for r in problems(text, {}))


@pytest.mark.parametrize("text", ["तीन दुकानों से बात करें।", "अरब देशों में भी माँग है।",
                                  "निर्यात {f1} रहा।"])
def test_ordinary_hindi_is_kept(text):
    from tests.test_trends import FACTS
    assert problems(text, FACTS) == []


def test_hindi_sentences_are_checked_one_by_one():
    report = VerificationReport()
    kept = keep_sentences("पहले FSSAI रजिस्ट्रेशन लें। इसमें दो लाख लगेंगे। फिर पैकेट बनवाएँ।", {}, "summary", report)
    assert kept == "पहले FSSAI रजिस्ट्रेशन लें। फिर पैकेट बनवाएँ।"
    assert len(report.lost) == 1


# ---------- the language flows through ----------

def reading(**fields):
    base = {"in_scope": True, "reason": "", "direction": "local", "product": "papad",
            "home_country": "", "counterpart_country": ""}
    return Reading(**{**base, **fields})


def test_the_plan_prompt_asks_for_the_language():
    intent = build_intent("papad", reading(), REFERENCE, language="hi")
    assert build_prompt(intent, {}, []).endswith(WRITE_IN["hi"])
    assert build_prompt(build_intent("papad", reading(), REFERENCE), {}, []).endswith(WRITE_IN["en"])


def test_questions_are_asked_in_hindi():
    p, *_ = pipeline(reader=FakeReader(direction="unknown", product="papad"))
    (question,) = p.intake("papad ka business", language="hi").questions
    assert question.text == "आप कहाँ बेचना चाहते हैं?"
    assert all(DEVANAGARI.search(o.label) for o in question.options)
    assert [o.value for o in question.options] == ["local", "national", "export", "import"]


def test_trade_questions_translate_their_own_words_not_comtrade_names():
    p, *_ = pipeline(reader=FakeReader(product="basmati rice", counterpart_country=""))
    product, market = p.intake("export basmati rice", language="hi").questions
    assert DEVANAGARI.search(product.text) and DEVANAGARI.search(product.options[-1].label)
    assert "(HS 100630)" in product.options[2].label and not DEVANAGARI.search(product.options[2].label)
    assert DEVANAGARI.search(market.options[0].label) and not DEVANAGARI.search(market.options[1].label)


def test_a_hindi_plan():
    p, _, gen, _ = pipeline(good_draft("FSSAI रजिस्ट्रेशन लें।"), reader=FakeReader(direction="local"))
    plan = p.run("papad business", language="hi").plan
    assert plan.language == "hi" and gen.calls[0]["intent"].language == "hi"
    assert plan.disclaimers == [tr(HOME_DISCLAIMER, "hi")]


def test_code_gaps_and_the_scope_note_are_translated():
    p, _, gen, _ = pipeline(good_draft("Talk to buyers."), reader=FakeReader(product="", counterpart_country="ARE"))
    p.run("export to the UAE", language="hi")
    assert gen.calls[0]["gaps"] == [tr(PRODUCT_GAP, "hi")]
    p, *_ = pipeline(good_draft(), reader=FakeReader(product="fresh mangoes", counterpart_country="ARE"))
    note = p.run("export mangoes to the UAE", language="hi").plan.disclaimers[0]
    assert note.startswith("व्यापार के आँकड़े HS कोड 080450") and note.endswith(tr("That can be broader than your product.", "hi"))


def test_out_of_scope_reasons_are_translated():
    p, *_ = pipeline(good_draft(), reader=FakeReader(home_country="PAK"))
    with pytest.raises(OutOfScope) as e:
        p.run("export mangoes from Pakistan", language="hi")
    assert e.value.reason == tr(reader.OUTSIDE_INDIA_REASON, "hi")


def test_fallback_titles_are_translated():
    d = PlanDraft(title="Plan for {f1}", insufficient_data=[], steps=[DraftStep(id="s1", title="Get {f1}", kind="legal",
                                                         description="FSSAI रजिस्ट्रेशन लें।")])
    plan, _ = verify(d, {}, query="papad", direction="local", language="hi")
    assert (plan.title, plan.steps[0].title) == (tr(DEFAULT_TITLE, "hi"), tr(STEP_TITLES["legal"], "hi"))


def test_the_api_takes_a_language():
    p, *_ = pipeline(reader=FakeReader(direction="unknown", product="papad"))
    app.dependency_overrides[get_pipeline] = lambda: p
    try:
        body = TestClient(app).post("/intake", json={"query": "papad business", "language": "hi"}).json()
        assert body["questions"][0]["text"] == "आप कहाँ बेचना चाहते हैं?"
        assert TestClient(app).post("/intake", json={"query": "papad business", "language": "fr"}).status_code == 422
    finally:
        app.dependency_overrides.clear()
