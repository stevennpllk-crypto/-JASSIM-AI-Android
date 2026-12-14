package com.jassim.ai;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.ActivityNotFoundException;
import android.speech.RecognizerIntent;
import android.webkit.JavascriptInterface;
import org.json.JSONObject;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Bundle;
import android.webkit.PermissionRequest;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.ConsoleMessage;
import android.util.Log;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.graphics.Color;
import androidx.webkit.WebViewAssetLoader;

/** Hosts the responsive JASSIM Supercomputer dashboard inside the Android APK.
 * Private-only contract: when the private server is unavailable, messages are not sent to an external provider.
 * لن تُرسل رسائلك إلى أي مزوّد خارجي عند تعذّر الوصول إلى الخادم الخاص.
 */
public class MainActivity extends Activity {
    private static final int FILE_CHOOSER_REQUEST = 4107;
    private static final int AUDIO_PERMISSION_REQUEST = 4108;
    private static final int NATIVE_VOICE_PERMISSION_REQUEST = 4109;
    private static final int NATIVE_VOICE_REQUEST = 4110;
    private static final String ASSET_HOST = "stevennpllk-crypto.github.io";
    private WebView webView;
    private ValueCallback<Uri[]> filePathCallback;
    private PermissionRequest pendingAudioRequest;
    private boolean pendingNativeVoice;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(Color.rgb(2, 8, 23));
        getWindow().setNavigationBarColor(Color.rgb(2, 8, 23));
        WebViewAssetLoader assetLoader = new WebViewAssetLoader.Builder()
            .setDomain(ASSET_HOST)
            .addPathHandler("/assets/", new WebViewAssetLoader.AssetsPathHandler(this))
            .build();

        webView = new WebView(this);
        webView.setBackgroundColor(Color.rgb(2, 8, 23));
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(true);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        settings.setSupportMultipleWindows(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setMediaPlaybackRequiresUserGesture(true);
        settings.setTextZoom(100);

        webView.setWebViewClient(new WebViewClient() {
            @Override public android.webkit.WebResourceResponse shouldInterceptRequest(
                    WebView view, WebResourceRequest request) {
                return assetLoader.shouldInterceptRequest(request.getUrl());
            }
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                return !ASSET_HOST.equalsIgnoreCase(uri.getHost())
                    && !"https".equalsIgnoreCase(uri.getScheme());
            }
            @Override public void onReceivedError(WebView view,
                    android.webkit.WebResourceRequest request,
                    android.webkit.WebResourceError error) {
                Log.e("JASSIM_WEBVIEW", "resource_error code=" + error.getErrorCode()
                    + " description=" + error.getDescription()
                    + " url=" + request.getUrl()
                    + " mainFrame=" + request.isForMainFrame());
            }
            @Override public void onReceivedHttpError(WebView view,
                    android.webkit.WebResourceRequest request,
                    android.webkit.WebResourceResponse response) {
                Log.e("JASSIM_WEBVIEW", "http_error status=" + response.getStatusCode()
                    + " reason=" + response.getReasonPhrase()
                    + " url=" + request.getUrl()
                    + " mainFrame=" + request.isForMainFrame());
            }
            @Override public void onPageFinished(WebView view, String url) {
                Log.i("JASSIM_WEBVIEW", "page_finished url=" + url
                    + " title=" + view.getTitle());
                // Capture the module/WebGL state after the asynchronous CDN imports
                // have had time to resolve. This is diagnostic only; it does not
                // change renderer behavior or send page data outside the device.
                view.postDelayed(() -> {
                    if (webView == null || isFinishing() || isDestroyed()) return;
                    String probe = "(function(){"
                        + "var c=document.querySelector('#view');"
                        + "var r=c?c.getBoundingClientRect():null;"
                        + "var resources=performance.getEntriesByType('resource')"
                        + ".filter(function(x){return /jsdelivr|three\\.module|OrbitControls|GLTFLoader/.test(x.name);})"
                        + ".map(function(x){return {name:x.name,duration:Math.round(x.duration),size:x.transferSize||0};});"
                        + "return JSON.stringify({url:location.href,ready:window.__jassimModuleStarted===true,"
                        + "webgl:typeof WebGLRenderingContext!=='undefined',"
                        + "context:!!(c&&(c.getContext('webgl2')||c.getContext('webgl')||c.getContext('experimental-webgl'))),"
                        + "canvas:r?{width:Math.round(r.width),height:Math.round(r.height)}:null,"
                        + "diagnostics:window.__jassimDiagnostics||[],resources:resources});"
                        + "})()";
                    webView.evaluateJavascript(probe, value ->
                        Log.i("JASSIM_WEBVIEW", "renderer_probe=" + value));
                }, 15000);
            }
        });
        webView.addJavascriptInterface(new NativeVoiceBridge(), "JASSIMNative");
        webView.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onConsoleMessage(ConsoleMessage message) {
                int priority = message.messageLevel() == ConsoleMessage.MessageLevel.ERROR
                    ? Log.ERROR : Log.INFO;
                Log.println(priority, "JASSIM_WEBVIEW",
                    message.message() + " -- " + message.sourceId() + ":" + message.lineNumber());
                return true;
            }

            @Override public void onPermissionRequest(PermissionRequest request) {
                runOnUiThread(() -> {
                    if (isFinishing() || isDestroyed()
                            || !isTrustedAudioOrigin(request.getOrigin())
                            || !requestsOnlyAudioCapture(request)) {
                        request.deny();
                        return;
                    }
                    if (checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                            == PackageManager.PERMISSION_GRANTED) {
                        request.grant(new String[] {PermissionRequest.RESOURCE_AUDIO_CAPTURE});
                        return;
                    }
                    if (pendingAudioRequest != null) pendingAudioRequest.deny();
                    pendingAudioRequest = request;
                    requestPermissions(
                        new String[] {Manifest.permission.RECORD_AUDIO},
                        AUDIO_PERMISSION_REQUEST
                    );
                });
            }

            @Override public void onPermissionRequestCanceled(PermissionRequest request) {
                if (pendingAudioRequest == request) pendingAudioRequest = null;
            }

            @Override public boolean onShowFileChooser(WebView view,
                    ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (filePathCallback != null) filePathCallback.onReceiveValue(null);
                filePathCallback = callback;
                try {
                    // Let WebView derive the native picker intent from the HTML
                    // accept attribute and use the platform document-provider flow.
                    Intent intent = params.createIntent();
                    if (intent.getType() == null || "*/*".equals(intent.getType())) {
                        intent.addCategory(Intent.CATEGORY_OPENABLE);
                        intent.setType("*/*");
                        intent.putExtra(Intent.EXTRA_MIME_TYPES,
                            new String[] {"model/gltf-binary", "application/octet-stream",
                                "application/json", "text/csv", "text/markdown", "text/plain"});
                    }
                    startActivityForResult(intent, FILE_CHOOSER_REQUEST);
                } catch (Exception error) {
                    Log.e("JASSIM_WEBVIEW", "file_picker_launch_failed", error);
                    filePathCallback = null;
                    callback.onReceiveValue(null);
                    return false;
                }
                return true;
            }
        });

        setContentView(webView, new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        webView.loadUrl("https://" + ASSET_HOST + "/assets/index.html");
    }

    private void notifyNativeVoiceError(String message) {
        if (webView == null) return;
        webView.evaluateJavascript("window.jassimNativeVoiceError && window.jassimNativeVoiceError("
            + JSONObject.quote(message) + ")", null);
    }

    private void launchNativeVoiceRecognition() {
        if (webView == null || !isTrustedAudioOrigin(Uri.parse(
                webView.getUrl() == null ? "" : webView.getUrl()))) {
            notifyNativeVoiceError("مصدر التطبيق غير موثوق.");
            return;
        }
        Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "ar-TN");
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, "ar-TN");
        intent.putExtra(RecognizerIntent.EXTRA_PROMPT, "تحدث لإملاء رسالتك إلى JASSIM AI");
        try {
            startActivityForResult(intent, NATIVE_VOICE_REQUEST);
        } catch (ActivityNotFoundException error) {
            notifyNativeVoiceError("لا يوجد تطبيق تعرّف على الكلام مثبت على هذا الجهاز.");
        }
    }

    private final class NativeVoiceBridge {
        @JavascriptInterface
        public void startVoiceRecognition() {
            runOnUiThread(() -> {
                if (webView == null || !isTrustedAudioOrigin(Uri.parse(
                        webView.getUrl() == null ? "" : webView.getUrl()))) {
                    notifyNativeVoiceError("مصدر التطبيق غير موثوق.");
                    return;
                }
                if (checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                        != PackageManager.PERMISSION_GRANTED) {
                    pendingNativeVoice = true;
                    requestPermissions(
                        new String[] {Manifest.permission.RECORD_AUDIO},
                        NATIVE_VOICE_PERMISSION_REQUEST
                    );
                } else launchNativeVoiceRecognition();
            });
        }
    }

    private boolean isTrustedAudioOrigin(Uri origin) {
        return origin != null
            && "https".equalsIgnoreCase(origin.getScheme())
            && ASSET_HOST.equalsIgnoreCase(origin.getHost());
    }

    private boolean requestsOnlyAudioCapture(PermissionRequest request) {
        String[] resources = request.getResources();
        return resources != null
            && resources.length == 1
            && PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(resources[0]);
    }

    @Override public void onRequestPermissionsResult(
            int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == NATIVE_VOICE_PERMISSION_REQUEST) {
            boolean granted = grantResults.length > 0
                && grantResults[0] == PackageManager.PERMISSION_GRANTED;
            if (pendingNativeVoice && granted) launchNativeVoiceRecognition();
            else notifyNativeVoiceError("تم رفض إذن الميكروفون.");
            pendingNativeVoice = false;
            return;
        }
        if (requestCode != AUDIO_PERMISSION_REQUEST) return;

        PermissionRequest request = pendingAudioRequest;
        pendingAudioRequest = null;
        if (request == null) return;

        boolean granted = grantResults.length > 0
            && grantResults[0] == PackageManager.PERMISSION_GRANTED
            && webView != null
            && isTrustedAudioOrigin(request.getOrigin())
            && isTrustedAudioOrigin(Uri.parse(webView.getUrl() == null ? "" : webView.getUrl()))
            && requestsOnlyAudioCapture(request);
        if (granted) {
            request.grant(new String[] {PermissionRequest.RESOURCE_AUDIO_CAPTURE});
        } else {
            request.deny();
        }
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == NATIVE_VOICE_REQUEST) {
            if (resultCode == RESULT_OK && data != null) {
                java.util.ArrayList<String> matches =
                    data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
                if (matches != null && !matches.isEmpty()) {
                    String result = JSONObject.quote(matches.get(0));
                    webView.evaluateJavascript(
                        "window.jassimNativeVoiceResult && window.jassimNativeVoiceResult(" + result + ")", null
                    );
                } else notifyNativeVoiceError("لم يتم التعرف على كلام واضح.");
            } else if (resultCode != RESULT_CANCELED) {
                notifyNativeVoiceError("تعذر إكمال التعرف على الكلام.");
            }
            return;
        }
        if (requestCode == FILE_CHOOSER_REQUEST && filePathCallback != null) {
            Uri[] result = null;
            if (resultCode == RESULT_OK && data != null && data.getData() != null) {
                result = new Uri[] { data.getData() };
            }
            filePathCallback.onReceiveValue(result);
            filePathCallback = null;
        }
    }

    @Override public void onBackPressed() {
        if (webView != null && webView.canGoBack()) webView.goBack();
        else super.onBackPressed();
    }

    @Override protected void onDestroy() {
        if (pendingAudioRequest != null) {
            pendingAudioRequest.deny();
            pendingAudioRequest = null;
        }
        if (filePathCallback != null) filePathCallback.onReceiveValue(null);
        if (webView != null) {
            webView.stopLoading();
            webView.setWebChromeClient(null);
            webView.setWebViewClient(null);
            webView.destroy();
            webView = null;
        }
        super.onDestroy();
    }
}
