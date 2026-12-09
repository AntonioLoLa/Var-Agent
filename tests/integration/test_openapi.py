import json

from var_agent.api.app import create_app
from var_agent.config import PROJECT_ROOT


def test_exported_openapi_spec_is_current():
    exported = json.loads((PROJECT_ROOT / "docs" / "openapi.json").read_text(encoding="utf-8"))
    assert exported == create_app().openapi(), "run `make openapi` and commit docs/openapi.json"
