import os
import secrets
import tempfile

# Set before the app is imported. The database host and password still come from .env.
os.environ["APP_ENV"] = "test"
os.environ["STORAGE_DIR"] = tempfile.mkdtemp(prefix="securefdr-test-")
os.environ["DB_NAME"] = os.environ.get("TEST_DB_NAME", "securefdr_test")
os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)
os.environ["AUDIT_HMAC_KEY"] = secrets.token_urlsafe(48)
os.environ["MFA_KEY"] = secrets.token_urlsafe(48)
os.environ["COOKIE_SECURE"] = "false"
os.environ["CORS_ORIGINS"] = '["http://localhost:5173"]'
os.environ["ALLOWED_HOSTS"] = '["localhost"]'
