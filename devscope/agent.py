from __future__ import annotations

import os
import json
from enum import Enum
from typing import Dict, Optional



class AgentTask(str, Enum):
    DAILY_REPORT = "daily_report"
    GOAL_COACHING = "goal_coaching"
    COMMAND_ANALYSIS = "command_analysis"
    QNA = "qna"


class CopilotAgent:
    def __init__(self) -> None:
        self.mode = os.environ.get("DEVSCOPE_AI_MODE", "off").lower()
        self.model = os.environ.get("DEVSCOPE_AI_MODEL")
        self.cli_path = os.environ.get("COPILOT_CLI_PATH")

    def run(self, task: AgentTask, snapshot: Dict, user_input: Optional[str] = None) -> str:
        if self.mode in {"sdk", "auto"}:
            return "Copilot agent is coming soon."
        if self.mode == "mock":
            return self._mock_response(task, snapshot, user_input)
        return (
            "Copilot agent is coming soon. Set DEVSCOPE_AI_MODE=mock for demo responses."
        )

    async def _sdk_response(self, task: AgentTask, snapshot: Dict, user_input: Optional[str]) -> str:
        return "Copilot agent is coming soon."

    def _mock_response(self, task: AgentTask, snapshot: Dict, user_input: Optional[str]) -> str:
        if task == AgentTask.DAILY_REPORT:
            return self._daily_report(snapshot)
        if task == AgentTask.GOAL_COACHING:
            return self._goal_coaching(snapshot)
        if task == AgentTask.COMMAND_ANALYSIS:
            return self._command_analysis(snapshot, user_input)
        return self._qna(snapshot, user_input)

    def _daily_report(self, snapshot: Dict) -> str:
        apps = snapshot.get("apps", {})
        domains = snapshot.get("domains", {})
        commands = snapshot.get("commands", {})
        if not apps and not domains and not commands:
            return "No activity data available for today."
        top_app = next(iter(apps)) if apps else None
        top_domain = next(iter(domains)) if domains else None
        top_command = next(iter(commands)) if commands else None
        parts = ["Mock Copilot summary:"]
        if top_app:
            parts.append(f"- Primary app: {top_app}.")
        if top_domain:
            parts.append(f"- Top domain: {top_domain}.")
        if top_command:
            parts.append(f"- Most used command: {top_command}.")
        return "\n".join(parts)

    def _goal_coaching(self, snapshot: Dict) -> str:
        goals = snapshot.get("goals", [])
        if not goals:
            return "No active goals to analyze."
        return "Mock Copilot coaching: keep steady pace on your active goals."

    def _command_analysis(self, snapshot: Dict, user_input: Optional[str]) -> str:
        if not user_input:
            return "No command specified for analysis."
        commands = snapshot.get("commands", {})
        if user_input not in commands:
            return f"No usage recorded for '{user_input}' today."
        count = commands[user_input].get("count", 0)
        return f"Mock Copilot analysis: '{user_input}' used {count} times today."

    def _qna(self, snapshot: Dict, user_input: Optional[str]) -> str:
        if not user_input:
            return "No question provided."
        if not snapshot.get("apps"):
            return "Not enough data to answer that question today."
        return f"Mock Copilot answer based on today's snapshot: {user_input}"


def _system_prompt() -> str:
    return (
        "You are DevScope Copilot. Use only the provided snapshot data. "
        "Never invent or infer missing data. Be concise and engineer-focused. "
        "If data is missing, say so explicitly."
    )


def _build_prompt(task: AgentTask, snapshot: Dict, user_input: Optional[str]) -> str:
    task_lines = {
        AgentTask.DAILY_REPORT: "Task: Provide a daily activity summary.",
        AgentTask.GOAL_COACHING: "Task: Analyze goal progress and pacing.",
        AgentTask.COMMAND_ANALYSIS: "Task: Analyze command usage patterns.",
        AgentTask.QNA: "Task: Answer the user's question using snapshot data only.",
    }
    parts = [
        task_lines.get(task, "Task: Provide analysis."),
        "",
        "Snapshot (JSON):",
        json.dumps(snapshot, indent=2, sort_keys=True),
    ]
    if user_input:
        parts.extend(["", f"User input: {user_input}"])
    return "\n".join(parts)
