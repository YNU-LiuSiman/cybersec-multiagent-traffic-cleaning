"""Zero-cost offline LLM replay client backed by recorded JSONL transcripts."""

from __future__ import annotations

import json
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional

from course_project.code.src.control_plane.llm_client import LLMCallResult


class ReplayLLMClient:
    """Drop-in replacement for LLMClient that replays saved transcript responses by `tag`."""

    def __init__(self, transcript_path: Path | str, model: str = "deepseek-v4-1-flash-261017") -> None:
        self.transcript_path = Path(transcript_path)
        self.model = model
        self.total_calls = 0
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self.total_tokens = 0
        self.total_latency_s = 0.0
        self.json_retries = 0
        self._queues: Dict[str, Deque[Dict[str, Any]]] = defaultdict(deque)

        with self.transcript_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                self._queues[str(rec["tag"])].append(rec)

    def chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_choice: Optional[str] = None,
        max_tokens: int = 4096,
        tag: str = "",
    ) -> LLMCallResult:
        del messages, tools, tool_choice, max_tokens
        queue = self._queues.get(tag)
        if not queue:
            raise KeyError(f"Replay transcript exhausted or missing tag '{tag}' in {self.transcript_path}")

        rec = queue.popleft()
        usage = rec.get("usage") or {}
        prompt_tok = int(usage.get("prompt_tokens", 0))
        comp_tok = int(usage.get("completion_tokens", 0))
        tot_tok = int(usage.get("total_tokens", prompt_tok + comp_tok))
        latency_s = float(rec.get("latency_s", 0.0))

        self.total_calls += 1
        if "retry" in tag:
            self.json_retries += 1
        self.total_prompt_tokens += prompt_tok
        self.total_completion_tokens += comp_tok
        self.total_tokens += tot_tok
        self.total_latency_s += latency_s

        content = rec.get("response_content") or ""
        tool_calls = rec.get("response_tool_calls") or []
        return LLMCallResult(
            content=content,
            tool_calls=tool_calls,
            finish_reason=str(rec.get("finish_reason", "")),
            prompt_tokens=prompt_tok,
            completion_tokens=comp_tok,
            total_tokens=tot_tok,
            latency_s=latency_s,
            model=str(rec.get("model", self.model)),
            raw_message={"content": content, "tool_calls": tool_calls},
        )

    def get_usage_summary(self) -> Dict[str, Any]:
        return {
            "total_calls": self.total_calls,
            "total_prompt_tokens": self.total_prompt_tokens,
            "total_completion_tokens": self.total_completion_tokens,
            "total_tokens": self.total_tokens,
            "total_latency_s": round(self.total_latency_s, 3),
            "json_retries": self.json_retries,
            "model": self.model,
        }
