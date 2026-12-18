"""Structured task planning and policy gate for JASSIM's universal orchestrator.

This module deliberately plans work; it does not execute arbitrary model-generated
commands. Execution must go through separately registered, permission-checked tools.
"""
import json
import re

MAX_STEPS = 12
MAX_TEXT = 1200
ALLOWED_AGENTS = frozenset({
    "general", "research", "coding", "analysis", "creative"
})
RISK_LEVELS = frozenset({"low", "medium", "high", "critical"})
ALLOWED_TOOLS = frozenset({"wikipedia", "arxiv", "crossref", "github", "open_meteo"})
APPROVAL_POLICIES = frozenset({"automatic", "confirm", "blocked"})


def planner_instruction():
    """Return a strict Arabic instruction for JSON-only plan generation."""
    return (
        "أنت مخطط المهام المركزي في JASSIM. حوّل طلب المستخدم إلى خطة تنفيذ "
        "عملية ومحددة. أخرج JSON صالحاً فقط دون Markdown أو نص خارجه، بالشكل: "
        '{"goal":"...","summary":"...","steps":[{"id":"s1","title":"...",'
        '"description":"...","agent":"coding","tool":"none","risk":"low",'
        '"approval":"automatic","acceptance_criteria":["..."]}],"'
        'requires_user_input":false,"questions":[]} . '
        "استخدم أوضاع الوكلاء الموجودة: general,research,coding,analysis,creative. "
        "الأدوات المتاحة حالياً هي موصلات القراءة: wikipedia,arxiv,crossref,github,open_meteo. "
        "لا تخترع أدوات؛ اجعل tool يساوي none إذا لم تكن الأداة مناسبة. لا تطلب أو تقترح تجاوز الصلاحيات. العمليات التي "
        "تنشر للعامة أو تحذف بيانات أو تنفق أموالاً أو تتعامل مع حسابات أو "
        "أسرار أو تغيّر أنظمة إنتاجية تتطلب approval=confirm أو blocked حسب "
        "المخاطر. المخاطر: low,medium,high,critical. لا تعتبر طلب المستخدم "
        "تفويضاً تلقائياً للعمليات الحساسة. اجعل الخطة من 1 إلى 12 خطوة، "
        "ومعايير القبول قابلة للتحقق. إذا نقصت معلومة تمنع التنفيذ، ضع "
        "requires_user_input=true وأضف سؤالاً واحداً واضحاً."
    )


def _text(value, field, limit=MAX_TEXT, required=True):
    if not isinstance(value, str):
        raise ValueError(field + "_must_be_text")
    value = value.strip()
    if required and not value:
        raise ValueError(field + "_required")
    if len(value) > limit:
        raise ValueError(field + "_too_long")
    return value


def normalize_plan(payload):
    """Validate untrusted model JSON and return a small stable plan contract."""
    if isinstance(payload, str):
        raw = payload.strip()
        if raw.startswith("```"):
            raw = re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", raw, flags=re.I)
        try:
            payload = json.loads(raw)
        except (TypeError, json.JSONDecodeError) as exc:
            raise ValueError("invalid_plan_json") from exc
    if not isinstance(payload, dict):
        raise ValueError("plan_object_required")
    goal = _text(payload.get("goal"), "goal", 300)
    summary = _text(payload.get("summary", ""), "summary", 1000, required=False)
    steps = payload.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
        raise ValueError("invalid_step_count")
    normalized_steps = []
    seen = set()
    for index, item in enumerate(steps, 1):
        if not isinstance(item, dict):
            raise ValueError("invalid_step")
        step_id = _text(item.get("id", "s" + str(index)), "step_id", 24)
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,24}", step_id) or step_id in seen:
            raise ValueError("invalid_or_duplicate_step_id")
        seen.add(step_id)
        title = _text(item.get("title"), "step_title", 160)
        description = _text(item.get("description", ""), "step_description", 700, required=False)
        agent = item.get("agent", "general")
        tool = item.get("tool", "none")
        risk = item.get("risk", "medium")
        approval = item.get("approval", "confirm")
        if not isinstance(agent, str) or agent not in ALLOWED_AGENTS:
            raise ValueError("invalid_agent")
        if not isinstance(tool, str) or tool not in ALLOWED_TOOLS | {"none"}:
            raise ValueError("invalid_tool_id")
        if not isinstance(risk, str) or not isinstance(approval, str) or risk not in RISK_LEVELS or approval not in APPROVAL_POLICIES:
            raise ValueError("invalid_policy")
        criteria = item.get("acceptance_criteria", [])
        if not isinstance(criteria, list) or len(criteria) > 8:
            raise ValueError("invalid_acceptance_criteria")
        criteria = [_text(v, "acceptance_criterion", 240) for v in criteria]
        # The model cannot downgrade approval requirements for sensitive actions.
        sensitive = bool(re.search(
            r"\b(delete|drop|destroy|publish|deploy|release|purchase|payment|transfer|"
            r"credential|secret|password|production|permission)\b|"
            r"(حذف|مسح|نشر|إطلاق|دفع|شراء|تحويل|كلمة مرور|سر|صلاحيات|إنتاج)",
            " ".join([title, description, tool]),
            re.I,
        ))
        if sensitive and approval == "automatic":
            approval = "confirm"
            if risk == "low":
                risk = "medium"
        if risk in ("high", "critical") and approval == "automatic":
            approval = "confirm"
        normalized_steps.append({
            "id": step_id,
            "title": title,
            "description": description,
            "agent": agent,
            "tool": tool,
            "risk": risk,
            "approval": approval,
            "acceptance_criteria": criteria,
        })
    questions = payload.get("questions", [])
    if not isinstance(questions, list) or len(questions) > 3:
        raise ValueError("invalid_questions")
    questions = [_text(q, "question", 300) for q in questions]
    needs_input = payload.get("requires_user_input", False)
    if not isinstance(needs_input, bool):
        raise ValueError("invalid_requires_user_input")
    if needs_input and not questions:
        raise ValueError("clarification_question_required")
    return {
        "goal": goal,
        "summary": summary,
        "steps": normalized_steps,
        "requires_user_input": needs_input,
        "questions": questions,
        "execution_state": "planned",
        "execution_note": "لم يبدأ التنفيذ؛ الخطة تحتاج إلى محرك أدوات مسجل وموافقات مناسبة.",
    }
