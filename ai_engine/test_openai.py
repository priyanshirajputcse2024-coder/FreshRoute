import os

from openai import OpenAI, OpenAIError


def main():
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise SystemExit("OPENAI_API_KEY not found in .env")

    client = OpenAI(api_key=api_key)
    try:
        response = client.responses.create(
            model=os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
            input="Say Hello FreshRoute AI!",
        )
    except OpenAIError as exc:
        raise SystemExit(f"OpenAI request failed: {exc}") from exc

    print(response.output_text)


if __name__ == "__main__":
    main()