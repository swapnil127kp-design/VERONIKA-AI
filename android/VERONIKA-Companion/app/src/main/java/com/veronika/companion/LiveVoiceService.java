package com.veronika.companion;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.os.Build;
import android.os.IBinder;

/**
 * Foreground microphone voice companion service with explicit Stop notification.
 * Adapted from MYRAA V2 LiveVoiceService (MIT) & Part 7 two-tier voice design.
 */
public final class LiveVoiceService extends Service {
    public static final String CHANNEL_ID = "veronika_voice_channel";
    public static final String ACTION_STOP = "com.veronika.companion.ACTION_STOP_VOICE";
    private static final int NOTIFICATION_ID = 1042;

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && ACTION_STOP.equals(intent.getAction())) {
            stopForeground(true);
            stopSelf();
            return START_NOT_STICKY;
        }
        ensureChannel();
        Intent stopIntent = new Intent(this, LiveVoiceService.class).setAction(ACTION_STOP);
        PendingIntent stopPending = PendingIntent.getService(
            this, 0, stopIntent, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
        );

        Notification.Builder nb = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
            ? new Notification.Builder(this, CHANNEL_ID)
            : new Notification.Builder(this);
        Notification n = nb
            .setContentTitle("VERONIKA Voice Active")
            .setContentText("Tap Stop to end voice capture")
            .setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .addAction(new Notification.Action.Builder(null, "Stop", stopPending).build())
            .setOngoing(true)
            .build();
        startForeground(NOTIFICATION_ID, n);
        return START_NOT_STICKY;
    }

    private void ensureChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationManager nm = getSystemService(NotificationManager.class);
            if (nm != null && nm.getNotificationChannel(CHANNEL_ID) == null) {
                nm.createNotificationChannel(
                    new NotificationChannel(CHANNEL_ID, "VERONIKA Voice", NotificationManager.IMPORTANCE_LOW)
                );
            }
        }
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
