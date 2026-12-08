package com.veronika.companion;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;

import java.util.ArrayList;
import java.util.List;

/**
 * Persistent SQLite offline queue for VERONIKA Android Companion.
 * Ensures chat messages, memory updates, and tasks survive network drops without duplicates.
 */
public final class OfflineOutboxDb extends SQLiteOpenHelper {
    private static final String DB_NAME = "veronika_companion.db";
    private static final int DB_VERSION = 1;

    public static final class OutboxItem {
        public long id;
        public String opType;
        public String clientUid;
        public String payloadJson;
        public String status;
    }

    public OfflineOutboxDb(Context context) {
        super(context, DB_NAME, null, DB_VERSION);
    }

    @Override
    public void onCreate(SQLiteDatabase db) {
        db.execSQL(
            "CREATE TABLE IF NOT EXISTS sync_outbox (" +
            "id INTEGER PRIMARY KEY AUTOINCREMENT, " +
            "op_type TEXT NOT NULL, " +
            "client_uid TEXT NOT NULL UNIQUE, " +
            "payload_json TEXT NOT NULL, " +
            "status TEXT NOT NULL DEFAULT 'pending', " +
            "created_at INTEGER NOT NULL)"
        );
    }

    @Override
    public void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion) {
        onCreate(db);
    }

    public long enqueue(String opType, String clientUid, String payloadJson) {
        SQLiteDatabase db = getWritableDatabase();
        ContentValues cv = new ContentValues();
        cv.put("op_type", opType);
        cv.put("client_uid", clientUid);
        cv.put("payload_json", payloadJson);
        cv.put("status", "pending");
        cv.put("created_at", System.currentTimeMillis());
        return db.insertWithOnConflict("sync_outbox", null, cv, SQLiteDatabase.CONFLICT_REPLACE);
    }

    public List<OutboxItem> getPending() {
        List<OutboxItem> out = new ArrayList<>();
        SQLiteDatabase db = getReadableDatabase();
        try (Cursor c = db.rawQuery(
            "SELECT id, op_type, client_uid, payload_json, status FROM sync_outbox WHERE status = 'pending' ORDER BY id ASC",
            null
        )) {
            while (c.moveToNext()) {
                OutboxItem item = new OutboxItem();
                item.id = c.getLong(0);
                item.opType = c.getString(1);
                item.clientUid = c.getString(2);
                item.payloadJson = c.getString(3);
                item.status = c.getString(4);
                out.add(item);
            }
        }
        return out;
    }

    public void markSynced(long id) {
        SQLiteDatabase db = getWritableDatabase();
        ContentValues cv = new ContentValues();
        cv.put("status", "synced");
        db.update("sync_outbox", cv, "id = ?", new String[]{String.valueOf(id)});
    }
}
