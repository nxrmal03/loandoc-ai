"""Admin commands, run from backend/:

    python -m app.manage reset-password someone@example.com
    python -m app.manage check-models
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

    checks = {
        settings.primary_llm: lambda: build_chat_model(settings.primary_llm).invoke(
            [HumanMessage(content="Reply with OK.")]
        ),
        settings.fallback_llm: lambda: build_chat_model(settings.fallback_llm).invoke(
            [HumanMessage(content="Reply with OK.")]
        ),
        settings.embedding_model: lambda: build_embeddings().embed_query("test"),
    }
    failed = False
    for name, call in checks.items():
        try:
            call()
            print(f"OK      {name}")
        except Exception as exc:
            failed = True
            print(f"FAILED  {name}: {exc.__cause__ or exc}")
    return int(failed)


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.manage")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("reset-password").add_argument("email")
    commands.add_parser("check-models")
    args = parser.parse_args()
    return reset_password(args.email) if args.command == "reset-password" else check_models()


if __name__ == "__main__":
    sys.exit(main())
