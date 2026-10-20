from app.schemas import Plan
from scripts.make_sample_plan import OUT, build


def test_frontend_sample_plan_is_valid_and_up_to_date():
    # If this fails, run `python -m scripts.make_sample_plan` from backend/.
    assert Plan.model_validate_json(OUT.read_text()) == build()
