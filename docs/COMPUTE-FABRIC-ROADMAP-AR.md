# خارطة بناء منظومة الحوسبة JASSIM / Astra

هذه الوثيقة سجل هندسي للحالة الفعلية، وليست إعلاناً عن امتلاك عتاد أو خادم سحابي لم يتم تشغيله.

## البنية المستهدفة

```text
لوحة JASSIM العربية
        |
        v
JASSIM API + حسابات المستخدمين
        |
        +---- محرك Ollama الخاص (استدلال مركزي + طابور مشترك)
        |
        +---- Astra Core (مهام + عقود + مهلات + نبضات)
        |          |
        |          +---- Planner
        |          +---- Engineer
        |          +---- Reviewer
        |          +---- Researcher
        |
        +---- PostgreSQL (مهام Astra والجلسات)
        |
        +---- Jassim Cloud Android (REST/MCP + ADB)
                   |
                   +---- Android Emulator / جهاز حقيقي
```

## ما هو موجود في المستودعات

| المكوّن | المستودع | الحالة المثبتة |
|---|---|---|
| واجهة JASSIM والـ API | `-JASSIM-AI-Android` | مشروع قائم؛ Astra Core في طلب مراجعة مفتوح #70 وجاهز للمراجعة، وليس مدمجاً بعد |
| تنسيق المهام | Astra Core داخل JASSIM | API للمهام والعاملين، أربعة أدوار منطقية، واختبارات Backend وPostgreSQL ناجحة في CI |
| عمال Astra | `backend/astra_worker.py` | عامل Python؛ يطلب الاستدلال عبر طابور JASSIM المشترك ولا ينفذ أوامر مولدة |
| PostgreSQL لـ Astra | `docker-compose.astra.yml` | إعداد Compose اختياري، لا يعني أن قاعدة بيانات بعيدة تعمل |
| التحكم في Android | `jassim-cloud-android` | REST/MCP وADB؛ دعم PostgreSQL محفوظ في طلب مراجعة مفتوح #6 وجاهز للمراجعة، وليس مدمجاً بعد |
| محاكاة Android | `jassim-cloud-android/android-host` | إعداد مضيف Redroid/KVM/Binder؛ يحتاج مضيف Linux مناسباً |

## دليل التحقق الحالي

- طلب Astra Core #70: [GitHub PR](https://github.com/stevennpllk-crypto/-JASSIM-AI-Android/pull/70).
- CI لـ JASSIM: [التشغيل 49622970494](https://github.com/stevennpllk-crypto/-JASSIM-AI-Android/actions/runs/49622970494) — نجح بناء Backend وCompose وOllama image وDebug APK وفحص حزمة APK.
- طلب PostgreSQL والتحصين في Android adapter #6: [GitHub PR](https://github.com/stevennpllk-crypto/jassim-cloud-android/pull/6).
- CI للـ Android adapter: [التشغيل 49623606003](https://github.com/stevennpllk-crypto/jassim-cloud-android/actions/runs/49623606003) — نجحت اختبارات Node وPostgreSQL والمصادقة وإعداد Compose.
- اختبار إقلاع المحاكي تخطّاه CI لأن KVM غير متاح على العامل المستضاف؛ وفحص جاهزية نموذج Ollama الخارجي تخطّاه لأنه لم يُسجل اتصال إنتاجي. لذلك لا يوجد إثبات أن محاكياً أو نموذجاً بعيداً يعمل الآن.

## حدود التشغيل الحالية

- لا يوجد إثبات أن خادماً سحابياً دائماً أو GPU مخصصاً قد تم إنشاؤه أو تشغيله.
- تعريف أربعة عمال لا يعني أنهم متصلون. يجب أن تظهر نبضات حديثة في API.
- تشغيل Ollama يتطلب نموذجاً محلياً متاحاً وذاكرة GPU/CPU كافية؛ عدد العمال لا يزيد قدرة العتاد.
- لا يعدّ محاكي Android جاهزاً حتى يقلع فعلياً ويظهر جهاز ADB بحالة `device`.
- لا ينفذ Astra حالياً تغييرات ملفات أو أوامر نظام تلقائياً؛ النتائج تقارير ومقترحات فقط.
- لا ترفع أسرار الحساب أو مفاتيح API أو كلمات المرور إلى GitHub. استخدم أسرار Actions أو ملف `.env` محلياً غير متعقب.

## مراحل الإكمال

1. إتمام مراجعة ودمج طلبي #70 و#6 بعد التحقق من التغييرات وموافقة مالك المستودع.
2. تشغيل Docker Compose على مضيف Linux يملكه المستخدم أو يختاره، بعد التأكد من التكلفة والموارد.
3. التحقق من `/health`: API online، Ollama reachable، model_ready، وmodel_loaded عند الحاجة.
4. تشغيل العمال الأربعة والتحقق من تسجيل كل عامل ونبضته الحديثة، مع إبقاء حد التزامن المركزي.
5. توصيل Android host أو جهاز حقيقي عبر شبكة خاصة، ثم اختبار ADB ولقطة شاشة فعلية.
6. تنفيذ مهمة اختبار غير مدمرة من إنشاء المهمة حتى مراجعتها، مع سجل واضح لكل خطوة.
7. تنفيذ مهام الملفات ضمن بيئة معزولة ومحدودة الصلاحيات، تبدأ باقتراح التغييرات ومراجعة بشرية قبل أي تنفيذ فعلي.

## قاعدة قبول

لا نعلن عن ميزة على أنها تعمل إلا بعد وجود اختبار أو سجل تشغيل يثبتها. إعدادات Compose والملفات البرمجية وحدها لا تثبت وجود مورد سحابي أو GPU أو جهاز Android يعمل.
