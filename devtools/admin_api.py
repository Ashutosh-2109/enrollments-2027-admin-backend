"""Serve the admin portal API without exposing student routes.

Run python -m uvicorn devtools.admin_api:app --env-file .env --reload --port 8000
from the repository root. Writes use the configured DynamoDB table.
"""

from app.main import create_app

app = create_app(include_student_routes=False)
