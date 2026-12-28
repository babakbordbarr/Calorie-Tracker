"""List the models available on the ChatAI platform and test one.

Usage:
    python check_models.py
    python check_models.py --test-text   <model_id>
    python check_models.py --test-vision <model_id>

The model list from the web UI may use display names ("Gemma 4 31B Instruct")
while the API needs an id ("gemma-4-31b-instruct"). This script prints the ids.
"""

import argparse
import sys

from openai import OpenAI

import config

# A small public image used to check whether a model really accepts images.
TEST_IMAGE = (
    "https://upload.wikimedia.org/wikipedia/commons/thumb/9/91/"
    "Pizza-3007395.jpg/320px-Pizza-3007395.jpg"
)


def get_client() -> OpenAI:
    if not config.CHATAI_BASE_URL or not config.CHATAI_API_KEY:
        sys.exit(
            "Missing credentials.\n"
            "Set CHATAI_BASE_URL and CHATAI_API_KEY in your .env file "
            "(copy .env.example to .env first)."
        )
    return OpenAI(base_url=config.CHATAI_BASE_URL, api_key=config.CHATAI_API_KEY)


def list_models(client: OpenAI) -> None:
    try:
        models = client.models.list()
    except Exception as exc:  # noqa: BLE001 - show the real error to the user
        sys.exit(
            f"Could not list models: {exc}\n\n"
            "Check that CHATAI_BASE_URL ends in /v1 and that the key is valid."
        )

    ids = sorted(m.id for m in models.data)
    print(f"{len(ids)} model(s) available:\n")
    for model_id in ids:
        print("  -", model_id)

    hints = ("vl", "vision", "llava", "gemma", "glm", "deepseek", "gpt-4o", "gemini", "pixtral")
    likely = [i for i in ids if any(h in i.lower() for h in hints)]
    if likely:
        print("\nName hints suggest these *might* accept images:")
        for model_id in likely:
            print("  *", model_id)
    print("\nName hints are only a guess — confirm with --test-vision <id>.")


def test_text(client: OpenAI, model: str) -> None:
    print(f"Testing text model: {model}")
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": "Reply with exactly: OK"}],
        max_tokens=10,
    )
    print("Reply:", resp.choices[0].message.content)


def test_vision(client: OpenAI, model: str) -> None:
    print(f"Testing vision model: {model}")
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "What food is in this image? Answer in one word."},
                    {"type": "image_url", "image_url": {"url": TEST_IMAGE}},
                ],
            }
        ],
        max_tokens=20,
    )
    print("Reply:", resp.choices[0].message.content)


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect ChatAI models.")
    parser.add_argument("--test-text", metavar="MODEL_ID")
    parser.add_argument("--test-vision", metavar="MODEL_ID")
    args = parser.parse_args()

    client = get_client()
    if args.test_text:
        test_text(client, args.test_text)
    elif args.test_vision:
        test_vision(client, args.test_vision)
    else:
        list_models(client)


if __name__ == "__main__":
    main()
