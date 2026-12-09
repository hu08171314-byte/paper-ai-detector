package com.example.paperai;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Bundle;
import android.webkit.JavascriptInterface;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class MainActivity extends Activity {

    private WebView web;
    private SharedPreferences prefs;
    private final ExecutorService pool = Executors.newFixedThreadPool(2);

    private static final String PREF_NAME = "paperai_api_config";
    private static final String K_PROVIDER = "provider";
    private static final String K_BASE = "base_url";
    private static final String K_KEY = "api_key";
    private static final String K_MODEL = "model";
    private static final String K_TIMEOUT = "timeout";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences(PREF_NAME, MODE_PRIVATE);
        web = new WebView(this);
        setContentView(web);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        s.setDefaultTextEncodingName("utf-8");

        web.setWebViewClient(new WebViewClient());
        web.addJavascriptInterface(new JsBridge(), "AndroidBridge");
        web.loadUrl("file:///android_asset/index.html");
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    private String readAsset(String name) {
        try {
            InputStream is = getAssets().open(name);
            BufferedReader br = new BufferedReader(new InputStreamReader(is, "UTF-8"));
            StringBuilder sb = new StringBuilder();
            String line;
            while ((line = br.readLine()) != null) sb.append(line).append('\n');
            br.close();
            return sb.toString();
        } catch (Exception e) {
            return "{}";
        }
    }

    /* 把 base_url 规范成 /chat/completions 端点，与桌面版 ai_api._endpoint 一致 */
    private static String endpoint(String baseUrl) {
        String b = baseUrl == null ? "" : baseUrl.trim();
        while (b.endsWith("/")) b = b.substring(0, b.length() - 1);
        if (b.endsWith("/chat/completions")) return b;
        return b + "/chat/completions";
    }

    /* 同步 POST，返回原始响应文本；异常由调用方转成 JSON */
    private String postChat(String baseUrl, String apiKey, String model,
                            String systemPrompt, String userPrompt,
                            int maxTokens, int timeoutSec) throws Exception {
        JSONObject body = new JSONObject();
        body.put("model", model == null || model.trim().isEmpty() ? "deepseek-chat" : model.trim());
        JSONArray messages = new JSONArray();
        messages.put(new JSONObject().put("role", "system").put("content", systemPrompt));
        messages.put(new JSONObject().put("role", "user").put("content", userPrompt));
        body.put("messages", messages);
        body.put("max_tokens", maxTokens > 0 ? maxTokens : 2000);
        body.put("temperature", 0.2);
        body.put("stream", false);

        URL url = new URL(endpoint(baseUrl));
        HttpURLConnection conn = (HttpURLConnection) url.openConnection();
        conn.setRequestMethod("POST");
        conn.setConnectTimeout(timeoutSec * 1000);
        conn.setReadTimeout(timeoutSec * 1000);
        conn.setDoOutput(true);
        conn.setRequestProperty("Content-Type", "application/json; charset=utf-8");
        conn.setRequestProperty("Accept", "application/json");
        conn.setRequestProperty("Authorization", "Bearer " + (apiKey == null ? "" : apiKey.trim()));

        OutputStream os = conn.getOutputStream();
        os.write(body.toString().getBytes(StandardCharsets.UTF_8));
        os.close();

        int code = conn.getResponseCode();
        InputStream is = code >= 200 && code < 300 ? conn.getInputStream() : conn.getErrorStream();
        String resp = "";
        if (is != null) {
            BufferedReader br = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder();
            String line;
            while ((line = br.readLine()) != null) sb.append(line).append('\n');
            br.close();
            resp = sb.toString();
        }
        conn.disconnect();
        if (code < 200 || code >= 300) {
            throw new RuntimeException("HTTP " + code + "：" + resp.substring(0, Math.min(240, resp.length())));
        }
        return resp;
    }

    private void callJs(final String callbackName, final String jsonArg) {
        web.post(new Runnable() {
            @Override
            public void run() {
                try {
                    web.evaluateJavascript(
                        "javascript:if(typeof " + callbackName + "==='function'){" + callbackName + "(" + JSONObject.quote(jsonArg) + ");}",
                        null);
                } catch (Exception e) {
                    // 页面可能已销毁，忽略
                }
            }
        });
    }

    public class JsBridge {
        @JavascriptInterface
        public String getRules() { return readAsset("rules.json"); }

        @JavascriptInterface
        public String getReplacements() { return readAsset("replacements.json"); }

        @JavascriptInterface
        public String getPlagiarism() { return readAsset("plagiarism.json"); }

        /* 返回联网检测所需资源（提示词/预设/上限）与本地已保存配置 */
        @JavascriptInterface
        public String getAiAssets() {
            try {
                JSONObject out = new JSONObject(readAsset("ai_api_config.json"));
                JSONObject saved = new JSONObject();
                saved.put(K_PROVIDER, prefs.getString(K_PROVIDER, "deepseek"));
                saved.put(K_BASE, prefs.getString(K_BASE, ""));
                saved.put(K_KEY, prefs.getString(K_KEY, ""));
                saved.put(K_MODEL, prefs.getString(K_MODEL, ""));
                saved.put(K_TIMEOUT, prefs.getInt(K_TIMEOUT, 60));
                out.put("saved", saved);
                return out.toString();
            } catch (Exception e) {
                return "{\"system\":\"\",\"presets\":{},\"saved\":{}}";
            }
        }

        @JavascriptInterface
        public String saveAiConfig(String provider, String baseUrl, String apiKey, String model, int timeout) {
            try {
                SharedPreferences.Editor ed = prefs.edit();
                ed.putString(K_PROVIDER, provider == null ? "" : provider);
                ed.putString(K_BASE, baseUrl == null ? "" : baseUrl.trim());
                ed.putString(K_KEY, apiKey == null ? "" : apiKey.trim());
                ed.putString(K_MODEL, model == null ? "" : model.trim());
                ed.putInt(K_TIMEOUT, timeout > 0 ? timeout : 60);
                ed.apply();
                return "ok";
            } catch (Exception e) {
                return "error：" + e.getMessage();
            }
        }

        /* 异步联网检测：reqJson 含 base_url/api_key/model/system/user/max_tokens/timeout，
           完成后回调 JS 函数 callbackName(jsonResult)。 */
        @JavascriptInterface
        public void aiDetect(String reqJson, final String callbackName) {
            final String req = reqJson;
            final String cb = callbackName == null || callbackName.trim().isEmpty()
                    ? "window.__paperAiCb" : callbackName.trim();
            pool.execute(new Runnable() {
                @Override
                public void run() {
                    JSONObject result = new JSONObject();
                    try {
                        JSONObject r = new JSONObject(req);
                        int timeout = r.optInt("timeout", 60);
                        if (timeout < 10) timeout = 10;
                        if (timeout > 120) timeout = 120;
                        String raw = postChat(
                            r.optString("base_url", ""),
                            r.optString("api_key", ""),
                            r.optString("model", ""),
                            r.optString("system", ""),
                            r.optString("user", ""),
                            r.optInt("max_tokens", 2000),
                            timeout);
                        result.put("ok", true);
                        result.put("content", raw);
                    } catch (Exception e) {
                        String msg = e.getMessage() == null ? e.toString() : e.getMessage();
                        String low = msg.toLowerCase();
                        // 把常见 HTTP 错误翻译成中文可操作提示（保留原始响应片段便于排查）
                        String detail = msg.length() > 160 ? msg.substring(0, 160) : msg;
                        if (msg.startsWith("HTTP 401") || msg.startsWith("HTTP 403")) {
                            msg = "API Key 无效或无权限（" + detail + "）。请确认 Key 正确、账户可用。";
                        } else if (msg.startsWith("HTTP 404")) {
                            msg = "接口地址不正确（" + detail + "）。base_url 一般填到 /v1 即可，程序会自动补 /chat/completions。";
                        } else if (msg.startsWith("HTTP 429")) {
                            msg = "请求过于频繁或额度不足（" + detail + "）。稍后再试或检查账户余额。";
                        } else if (low.contains("failed to connect") || low.contains("timed out")
                                || low.contains("time out") || low.contains("unable to resolve")) {
                            msg = "网络连接失败或超时，请检查手机网络、base_url 与超时设置。";
                        }
                        // 用 JSONObject.quote 构造，避免 catch 块内再抛 JSONException
                        callJs(cb, "{\"ok\":false,\"error\":" + JSONObject.quote(msg) + "}");
                        return;
                    }
                    callJs(cb, result.toString());
                }
            });
        }

        @JavascriptInterface
        public void copyText(final String text) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                    cm.setPrimaryClip(ClipData.newPlainText("修改稿", text));
                    Toast.makeText(MainActivity.this, "已复制到剪贴板", Toast.LENGTH_SHORT).show();
                }
            });
        }

        @JavascriptInterface
        public void shareText(final String text) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    Intent send = new Intent(Intent.ACTION_SEND);
                    send.setType("text/plain");
                    send.putExtra(Intent.EXTRA_TEXT, text);
                    try {
                        startActivity(Intent.createChooser(send, "分享修改稿"));
                    } catch (Exception e) {
                        Toast.makeText(MainActivity.this, "没有可分享的应用", Toast.LENGTH_SHORT).show();
                    }
                }
            });
        }
    }
}
