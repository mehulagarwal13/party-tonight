import os
import tempfile

# Real SQLite file (not :memory:) so parallel-request tests exercise real locking.
_dir = tempfile.mkdtemp(prefix="pp-test-")
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_dir}/test.db"
os.environ.setdefault("SUPABASE_URL", "https://test.supabase.co")
