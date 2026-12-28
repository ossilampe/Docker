"""Benutzerverwaltung auf der Konsole, falls jemand sein Passwort vergessen hat.

    docker exec -it stl-copilot verwaltung benutzer
    docker exec -it stl-copilot verwaltung passwort NAME
    docker exec -it stl-copilot verwaltung verwalter NAME
"""
import argparse
import secrets
import sys

from . import auth, db

# ohne leicht verwechselbare Zeichen wie 0/O und 1/l/I
LETTERS = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def find(name):
    user = db.one("SELECT * FROM users WHERE name=?", name)
    if not user:
        names = ", ".join(u["name"] for u in db.all_("SELECT name FROM users ORDER BY name")) or "keine"
        sys.exit(f"Den Benutzer „{name}“ gibt es nicht. Vorhanden: {names}")
    return user


def reset_password(name):
    """Löscht das Passwort, alle Anmeldungen und alle API-Tokens; liefert ein Einmal-Passwort."""
    user = find(name)
    once = "-".join("".join(secrets.choice(LETTERS) for _ in range(4)) for _ in range(3))
    with db.transaction() as c:
        c.execute("UPDATE users SET pw=?, must_change=1 WHERE id=?", (auth.hash_pw(once), user["id"]))
        c.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
        c.execute("DELETE FROM tokens WHERE user_id=?", (user["id"],))
    return once


def main(argv=None):
    p = argparse.ArgumentParser(prog="verwaltung", description="STL-Copilot: Benutzer auf der Konsole verwalten")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="BEFEHL")
    sub.add_parser("benutzer", help="alle Benutzer anzeigen")
    pw = sub.add_parser("passwort", help="Passwort löschen und ein Einmal-Passwort ausgeben")
    pw.add_argument("name")
    pw.add_argument("--tokens-sperren", action="store_true", help=argparse.SUPPRESS)  # bis 1.7.5, passiert jetzt immer
    ad = sub.add_parser("verwalter", help="Benutzer freigeben und zum Verwalter machen")
    ad.add_argument("name")
    args = p.parse_args(argv)
    db.init()
    if args.cmd == "benutzer":
        rows = db.all_("SELECT * FROM users ORDER BY name COLLATE NOCASE")
        for u in rows:
            notes = ([] if u["active"] else ["gesperrt"]) + (["Einmal-Passwort offen"] if u["must_change"] else [])
            print(f"{u['name']:<24} {u['role']:<12} {', '.join(notes)}".rstrip())
        if not rows:
            print("Noch keine Benutzer. Öffne die Webseite und lege den ersten Zugang an.")
    elif args.cmd == "passwort":
        name = find(args.name)["name"]
        once = reset_password(name)
        print(f"Das Passwort von „{name}“ ist gelöscht, alle Browser und Apps sind abgemeldet.\n\n"
              f"    Einmal-Passwort: {once}\n\n"
              "Beim nächsten Anmelden muss ein neues Passwort vergeben werden.")
        if not db.one("SELECT active FROM users WHERE name=?", name)["active"]:
            print("Achtung: Der Benutzer ist gesperrt. Freigeben unter Einstellungen → Benutzer.")
    else:
        user = find(args.name)
        db.run("UPDATE users SET role='admin', active=1 WHERE id=?", user["id"])
        print(f"„{user['name']}“ ist jetzt Verwalter und freigegeben.")


if __name__ == "__main__":
    main()
