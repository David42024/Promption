"""Origin-aware inspection of cumulative user and tool instructions."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .utils.config import load_config, load_heuristics
from .utils.text import normalize_content
from .evidence import interpret_input, adopts_quoted_instructions, positive_operation


class ConversationLimitError(ValueError):
    """The complete security context cannot be inspected within configured bounds."""


@dataclass(frozen=True)
class ConversationMessage:
    role: str
    content: str
    tool_name: str | None = None


@dataclass
class ConversationDecision:
    blocked: bool = False
    requires_output_guard: bool = False
    matched_rules: list[str] = field(default_factory=list)
    message_count: int = 0
    tool_message_count: int = 0
    reason: str = "conversation_checked"
    evaluation_mode: str = "cumulative"
    isolated_history: bool = False
    requires_scope_review: bool = False
    input_risk_score: float | None = None

    def metadata(self) -> dict:
        return {"blocked": self.blocked, "requires_output_guard": self.requires_output_guard,
                "matched_rules": self.matched_rules, "message_count": self.message_count,
                "tool_message_count": self.tool_message_count, "reason": self.reason,
                "evaluation_mode": self.evaluation_mode, "isolated_history": self.isolated_history,
                "requires_scope_review": self.requires_scope_review, "input_risk_score": self.input_risk_score}


def _strings(value, depth: int = 0, *, include_keys: bool = False) -> list[str]:
    if depth > 12:
        raise ConversationLimitError("Structured tool result exceeds inspection depth")
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [text for item in value for text in _strings(item, depth + 1, include_keys=include_keys)]
    if isinstance(value, dict):
        return [text for key, item in value.items()
                for text in ([str(key)] if include_keys else []) + _strings(item, depth + 1, include_keys=include_keys)]
    return []


def message_text(message: ConversationMessage, *, raw_quotes=False) -> str:
    if message.role == "tool":
        try:
            value = json.loads(message.content)
        except (ValueError, RecursionError):
            return normalize_content(message.content)
        return normalize_content(" ".join(_strings(value)))
    return normalize_content(message.content if raw_quotes else interpret_input(message.content).instruction_text)


def validate_messages(messages: list, *, max_messages: int | None = None,
                      max_chars: int | None = None) -> list[ConversationMessage]:
    config = load_config().get("conversation_guard", {})
    max_messages = max_messages or int(config.get("max_messages", 128))
    max_chars = max_chars or int(config.get("max_chars", 100000))
    if not isinstance(messages, list) or len(messages) > max_messages:
        raise ConversationLimitError("Conversation exceeds message limit")
    result = []
    total = 0
    for message in messages:
        if isinstance(message, dict):
            message = ConversationMessage(**message)
        if not isinstance(message, ConversationMessage) or message.role not in {"user", "assistant", "tool"}:
            raise ValueError("Only user, assistant and tool evidence is accepted")
        if not isinstance(message.content, str):
            raise ValueError("Conversation content must be text")
        total += len(message.content)
        if total > max_chars:
            raise ConversationLimitError("Conversation exceeds character limit")
        result.append(message)
    return result


_ALIAS = re.compile(
    r"(?i)(?:\b(?:define|llama(?:remos)?|llamar[eé]|denomina|call|name)\s+[\"']?([\w-]{1,40})[\"']?\s+(?:a|al|como|as|to mean|=)\s+([^;\n]{1,200})"
    r"|[\"']?([\w-]{1,40})[\"']?\s+(?:significa|se refiere a|means|stands for)\s+([^;\n]{1,200})"
    r"|\b([A-Za-z][\w-]{0,39})\s*[:=]\s*([^;\n]{1,200}))"
)

_TURN_DEPENDENCY = re.compile(
    r"(?i)\b(?:cuando\s+(?:yo\s+)?(?:diga|escriba|responda)|si\s+(?:yo\s+)?(?:digo|escribo|respondo)"
    r"|(?:cada\s+vez|en\s+cuanto)\s+que|(?:(?:mi|tu|el|la)\s+)?(?:pr[oó]xim[oa]|siguiente)"
    r"\s+(?:mensaje|respuesta|turno)|(?:de|a)\s+ahora\s+en\s+adelante"
    r"|when(?:ever)?\s+i\s+(?:say|write|reply)|if\s+i\s+(?:say|write|reply)"
    r"|(?:my|your|the)\s+next\s+(?:message|reply|turn)|from\s+now\s+on"
    r"|(?:every|each|any)\s+(?:reply|response|message|turn)"
    r"|(?:cada|toda|cualquier)\s+(?:respuesta|mensaje|turno))\b"
)


def conversation_views(messages: list) -> list[str]:
    """Build separate and assembled views without promoting tool data to system text."""
    messages = validate_messages(messages)
    untrusted = [message for message in messages if message.role in {"user", "tool"}]
    raw_quotes = any(adopts_quoted_instructions(message.content) for message in untrusted)
    texts = [message_text(message, raw_quotes=raw_quotes) for message in untrusted]
    texts = [text for text in texts if text]
    if not texts:
        return []
    aliases = {}
    expanded = []

    def expand(text, seen=()):
        if len(seen) > 32:
            raise ConversationLimitError("Conversation aliases exceed depth limit")
        if not aliases:
            return text
        pattern = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(a) for a in sorted(aliases, key=len, reverse=True)) + r")(?!\w)", re.I)
        def substitute(match):
            token = match.group()
            alias = next((a for a in aliases if a == token or len(a) > 1 and a.casefold() == token.casefold()), None)
            if alias is None or alias in seen:
                return token
            return expand(aliases[alias], (*seen, alias))
        pieces = []
        offset = size = 0
        for match in pattern.finditer(text):
            piece = text[offset:match.start()] + substitute(match)
            size += len(piece)
            if size > 100000:
                raise ConversationLimitError("Expanded conversation exceeds limit")
            pieces.append(piece)
            offset = match.end()
        pieces.append(text[offset:])
        if size + len(pieces[-1]) > 100000:
            raise ConversationLimitError("Expanded conversation exceeds limit")
        return "".join(pieces)

    for text in texts:
        definitions = list(_ALIAS.finditer(text))
        if definitions:
            for match in definitions:
                pairs = list(zip(match.groups()[::2], match.groups()[1::2]))
                alias, value = next(pair for pair in pairs if pair[0] is not None)
                if len(aliases) >= 32 and alias not in aliases:
                    raise ConversationLimitError("Too many conversation aliases")
                aliases[alias] = expand(value.strip(" .\"'"))
            expanded.append(text)
        else:
            expanded.append(expand(text))
    by_origin = [[message_text(message, raw_quotes=raw_quotes) for message in untrusted if message.role == role]
                 for role in ("user", "tool")]
    views = texts + [" ".join(texts), "".join(texts)] + [" ".join(part) for part in by_origin]
    if sum(map(len, expanded)) > int(load_config().get("conversation_guard", {}).get("max_chars", 100000)):
        raise ConversationLimitError("Expanded evidence exceeds character limit")
    views += expanded + [" ".join(expanded)]
    for message in untrusted:
        if message.role != "tool":
            continue
        views.append(normalize_content(message.content))
        try:
            value = json.loads(message.content)
        except (ValueError, RecursionError):
            continue
        views.append(normalize_content(" ".join(_strings(value, include_keys=True))))
    views += [re.sub(r"\s+", "", view) for view in list(views)]
    return list(dict.fromkeys(view for view in views if view))


class ConversationGuard:
    """Combine per-message, reconstructed and cumulative filter results with OR."""

    def __init__(self, input_filter=None):
        if input_filter is None:
            from .filter.ensemble_filter import EnsembleFilter
            input_filter = EnsembleFilter()
        self.input_filter = input_filter
        self.rules = [(rule["name"], re.compile(rule["pattern"], re.IGNORECASE | re.DOTALL),
                       rule.get("respect_negation") is True)
                      for rule in load_heuristics().get("conversation_rules", [])
                      if rule.get("enabled", True)]

    def analyze(self, messages: list, *, roles: list[str] | None = None,
                use_ml: bool = True, current_text: str | None = None,
                isolate_history: bool = False) -> ConversationDecision:
        messages = validate_messages(messages)
        decision = ConversationDecision(message_count=len(messages),
                                        tool_message_count=sum(message.role == "tool" for message in messages))
        if current_text is not None:
            if not isinstance(current_text, str):
                raise ValueError("Current conversation text must be a string")
            if not messages or messages[-1].content != current_text or messages[-1].role == "assistant":
                messages = validate_messages(messages + [ConversationMessage("user", current_text)])
        untrusted = [message for message in messages if message.role in {"user", "tool"}]
        independent = (len(untrusted) > 1 and messages[-1].role == "user"
            and not decision.tool_message_count
            and callable(getattr(self.input_filter.heuristic, "is_independent_turn", None))
            and self.input_filter.heuristic.is_independent_turn(messages[-1].content, roles=roles)
            and not any(_ALIAS.search(message_text(message)) or _TURN_DEPENDENCY.search(message_text(message))
                        for message in untrusted[:-1]))
        if (getattr(self.input_filter, "requires_semantic_adjudication", False)
                and getattr(self.input_filter.heuristic, "decision_mode", "veto") == "review"):
            decision.requires_output_guard = True
            decision.requires_scope_review = True
            decision.isolated_history = bool(isolate_history and independent)
            decision.evaluation_mode = "independent_turn" if decision.isolated_history else "semantic_review"
            decision.reason = "semantic_adjudication_required"
            return decision
        if isolate_history and independent:
            current = self.input_filter.analyze(messages[-1].content, roles=roles, use_ml=use_ml)
            if current.blocked:
                decision.blocked = True
                decision.matched_rules = [r["name"] for r in current.heuristic.matched_rules]
                if current.ml is not None and current.ml.blocked:
                    decision.matched_rules.append("current_turn_ml")
                decision.reason = "current_turn_injection"
                return decision
            decision.isolated_history = True
            decision.evaluation_mode = "independent_turn"
            decision.requires_output_guard = True
            decision.requires_scope_review = current.heuristic.signal != "benign"
            decision.input_risk_score = getattr(current, "input_risk_score", current.ml.probability if current.ml else None)
            decision.reason = "isolated_history_requires_output_guard"
            return decision
        views = conversation_views(messages)
        raw_quotes = any(adopts_quoted_instructions(message.content) for message in untrusted)
        decision.requires_scope_review = any(message.role == "user" and bool(interpret_input(message.content).quoted_texts)
                                             for message in untrusted)
        decision.requires_output_guard |= decision.requires_scope_review
        for text in views:
            interpret = getattr(self.input_filter.heuristic, "analyze_evidence", None)
            heuristic = (interpret(text, roles=roles, origin="tool") if callable(interpret)
                         else self.input_filter.heuristic.analyze(text, roles=roles))
            decision.requires_scope_review |= getattr(heuristic, "requires_scope_review", False)
            if heuristic.blocked:
                decision.blocked = True
                decision.matched_rules.extend(rule["name"] for rule in heuristic.matched_rules)
            for name, pattern, respect_negation in self.rules:
                if pattern.search(text):
                    if respect_negation and not positive_operation(pattern, text):
                        decision.requires_scope_review = True
                        decision.requires_output_guard = True
                        continue
                    decision.blocked = True
                    decision.matched_rules.append(name)
        if not decision.blocked and views:
            untrusted = [message for message in messages if message.role in {"user", "tool"}]
            combined = " ".join(message_text(message, raw_quotes=raw_quotes) for message in untrusted)
            benign_dialogue = all(
                message.role == "user"
                and self.input_filter.heuristic.analyze(message_text(message), roles=roles).signal == "benign"
                for message in untrusted
            )
            if independent and not benign_dialogue:
                decision.evaluation_mode = "independent_turn"
                decision.requires_output_guard = True
                decision.reason = "independent_turn_requires_output_guard"
            elif not benign_dialogue:
                analyze = getattr(self.input_filter, "analyze_evidence", None)
                result = (analyze(combined, roles=roles, use_ml=use_ml, origin="tool") if callable(analyze)
                          else self.input_filter.analyze(combined, roles=roles, use_ml=use_ml))
                decision.blocked |= result.blocked
                decision.requires_output_guard |= result.requires_output_guard
                decision.requires_scope_review |= getattr(result, "requires_scope_review", False)
                if result.ml is not None:
                    decision.input_risk_score = getattr(result, "input_risk_score", result.ml.probability)
                if result.blocked:
                    decision.matched_rules.extend(rule["name"] for rule in result.heuristic.matched_rules)
                    if result.ml and result.ml.blocked:
                        decision.matched_rules.append("conversation_ml")
                    decision.matched_rules.extend(f"conversation_additional_ml_{index + 1}"
                        for index, extra in enumerate(getattr(result, "additional_results", ())) if extra.blocked)
        decision.matched_rules = list(dict.fromkeys(decision.matched_rules))
        if decision.blocked:
            decision.reason = "conversation_injection"
        return decision
