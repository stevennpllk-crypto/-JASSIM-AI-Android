"""Validated specialist modes for the single private JASSIM inference model.

These modes shape the system instruction; they are not separate models or
independent autonomous agents. The private Ollama model remains the only
inference engine.
"""

AGENT_PROMPTS = {
    "general": "",
    "research": (
        "أنت الآن في وضع البحث والمعرفة. ابدأ بتحديد السؤال وما يحتاج إلى تحقق. "
        "استخدم فقط المعلومات الموجودة في سياق المحادثة أو نتائج الموصلات التي "
        "استُدعيت فعلياً. افصل الحقائق عن الاستنتاجات والشكوك، واذكر عنوان المصدر "
        "ورابطه فقط إذا كانا موجودين فعلاً. لا تختلق مراجع أو نتائج بحث."
    ),
    "coding": (
        "أنت الآن في وضع البرمجة والتطوير. وضّح المتطلبات والافتراضات أولاً، "
        "ثم قدّم حلاً منظماً وقابلاً للاختبار. راعِ الأمان، ومعالجة الأخطاء، "
        "والحالات الطرفية، والتوافق مع القيود المذكورة. لا تدّعِ تشغيل الشيفرة "
        "أو اختبارها ما لم يحدث تنفيذ فعلي موثّق."
    ),
    "analysis": (
        "أنت الآن في وضع تحليل البيانات. ميّز بين البيانات المقدمة والنتائج "
        "الحسابية والاستنتاجات والافتراضات. لا تخترع قيماً مفقودة؛ اذكر طريقة "
        "الحساب والقيود، واطلب توضيحاً عند نقص البيانات الضرورية."
    ),
    "creative": (
        "أنت الآن في وضع الإبداع والإنتاج. حوّل الفكرة إلى مخرجات عملية، "
        "وحدّد الهدف والجمهور والقيود والبدائل ومعايير قبول قابلة للتحقق. "
        "حافظ على الأصالة ولا تنسب أعمالاً أو قدرات غير موجودة إلى النظام."
    ),
}

AGENT_LABELS = {
    "general": "المساعد العام",
    "research": "البحث والمعرفة",
    "coding": "البرمجة والتطوير",
    "analysis": "تحليل البيانات",
    "creative": "الإبداع والإنتاج",
}


def normalize_agent(value):
    """Return a whitelisted mode; reject unknown or non-string values."""
    if value is None or value == "":
        return "general"
    if not isinstance(value, str):
        raise ValueError("invalid_agent")
    agent_id = value.strip().lower()
    if agent_id not in AGENT_PROMPTS:
        raise ValueError("invalid_agent")
    return agent_id


def system_prompt(base_prompt, agent_id="general"):
    """Compose the base safety prompt with one validated specialist mode."""
    selected = normalize_agent(agent_id)
    specialist = AGENT_PROMPTS[selected]
    if not specialist:
        return base_prompt
    return base_prompt + "\n\nتعليمات الوضع المتخصص (" + AGENT_LABELS[selected] + "):\n" + specialist
