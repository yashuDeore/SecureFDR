"""Create ../../.env from .env.example with strong random secrets, or add secrets that a newer version needs."""
import re
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SECRET_KEYS = ("DB_PASSWORD", "JWT_SECRET", "AUDIT_HMAC_KEY", "MFA_KEY", "SEED_PASSWORD")


def main() -> int:
    target = ROOT / ".env"
    if target.exists():
        text = target.read_text(encoding="utf-8")
        if not re.search(r"^MFA_KEY=", text, flags=re.M):
            with target.open("a", encoding="utf-8", newline="\n") as f:
                f.write(("" if text.endswith("\n") else "\n") + f"MFA_KEY={secrets.token_urlsafe(48)}\n")
            print(f"Added MFA_KEY to {target}.")
        return 0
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
