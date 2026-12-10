"""Settings are built once from the first test file imported, so env every file needs goes here."""
import os

os.environ.setdefault("SUPER_ADMIN_PASSWORD", "op-pw")
