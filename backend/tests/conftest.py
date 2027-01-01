import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["SESSION_SECRET"] = "test"
os.environ["ADMIN_PASSWORD"] = "test-password"
os.environ["CITY_KEY"] = "test-key"
os.environ["GROQ_API_KEY"] = os.environ["GEMINI_API_KEY"] = ""
