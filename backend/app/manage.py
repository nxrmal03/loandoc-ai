"""Admin commands, run from backend/:

    python -m app.manage reset-password someone@example.com
    python -m app.manage check-models
    python -m app.manage download-model
"""
import argparse
import getpass
import sys

from langchain_core.messages import HumanMessage

from app.core.config import settings


def reset_password(email: str) -> int:
    from app.core.dependencies import get_auth_service

    password = getpass.getpass("New password (10 characters or more): ")
    if len(password) < 10:
        print("That password is too short.")
        return 1
    if len(password) > 200:  # sign-in refuses anything longer
        print("That password is too long.")
        return 1
    if not get_auth_service().set_password(email, password):
        print("No account has that email.")
        return 1
    print("Password changed. The user has been signed out everywhere.")
    return 0


def check_models() -> int:
    """Call each configured model once, to prove that the key and names work."""
    from app.services.llm import build_chat_model, build_embeddings

    def ask(name: str):
        return lambda: build_chat_model(name).invoke([HumanMessage(content="Reply with OK.")])

    checks = {name: ask(name) for name in (settings.answer_model, settings.backup_model)}
    checks["search model (runs on this machine)"] = build_embeddings
    failed = False
    for name, call in checks.items():
        try:
            call()
            print(f"OK      {name}")
        except Exception as exc:
            failed = True
            print(f"FAILED  {name}: {exc.__cause__ or exc}")
    return int(failed)


def download_model() -> int:
    """Fetch the search model ahead of time, for example while deploying."""
    from app.services.llm import build_embeddings

    build_embeddings()
    print(f"The search model is in {settings.model_dir_abs}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.manage")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("reset-password").add_argument("email")
    commands.add_parser("check-models")
    commands.add_parser("download-model")
    args = parser.parse_args()
    if args.command == "reset-password":
        return reset_password(args.email)
    return check_models() if args.command == "check-models" else download_model()


if __name__ == "__main__":
    sys.exit(main())
