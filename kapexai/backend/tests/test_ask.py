import pytest
from fastapi.testclient import TestClient

from app.ask import (
    NO_ANSWER,
    OFF_TOPIC,
    THIN_ANSWER,
    AnswerDraft,
    FollowUp,
    Turn,
    build_prompt,
)
from app.llm import BadOutputError, LLMError, RefusalError
from app.main import app, get_follow_up
from app.reader import DECLINED_REASON
from scripts.make_sample_plan import build

# NOTE: the sample plan holds made-up numbers.
PLAN = build()


class ScriptedLLM:
    """Returns (or raises) the given outcomes in order and records the prompts."""

    def __init__(self, *outcomes):
        self.outcomes, self.prompts = list(outcomes), []

    def parse(self, *, prompt, output_format, **kwargs):
        assert output_format is AnswerDraft
        self.prompts.append(prompt)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def answer(text, in_scope=True):
    return AnswerDraft(in_scope=in_scope, answer=text)


def ask(*outcomes, question="Which market is biggest?", history=None):
    llm = ScriptedLLM(*outcomes)
    return FollowUp(llm, model="m").ask(PLAN, question, history), llm


def test_answer_with_placeholders_is_kept():
    text = "The United Arab Emirates bought {f4}, the most of any country."
    reply, llm = ask(answer(text))
    assert (reply.status, reply.answer) == ("answered", text)
    assert len(llm.prompts) == 1


def test_typed_numbers_are_dropped_and_asked_for_again():
    reply, llm = ask(answer("The UAE bought {f4}. That is 35% of the total."),
                     answer("The UAE bought {f4}, about a third of the total {f1}."))
    assert reply.answer == "The UAE bought {f4}, about a third of the total {f1}."
    assert "That is 35% of the total." in llm.prompts[1]


def test_unknown_facts_are_dropped():
    reply, _ = ask(answer("Duty is {f99}. Check with your clearing agent."),
                   answer("Check with your clearing agent. Duty is {f77}."))
    assert reply.status == "answered"
    assert reply.answer == f"{THIN_ANSWER} Check with your clearing agent."


def test_nothing_left_is_no_answer():
    reply, _ = ask(answer("Freight costs 2 dollars a kilo."), answer("About 3 dollars."))
    assert (reply.status, reply.answer) == ("no_answer", NO_ANSWER)


def test_off_topic_is_declined_politely():
    text = "I can help with your mango export plan, not with poems."
    reply, _ = ask(answer(text, in_scope=False), question="Write me a poem")
    assert (reply.status, reply.answer) == ("out_of_scope", text)
    reply, _ = ask(answer("I won't do 2 things.", in_scope=False))
    assert (reply.status, reply.answer) == ("out_of_scope", OFF_TOPIC)


def test_refusal_is_out_of_scope():
    reply, _ = ask(RefusalError("no"))
    assert (reply.status, reply.answer) == ("out_of_scope", DECLINED_REASON)


def test_bad_output_is_retried():
    reply, llm = ask(BadOutputError("cut off"), answer("Start with step two."))
    assert reply.status == "answered" and "cut off" in llm.prompts[1]


def test_an_answer_cut_down_to_a_pointer_says_why_it_is_short():
    cut = answer("Japan asks for a certificate that takes ten days. Confirm the list with a customs broker.")
    reply, _ = ask(cut, cut)
    assert reply.status == "answered"
    assert reply.answer.startswith("I can't answer that reliably")
    assert reply.answer.endswith("Confirm the list with a customs broker.")


def test_a_pointer_the_model_chose_is_left_alone():
    reply, _ = ask(answer("Check the current fee on the DGFT website."))
    assert reply.answer == "Check the current fee on the DGFT website."


def test_api_failure_is_raised():
    with pytest.raises(LLMError):
        ask(LLMError("no key"))


def test_a_failed_second_try_keeps_the_checked_answer():
    # The first answer lost a sentence; asking again hit the rate limit.
    reply, llm = ask(answer("Apply on the DGFT portal. It takes 2 days."), LLMError("rate limit"))
    assert (reply.status, reply.answer) == ("answered", "Apply on the DGFT portal.")
    assert len(llm.prompts) == 2


def test_prompt_carries_the_plan_facts_history_and_question():
    history = [Turn(question="What first?", answer="Get your exporter code.")]
    prompt = build_prompt(PLAN, "Which documents?", history)
    assert "Get your exporter code" in prompt and "First: Apply for an Importer-Exporter Code" in prompt
    assert "{f4}: Value of India's exports" in prompt and "21 million USD (2024)" in prompt
    assert "Q: What first?\nA: Get your exporter code." in prompt
    assert "Assessment: Promising, with conditions. Worth pursuing if" in prompt
    assert "   Risk: Fresh mangoes spoil fast" in prompt
    assert "<question>\nWhich documents?\n</question>" in prompt
    assert prompt.endswith("</mistakes_to_avoid>\n\nWrite in plain English.")


def test_prompt_lists_the_only_trends_in_the_data():
    # "Is the UAE growing?" must not be answered from the all-countries total.
    prompt = build_prompt(PLAN, "Is the UAE market growing?", [])
    assert ("<changes>\n- {f2} (2023) to {f1} (2024): rose by 15.4%. Value of India's exports of "
            "guavas, mangoes and mangosteens (HS 080450) to all countries\n</changes>") in prompt
    single = PLAN.model_copy(update={"facts": {"f4": PLAN.facts["f4"]}})
    assert "<changes>\n(none: no figure has more than one period)\n</changes>" in build_prompt(single, "Growing?", [])


def _mistakes(prompt):
    return prompt.split("<mistakes_to_avoid>")[1].split("</mistakes_to_avoid>")[0]


def test_the_prompt_lists_the_mistakes_for_the_plan_path():
    assert "DGFT's current notifications" in _mistakes(build_prompt(PLAN, "Any ban?", []))
    local = PLAN.model_copy(update={"direction": "local"})
    rules = _mistakes(build_prompt(local, "Which licences?", []))
    assert "demand" in rules and "DGFT" not in rules


def test_the_answer_follows_the_language():
    assert build_prompt(PLAN, "Which documents?", []).endswith("Write in plain English.")
    assert "simple, everyday Hindi" in build_prompt(PLAN, "Which documents?", [], language="hi")
    hindi_plan = PLAN.model_copy(update={"language": "hi"})
    assert "simple, everyday Hindi" in build_prompt(hindi_plan, "Which documents?", [])


# ---------- POST /ask ----------

@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


def use(*outcomes):
    llm = ScriptedLLM(*outcomes)
    app.dependency_overrides[get_follow_up] = lambda: FollowUp(llm, model="m")
    return llm


def test_ask_endpoint(client):
    use(answer("The UAE bought {f4}."))
    body = {"plan": PLAN.model_dump(mode="json"), "question": "  Which market is biggest?  ",
            "history": [{"question": "What first?", "answer": "Get your exporter code."}]}
    response = client.post("/ask", json=body)
    assert response.status_code == 200
    assert response.json() == {"status": "answered", "answer": "The UAE bought {f4}."}


@pytest.mark.parametrize("question", ["", "hi", "x" * 501])
def test_ask_rejects_bad_questions(client, question):
    use(answer("ok"))
    body = {"plan": PLAN.model_dump(mode="json"), "question": question}
    assert client.post("/ask", json=body).status_code == 422


def test_ask_unavailable_is_503(client):
    use(LLMError("down"))
    response = client.post("/ask", json={"plan": PLAN.model_dump(mode="json"), "question": "What first?"})
    assert response.status_code == 503
