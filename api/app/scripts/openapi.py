"""Print the API's OpenAPI schema as JSON (used by `npm run gen:api` in web/)."""

import json

from app.main import app

print(json.dumps(app.openapi()))
