"""Export the citizen schema without starting services or loading credentials."""

import json
from pathlib import Path

from app.core.config import Settings
from app.main import create_app

root = Path(__file__).resolve().parents[3]
schema = create_app(Settings.model_construct(environment="test")).openapi()
schema["paths"] = {key: value for key, value in schema["paths"].items() if "/citizen/" in key}
target = root / "packages/contracts/citizen.openapi.json"
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8", newline="\n")
print("Exported citizen OpenAPI contract; no service connections or credentials used.")
