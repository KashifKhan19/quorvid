"""One-time setup of the owner's admin sign-in. Run it on YOUR computer (never on the server):

    backend\venv\Scripts\python.exe backend\scripts\admin_setup.py

It asks you to choose a password (typed hidden; the app never stores it -- only a scrambled "hash" of it), creates the
secret for your authenticator app, and writes two files in the project folder:
  admin-setup-qr.png        scan this with Google Authenticator / Microsoft Authenticator, then DELETE it
  backend/.env.admin        the two lines the server needs (also gitignored). Upload it, then DELETE it.
"""
import getpass
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.admin_auth import hash_password, new_totp_secret, totp_uri  # noqa: E402


def main() -> None:
    print("\nQuorvid admin setup\n" + "-" * 20)
    while True:
        pw = getpass.getpass("Choose an admin password (at least 14 characters; nothing shows as you type): ")
        if len(pw) < 14:
            print("Too short -- use at least 14 characters (a few random words with a number works well).")
            continue
        if getpass.getpass("Type it again: ") != pw:
            print("They didn't match. Try again.")
            continue
        break

    secret = new_totp_secret()
    env = ROOT / "backend" / ".env.admin"
    env.write_text(f"ADMIN_ENABLED=true\nADMIN_PASSWORD_HASH={hash_password(pw)}\nADMIN_TOTP_SECRET={secret}\n", encoding="utf-8")

    uri = totp_uri(secret)
    try:
        import qrcode

        qr = ROOT / "admin-setup-qr.png"
        qrcode.make(uri).save(qr)
        print(f"\n1) Open the picture and scan it with your authenticator app:\n   {qr}")
    except ImportError:
        print(f"\n1) In your authenticator app choose 'Enter a setup key' and type this key:  {secret}")
    print(f"2) Server settings were written to:\n   {env}")
    print("3) Tell Claude 'admin setup done' -- then delete the picture and that file (they are secrets).\n")


if __name__ == "__main__":
    main()
