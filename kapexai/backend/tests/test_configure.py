import httpx
from dotenv import dotenv_values

from app import configure

MODELS = {"object": "list", "data": [{"id": "llama-3.3-70b-versatile"}, {"id": "other-model"}]}


def serve(status=200, body=None, seen=None):
    def handler(request):
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=body if body is not None else MODELS)
    return httpx.Client(transport=httpx.MockTransport(handler))


def run(tmp_path, answers, secret="gsk_secret", client=None):
    said, answers = [], list(answers)
    code = configure.main(ask=lambda _: answers.pop(0), ask_secret=lambda _: secret, say=said.append,
                          env_file=tmp_path / ".env", client=client or serve())
    return code, "\n".join(said), dotenv_values(tmp_path / ".env")


def test_groq_is_the_default_and_keeps_other_settings(tmp_path):
    (tmp_path / ".env.example").write_text("KAPEXAI_DEFAULT_HOME=IND\nKAPEXAI_LLM_API_KEY=\n")
    code, out, env = run(tmp_path, ["", ""])
    assert code == 0
    assert env["KAPEXAI_LLM_PROVIDER"] == "openai_compatible"
    assert env["KAPEXAI_LLM_BASE_URL"] == "https://api.groq.com/openai/v1"
    assert env["KAPEXAI_LLM_API_KEY"] == "gsk_secret"
    assert env["KAPEXAI_MODEL"] == "llama-3.3-70b-versatile"
    assert env["KAPEXAI_DEFAULT_HOME"] == "IND"  # untouched
    assert "You're ready" in out


def test_existing_lines_are_replaced_not_duplicated(tmp_path):
    (tmp_path / ".env").write_text("KAPEXAI_LLM_API_KEY=old\nANTHROPIC_API_KEY=keep-me\n")
    run(tmp_path, ["1", ""])
    text = (tmp_path / ".env").read_text()
    assert text.count("KAPEXAI_LLM_API_KEY=") == 1 and "old" not in text
    assert "ANTHROPIC_API_KEY=keep-me" in text


def test_the_key_is_never_printed_and_is_sent_only_as_a_header(tmp_path):
    seen = []
    _, out, _ = run(tmp_path, ["1", ""], client=serve(seen=seen))
    assert "gsk_secret" not in out
    assert seen[0].headers["Authorization"] == "Bearer gsk_secret"
    assert str(seen[0].url) == "https://api.groq.com/openai/v1/models"


def test_rejected_key_is_reported(tmp_path):
    code, out, _ = run(tmp_path, ["1", ""], client=serve(status=401, body={"error": "bad"}))
    assert code == 0 and "rejected" in out


def test_unknown_model_lists_the_ones_offered(tmp_path):
    _, out, env = run(tmp_path, ["1", "retired-model"])
    assert env["KAPEXAI_MODEL"] == "retired-model"
    assert "not offered" in out and "llama-3.3-70b-versatile" in out


def test_ollama_needs_no_key(tmp_path):
    asked = []
    said, answers = [], ["2", ""]
    configure.main(ask=lambda _: answers.pop(0), ask_secret=lambda p: asked.append(p) or "",
                   say=said.append, env_file=tmp_path / ".env",
                   client=serve(body={"data": [{"id": "llama3.1"}]}))
    env = dotenv_values(tmp_path / ".env")
    assert asked == []
    assert (env["KAPEXAI_LLM_BASE_URL"], env["KAPEXAI_LLM_API_KEY"], env["KAPEXAI_MODEL"]) == (
        "http://localhost:11434/v1", "", "llama3.1")


def test_ollama_not_running_is_reported(tmp_path):
    def handler(request):
        raise httpx.ConnectError("refused", request=request)
    _, out, _ = run(tmp_path, ["2", ""], client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert "Could not reach" in out


def test_claude(tmp_path):
    _, out, env = run(tmp_path, ["3", ""], secret="sk-ant-x")
    assert (env["KAPEXAI_LLM_PROVIDER"], env["ANTHROPIC_API_KEY"]) == ("anthropic", "sk-ant-x")


def test_empty_key_changes_nothing(tmp_path):
    (tmp_path / ".env").write_text("KAPEXAI_DEFAULT_HOME=IND\n")
    code, out, env = run(tmp_path, ["1"], secret="  ")
    assert code == 1 and "nothing was changed" in out
    assert env == {"KAPEXAI_DEFAULT_HOME": "IND"}


def test_bad_choice(tmp_path):
    code, out, _ = run(tmp_path, ["7"])
    assert code == 2 and "1, 2 or 3" in out
