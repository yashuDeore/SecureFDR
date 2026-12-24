"""A small request tool for testing your own local SecureFDR by hand.

It only ever talks to this computer. Every request and reply is saved as evidence, without passwords or tokens.
"""
import base64
import getpass
import http.client
import json
import os
from datetime import datetime
from pathlib import Path

HOST, PORT = "127.0.0.1", int(os.getenv("SECUREFDR_API_PORT", "8000"))
EVIDENCE = Path(__file__).resolve().parents[2] / "lab-evidence"
HELP = """Commands
  login NAME            sign in, for example: login pune.admin
  as NAME               switch to an account you already signed in
  ids                   list the deposits this account can see, with their ids
  get PATH              for example: get /users
  post PATH JSON        for example: post /fdr {"bank_name": "Test"}
  put PATH JSON         delete PATH
  guess NAME COUNT      send wrong passwords, at most 10
  token                 show what is inside your access token
  forge                 replace your token with an unsigned copy
  note TEXT             add your own remark to the evidence file
  exit"""


class Lab:
    def __init__(self):
        self.tokens: dict[str, str] = {}
        self.name = ""
        EVIDENCE.mkdir(exist_ok=True)
        self.file = EVIDENCE / f"{datetime.now():%Y-%m-%d_%H-%M-%S}.txt"

    def say(self, text: str) -> None:
        print(text)
        with self.file.open("a", encoding="utf-8") as f:
            f.write(text + "\n")

    def send(self, method: str, path: str, body: object = None, *, secret: bool = False, quiet: bool = False):
        path = "/api" + path if not path.startswith("/api") else path
        headers = {"Content-Type": "application/json"}
        if self.name in self.tokens and not secret:
            headers["Authorization"] = f"Bearer {self.tokens[self.name]}"
        con = http.client.HTTPConnection(HOST, PORT, timeout=30)
        try:
            con.request(method, path, body if isinstance(body, str) else json.dumps(body) if body else None, headers)
            reply = con.getresponse()
            raw = reply.read().decode("utf-8", "replace")
        finally:
            con.close()
        try:
            data = json.loads(raw)
        except ValueError:
            data = raw
        shown = body if not secret else {**body, "password": "(hidden)"}
        self.say(f"\n[{datetime.now():%H:%M:%S}] {self.name or 'nobody'} > {method} {path}"
                 + (f"\n  sent: {shown if isinstance(shown, str) else json.dumps(shown)}" if shown else ""))
        self.say(f"  reply: {reply.status} {reply.reason}")
        if not quiet:
            safe = {**data, "access_token": "(hidden)"} if isinstance(data, dict) and "access_token" in data else data
            text = json.dumps(safe, indent=2, ensure_ascii=False) if not isinstance(safe, str) else safe
            lines = text.splitlines()
            self.say("\n".join("  " + x for x in lines[:40]) + (f"\n  ... {len(lines) - 40} more lines" if len(lines) > 40 else ""))
        return reply.status, data

    def login(self, name: str) -> None:
        name = name.removesuffix("@example.com")
        password = getpass.getpass(f"Password for {name} (nothing appears while you type): ")
        self.name = name
        status, data = self.send("POST", "/auth/login", {"email": f"{name}@example.com", "password": password},
                                 secret=True, quiet=True)
        if status == 200:
            self.tokens[name] = data["access_token"]
            self.say(f"  signed in as {name}")
        else:
            self.tokens.pop(name, None)
            self.say(f"  {data['error']['message'] if isinstance(data, dict) else data}")

    def guess(self, name: str, count: str) -> None:
        for i in range(min(int(count), 10)):
            body = {"email": f"{name.removesuffix('@example.com')}@example.com", "password": f"wrong guess {i}"}
            status, data = self.send("POST", "/auth/login", body, secret=True, quiet=True)
            self.say(f"  {data['error']['message']}")

    def ids(self) -> None:
        status, data = self.send("GET", "/fdr?page_size=50", quiet=True)
        if status == 200:
            self.say("\n".join(f"  {f['fdr_code']}  {f['id']}  {f['institution']['name']}" for f in data["items"])
                     or "  This account has no deposits.")

    def claims(self) -> dict:
        part = self.tokens[self.name].split(".")[1]
        return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))

    def forge(self) -> None:
        def pack(value):
            return base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()
        self.tokens[self.name] = f"{pack({'alg': 'none', 'typ': 'JWT'})}.{pack(self.claims())}."
        self.say(f"  {self.name} now uses a token that says alg=none and has no signature. Use login to get a real one.")

    def run(self, line: str) -> bool:
        word, _, rest = line.strip().partition(" ")
        word, rest = word.lower(), rest.strip()
        if word in ("exit", "quit"):
            return False
        if word == "login" and rest:
            self.login(rest)
        elif word == "as" and rest in self.tokens:
            self.name = rest
        elif word == "as":
            print(f"Sign in first: login {rest}")
        elif word == "ids":
            self.ids()
        elif word in ("get", "post", "put", "delete") and rest:
            path, _, body = rest.partition(" ")
            self.send(word.upper(), path if path.startswith("/") else "/" + path, body.strip() or None)
        elif word == "guess" and len(rest.split()) == 2 and rest.split()[1].isdigit():
            self.guess(*rest.split())
        elif word in ("token", "forge") and self.name in self.tokens:
            self.forge() if word == "forge" else self.say(json.dumps(self.claims(), indent=2))
        elif word in ("token", "forge"):
            print("Sign in first, for example: login pune.admin")
        elif word == "note":
            self.say(f"  NOTE: {rest}")
        elif word:
            print(HELP)
        return True


def main() -> None:
    lab = Lab()
    print(f"SecureFDR practice lab. Testing only http://{HOST}:{PORT}\n\n{HELP}\n\nEvidence is saved in {lab.file}\n")
    going = True
    while going:
        try:
            going = lab.run(input(f"{lab.name or 'nobody'}> "))
        except (EOFError, KeyboardInterrupt):
            break
        except (OSError, http.client.HTTPException):
            print("Cannot reach SecureFDR. Is the window that says \"SecureFDR is running\" still open?")


if __name__ == "__main__":
    main()
