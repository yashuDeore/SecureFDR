import re
import subprocess
import sys

import pytest

from app.core.config import REPO_ROOT
from app.security import totp


@pytest.mark.parametrize("seconds,code", [(59, "287082"), (1111111109, "081804"), (1111111111, "050471"),
                                          (1234567890, "005924"), (2000000000, "279037"), (20000000000, "353130")])
def test_matches_the_published_rfc_6238_examples(seconds, code):
    assert totp.code_at(b"12345678901234567890", seconds // 30) == code


def test_a_missing_key_is_added_without_touching_the_rest(tmp_path):
    """generate_env.py runs on every start, so it must never change an existing value."""
    (tmp_path / "backend" / "scripts").mkdir(parents=True)
    script = tmp_path / "backend" / "scripts" / "generate_env.py"
    script.write_text((REPO_ROOT / "backend/scripts/generate_env.py").read_text(encoding="utf-8"), encoding="utf-8")
    env = tmp_path / ".env"
    env.write_text("DB_PASSWORD=keep-me\nJWT_SECRET=x", encoding="utf-8")
    for _ in range(2):
        assert subprocess.run([sys.executable, script], capture_output=True).returncode == 0
    assert re.fullmatch(r"DB_PASSWORD=keep-me\nJWT_SECRET=x\nMFA_KEY=[\w-]{64}\n", env.read_text(encoding="utf-8"))
