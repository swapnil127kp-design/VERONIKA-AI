package com.veronika.companion;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.UUID;

/**
 * REST client wired to VERONIKA Phase 9/11 FastAPI Sync Server (`server/sync_api.py`).
 * Handles login, JWT refresh, idempotent chat/memory/task sync, and offline outbox flushing.
 */
public final class VeronikaSyncClient {
    private final VeronikaKeystore vault;
    private final OfflineOutboxDb outbox;

    public VeronikaSyncClient(VeronikaKeystore vault, OfflineOutboxDb outbox) {
        this.vault = vault;
        this.outbox = outbox;
    }

    public String getServerUrl() {
        return vault.getString("server_url", "http://10.0.2.2:8000").replaceAll("/+$", "");
    }

    public void setServerUrl(String url) {
        vault.saveString("server_url", url);
    }

    public boolean isLoggedIn() {
        return vault.getDecrypted("access_token") != null;
    }

    public JSONObject login(String email, String password, String deviceName) throws Exception {
        JSONObject body = new JSONObject();
        body.put("email", email);
        body.put("password", password);
        body.put("device_name", deviceName == null || deviceName.isEmpty() ? "Android-Companion" : deviceName);
        body.put("device_type", "android");

        HttpResult res = request("POST", "/api/auth/login", body.toString(), false);
        if (res.code == 200) {
            JSONObject json = new JSONObject(res.body);
            vault.putEncrypted("access_token", json.getString("access_token"));
            vault.putEncrypted("refresh_token", json.getString("refresh_token"));
            vault.saveString("user_id", String.valueOf(json.getInt("user_id")));
            vault.saveString("device_id", String.valueOf(json.getInt("device_id")));
            return json;
        }
        throw new IllegalStateException("Login failed (" + res.code + "): " + res.body);
    }

    public boolean refreshToken() {
        String rt = vault.getDecrypted("refresh_token");
        if (rt == null) return false;
        try {
            JSONObject body = new JSONObject();
            body.put("refresh_token", rt);
            HttpResult res = request("POST", "/api/auth/refresh", body.toString(), false);
            if (res.code == 200) {
                JSONObject json = new JSONObject(res.body);
                vault.putEncrypted("access_token", json.getString("access_token"));
                return true;
            }
        } catch (Exception ignored) {}
        return false;
    }

    public JSONObject sendChatMessage(String role, String content, Integer conversationId) throws Exception {
        String uid = "android-msg-" + UUID.randomUUID().toString();
        JSONObject payload = new JSONObject();
        payload.put("role", role);
        payload.put("content", content);
        payload.put("client_message_id", uid);
        if (conversationId != null) {
            payload.put("conversation_id", conversationId);
        } else {
            payload.put("title", "VERONIKA Mobile Session");
        }

        try {
            HttpResult res = authedRequest("POST", "/api/chat", payload.toString());
            if (res.code >= 200 && res.code < 300) {
                return new JSONObject(res.body);
            }
        } catch (Exception ignored) {}

        outbox.enqueue("chat_message", uid, payload.toString());
        JSONObject queued = new JSONObject();
        queued.put("queued_offline", true);
        queued.put("client_message_id", uid);
        return queued;
    }

    public JSONObject createMemory(String category, String content) throws Exception {
        String uid = "android-mem-" + UUID.randomUUID().toString();
        JSONObject payload = new JSONObject();
        payload.put("category", category);
        payload.put("content", content);
        payload.put("source", "android");
        payload.put("client_memory_id", uid);
        try {
            HttpResult res = authedRequest("POST", "/api/memory", payload.toString());
            if (res.code >= 200 && res.code < 300) {
                return new JSONObject(res.body);
            }
        } catch (Exception ignored) {}
        outbox.enqueue("memory_create", uid, payload.toString());
        JSONObject queued = new JSONObject();
        queued.put("queued_offline", true);
        return queued;
    }

    public JSONObject createTask(String title, String description, String status) throws Exception {
        String uid = "android-task-" + UUID.randomUUID().toString();
        JSONObject payload = new JSONObject();
        payload.put("title", title);
        payload.put("description", description);
        payload.put("status", status == null ? "pending" : status);
        payload.put("client_task_id", uid);
        try {
            HttpResult res = authedRequest("POST", "/api/tasks", payload.toString());
            if (res.code >= 200 && res.code < 300) {
                return new JSONObject(res.body);
            }
        } catch (Exception ignored) {}
        outbox.enqueue("task_create", uid, payload.toString());
        JSONObject queued = new JSONObject();
        queued.put("queued_offline", true);
        return queued;
    }

    public int flushOutbox() {
        int pushed = 0;
        List<OfflineOutboxDb.OutboxItem> pending = outbox.getPending();
        for (OfflineOutboxDb.OutboxItem item : pending) {
            String path = "/api/chat";
            if ("memory_create".equals(item.opType)) path = "/api/memory";
            else if ("task_create".equals(item.opType)) path = "/api/tasks";
            try {
                HttpResult res = authedRequest("POST", path, item.payloadJson);
                if (res.code >= 200 && res.code < 300) {
                    outbox.markSynced(item.id);
                    pushed++;
                }
            } catch (Exception ignored) {
                break;
            }
        }
        return pushed;
    }

    public JSONArray fetchChatHistory() throws Exception {
        HttpResult res = authedRequest("GET", "/api/chat/history", null);
        return res.code == 200 ? new JSONArray(res.body) : new JSONArray();
    }

    public JSONArray fetchMemories() throws Exception {
        HttpResult res = authedRequest("GET", "/api/memory", null);
        return res.code == 200 ? new JSONArray(res.body) : new JSONArray();
    }

    public JSONArray fetchTasks() throws Exception {
        HttpResult res = authedRequest("GET", "/api/tasks", null);
        return res.code == 200 ? new JSONArray(res.body) : new JSONArray();
    }

    private HttpResult authedRequest(String method, String path, String jsonBody) throws Exception {
        HttpResult res = request(method, path, jsonBody, true);
        if (res.code == 401 && refreshToken()) {
            res = request(method, path, jsonBody, true);
        }
        return res;
    }

    private HttpResult request(String method, String path, String jsonBody, boolean withAuth) throws Exception {
        URL url = new URL(getServerUrl() + path);
        HttpURLConnection conn = (HttpURLConnection) url.openConnection();
        conn.setRequestMethod(method);
        conn.setConnectTimeout(7000);
        conn.setReadTimeout(10000);
        conn.setRequestProperty("Accept", "application/json");
        if (withAuth) {
            String token = vault.getDecrypted("access_token");
            if (token != null) {
                conn.setRequestProperty("Authorization", "Bearer " + token);
            }
        }
        if (jsonBody != null) {
            conn.setDoOutput(true);
            conn.setRequestProperty("Content-Type", "application/json; charset=utf-8");
            try (OutputStream os = conn.getOutputStream()) {
                os.write(jsonBody.getBytes(StandardCharsets.UTF_8));
            }
        }
        int code = conn.getResponseCode();
        InputStream is = code >= 400 ? conn.getErrorStream() : conn.getInputStream();
        StringBuilder sb = new StringBuilder();
        if (is != null) {
            try (BufferedReader br = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8))) {
                String line;
                while ((line = br.readLine()) != null) sb.append(line);
            }
        }
        return new HttpResult(code, sb.toString());
    }

    private static final class HttpResult {
        final int code;
        final String body;
        HttpResult(int code, String body) { this.code = code; this.body = body; }
    }
}
