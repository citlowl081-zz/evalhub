"""Customs gateway target.

The customs agent is not one JSON call. Each trial logs in, opens one agent
case, reads the event stream, and keeps the answer plus the agent log as a trace.
Gold answers never leave EvalHub.

The gateway never sends prompts, raw reasoning or file text. Those stay
uncollected in the trace instead of being filled in.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import html
import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx

from evalhub.adapters.http import EndpointPolicy
from evalhub.domain.models import (
    AgentStep,
    ChatMessage,
    EnvironmentSnapshot,
    ErrorClass,
    ErrorInfo,
    ExecutionStatus,
    FinishReason,
    Span,
    TargetInput,
    TargetObservation,
    ToolCallRecord,
    Trace,
    Usage,
)
from evalhub.protocols.core import SecretResolver, TargetExecutionRequest, TargetRuntime

_HIDDEN_DETAIL_KEYS = {"password", "token", "secret", "authorization", "api_key", "apikey"}
_TOOL_META_KEYS = {
    "phase",
    "planning_seconds",
    "tool_seconds",
    "tool_count",
    "status",
    "tool",
    "stage_id",
    "missing_count",
    "pipeline_started",
}
_TRACE_EVENTS = {"agent_log", "stage_start", "stage_done", "stage_error", "user_prompt"}
STAGE_GROUPS: dict[str, tuple[str, str]] = {
    "report_draft": ("report", "报告生成"),
    "report_polish": ("report", "报告生成"),
    "report_generation": ("report", "报告生成"),
    "screening": ("hard_screening", "硬性筛选"),
}
_TEXT_LIMIT = 2000
_LIST_LIMIT = 20
_KEY_LIMIT = 40
_DEPTH_LIMIT = 6


@dataclass(slots=True)
class CustomsEvent:
    name: str
    data: dict[str, Any]
    at: datetime | None = None
    channel: int | None = None


@dataclass(slots=True)
class CustomsTurn:
    answer: str = ""
    error: str = ""
    case_id: str = ""
    logs: list[dict[str, Any]] = field(default_factory=list)
    events: list[CustomsEvent] = field(default_factory=list)
    report: str = ""
    case_status: str = ""
    report_url: str = ""
    collection_card: dict[str, Any] | None = None
    timings: dict[str, Any] = field(default_factory=dict)
    answer_at: datetime | None = None
    snapshot: dict[str, Any] = field(default_factory=dict)
    artifacts: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class HttpCall:
    name: str
    method: str
    path: str
    started_at: datetime
    ended_at: datetime
    status_code: int | None = None
    input: Any = None
    output: Any = None
    channel: int | None = None


class _SseDecoder:
    def __init__(self, *, stamp: bool, channel: int | None = None) -> None:
        self.stamp = stamp
        self.channel = channel
        self.event_name = ""
        self.data_lines: list[str] = []

    def feed(self, line: str) -> CustomsEvent | None:
        if line.startswith("event:"):
            self.event_name = line[6:].strip()
        elif line.startswith("data:"):
            self.data_lines.append(line[5:].strip())
        elif line == "":
            return self.flush()
        return None

    def flush(self) -> CustomsEvent | None:
        name = self.event_name
        self.event_name = ""
        if not self.data_lines:
            return None
        raw = "\n".join(self.data_lines)
        self.data_lines.clear()
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            return None
        if not isinstance(obj, dict):
            return None
        return CustomsEvent(
            name=name, data=obj, at=_now() if self.stamp else None, channel=self.channel
        )


def parse_customs_sse(body: str) -> CustomsTurn:
    decoder = _SseDecoder(stamp=False)
    events = [event for line in body.splitlines() if (event := decoder.feed(line))]
    if (tail := decoder.flush()) is not None:
        events.append(tail)
    return turn_from_events(events)


def turn_from_events(events: list[CustomsEvent]) -> CustomsTurn:
    turn = CustomsTurn()
    texts: dict[str, str] = {}
    report_parts: list[str] = []
    for event in events:
        data = event.data
        if event.name == "assistant_message":
            message_id = str(data.get("message_id") or "")
            full_text = data.get("full_text")
            if isinstance(full_text, str) and full_text:
                texts[message_id] = full_text
            else:
                texts[message_id] = texts.get(message_id, "") + str(data.get("delta") or "")
            if event.at is not None:
                turn.answer_at = event.at
            if isinstance(data.get("collection_card"), dict):
                turn.collection_card = _clean(data["collection_card"])
            if isinstance(data.get("timings"), dict):
                turn.timings.update(_clean(data["timings"]))
        elif event.name == "report_token":
            report_parts.append(str(data.get("delta") or ""))
        elif event.name == "error":
            turn.error = str(data.get("message") or data.get("detail") or data)
        elif event.name == "final":
            if data.get("case_id") is not None:
                turn.case_id = str(data["case_id"])
            turn.case_status = str(data.get("status") or "")
            turn.report = str(data.get("report_markdown") or "")
            turn.report_url = str(data.get("report_download_url") or "")
        if event.name == "agent_log":
            turn.logs.append(data)
        if event.name in _TRACE_EVENTS:
            turn.events.append(event)
    if not turn.report and report_parts:
        turn.report = "".join(report_parts)
    turn.answer = "\n".join(part for part in texts.values() if part.strip()).strip()
    return turn


def turn_from_messages(messages: list[dict[str, Any]], *, case_id: str) -> CustomsTurn:
    """Rebuild one finished customs case from its stored history."""
    events: list[CustomsEvent] = []
    answers: list[str] = []
    asked = False
    error = ""
    report = ""
    answer_at: datetime | None = None
    for message in messages:
        if not isinstance(message, dict):
            continue
        role = message.get("role")
        event_type = str(message.get("event_type") or "")
        content = str(message.get("content") or "").strip()
        meta = message.get("meta") if isinstance(message.get("meta"), dict) else {}
        at = _time(message.get("created_at"))
        if role == "user" and content:
            asked = True
        elif event_type == "agent_log":
            events.append(
                CustomsEvent(
                    "agent_log",
                    {
                        "id": message.get("id"),
                        "content": content,
                        "log_type": meta.get("log_type") or "info",
                        "category": meta.get("category") or "",
                        "detail": meta.get("detail") or {},
                        "created_at": message.get("created_at"),
                    },
                    at,
                )
            )
        elif event_type in {"stage_start", "stage_done", "stage_error"}:
            events.append(
                CustomsEvent(event_type, {**meta, "summary": meta.get("summary") or content}, at)
            )
        elif event_type == "error" and content:
            error = content
        elif event_type == "report" and content:
            report = content
        elif asked and role == "assistant" and event_type == "text" and content:
            answers.append(content)
            answer_at = at or answer_at
    turn = turn_from_events(events)
    turn.case_id = case_id
    turn.error = error
    turn.report = report
    turn.answer = "\n".join(answers).strip()
    turn.answer_at = answer_at
    return turn


def first_question(messages: list[dict[str, Any]]) -> str:
    for message in messages:
        if isinstance(message, dict) and message.get("role") == "user":
            content = str(message.get("content") or "").strip()
            if content:
                return content
    return ""


def question_text(target_input: TargetInput) -> str:
    if target_input.query and target_input.query.strip():
        return target_input.query.strip()
    parts = [
        message.content.strip()
        for message in target_input.messages
        if message.role == "user" and message.content.strip()
    ]
    return "\n".join(parts)


class _TraceBuilder:
    def __init__(self, turn: CustomsTurn, case_id: str, question: str | None) -> None:
        self.turn = turn
        self.case_id = case_id
        self.question = question
        self.spans: list[Span] = []
        self.steps: list[AgentStep] = []
        self.calls: list[tuple[ToolCallRecord, Span, AgentStep]] = []
        self.pending: list[tuple[ToolCallRecord, Span, AgentStep]] = []
        self.planned: list[tuple[ToolCallRecord, Span, AgentStep]] = []
        self.stages: dict[str, Span] = {}
        self.open_stage: Span | None = None
        self.last_stage: Span | None = None
        self.clock: datetime | None = None

    def tick(self, at: datetime | None) -> datetime:
        if at is not None and (self.clock is None or at >= self.clock):
            self.clock = at
        return at or self.clock or _now()

    def span(
        self,
        span_type: str,
        name: str,
        parent: Span | None,
        at: datetime,
        *,
        kind: str,
        level: str = "DEFAULT",
        **attrs: Any,
    ) -> Span:
        attributes = {key: value for key, value in attrs.items() if value is not None}
        attributes["observationType"] = kind
        attributes["level"] = level
        span = Span(
            span_type=span_type,
            name=(name or span_type)[:120],
            parent_span_id=parent.span_id if parent else None,
            started_at=at,
            ended_at=at if kind == "EVENT" else None,
            attributes=attributes,
        )
        self.spans.append(span)
        return span

    def event(
        self, name: str, parent: Span, at: datetime, *, level: str = "DEFAULT", **attrs: Any
    ) -> Span:
        return self.span("BASE", name, parent, at, kind="EVENT", level=level, **attrs)

    def step(
        self, step_type: str, span: Span, at: datetime, content: str | None, data: dict[str, Any]
    ) -> AgentStep:
        step = AgentStep(
            sequence_no=len(self.steps),
            step_type=step_type,
            span_id=span.span_id,
            status=span.status,
            content=content or None,
            data=data,
            started_at=at,
        )
        self.steps.append(step)
        return step

    def build(
        self, http_calls: list[HttpCall], source: str
    ) -> tuple[Trace, list[ToolCallRecord], list[AgentStep]]:
        turn = self.turn
        known = [event.at for event in turn.events if event.at] + [
            call.started_at for call in http_calls
        ]
        root = self.span(
            "AGENT",
            f"海关会话 {self.case_id}" if self.case_id else "海关会话",
            None,
            min(known) if known else _now(),
            kind="AGENT",
            level="ERROR" if turn.error and not turn.answer else "DEFAULT",
            caseId=self.case_id or None,
            source=source,
            usageCollected=False,
            input=self.question,
            output=turn.answer or turn.report or None,
        )
        self.tick(root.started_at)
        container = root
        streams: dict[int, Span] = {}
        for call in http_calls:
            if call.name in _COLLECT_CALLS:
                continue
            span = self.span(
                "HTTP",
                call.name,
                root,
                call.started_at,
                kind="SPAN",
                level="ERROR" if call.status_code is None or call.status_code >= 400 else "DEFAULT",
                method=call.method,
                path=call.path,
                statusCode=call.status_code,
                input=call.input,
                output=call.output,
            )
            span.ended_at = call.ended_at
            if span.attributes["level"] == "ERROR":
                span.status = "ERROR"
            if call.channel is not None:
                streams[call.channel] = span
                container = span
            self.tick(call.started_at)
        if turn.timings:
            container.attributes["timings"] = turn.timings
        for event in turn.events:
            at = self.tick(event.at)
            handler = getattr(self, f"_on_{event.name}")
            parent = streams.get(event.channel, container) if event.channel else container
            handler(event.data, at, parent)
        self._link_stages()
        for call, span, step in self.pending:
            span.span_type = "BASE"
            span.name = f"计划调用 {call.tool_name}（未执行）"[:120]
            span.ended_at = span.started_at
            span.attributes.pop("toolCallId", None)
            span.attributes["observationType"] = "EVENT"
            span.attributes["level"] = "WARNING"
            step.step_type = "PLAN"
            step.tool_call_id = None
        if turn.answer:
            at = self.tick(turn.answer_at)
            span = self.event("最终回复", container, at, output=turn.answer)
            self.step("FINAL", span, at, turn.answer, {"caseId": self.case_id})
        if turn.report:
            at = self.tick(None)
            self.event(
                "最终报告",
                container,
                at,
                output=report_text(turn.report),
                reportChars=len(turn.report),
                reportDownloadUrl=turn.report_url or None,
                caseStatus=turn.case_status or None,
            )
        ends = [call.ended_at for call in http_calls] + [self.clock or root.started_at]
        root.ended_at = max(ends)
        _close_spans(self.spans)
        tool_calls = []
        for sequence, (call, span, _step) in enumerate(self.calls):
            call.sequence_no = sequence
            call.started_at = span.started_at
            call.ended_at = call.ended_at or span.ended_at
            tool_calls.append(call)
        trace = Trace(
            external_trace_id=self.case_id or None,
            trace_schema="CUSTOM",
            spans=self.spans,
            status="ERROR" if turn.error and not turn.answer else "OK",
        )
        return trace, tool_calls, self.steps

    def _parent(self, detail: dict[str, Any], category: str, at: datetime, container: Span) -> Span:
        stage_id = str(detail.get("stage_id") or "")
        if stage_id:
            span = self._stage(stage_id, None, at, container)
            if span.ended_at is None:
                self.open_stage = span
            return span
        if self.open_stage is not None:
            return self.open_stage
        if category == "analysis" and self.last_stage is not None:
            return self.last_stage
        return container

    def _stage(self, stage_id: str, title: str | None, at: datetime, container: Span) -> Span:
        span = self.stages.get(stage_id) if stage_id else None
        if span is None:
            span = self.span("AGENT", title or stage_id or "分析阶段", container, at, kind="CHAIN")
            span.attributes["stageId"] = stage_id or None
            if stage_id in STAGE_GROUPS:
                group, label = STAGE_GROUPS[stage_id]
                span.attributes["stageGroup"] = group
                span.attributes["stageGroupLabel"] = label
            if stage_id:
                self.stages[stage_id] = span
            self.step("PLAN", span, at, f"开始阶段：{span.name}", {"stageId": stage_id})
        elif title:
            span.name = title[:120]
        return span

    def _on_stage_start(self, data: dict[str, Any], at: datetime, container: Span) -> None:
        stage_id = str(data.get("stage_id") or "")
        span = self._stage(stage_id, str(data.get("title") or "") or None, at, container)
        self.open_stage = span
        span.attributes["input"] = _prune(
            _clean(
                {
                    "计划 Skill": data.get("skills"),
                    "预期 MCP 工具": data.get("expected_mcp_tools"),
                    "参数": data.get("detail"),
                }
            )
        )

    def _on_stage_done(
        self, data: dict[str, Any], at: datetime, container: Span, *, failed: bool = False
    ) -> None:
        stage_id = str(data.get("stage_id") or "")
        span = self._stage(stage_id, str(data.get("title") or "") or None, at, container)
        self.last_stage = span
        span.ended_at = max(at, span.started_at)
        if failed:
            span.status = "ERROR"
            span.attributes["level"] = "ERROR"
            span.attributes["statusMessage"] = str(data.get("summary") or "")[:500] or None
        span.attributes["output"] = _clean(
            {
                "结论": data.get("summary"),
                "调用的工具": data.get("invoked_tools") or data.get("mcp_tools"),
                "明细": data.get("detail"),
            }
        )
        if self.open_stage is span:
            self.open_stage = None

    def _link_stages(self) -> None:
        """Each stage reads what flowed in and what it concluded, not the gateway's raw chatter."""
        by_id = {span.span_id: span for span in self.spans}
        previous: Span | None = None
        for stage in sorted(self.stages.values(), key=lambda item: item.started_at):
            notes = [
                str(span.attributes.get("output") or span.name)
                for span in self.spans
                if span.parent_span_id == stage.span_id
                and span.attributes.get("observationType") == "EVENT"
                and span.attributes.get("level") == "DEFAULT"
            ]
            output = stage.attributes.get("output")
            output = dict(output) if isinstance(output, dict) else {}
            if notes:
                output = {"结论": output.pop("结论", None), "要点": notes[:_LIST_LIMIT], **output}
            stage.attributes["output"] = _prune(output) or None
            if previous is not None:
                upstream = {"阶段": previous.name, "结论": _conclusion(previous)}
            else:
                container = by_id.get(stage.parent_span_id or "")
                upstream = container.attributes.get("input") if container else self.question
            own = stage.attributes.get("input")
            stage.attributes["input"] = (
                _prune({"上游": upstream, **(own if isinstance(own, dict) else {})}) or None
            )
            result = self.turn.snapshot.get(str(stage.attributes.get("stageId") or ""))
            if result:
                stage.attributes["output"] = {
                    **(stage.attributes["output"] or {}),
                    "结构化结果": _clean(result),
                }
            self._fill_only_skill(stage)
            previous = stage
        for item in list(self.planned):
            self.planned.remove(item)
            self._as_plan(*item, reused=False)

    def _fill_only_skill(self, stage: Span) -> None:
        """A stage start only announces planned Skills. One Skill inherits the stage result."""
        announced = [
            span
            for span in self.spans
            if span.parent_span_id == stage.span_id
            and span.attributes.get("plannedSkill") is True
            and not any(item[1] is span for item in self.pending)
        ]
        if len(announced) != 1:
            for span in announced:
                item = self._take_planned(span)
                if item is not None:
                    self._as_plan(*item, reused=False)
            return
        span = announced[0]
        item = self._take_planned(span)
        if item is None:
            return
        output = stage.attributes.get("output")
        if not output or self._same_measured_artifact(item[0].tool_name, stage):
            self._as_plan(*item, reused=bool(output))
            return
        call, span, step = item
        span.attributes["input"] = span.attributes.get("input") or stage.attributes.get("input")
        span.attributes["output"] = output
        span.attributes["resultCollected"] = True
        span.attributes["resultSource"] = "阶段结果（该阶段只调用了这一个 Skill）"
        call.result = {"source": "stage", "conclusion": output.get("结论")}
        if stage.status == "ERROR":
            call.status = "ERROR"
            span.status = "ERROR"
            span.attributes["level"] = "ERROR"
            step.status = "ERROR"
        self.calls.append(item)

    def _take_planned(
        self, span: Span
    ) -> tuple[ToolCallRecord, Span, AgentStep] | None:
        for index, item in enumerate(self.planned):
            if item[1] is span:
                return self.planned.pop(index)
        return None

    def _as_plan(
        self,
        call: ToolCallRecord,
        span: Span,
        step: AgentStep,
        *,
        reused: bool,
    ) -> None:
        """A planned Skill with no result of its own is not a successful tool call."""
        span.span_type = "BASE"
        span.name = f"{'沿用' if reused else '计划调用'} {call.tool_name}"[:120]
        span.attributes.pop("toolCallId", None)
        span.attributes["observationType"] = "EVENT"
        span.attributes["level"] = "DEFAULT"
        span.attributes["output"] = (
            "本阶段沿用已生成的结果，没有重新调用这个 Skill"
            if reused
            else "阶段未返回这个 Skill 的单独结果，结果在阶段结论里"
        )
        step.step_type = "PLAN"
        step.tool_call_id = None

    def _same_measured_artifact(self, tool_name: str, stage: Span) -> bool:
        artifact = _report_artifact(stage)
        if artifact is None:
            return False
        for call, span, _step in self.calls:
            if call.tool_name != tool_name:
                continue
            parent = next(
                (item for item in self.stages.values() if item.span_id == span.parent_span_id),
                None,
            )
            if parent is not None and _same_report(_report_artifact(parent), artifact):
                return True
        return False

    def _on_stage_error(self, data: dict[str, Any], at: datetime, container: Span) -> None:
        self._on_stage_done(data, at, container, failed=True)

    def _on_user_prompt(self, data: dict[str, Any], at: datetime, container: Span) -> None:
        prompt = str(data.get("prompt") or "")
        span = self.event(
            f"追问：{prompt}" if prompt else "追问用户",
            container,
            at,
            level="WARNING",
            input=_clean({"slotId": data.get("slot_id"), "schema": data.get("schema")}),
            output=_clean({"prompt": prompt, "progress": data.get("progress")}),
        )
        self.step("PLAN", span, at, prompt, {"slotId": data.get("slot_id")})

    def _on_agent_log(self, data: dict[str, Any], at: datetime, container: Span) -> None:
        content = str(data.get("content") or "").strip()
        log_type = str(data.get("log_type") or "info")
        category = str(data.get("category") or "")
        detail = _public_detail(data.get("detail"))
        parent = self._parent(detail, category, at, container)
        base = {
            "category": category or None,
            "logType": log_type,
            "logId": str(data["id"]) if data.get("id") is not None else None,
            "gatewayTime": data.get("created_at"),
        }
        failed = log_type == "error" or detail.get("status") in {"error", "failed"}
        if log_type == "tool" and _names_a_tool(detail, content):
            self._tool_log(content, category, detail, failed, parent, at, base)
            return
        if log_type == "thinking":
            span = self.span(
                "LLM",
                content,
                parent,
                at,
                kind="GENERATION",
                output=content,
                detail=detail or None,
                **base,
            )
            span.attributes["promptCollected"] = False
            self.step("LLM", span, at, content, detail)
            return
        level = _log_level(content, log_type, failed)
        span = self.event(
            content or log_type,
            parent,
            at,
            level=level,
            output=content,
            detail=detail or None,
            **base,
        )
        if failed:
            span.status = "ERROR"
            span.attributes["statusMessage"] = content[:500] or None
        if level != "DEBUG":
            self.step("ERROR" if failed else "PLAN", span, at, content, detail)

    def _tool_log(
        self,
        content: str,
        category: str,
        detail: dict[str, Any],
        failed: bool,
        parent: Span,
        at: datetime,
        base: dict[str, Any],
    ) -> None:
        name = _tool_name(detail, category, content)
        arguments = {key: value for key, value in detail.items() if key not in _TOOL_META_KEYS}
        phase = str(detail.get("phase") or "")
        if phase == "after_processing":
            match = next(
                (
                    item
                    for item in self.pending
                    if item[0].tool_name == name and item[0].arguments == arguments
                ),
                None,
            )
            if match is not None:
                self.pending.remove(match)
                call, span, step = match
                self._finish(call, span, step, detail, content, failed, at)
                return
        call = ToolCallRecord(
            tool_call_id=None,
            sequence_no=0,
            tool_name=name,
            arguments=arguments,
            status="ERROR" if failed else "OK",
        )
        span = self.span(
            "TOOL",
            name,
            parent,
            at,
            kind="TOOL",
            level="ERROR" if failed else "DEFAULT",
            input=arguments or None,
            plan=content or None,
            **base,
        )
        call.tool_call_id = span.span_id
        span.attributes["toolCallId"] = span.span_id
        planned_skill = (
            _SKILL_MARKER in content
            and phase not in {"before_processing", "after_processing"}
            and "status" not in detail
        )
        if planned_skill:
            span.attributes["resultCollected"] = False
            span.attributes["plannedSkill"] = True
        step = self.step("TOOL", span, at, content, detail)
        step.tool_call_id = call.tool_call_id
        item = (call, span, step)
        if planned_skill:
            self.planned.append(item)
            return
        if phase == "before_processing":
            self.pending.append(item)
            return
        self.calls.append(item)
        if phase == "after_processing" or "status" in detail:
            self._finish(call, span, step, detail, content, failed, at, record=False)

    def _finish(
        self,
        call: ToolCallRecord,
        span: Span,
        step: AgentStep,
        detail: dict[str, Any],
        content: str,
        failed: bool,
        at: datetime,
        *,
        record: bool = True,
    ) -> None:
        result = {"status": detail.get("status") or ("error" if failed else "success")}
        if content:
            result["message"] = content
        call.result = result
        call.status = "ERROR" if failed else "OK"
        call.ended_at = max(at, span.started_at)
        call.latency_ms = int((call.ended_at - span.started_at).total_seconds() * 1000)
        span.ended_at = call.ended_at
        span.status = "ERROR" if failed else "OK"
        span.attributes["level"] = "ERROR" if failed else "DEFAULT"
        span.attributes["output"] = result
        step.status = span.status
        step.ended_at = call.ended_at
        if record:
            self.calls.append((call, span, step))


def observation_from_turn(
    turn: CustomsTurn,
    *,
    case_id: str,
    source: str = "customs-run",
    question: str | None = None,
    http_calls: list[HttpCall] | None = None,
) -> TargetObservation:
    resolved_case_id = turn.case_id or case_id
    trace, tool_calls, steps = _TraceBuilder(turn, resolved_case_id, question).build(
        http_calls or [], source
    )
    if turn.error and not turn.answer:
        return TargetObservation(
            status=ExecutionStatus.TARGET_FAILED,
            output={"caseId": resolved_case_id} if resolved_case_id else None,
            tool_calls=tool_calls,
            agent_steps=steps,
            trace=trace,
            error=ErrorInfo(
                error_class=ErrorClass.TARGET_EXECUTION,
                code="CUSTOMS_AGENT_ERROR",
                message=turn.error[:500],
            ),
            counts_as_task_failure=True,
            finish_reason=FinishReason.TARGET_ERROR,
            tool_calls_collected=True,
            trace_collected=True,
        )
    if not turn.answer:
        return TargetObservation(
            status=ExecutionStatus.TARGET_FAILED,
            output={"caseId": resolved_case_id} if resolved_case_id else None,
            tool_calls=tool_calls,
            agent_steps=steps,
            trace=trace,
            error=ErrorInfo(
                error_class=ErrorClass.TARGET_EXECUTION,
                code="CUSTOMS_EMPTY_ANSWER",
                message="海关后台没有返回回答",
            ),
            counts_as_task_failure=True,
            finish_reason=FinishReason.TARGET_ERROR,
            tool_calls_collected=True,
            trace_collected=True,
        )
    output: dict[str, Any] = {"answer": turn.answer, "caseId": resolved_case_id, "source": source}
    if turn.report:
        output["report"] = report_text(turn.report)
        output["reportFormat"] = "text"
    if turn.case_status:
        output["caseStatus"] = turn.case_status
    if turn.report_url:
        output["reportDownloadUrl"] = turn.report_url
    if turn.collection_card:
        output["collectionCard"] = turn.collection_card
    prompts = [
        str(event.data.get("prompt")) for event in turn.events if event.name == "user_prompt"
    ]
    if prompts:
        output["pendingInputs"] = prompts
    # Judges read the whole output, so the full report and rosters live in the case's end state.
    state = {
        key: value
        for key, value in (
            {"caseId": resolved_case_id, "report": turn.report, "pipeline": turn.snapshot}
            | turn.artifacts
        ).items()
        if value
    }
    collected = bool(turn.snapshot or turn.artifacts)
    return TargetObservation(
        status=ExecutionStatus.SUCCEEDED,
        output=output,
        messages=[ChatMessage(role="assistant", content=turn.answer)],
        tool_calls=tool_calls,
        agent_steps=steps,
        trace=trace,
        environment_snapshot=EnvironmentSnapshot(state=state) if collected else None,
        usage=Usage(),
        finish_reason=FinishReason.COMPLETED,
        tool_calls_collected=True,
        trace_collected=True,
        environment_snapshot_collected=True if collected else None,
    )


class CustomsGatewayAdapter:
    name = "customs-gateway"

    def __init__(
        self,
        *,
        policy: EndpointPolicy,
        secret_resolver: SecretResolver,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.policy = policy
        self.secret_resolver = secret_resolver
        self.client = client

    def validate_config(self, config: dict[str, Any]) -> list[str]:
        errors = []
        if not config.get("gateway_url"):
            errors.append("gateway_url is required")
        for key in ("username_secret_ref", "password_secret_ref"):
            ref = str(config.get(key) or "")
            if not ref.startswith(("env://", "secret://")):
                errors.append(f"{key} must be an env:// or secret:// reference")
        mode = str(config.get("agent_execution_mode", "")).upper()
        if mode not in {"MOCK", "TEST", "SANDBOX"}:
            errors.append("agent_execution_mode must be MOCK, TEST, or SANDBOX")
        return errors

    async def execute(
        self,
        request: TargetExecutionRequest,
        runtime: TargetRuntime,
    ) -> TargetObservation:
        config = request.target_version.adapter_config
        problems = self.validate_config(config)
        if problems:
            return _failed("CUSTOMS_CONFIG", "；".join(problems))
        gateway = str(config["gateway_url"]).rstrip("/")
        try:
            self.policy.validate(gateway, config)
        except ValueError as exc:
            return _failed("CUSTOMS_ENDPOINT_BLOCKED", str(exc))
        imported_case = request.target_input.options.get("customsCaseId")
        question = question_text(request.target_input)
        if not question and imported_case is None:
            return _failed("CUSTOMS_QUESTION_MISSING", "这条用例没有可以发给海关后台的问题")
        try:
            analysis = _analysis_form(request.target_input)
        except ValueError as exc:
            return _failed("CUSTOMS_ATTACHMENT", str(exc))
        try:
            username = self.secret_resolver.resolve(str(config["username_secret_ref"]))
            password = self.secret_resolver.resolve(str(config["password_secret_ref"]))
        except (KeyError, ValueError) as exc:
            return _failed(
                "CUSTOMS_SECRET_MISSING",
                "Worker 没有海关账号。请在 Worker 环境配置 "
                f"{config['username_secret_ref']} 和 {config['password_secret_ref']}。"
                f" 原因：{exc}",
            )
        timeout = httpx.Timeout(runtime.timeout_seconds)
        client = self.client or httpx.AsyncClient(timeout=timeout, follow_redirects=False)
        owns_client = self.client is None
        calls: list[HttpCall] = []
        try:
            started = _now()
            login = await _post_json(
                client,
                f"{gateway}/api/auth/login",
                {"username": username, "password": password},
                "",
            )
            token = str(login.get("token") or "")
            calls.append(
                HttpCall(
                    "登录",
                    "POST",
                    "/api/auth/login",
                    started,
                    _now(),
                    200,
                    output={"token": "已获取" if token else "没有返回"},
                )
            )
            if not token:
                return _failed("CUSTOMS_LOGIN", "海关登录没有返回 token")
            if imported_case is not None:
                path = f"/api/agent/cases/{imported_case}/messages"
                started = _now()
                history = await _get_json(
                    client, f"{gateway}{path}", {"include_thinking": "false"}, token
                )
                messages = (
                    history.get("messages") if isinstance(history.get("messages"), list) else []
                )
                calls.append(
                    HttpCall(
                        "读取会话记录",
                        "GET",
                        path,
                        started,
                        _now(),
                        200,
                        output={"messages": len(messages)},
                    )
                )
                turn = turn_from_messages(messages, case_id=str(imported_case))
                case = history.get("case") if isinstance(history.get("case"), dict) else {}
                snapshot = case.get("pipeline_snapshot")
                turn.snapshot = snapshot if isinstance(snapshot, dict) else {}
                if turn.snapshot:
                    turn.artifacts = await _collect_artifacts(
                        client, gateway, str(imported_case), turn.snapshot, token, calls
                    )
                return observation_from_turn(
                    turn,
                    case_id=str(imported_case),
                    source="customs-import",
                    question=question or first_question(messages) or None,
                    http_calls=calls,
                )
            started = _now()
            created = await _post_json(
                client, f"{gateway}/api/agent/cases", {"title": "EvalHub评测"}, token
            )
            case_id = created.get("id")
            calls.append(
                HttpCall(
                    "建会话",
                    "POST",
                    "/api/agent/cases",
                    started,
                    _now(),
                    200,
                    input={"title": "EvalHub评测"},
                    output={"caseId": case_id},
                )
            )
            if case_id is None:
                return _failed("CUSTOMS_CASE", "海关后台没有返回会话编号")
            case_path = f"/api/agent/cases/{case_id}"

            async def send(name: str, path: str, shown: Any, **body: Any) -> list[CustomsEvent]:
                channel = len(calls) + 1
                started = _now()
                received = await _stream_events(
                    client, f"{gateway}{path}", token, channel=channel, **body
                )
                calls.append(
                    HttpCall(
                        name,
                        "POST",
                        path,
                        started,
                        _now(),
                        200,
                        input=shown,
                        output={"events": len(received)},
                        channel=channel,
                    )
                )
                events.extend(received)
                return received

            events: list[CustomsEvent] = []
            report = ""
            if analysis is None:
                payload = {"user_message": question, "deep_thinking": False}
                last = await send("对话", f"{case_path}/chat", payload, json_body=payload)
            else:
                fields, attachment = analysis
                form = {
                    "user_message": question,
                    "deep_thinking": "false",
                    "intake_form_data": json.dumps(fields, ensure_ascii=False),
                }
                last = await send(
                    "提交资料",
                    f"{case_path}/submit",
                    {
                        "user_message": question,
                        "intakeForm": fields,
                        "files": [_file_summary(attachment)] if attachment else [],
                    },
                    form=form,
                    files=[("files", attachment)] if attachment else None,
                )
                for reply in ("开始分析", "继续执行", "继续执行"):
                    if _has_event(last, "final") or _has_event(last, "error"):
                        break
                    payload = {"user_message": reply, "deep_thinking": False}
                    last = await send(reply, f"{case_path}/chat", payload, json_body=payload)
            if _has_event(events, "final") and not turn_from_events(events).report:
                report = await _read_report(client, gateway, f"{case_path}/report", token, calls)
            snapshot: dict[str, Any] = {}
            artifacts: dict[str, Any] = {}
            if _has_event(events, "final"):
                snapshot = await _read_snapshot(client, gateway, case_path, token, calls)
                if snapshot:
                    artifacts = await _collect_artifacts(
                        client, gateway, str(case_id), snapshot, token, calls
                    )
        except httpx.HTTPError as exc:
            return _failed("CUSTOMS_HTTP", f"调用海关后台失败：{type(exc).__name__}")
        except RuntimeError as exc:
            return _failed("CUSTOMS_HTTP", str(exc))
        finally:
            if owns_client:
                await client.aclose()
        turn = turn_from_events(events)
        turn.report = turn.report or report
        turn.snapshot = snapshot
        turn.artifacts = artifacts
        closing = turn_from_events(last)
        if closing.answer:
            turn.answer = closing.answer
            turn.answer_at = closing.answer_at
        return observation_from_turn(
            turn,
            case_id=str(case_id),
            question=question,
            http_calls=calls,
        )


def _close_spans(spans: list[Span]) -> None:
    """Give every span an end: its own, the next sibling's start, or its parent's end."""
    by_id = {span.span_id: span for span in spans}
    children: dict[str | None, list[Span]] = {}
    for span in spans:
        parent = span.parent_span_id if span.parent_span_id in by_id else None
        children.setdefault(parent, []).append(span)

    def close(parent_end: datetime | None, siblings: list[Span]) -> None:
        ordered = sorted(siblings, key=lambda item: item.started_at)
        for index, span in enumerate(ordered):
            if span.ended_at is None:
                later = [
                    item.started_at
                    for item in ordered[index + 1 :]
                    if item.started_at > span.started_at
                ]
                end = min(later) if later else parent_end
                span.ended_at = max(end, span.started_at) if end else span.started_at
            close(span.ended_at, children.get(span.span_id, []))

    close(None, children.get(None, []))


_INTAKE_FIELDS = (
    "companyName",
    "productDescription",
    "registeredCountry",
    "businessTypes",
    "creditCode",
    "mainBusiness",
    "keywords",
)
_ATTACHMENT_LIMIT = 20 * 1024 * 1024


def _analysis_form(
    target_input: TargetInput,
) -> tuple[dict[str, Any], tuple[str, bytes, str] | None] | None:
    """Cases that carry the intake form run the whole analysis instead of one chat turn."""
    options = target_input.options
    if not options.get("companyName") or not options.get("productDescription"):
        return None
    fields = {key: options[key] for key in _INTAKE_FIELDS if options.get(key) not in (None, "")}
    report = options.get("auditReport")
    if not isinstance(report, dict) or not report.get("contentBase64"):
        return fields, None
    try:
        content = base64.b64decode(str(report["contentBase64"]), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("审计报告不是有效的 base64") from exc
    if len(content) > _ATTACHMENT_LIMIT:
        raise ValueError("审计报告超过 20 MB")
    expected = str(report.get("sha256") or "")
    if expected and hashlib.sha256(content).hexdigest() != expected:
        raise ValueError("审计报告的 sha256 与用例记录不一致")
    filename = str(report.get("filename") or "audit-report.pdf")
    media_type = str(report.get("mediaType") or "application/pdf")
    return fields, (filename, content, media_type)


def _file_summary(attachment: tuple[str, bytes, str]) -> dict[str, Any]:
    filename, content, media_type = attachment
    return {
        "filename": filename,
        "mediaType": media_type,
        "bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
    }


def _has_event(events: list[CustomsEvent], name: str) -> bool:
    return any(event.name == name for event in events)


_SKILL_MARKER = "调用 Skill:"
_DEBUG_PREFIXES = ("正在", "▶", "✓", "[")


def _log_level(content: str, log_type: str, failed: bool) -> str:
    if failed:
        return "ERROR"
    if log_type in {"warning", "warn"}:
        return "WARNING"
    if content.startswith(_DEBUG_PREFIXES) or content.endswith("…"):
        return "DEBUG"
    return "DEFAULT"


async def _read_report(
    client: httpx.AsyncClient,
    gateway: str,
    path: str,
    token: str,
    calls: list[HttpCall],
) -> str:
    """The final event often carries only a download link; the report body has its own route."""
    started = _now()
    try:
        body = await _get_json(client, f"{gateway}{path}", {}, token)
    except (httpx.HTTPError, RuntimeError) as exc:
        calls.append(
            HttpCall(
                "读取报告", "GET", path, started, _now(), None, output={"error": str(exc)[:300]}
            )
        )
        return ""
    report = str(body.get("report_markdown") or "")
    calls.append(
        HttpCall(
            "读取报告",
            "GET",
            path,
            started,
            _now(),
            200,
            output={"status": body.get("status"), "reportChars": len(report)},
        )
    )
    return report


def report_text(report: str) -> str:
    """The gateway's report is mostly inline-styled HTML tables; keep only what a reader sees."""
    text = re.sub(r"<\s*(br|/p|/div|/h\d|/li)\s*/?>", "\n", report, flags=re.I)
    text = re.sub(r"<\s*/t[dh]\s*>", " | ", text, flags=re.I)
    text = re.sub(r"<\s*/tr\s*>", "\n", text, flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" \| *\n", "\n", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


async def _read_snapshot(
    client: httpx.AsyncClient,
    gateway: str,
    case_path: str,
    token: str,
    calls: list[HttpCall],
) -> dict[str, Any]:
    """Each stage's structured result lives in the case's pipeline snapshot, not in the stream."""
    path = f"{case_path}/messages"
    started = _now()
    try:
        body = await _get_json(
            client, f"{gateway}{path}", {"limit": 1, "include_thinking": "false"}, token
        )
    except (httpx.HTTPError, RuntimeError) as exc:
        calls.append(
            HttpCall(
                "读取阶段结果", "GET", path, started, _now(), None, output={"error": str(exc)[:300]}
            )
        )
        return {}
    case = body.get("case") if isinstance(body.get("case"), dict) else {}
    snapshot = case.get("pipeline_snapshot")
    snapshot = snapshot if isinstance(snapshot, dict) else {}
    calls.append(
        HttpCall(
            "读取阶段结果",
            "GET",
            path,
            started,
            _now(),
            200,
            output={"stages": sorted(snapshot)},
        )
    )
    return snapshot


_COLLECT_CALLS = {
    "读取报告",
    "读取阶段结果",
    "读取定量精筛名单",
    "读取硬性筛选名单",
    "导出报告 PDF",
}
_ROSTERS = (
    ("scoringBoard", "scoring", "scoring-board", "读取定量精筛名单"),
    ("screeningCandidates", "hard_screening", "hard-screening-candidates", "读取硬性筛选名单"),
)


async def _collect_artifacts(
    client: httpx.AsyncClient,
    gateway: str,
    case_id: str,
    snapshot: dict[str, Any],
    token: str,
    calls: list[HttpCall],
) -> dict[str, Any]:
    """Full company rosters and the PDF export; a failed read is recorded, never fatal."""
    artifacts: dict[str, Any] = {}
    for key, stage, route, name in _ROSTERS:
        if stage not in snapshot:
            continue
        path = f"/api/agent/cases/{case_id}/{route}"
        started = _now()
        try:
            body = await _get_json(client, f"{gateway}{path}", {}, token)
        except (httpx.HTTPError, RuntimeError) as exc:
            calls.append(
                HttpCall(name, "GET", path, started, _now(), None, output={"error": str(exc)[:300]})
            )
            continue
        body.pop("preview", None)
        artifacts[key] = body
        rows = body.get("companies") or body.get("initial_candidates") or []
        calls.append(
            HttpCall(name, "GET", path, started, _now(), 200, output={"companies": len(rows)})
        )
    if "report_polish" in snapshot or "report_draft" in snapshot:
        artifacts["reportPdf"] = await _check_pdf(client, gateway, case_id, token, calls)
    return artifacts


async def _check_pdf(
    client: httpx.AsyncClient,
    gateway: str,
    case_id: str,
    token: str,
    calls: list[HttpCall],
) -> dict[str, Any]:
    """There is no object storage yet, so only the export's fingerprint is kept."""
    path = f"/api/dashboard/cases/{case_id}/report.pdf"
    started = _now()
    try:
        response = await client.get(f"{gateway}{path}", headers=_headers(token))
    except httpx.HTTPError as exc:
        result = {"available": False, "reason": type(exc).__name__}
        calls.append(HttpCall("导出报告 PDF", "GET", path, started, _now(), None, output=result))
        return result
    content = response.content
    if response.status_code >= 400 or not content.startswith(b"%PDF"):
        result = {"available": False, "reason": _safe_body(response)}
    else:
        result = {
            "available": True,
            "bytes": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
            "pages": len(re.findall(rb"/Type\s*/Page(?![s\w])", content)) or None,
            "stored": False,
        }
    calls.append(
        HttpCall("导出报告 PDF", "GET", path, started, _now(), response.status_code, output=result)
    )
    return result


def _names_a_tool(detail: dict[str, Any], content: str) -> bool:
    """Gateway result lines also use log_type=tool; only a named tool or skill is a call."""
    if _SKILL_MARKER in content:
        return True
    return any(
        isinstance(detail.get(key), str) and detail[key].strip()
        for key in ("tool", "name", "field")
    )


def _tool_name(detail: dict[str, Any], category: str, content: str = "") -> str:
    for key in ("tool", "name", "field"):
        value = detail.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()[:120]
    if _SKILL_MARKER in content:
        return content.split(_SKILL_MARKER, 1)[1].strip()[:120] or "skill"
    return category.strip()[:120] or "customs-tool"


def _clean(value: Any, depth: int = 0) -> Any:
    if depth > _DEPTH_LIMIT:
        return "…"
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for index, (key, item) in enumerate(value.items()):
            if index >= _KEY_LIMIT:
                cleaned["…"] = f"还有 {len(value) - _KEY_LIMIT} 项未保存"
                break
            if str(key).lower() in _HIDDEN_DETAIL_KEYS or item is None:
                continue
            cleaned[str(key)] = _clean(item, depth + 1)
        return cleaned
    if isinstance(value, list):
        items = [_clean(item, depth + 1) for item in value[:_LIST_LIMIT]]
        if len(value) > _LIST_LIMIT:
            items.append(f"…还有 {len(value) - _LIST_LIMIT} 项未保存")
        return items
    if isinstance(value, str):
        return value[:_TEXT_LIMIT]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)[:_TEXT_LIMIT]


def _prune(value: Any) -> Any:
    """Drop empty fields so a step shows only data that actually flowed through it."""
    if isinstance(value, dict):
        pruned = {key: _prune(item) for key, item in value.items()}
        return {key: item for key, item in pruned.items() if item not in (None, "", [], {})}
    if isinstance(value, list):
        return [
            item for item in (_prune(entry) for entry in value) if item not in (None, "", [], {})
        ]
    return value


def _report_artifact(stage: Span) -> tuple[str | None, Any] | None:
    output = stage.attributes.get("output")
    structured = output.get("结构化结果") if isinstance(output, dict) else None
    if not isinstance(structured, dict):
        return None
    filename = structured.get("report_filename")
    length = structured.get("report_length")
    if filename in (None, "") and length in (None, ""):
        return None
    return (filename or None, length)


def _same_report(
    previous: tuple[str | None, Any] | None,
    current: tuple[str | None, Any] | None,
) -> bool:
    """Polish keeps the draft length and often drops the filename."""
    if previous is None or current is None or previous[1] != current[1] or current[1] in (None, ""):
        return False
    if previous[0] in (None, "") or current[0] in (None, ""):
        return True
    return previous[0] == current[0]


def _conclusion(stage: Span) -> Any:
    output = stage.attributes.get("output")
    if not isinstance(output, dict):
        return None
    return output.get("结论") or output.get("要点")


def _public_detail(value: Any) -> dict[str, Any]:
    return _clean(value) if isinstance(value, dict) else {}


def _now() -> datetime:
    return datetime.now(UTC)


def _time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _failed(code: str, message: str) -> TargetObservation:
    return TargetObservation(
        status=ExecutionStatus.TARGET_FAILED,
        error=ErrorInfo(
            error_class=ErrorClass.TARGET_EXECUTION,
            code=code,
            message=message[:500],
        ),
        counts_as_task_failure=True,
        finish_reason=FinishReason.TARGET_ERROR,
    )


async def _post_json(
    client: httpx.AsyncClient,
    url: str,
    payload: dict[str, Any],
    token: str,
) -> dict[str, Any]:
    response = await client.post(url, json=payload, headers=_headers(token))
    if response.status_code >= 400:
        raise RuntimeError(f"海关后台返回 HTTP {response.status_code}：{_safe_body(response)}")
    body = response.json()
    if not isinstance(body, dict):
        raise RuntimeError("海关后台返回的不是 JSON 对象")
    return body


async def _get_json(
    client: httpx.AsyncClient,
    url: str,
    params: dict[str, Any],
    token: str,
) -> dict[str, Any]:
    response = await client.get(url, params=params, headers=_headers(token))
    if response.status_code >= 400:
        raise RuntimeError(f"海关后台返回 HTTP {response.status_code}：{_safe_body(response)}")
    body = response.json()
    if not isinstance(body, dict):
        raise RuntimeError("海关后台返回的不是 JSON 对象")
    return body


async def _stream_events(
    client: httpx.AsyncClient,
    url: str,
    token: str,
    *,
    channel: int,
    json_body: dict[str, Any] | None = None,
    form: dict[str, str] | None = None,
    files: list[tuple[str, tuple[str, bytes, str]]] | None = None,
) -> list[CustomsEvent]:
    headers = _headers(token)
    headers["Accept"] = "text/event-stream"
    if json_body is None:
        headers.pop("Content-Type")
    decoder = _SseDecoder(stamp=True, channel=channel)
    events: list[CustomsEvent] = []
    async with client.stream(
        "POST", url, json=json_body, data=form, files=files, headers=headers
    ) as response:
        if response.status_code >= 400:
            await response.aread()
            raise RuntimeError(f"海关后台返回 HTTP {response.status_code}：{_safe_body(response)}")
        async for line in response.aiter_lines():
            event = decoder.feed(line)
            if event is not None:
                events.append(event)
    if (tail := decoder.flush()) is not None:
        events.append(tail)
    return events


def _headers(token: str) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _safe_body(response: httpx.Response) -> str:
    text = " ".join(response.text.split())
    return text[:180] or response.reason_phrase
