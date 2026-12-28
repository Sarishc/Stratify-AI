"""Write the API contract:  python -m app.openapi ../docs/api/openapi.json"""
import json
import sys

from app.main import app

with open(sys.argv[1], "w", encoding="utf-8") as f:
    f.write(json.dumps(app.openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n")
