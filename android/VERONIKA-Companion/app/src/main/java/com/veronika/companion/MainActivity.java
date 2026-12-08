package com.veronika.companion;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.speech.RecognizerIntent;
import android.speech.tts.TextToSpeech;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONObject;

import java.io.InputStream;
import java.util.ArrayList;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * VERONIKA Companion MainActivity:
 * Hardened WebView shell + Keystore-backed Sync Client + Native Speech/TTS + Risk-gated PC Tasks.
 */
public class MainActivity extends Activity {
    private static final int REQ_SPEECH = 9001;

    private WebView webView;
    private VeronikaKeystore vault;
    private OfflineOutboxDb outbox;
    private VeronikaSyncClient sync;
    private TextToSpeech tts;
    private final ExecutorService executor = Executors.newSingleThreadExecutor();

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        vault = new VeronikaKeystore(this);
        outbox = new OfflineOutboxDb(this);
        sync = new VeronikaSyncClient(vault, outbox);

        tts = new TextToSpeech(this, status -> {
            if (status == TextToSpeech.SUCCESS) {
                tts.setLanguage(new Locale("en", "IN"));
            }
        });

        webView = new WebView(this);
        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(false);
        ws.setAllowFileAccess(false);
        ws.setAllowContentAccess(false);
        ws.setSupportMultipleWindows(false);

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                String path = request.getUrl().getPath();
                if (path != null && path.startsWith("/")) {
                    String assetPath = path.substring(1);
                    if (assetPath.isEmpty()) assetPath = "veronika/index.html";
                    try {
                        InputStream is = getAssets().open(assetPath);
                        String mime = assetPath.endsWith(".js") ? "application/javascript"
                            : assetPath.endsWith(".css") ? "text/css"
                            : "text/html";
                        return new WebResourceResponse(mime, "UTF-8", is);
                    } catch (Exception ignored) {}
                }
                return super.shouldInterceptRequest(view, request);
            }
        });

        webView.addJavascriptInterface(new VeronikaJsBridge(), "VeronikaNative");
        setContentView(webView);
        webView.loadUrl("https://appassets.androidplatform.net/veronika/index.html");
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_SPEECH && resultCode == RESULT_OK && data != null) {
            ArrayList<String> matches = data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
            if (matches != null && !matches.isEmpty()) {
                String spoken = JSONObject.quote(matches.get(0));
                webView.post(() -> webView.evaluateJavascript("window.onNativeSpeech(" + spoken + ");", null));
            }
        }
    }

    @Override
    protected void onDestroy() {
        if (tts != null) tts.shutdown();
        executor.shutdownNow();
        super.onDestroy();
    }

    public final class VeronikaJsBridge {
        @JavascriptInterface
        public void login(String serverUrl, String email, String password, String deviceName) {
            executor.submit(() -> {
                try {
                    sync.setServerUrl(serverUrl);
                    JSONObject res = sync.login(email, password, deviceName);
                    // Never forward raw JWT tokens to JS — return status + user/device IDs only
                    JSONObject safe = new JSONObject();
                    safe.put("ok", true);
                    safe.put("user_id", res.getInt("user_id"));
                    safe.put("device_id", res.getInt("device_id"));
                    emitJs("onAuthResult", safe.toString());
                } catch (Exception e) {
                    emitJs("onAuthResult", "{\"ok\":false,\"error\":" + JSONObject.quote(e.getMessage()) + "}");
                }
            });
        }

        @JavascriptInterface
        public void sendChat(String text) {
            executor.submit(() -> {
                try {
                    JSONObject res = sync.sendChatMessage("user", text, null);
                    emitJs("onSyncUpdate", res.toString());
                } catch (Exception e) {
                    emitJs("onSyncError", JSONObject.quote(e.getMessage()));
                }
            });
        }

        @JavascriptInterface
        public void syncAll() {
            executor.submit(() -> {
                try {
                    int pushed = sync.flushOutbox();
                    JSONObject out = new JSONObject();
                    out.put("pushed", pushed);
                    out.put("conversations", sync.fetchChatHistory());
                    out.put("memories", sync.fetchMemories());
                    out.put("tasks", sync.fetchTasks());
                    emitJs("onFullSync", out.toString());
                } catch (Exception e) {
                    emitJs("onSyncError", JSONObject.quote(e.getMessage()));
                }
            });
        }

        @JavascriptInterface
        public void requestRemotePcTask(String title, String description, boolean ownerConfirmed) {
            if (!ownerConfirmed) {
                emitJs("onSyncError", JSONObject.quote("Confirmation required before queuing remote PC task."));
                return;
            }
            executor.submit(() -> {
                try {
                    JSONObject res = sync.createTask("[PC_REMOTE] " + title, description, "pending");
                    emitJs("onSyncUpdate", res.toString());
                } catch (Exception e) {
                    emitJs("onSyncError", JSONObject.quote(e.getMessage()));
                }
            });
        }

        @JavascriptInterface
        public void startVoiceInput() {
            runOnUiThread(() -> {
                Intent i = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
                i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
                i.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "en-IN");
                startActivityForResult(i, REQ_SPEECH);
            });
        }

        @JavascriptInterface
        public void speak(String text) {
            if (tts != null) {
                tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "veronika-tts");
            }
        }

        private void emitJs(String fn, String jsonArg) {
            webView.post(() -> webView.evaluateJavascript("if(window." + fn + ")window." + fn + "(" + jsonArg + ");", null));
        }
    }
}
