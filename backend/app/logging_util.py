import json
from typing import Any


def _mask(key: str, value: Any) -> Any:
    if not isinstance(value, str) or "key" not in key.lower():
        return value
    if len(value) <= 10:
        return "*" * len(value)
    return f"{value[:6]}...{value[-4:]}"


def log_api_call(
    title: str,
    url: str,
    params: dict[str, Any],
    status_code: int | None = None,
    parsed_json: Any | None = None,
    raw_text: str | None = None,
    error: str | None = None,
) -> None:
    print("=" * 50)
    print(f"[API TEST] {title}")
    print("=" * 50)
    print()
    print("[REQUEST]")
    print(f"URL: {url}")
    print("PARAMETERS:")
    for key, value in params.items():
        print(f"- {key}: {_mask(key, value)}")
    print()

    if error:
        print("[ERROR]")
        print(error)
        print("=" * 50)
        return

    print("[RESPONSE]")
    print(f"HTTP STATUS: {status_code}")
    print()
    if parsed_json is not None:
        print("[JSON RESPONSE]")
        print(json.dumps(parsed_json, ensure_ascii=False, indent=2))
    else:
        print("[RAW RESPONSE] (JSON이 아니거나 파싱에 실패하여 원본 응답을 그대로 출력합니다)")
        print(raw_text)
    print("=" * 50)
