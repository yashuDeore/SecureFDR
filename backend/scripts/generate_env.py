"""Create ../../.env from .env.example with strong random secrets."""
import re
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SECRET_KEYS = ("DB_PASSWORD", "JWT_SECRET", "AUDIT_HMAC_KEY", "SEED_PASSWORD")


def main() -> int:
    target = ROOT / ".env"
    if target.exists():
        print(f"{target} already exists; leaving it unchanged.")
        return 1
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    text = text.split("\n\n", 1)[1]  # drop the "do not fill in" header
    text = re.sub(r"[ \t]+#.*$", "", text, flags=re.M)
    for key in SECRET_KEYS:
        size = 18 if key == "SEED_PASSWORD" else 48
        text = re.sub(rf"^{key}=$", f"{key}={secrets.token_urlsafe(size)}", text, flags=re.M)
    target.write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {target}. The demo accounts' password is SEED_PASSWORD in that file.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
