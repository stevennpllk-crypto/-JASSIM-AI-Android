import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

import connectors

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD = ROOT / "dashboard"


class DashboardMarkup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.views = []
        self.nav_views = []
        self.connector_options = []
        self.buttons = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.ids.append(attrs["id"])
        if tag == "button":
            self.buttons.append(attrs)
        classes = attrs.get("class", "").split()
        if tag == "section" and "view" in classes and attrs.get("id"):
            self.views.append(attrs["id"])
        if attrs.get("data-view"):
            self.nav_views.append(attrs["data-view"])
        if tag == "option" and attrs.get("value") and attrs["value"] in {
            "wikipedia", "arxiv", "crossref", "github", "open_meteo"
        }:
            self.connector_options.append(attrs["value"])


class DashboardContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (DASHBOARD / "index.html").read_text(encoding="utf-8")
        cls.js = (DASHBOARD / "app.js").read_text(encoding="utf-8")
        cls.css = (DASHBOARD / "style.css").read_text(encoding="utf-8")
        cls.parser = DashboardMarkup()
        cls.parser.feed(cls.html)

    def test_navigation_targets_exist(self):
        missing = sorted(set(self.parser.nav_views) - set(self.parser.views))
        self.assertEqual(missing, [])

    def test_every_static_button_has_a_declared_interaction_path(self):
        for button in self.parser.buttons:
            if button.get("disabled") is not None:
                continue  # Disabled controls intentionally have no action until their capability is ready.
            button_id = button.get("id")
            if button_id:
                if button_id == "toggleAccountPassword":
                    self.assertIn('passwordToggle.addEventListener("click"', self.js)
                else:
                    self.assertIn(f'$(" {button_id}").addEventListener'.replace('$(" ', '$("'), self.js)
                continue
            if button.get("data-view"):
                self.assertIn('querySelectorAll("[data-view]")', self.js)
            elif button.get("data-prompt") is not None:
                self.assertIn('querySelectorAll("[data-prompt]")', self.js)
            elif button.get("data-open"):
                self.assertIn('querySelectorAll("[data-open]")', self.js)
            elif button.get("type") == "submit":
                self.assertIn('$("chatForm").addEventListener("submit"', self.js)
            elif button.get("value") == "cancel":
                continue  # Native <dialog> form cancellation.
            else:
                self.fail(f"Button has no declared interaction path: {button}")

    def test_html_ids_are_unique(self):
        duplicates = sorted({item for item in self.parser.ids if self.parser.ids.count(item) > 1})
        self.assertEqual(duplicates, [])

    def test_javascript_dom_references_exist(self):
        references = set(re.findall(r'\$\("([^"]+)"\)', self.js))
        missing = sorted(references - set(self.parser.ids))
        self.assertEqual(missing, [])

    def test_connector_catalog_matches_dashboard_options(self):
        catalog = {item["id"] for item in connectors.CATALOG if item["enabled"]}
        self.assertEqual(set(self.parser.connector_options), catalog)

    def test_connector_results_are_rendered_as_text_not_html(self):
        self.assertIn("snippet.textContent=item.snippet||\"\"", self.js)
        self.assertIn('link.rel="noopener noreferrer"', self.js)

    def test_responsive_navigation_has_one_authoritative_rule_set(self):
        self.assertNotIn("Mobile navigation: keep every workspace destination", self.css)
        self.assertIn("@media(max-width:760px)", self.css)

    def test_health_diagnostics_distinguish_api_from_inference_readiness(self):
        self.assertIn("inference_ready", (ROOT / "backend" / "server.py").read_text(encoding="utf-8"))
        for diagnostic_id in ("diagApi","diagAuth","diagOllama","diagModel","diagLoaded","diagInference"):
            self.assertIn(f'id="{diagnostic_id}"', self.html)
            self.assertIn(f'"{diagnostic_id}"', self.js)

    def test_connector_status_does_not_claim_unverified_connectivity(self):
        self.assertIn("لم يُختبر المصدر بعد", self.js)
        self.assertIn("نجح الاتصال", self.js)

    def test_dashboard_requests_have_a_bounded_timeout(self):
        self.assertIn("setTimeout(()=>controller.abort(),15000)", self.js)
        self.assertIn("انتهت مهلة الاتصال بخادم JASSIM", self.js)

    def test_private_engine_health_is_periodically_refreshed(self):
        self.assertIn("window.setInterval", self.js)
        self.assertIn("checkHealth()},30000)", self.js)

    def test_chat_attachment_accepts_only_supported_text_formats(self):
        self.assertIn('.csv,.json,text/plain,text/markdown,text/csv,application/json', self.html)
        self.assertIn('name.endsWith(".csv")||name.endsWith(".json")', self.js)
        self.assertIn("file.size>30000", self.js)

    def test_chat_attachment_reads_content_and_inserts_it_into_the_message(self):
        self.assertIn("const content=await file.text()", self.js)
        self.assertIn('attachment="\\n\\n[مرفق: "+file.name+"]\\n"+content.slice(0,6000)', self.js)
        self.assertIn("اقرأ المرفق النصي التالي واستخدم محتواه في الإجابة", self.js)
        self.assertIn('field.dispatchEvent(new Event("input",{bubbles:true}))', self.js)
        self.assertIn("event.target.value=\"\"", self.js)
        self.assertIn("if(next.length>8000)", self.js)
        self.assertIn('body:JSON.stringify({message,conversation_id:state.conversation,agent})', self.js)

    def test_development_task_ledger_is_account_scoped_and_interactive(self):
        for element_id in ("developmentTaskTitle", "developmentTaskDescription", "developmentTaskEvidence",
                           "createDevelopmentTask", "refreshDevelopmentTasks", "developmentTaskList"):
            self.assertIn(f'id="{element_id}"', self.html)
        self.assertIn('"/api/development/tasks"', (ROOT / "backend" / "server.py").read_text(encoding="utf-8"))
        self.assertIn('"/api/development/tasks"', self.js)
        self.assertIn('method:"PATCH"', self.js)
        self.assertIn("development_tasks.list_tasks(db, identity[\"user_id\"])", (ROOT / "backend" / "server.py").read_text(encoding="utf-8"))

    def test_conversation_history_is_account_backed_and_persistent(self):
        for element_id in ("chatHistoryBtn", "chatHistoryDrawer", "chatHistoryClose",
                           "chatHistoryNew", "chatHistorySearch", "chatHistoryList"):
            self.assertIn(f'id="{element_id}"', self.html)
        self.assertIn('sessionStorage.getItem("jassim_conversation")', self.js)
        self.assertIn('sessionStorage.setItem("jassim_conversation"', self.js)
        self.assertIn('request("/api/conversations?limit=50")', self.js)
        self.assertIn('request("/api/history?conversation_id="+encodeURIComponent(conversationId))', self.js)
        self.assertIn('method:"DELETE"', self.js)
        server = (ROOT / "backend" / "server.py").read_text(encoding="utf-8")
        self.assertIn('parsed.path == "/api/conversations"', server)
        self.assertIn('"/api/history"', server)
        self.assertIn('history(conversation_id, 100, identity["user_id"])', server)

    def test_specialist_agent_cards_have_distinct_workflows(self):
        for marker in ("وكيل البحث والمعرفة:","وكيل البرمجة والتطوير:","وكيل التحليل والبيانات:","وكيل الإبداع والإنتاج:"):
            self.assertIn(marker, self.html)

    def test_specialist_agents_are_sent_as_validated_backend_modes(self):
        for agent_id in ("research", "coding", "analysis", "creative"):
            self.assertIn(f'data-agent="{agent_id}"', self.html)
        self.assertIn('body:JSON.stringify({message,conversation_id:state.conversation,agent})', self.js)
        server = (ROOT / "backend" / "server.py").read_text(encoding="utf-8")
        self.assertIn('agents.normalize_agent(body.get("agent", "general"))', server)
        self.assertIn('agents.system_prompt(SYSTEM_PROMPT, agent_id)', server)

    def test_android_native_voice_fallback_is_available_when_web_speech_is_missing(self):
        activity = (ROOT / "app" / "src" / "main" / "java" / "com" / "jassim" / "ai" / "MainActivity.java").read_text(encoding="utf-8")
        self.assertIn('addJavascriptInterface(new NativeVoiceBridge(), "JASSIMNative")', activity)
        self.assertIn('RecognizerIntent.ACTION_RECOGNIZE_SPEECH', activity)
        self.assertIn('NATIVE_VOICE_PERMISSION_REQUEST', activity)
        self.assertIn('isTrustedAudioOrigin(Uri.parse(', activity)
        self.assertIn('window.JASSIMNative.startVoiceRecognition()', self.js)
        self.assertIn('window.jassimNativeVoiceResult=text=>', self.js)

    def test_emulator_smoke_targets_the_unified_single_package_editor(self):
        smoke = (ROOT / ".github" / "scripts" / "emulator-smoke.sh").read_text(encoding="utf-8")
        for marker in (
            'assert_text "SCENE EDITOR"',
            'tap_text "JASSIM AI"',
            'assert_text "JASSIM AI WORKSPACE"',
            'tap_text "Import GLB"',
            'JASSIM_UNIFIED_APP_SMOKE_OK',
        ):
            self.assertIn(marker, smoke)
        self.assertNotIn('tap_visible_text "إضافة مرفق أو أداة"', smoke)



    def test_modern_account_dialog_has_accessible_login_and_password_controls(self):
        self.assertIn('class="auth-dialog"', self.html)
        self.assertIn('id="authTitle"', self.html)
        self.assertIn('id="accountEmail"', self.html)
        self.assertIn('autocomplete="email"', self.html)
        self.assertIn('id="accountPassword"', self.html)
        self.assertIn('id="toggleAccountPassword"', self.html)
        self.assertIn('id="loginAccount"', self.html)
        self.assertIn('id="registerAccount"', self.html)
        self.assertIn("auth-field:focus-within", self.css)
        self.assertIn("auth-actions", self.css)
        self.assertIn('field.type=show?"text":"password"', self.js)
        self.assertIn('passwordToggle.setAttribute("aria-label"', self.js)


    def test_google_sign_in_uses_google_identity_services_and_private_session_exchange(self):
        self.assertIn('https://accounts.google.com/gsi/client', self.html)
        self.assertIn('id="googleSignInButton"', self.html)
        self.assertIn('id="googleSignInHint"', self.html)
        self.assertIn('window.google.accounts.id.initialize', self.js)
        self.assertIn('window.google.accounts.id.renderButton', self.js)
        self.assertIn('"/api/auth/config"', self.js)
        self.assertIn('"/api/auth/google"', self.js)
        self.assertIn('JSON.stringify({credential:response.credential})', self.js)
        self.assertIn('GOOGLE_OAUTH_CLIENT_ID', (ROOT / ".env.example").read_text(encoding="utf-8"))
        server = (ROOT / "backend" / "server.py").read_text(encoding="utf-8")
        self.assertIn('claims.get("aud") != client_id', server)
        self.assertIn('claims.get("email_verified") not in (True, "true")', server)
        self.assertIn('google_identities', (ROOT / "backend" / "storage.py").read_text(encoding="utf-8"))


    def test_android_native_picker_mime_types_match_dashboard_csv_json_support(self):
        activity = (ROOT / "app" / "src" / "main" / "java" / "com" / "jassim" / "ai" / "MainActivity.java").read_text(encoding="utf-8")
        self.assertIn('"text/csv"', activity)
        self.assertIn('"application/json"', activity)
        self.assertIn('text/csv', self.html)
        self.assertIn('application/json', self.html)


if __name__ == "__main__":
    unittest.main()
