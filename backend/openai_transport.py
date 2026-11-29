"""Server-side OpenAI Responses API transport. Never expose credentials to clients."""
import json
import urllib.error
import urllib.request


class OpenAIResponsesClient:
    def __init__(self, api_key, model, timeout=180):
        self._api_key = str(api_key or "").strip()
        self.model = str(model or "").strip()
        self.timeout = max(10, min(int(timeout), 600))
        if not self.model:
            raise ValueError("OPENAI_MODEL must not be empty")

    def generate(self, instructions, messages):
        if not self._api_key:
            raise RuntimeError("OpenAI server credential is not configured.")
        clean_messages = []
        for item in messages:
            role = item.get("role")
            if role in ("user", "assistant"):
                content = str(item.get("content", ""))
                if content:
                    clean_messages.append({"role": role, "content": content})
        payload = {
            "model": self.model,
            "instructions": str(instructions),
            "input": clean_messages,
            "store": False,
            "max_output_tokens": 2048,
            "reasoning": {"effort": "medium"}
        }
        request = urllib.request.Request(
            "https://api.openai.com/v1/responses",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": "Bearer " + self._api_key,
                "Content-Type": "application/json",
                "Accept": "application/json"
            },
            method="POST"
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read(4 * 1024 * 1024).decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise RuntimeError("OpenAI API request failed with HTTP " + str(exc.code)) from None
        except (urllib.error.URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError):
            raise RuntimeError("Could not connect to the OpenAI API.") from None
        answer = str(result.get("output_text", "")).strip()
        if not answer:
            parts = []
            for item in result.get("output", []):
                if not isinstance(item, dict) or item.get("type") != "message":
                    continue
                for content in item.get("content", []):
                    if isinstance(content, dict) and content.get("type") == "output_text":
                        parts.append(str(content.get("text", "")))
            answer = "\n".join(parts).strip()
        if not answer:
            raise RuntimeError("OpenAI API returned no text output.")
        return answer
