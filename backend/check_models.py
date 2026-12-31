"""
Small helper: list the Groq chat models your API key can use.

Run from the backend folder:
    .venv\\Scripts\\python.exe check_models.py

If GROQ_MODEL in .env stops working (Groq retires models from time to time),
pick a chat model from this list and put its id in .env.
"""

from groq import Groq

from app.config import get_settings


def main() -> None:
    settings = get_settings()
    if not settings.groq_api_key or settings.groq_api_key == "your_groq_api_key_here":
        print("GROQ_API_KEY is missing. Add it to backend/.env first.")
        return

    client = Groq(api_key=settings.groq_api_key)
    models = client.models.list().data

    # Models that are not chat models (speech, safety classifiers) are skipped
    not_chat = ("whisper", "orpheus", "prompt-guard", "safeguard")

    print(f"Current GROQ_MODEL in .env: {settings.groq_model}\n")
    print("Chat models available to your key:")
    for model in sorted(models, key=lambda m: m.id):
        if any(word in model.id.lower() for word in not_chat):
            continue
        info = model.model_dump()
        context = info.get("context_window") or "?"
        print(f"  - {model.id}  (context: {context})")

    print("\nPut one of these ids after GROQ_MODEL= in backend/.env, then restart the server.")


if __name__ == "__main__":
    main()
