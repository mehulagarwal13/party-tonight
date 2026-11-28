"""Print the API's OpenAPI schema as JSON (used by `npm run gen:api` in web/)."""

import json
import os

os.environ.setdefault("ENVIRONMENT", "dev")  # only describes the API; never serves requests

from app.main import app  # noqa: E402

print(json.dumps(app.openapi()))
