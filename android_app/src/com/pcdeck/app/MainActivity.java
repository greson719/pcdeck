package com.pcdeck.app;

import android.Manifest;
import android.app.Activity;
import android.app.DownloadManager;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.ContentResolver;
import android.content.ContentUris;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.content.pm.Signature;
import java.security.MessageDigest;
import java.util.List;
import android.content.res.Configuration;
import android.database.Cursor;
import android.graphics.Color;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioRecord;
import android.media.AudioTrack;
import android.media.MediaRecorder;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.ParcelFileDescriptor;
import android.os.PowerManager;
import android.net.wifi.WifiManager;
import android.provider.MediaStore;
import android.provider.OpenableColumns;
import android.provider.Settings;
import android.view.View;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.view.inputmethod.InputMethodManager;
import android.util.Log;
import android.annotation.TargetApi;
import android.webkit.DownloadListener;
import android.webkit.JavascriptInterface;
import android.webkit.MimeTypeMap;
import android.webkit.PermissionRequest;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.Toast;
import android.view.ViewGroup;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.util.Enumeration;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONObject;

public class MainActivity extends Activity {

    private WebView webView;
    private static final int CAMERA_PERMISSION_REQUEST = 101;
    private static final int FILE_CHOOSER_REQUEST = 102;
    private static final int STORAGE_PERMISSION_REQUEST = 103;
    private static final int NOTIF_PERMISSION_REQUEST = 104;
    private static final int MIC_PERMISSION_REQUEST = 105;
    private static final int WEB_PERMISSION_REQUEST = 106;
    private ValueCallback<Uri[]> mUploadMessage;
    private PermissionRequest mPendingWebPermissionRequest;
    private String mPendingMicHost = null;
    private int mPendingMicPort = 8002;
    private volatile String mLastPairingToken = "";
    private WebAppInterface webAppInterface = null;
    private View mCustomView = null;
    private WebChromeClient.CustomViewCallback mCustomViewCallback = null;

    private static final String NOTIF_CHANNEL_ID = "pcdeck_transfers_channel";
    private static final int TRANSFER_NOTIF_ID = 2026;
    private NotificationManager notificationManager = null;

    private void createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel channel = new NotificationChannel(
                NOTIF_CHANNEL_ID,
                "PCDeck Transfers",
                NotificationManager.IMPORTANCE_LOW
            );
            channel.setDescription("Shows live progress for active PCDeck file transfers");
            channel.setShowBadge(false);
            channel.enableVibration(false);
            channel.setSound(null, null);
            NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm != null) {
                nm.createNotificationChannel(channel);
            }
        }
    }

    public void requestNotificationPermissionIfNeeded() {
        if (Build.VERSION.SDK_INT >= 33) {
            if (checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, NOTIF_PERMISSION_REQUEST);
            }
        }
    }

    private void updateTransferNotification(String title, String text, int progress, boolean ongoing) {
        try {
            if (notificationManager == null) {
                notificationManager = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
            }
            if (notificationManager == null) return;

            Intent intent = new Intent(this, MainActivity.class);
            intent.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP);
            PendingIntent pendingIntent = PendingIntent.getActivity(
                this, 0, intent,
                Build.VERSION.SDK_INT >= Build.VERSION_CODES.M ? PendingIntent.FLAG_IMMUTABLE : 0
            );

            android.app.Notification.Builder builder;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                builder = new android.app.Notification.Builder(this, NOTIF_CHANNEL_ID);
            } else {
                builder = new android.app.Notification.Builder(this);
            }

            builder.setContentTitle(title)
                   .setContentText(text)
                   .setSmallIcon(R.drawable.ic_notification)
                   .setContentIntent(pendingIntent)
                   .setOngoing(ongoing)
                   .setAutoCancel(!ongoing)
                   .setOnlyAlertOnce(true);

            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
                builder.setColor(0xFF00FF9D);
            }

            if (progress >= 0 && progress <= 100 && ongoing) {
                builder.setProgress(100, progress, false);
            } else {
                builder.setProgress(0, 0, false);
            }

            notificationManager.notify(TRANSFER_NOTIF_ID, builder.build());
        } catch (Exception ignored) {}
    }

    private void clearTransferNotification() {
        try {
            if (notificationManager != null) {
                notificationManager.cancel(TRANSFER_NOTIF_ID);
            }
        } catch (Exception ignored) {}
    }

    private String formatSize(long bytes) {
        if (bytes <= 0) return "0 B";
        if (bytes < 1024) return bytes + " B";
        if (bytes < 1048576) return String.format(java.util.Locale.US, "%.1f KB", bytes / 1024.0);
        if (bytes < 1073741824L) return String.format(java.util.Locale.US, "%.1f MB", bytes / 1048576.0);
        return String.format(java.util.Locale.US, "%.2f GB", bytes / 1073741824.0);
    }

    private PowerManager.WakeLock transferWakeLock = null;
    private WifiManager.WifiLock transferWifiLock = null;
    private WifiManager.MulticastLock multicastLock = null;
    private static final int DISCOVERY_PORT = 8001;
    private long lastDiscoveryTime = 0;

    public synchronized void startUdpDiscovery() {
        long now = System.currentTimeMillis();
        if (now - lastDiscoveryTime < 800) return; // Debounce rapid triggers
        lastDiscoveryTime = now;

        new Thread(new Runnable() {
            @Override
            public void run() {
                DatagramSocket socket = null;
                try {
                    WifiManager wm = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
                    if (wm != null) {
                        try {
                            if (multicastLock == null) {
                                multicastLock = wm.createMulticastLock("PCDeck:DiscoveryLock");
                                multicastLock.setReferenceCounted(false);
                            }
                            if (multicastLock != null && !multicastLock.isHeld()) {
                                multicastLock.acquire();
                            }
                        } catch (Exception ignored) {}
                    }

                    socket = new DatagramSocket();
                    socket.setBroadcast(true);
                    socket.setSoTimeout(1200);

                    byte[] sendData = "PCDECK_DISCOVER".getBytes("UTF-8");

                    // Collect all broadcast targets (global + active interface subnets)
                    List<InetAddress> broadcastTargets = new ArrayList<InetAddress>();
                    broadcastTargets.add(InetAddress.getByName("255.255.255.255"));

                    if (wm != null && wm.getDhcpInfo() != null) {
                        try {
                            int netmask = wm.getDhcpInfo().netmask;
                            int ip = wm.getDhcpInfo().ipAddress;
                            if (netmask != 0 && ip != 0) {
                                int bcast = (ip & netmask) | ~netmask;
                                String bcastStr = String.format(java.util.Locale.US, "%d.%d.%d.%d",
                                    (bcast & 0xff), (bcast >> 8 & 0xff), (bcast >> 16 & 0xff), (bcast >> 24 & 0xff));
                                broadcastTargets.add(InetAddress.getByName(bcastStr));
                            }
                        } catch (Exception ignored) {}
                    }

                    try {
                        Enumeration<NetworkInterface> interfaces = NetworkInterface.getNetworkInterfaces();
                        while (interfaces != null && interfaces.hasMoreElements()) {
                            NetworkInterface networkInterface = interfaces.nextElement();
                            if (networkInterface.isLoopback() || !networkInterface.isUp()) continue;
                            for (InterfaceAddress interfaceAddress : networkInterface.getInterfaceAddresses()) {
                                InetAddress broadcast = interfaceAddress.getBroadcast();
                                if (broadcast != null && !broadcastTargets.contains(broadcast)) {
                                    broadcastTargets.add(broadcast);
                                }
                            }
                        }
                    } catch (Exception ignored) {}

                    // Broadcast discovery packet to all targets
                    for (InetAddress target : broadcastTargets) {
                        try {
                            DatagramPacket sendPacket = new DatagramPacket(sendData, sendData.length, target, DISCOVERY_PORT);
                            socket.send(sendPacket);
                        } catch (Exception ignored) {}
                    }

                    // Listen for instant response (< 5ms)
                    byte[] recvBuf = new byte[1024];
                    DatagramPacket recvPacket = new DatagramPacket(recvBuf, recvBuf.length);

                    long listenDeadline = System.currentTimeMillis() + 1200;
                    while (System.currentTimeMillis() < listenDeadline) {
                        try {
                            socket.receive(recvPacket);
                            String message = new String(recvPacket.getData(), 0, recvPacket.getLength(), "UTF-8").trim();
                            if (message.startsWith("PCDECK_SERVER:") || message.startsWith("PCDECK_BEACON:")) {
                                String[] parts = message.split(":", -1);
                                final String rawPort = parts.length > 1 && !parts[1].isEmpty() ? parts[1].trim() : "8000";
                                final String rawIp = parts.length > 3 && !parts[3].isEmpty() ? parts[3].trim() : recvPacket.getAddress().getHostAddress();
                                final String rawToken = parts.length > 5 ? parts[5].trim() : "";

                                if (!rawIp.matches("^[A-Za-z0-9._-]+$") || !rawPort.matches("^\\d{1,5}$")) {
                                    continue;
                                }
                                final String serverPort = rawPort;
                                final String serverIp = rawIp;
                                final String serverToken = rawToken.matches("^[A-Za-z0-9_-]{0,128}$") ? rawToken : "";
                                if (!serverToken.isEmpty()) {
                                    mLastPairingToken = serverToken;
                                }

                                runOnUiThread(new Runnable() {
                                    @Override
                                    public void run() {
                                        if (webView != null) {
                                            String js = "if (window.onServerDiscovered) { window.onServerDiscovered("
                                                + JSONObject.quote(serverIp) + ", "
                                                + JSONObject.quote(serverPort) + ", "
                                                + JSONObject.quote(serverToken) + "); }";
                                            webView.evaluateJavascript(js, null);
                                        }
                                    }
                                });
                                break; // Instant discovery complete!
                            }
                        } catch (java.net.SocketTimeoutException e) {
                            break;
                        }
                    }
                } catch (Exception ignored) {
                } finally {
                    if (socket != null) {
                        try { socket.close(); } catch (Exception ignored) {}
                    }
                    if (multicastLock != null && multicastLock.isHeld()) {
                        try { multicastLock.release(); } catch (Exception ignored) {}
                    }
                }
            }
        }, "PCDeck-UDP-Discover").start();
    }

    private synchronized void acquireTransferLocks() {
        try {
            if (transferWakeLock == null) {
                PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
                if (pm != null) {
                    transferWakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "PCDeck:TransferWakeLock");
                    transferWakeLock.setReferenceCounted(false);
                }
            }
            if (transferWakeLock != null && !transferWakeLock.isHeld()) {
                transferWakeLock.acquire(3600000); // 1 hour max safety limit
            }
        } catch (Exception ignored) {}

        try {
            if (transferWifiLock == null) {
                WifiManager wm = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
                if (wm != null) {
                    transferWifiLock = wm.createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "PCDeck:TransferWifiLock");
                    transferWifiLock.setReferenceCounted(false);
                }
            }
            if (transferWifiLock != null && !transferWifiLock.isHeld()) {
                transferWifiLock.acquire();
            }
        } catch (Exception ignored) {}
    }

    private synchronized void releaseTransferLocks() {
        try {
            if (transferWakeLock != null && transferWakeLock.isHeld()) {
                transferWakeLock.release();
            }
        } catch (Exception ignored) {}
        try {
            if (transferWifiLock != null && transferWifiLock.isHeld()) {
                transferWifiLock.release();
            }
        } catch (Exception ignored) {}
    }

    private WifiManager.WifiLock streamWifiLock = null;

    private synchronized void acquireStreamingWifiLock() {
        try {
            if (streamWifiLock == null) {
                WifiManager wm = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
                if (wm != null) {
                    int mode = WifiManager.WIFI_MODE_FULL_HIGH_PERF;
                    if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.Q) {
                        mode = WifiManager.WIFI_MODE_FULL_LOW_LATENCY;
                    }
                    streamWifiLock = wm.createWifiLock(mode, "PCDeck:StreamLowLatencyLock");
                    streamWifiLock.setReferenceCounted(false);
                }
            }
            if (streamWifiLock != null && !streamWifiLock.isHeld()) {
                streamWifiLock.acquire();
            }
        } catch (Exception ignored) {}
    }

    private synchronized void releaseStreamingWifiLock() {
        try {
            if (streamWifiLock != null && streamWifiLock.isHeld()) {
                streamWifiLock.release();
            }
        } catch (Exception ignored) {}
    }

    // --- Gyroscope Super Motion Sensor Engine ---
    private SensorManager mSensorManager = null;
    private Sensor mRotationSensor = null;
    private Sensor mGyroSensor = null;
    private volatile boolean mNativeGyroActive = false;
    private final float[] mRotationMatrix = new float[9];
    private final float[] mOrientationAngles = new float[3];
    private long mLastGyroDispatchTime = 0;

    private final SensorEventListener mSensorListener = new SensorEventListener() {
        @Override
        public void onSensorChanged(SensorEvent event) {
            if (!mNativeGyroActive) return;
            long now = System.currentTimeMillis();
            if (now - mLastGyroDispatchTime < 14) return; // ~60Hz rate limit for ultra-low latency
            mLastGyroDispatchTime = now;

            if (event.sensor.getType() == Sensor.TYPE_GYROSCOPE) {
                final float gx = (float) Math.toDegrees(event.values[0]); // pitch rate deg/s
                final float gy = (float) Math.toDegrees(event.values[1]); // roll rate deg/s
                final float gz = (float) Math.toDegrees(event.values[2]); // yaw rate deg/s
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        if (webView != null) {
                            webView.evaluateJavascript(
                                String.format(java.util.Locale.US, "if(window.onNativeGyroRate) window.onNativeGyroRate(%.2f, %.2f, %.2f);", gx, gy, gz),
                                null
                            );
                        }
                    }
                });
                return;
            }

            if (event.sensor.getType() == Sensor.TYPE_GAME_ROTATION_VECTOR ||
                event.sensor.getType() == Sensor.TYPE_ROTATION_VECTOR) {
                SensorManager.getRotationMatrixFromVector(mRotationMatrix, event.values);
                SensorManager.getOrientation(mRotationMatrix, mOrientationAngles);
                final float yawDeg = (float) Math.toDegrees(mOrientationAngles[0]);
                final float pitchDeg = (float) Math.toDegrees(mOrientationAngles[1]);
                final float rollDeg = (float) Math.toDegrees(mOrientationAngles[2]);

                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        if (webView != null) {
                            webView.evaluateJavascript(
                                String.format(java.util.Locale.US, "if(window.onNativeGyroUpdate) window.onNativeGyroUpdate(%.2f, %.2f, %.2f);", rollDeg, pitchDeg, yawDeg),
                                null
                            );
                        }
                    }
                });
            }
        }

        @Override
        public void onAccuracyChanged(Sensor sensor, int accuracy) {}
    };

    public synchronized boolean isGyroSensorAvailable() {
        try {
            if (mSensorManager == null) {
                mSensorManager = (SensorManager) getSystemService(Context.SENSOR_SERVICE);
            }
            if (mSensorManager == null) return false;
            return mSensorManager.getDefaultSensor(Sensor.TYPE_GAME_ROTATION_VECTOR) != null ||
                   mSensorManager.getDefaultSensor(Sensor.TYPE_ROTATION_VECTOR) != null ||
                   mSensorManager.getDefaultSensor(Sensor.TYPE_GYROSCOPE) != null;
        } catch (Exception ignored) {
            return false;
        }
    }

    public synchronized boolean startSensorTracking() {
        try {
            if (mSensorManager == null) {
                mSensorManager = (SensorManager) getSystemService(Context.SENSOR_SERVICE);
            }
            if (mSensorManager == null) return false;

            mRotationSensor = mSensorManager.getDefaultSensor(Sensor.TYPE_GAME_ROTATION_VECTOR);
            if (mRotationSensor == null) {
                mRotationSensor = mSensorManager.getDefaultSensor(Sensor.TYPE_ROTATION_VECTOR);
            }
            mGyroSensor = mSensorManager.getDefaultSensor(Sensor.TYPE_GYROSCOPE);

            boolean registered = false;
            if (mRotationSensor != null) {
                mSensorManager.registerListener(mSensorListener, mRotationSensor, SensorManager.SENSOR_DELAY_GAME);
                registered = true;
            }
            if (mGyroSensor != null) {
                mSensorManager.registerListener(mSensorListener, mGyroSensor, SensorManager.SENSOR_DELAY_GAME);
                registered = true;
            }
            mNativeGyroActive = registered;
            return registered;
        } catch (Exception e) {
            android.util.Log.e("PCDeck-Sensor", "Cannot start gyro sensor: " + e.getMessage());
            return false;
        }
    }

    public synchronized void stopSensorTracking() {
        try {
            mNativeGyroActive = false;
            if (mSensorManager != null) {
                mSensorManager.unregisterListener(mSensorListener);
            }
        } catch (Exception ignored) {}
    }

    public boolean hasStorageAccessPermission() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            return Environment.isExternalStorageManager();
        } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            return checkSelfPermission(Manifest.permission.READ_EXTERNAL_STORAGE) == PackageManager.PERMISSION_GRANTED;
        }
        return true;
    }

    public void requestAllStorageAccess() {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                try {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                        if (!Environment.isExternalStorageManager()) {
                            try {
                                Intent intent = new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION);
                                intent.setData(Uri.parse("package:" + getPackageName()));
                                startActivityForResult(intent, STORAGE_PERMISSION_REQUEST);
                            } catch (Exception e) {
                                Intent intent = new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION);
                                startActivityForResult(intent, STORAGE_PERMISSION_REQUEST);
                            }
                        } else {
                            Toast.makeText(MainActivity.this, "Full storage access already granted", Toast.LENGTH_SHORT).show();
                        }
                    } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                        List<String> perms = new ArrayList<String>();
                        if (checkSelfPermission(Manifest.permission.READ_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED) {
                            perms.add(Manifest.permission.READ_EXTERNAL_STORAGE);
                        }
                        if (checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED) {
                            perms.add(Manifest.permission.WRITE_EXTERNAL_STORAGE);
                        }
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                            if (checkSelfPermission(Manifest.permission.READ_MEDIA_IMAGES) != PackageManager.PERMISSION_GRANTED) {
                                perms.add(Manifest.permission.READ_MEDIA_IMAGES);
                            }
                            if (checkSelfPermission(Manifest.permission.READ_MEDIA_VIDEO) != PackageManager.PERMISSION_GRANTED) {
                                perms.add(Manifest.permission.READ_MEDIA_VIDEO);
                            }
                            if (checkSelfPermission(Manifest.permission.READ_MEDIA_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                                perms.add(Manifest.permission.READ_MEDIA_AUDIO);
                            }
                        }
                        if (!perms.isEmpty()) {
                            requestPermissions(perms.toArray(new String[0]), STORAGE_PERMISSION_REQUEST);
                        } else {
                            Toast.makeText(MainActivity.this, "Full storage access already granted", Toast.LENGTH_SHORT).show();
                        }
                    }
                } catch (Exception e) {
                    Toast.makeText(MainActivity.this, "Cannot request storage permissions: " + e.getMessage(), Toast.LENGTH_SHORT).show();
                }
            }
        });
    }

    public void installDownloadedApk(File apkFile) {
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                if (!getPackageManager().canRequestPackageInstalls()) {
                    Toast.makeText(this, "Please allow PCDeck to install app updates", Toast.LENGTH_LONG).show();
                    Intent settingsIntent = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES);
                    settingsIntent.setData(Uri.parse("package:" + getPackageName()));
                    startActivity(settingsIntent);
                }
            }

            Intent intent = new Intent(Intent.ACTION_VIEW);
            Uri apkUri = GenericFileProvider.getUriForFile(apkFile);
            intent.setDataAndType(apkUri, "application/vnd.android.package-archive");
            intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION);
            startActivity(intent);
        } catch (Exception e) {
            Toast.makeText(this, "Cannot launch installer: " + e.getMessage(), Toast.LENGTH_LONG).show();
        }
    }

    public class WebAppInterface {
        Context mContext;
        private boolean isProActive = true;

        WebAppInterface(Context c) {
            mContext = c;
        }

        @JavascriptInterface
        public int getAppVersionCode() {
            try {
                return getPackageManager().getPackageInfo(getPackageName(), 0).versionCode;
            } catch (Exception e) {
                return 279;
            }
        }

        @JavascriptInterface
        public String getAppVersionName() {
            try {
                return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
            } catch (Exception e) {
                return "2.8.2";
            }
        }

        @JavascriptInterface
        public boolean isNativeApp() {
            return true;
        }

        @JavascriptInterface
        public void saveLastTab(final String tabId) {
            if (tabId == null || tabId.trim().isEmpty()) return;
            try {
                android.content.SharedPreferences prefs = mContext.getSharedPreferences("pcdeck_settings", Context.MODE_PRIVATE);
                prefs.edit().putString("last_active_tab", tabId.trim()).apply();
            } catch (Exception ignored) {}
        }

        @JavascriptInterface
        public String getLastTab() {
            try {
                android.content.SharedPreferences prefs = mContext.getSharedPreferences("pcdeck_settings", Context.MODE_PRIVATE);
                return prefs.getString("last_active_tab", "");
            } catch (Exception ignored) {
                return "";
            }
        }

        @JavascriptInterface
        public void openExternalUrl(final String url) {
            if (url == null || url.trim().isEmpty()) return;
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    try {
                        Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(url.trim()));
                        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                        mContext.startActivity(intent);
                    } catch (Exception e) {
                        Log.e("PCDeck-App", "Error opening external url: " + url, e);
                    }
                }
            });
        }

        @JavascriptInterface
        public void playMediaInExternalPlayer(final String streamUrl, final String mimeType) {
            if (streamUrl == null || streamUrl.trim().isEmpty()) return;
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    try {
                        Intent intent = new Intent(Intent.ACTION_VIEW);
                        Uri uri = Uri.parse(streamUrl.trim());
                        String type = (mimeType != null && !mimeType.trim().isEmpty()) ? mimeType.trim() : "video/*";
                        intent.setDataAndType(uri, type);
                        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION);
                        mContext.startActivity(Intent.createChooser(intent, "Play in External Player (VLC / MX Player)"));
                    } catch (Exception e) {
                        Log.e("PCDeck-App", "Error launching external player for: " + streamUrl, e);
                        Toast.makeText(mContext, "No external video player found", Toast.LENGTH_SHORT).show();
                    }
                }
            });
        }

        @JavascriptInterface
        public void sendEmail(final String to, final String subject, final String body) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    String targetEmail = (to != null && !to.trim().isEmpty()) ? to.trim() : "gresonparichha719@gmail.com";
                    try {
                        Intent intent = new Intent(Intent.ACTION_SENDTO);
                        intent.setData(Uri.parse("mailto:" + Uri.encode(targetEmail)));
                        if (subject != null) intent.putExtra(Intent.EXTRA_SUBJECT, subject);
                        if (body != null) intent.putExtra(Intent.EXTRA_TEXT, body);
                        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                        mContext.startActivity(Intent.createChooser(intent, "Send Email..."));
                    } catch (Exception e) {
                        try {
                            String mailUrl = "mailto:" + Uri.encode(targetEmail);
                            if (subject != null || body != null) {
                                mailUrl += "?subject=" + Uri.encode(subject != null ? subject : "") + "&body=" + Uri.encode(body != null ? body : "");
                            }
                            Intent fallback = new Intent(Intent.ACTION_VIEW, Uri.parse(mailUrl));
                            fallback.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                            mContext.startActivity(fallback);
                        } catch (Exception err) {
                            Log.e("PCDeck-App", "Error sending email via intent", err);
                        }
                    }
                }
            });
        }

        @JavascriptInterface
        public void discoverServer() {
            MainActivity.this.startUdpDiscovery();
        }

        @JavascriptInterface
        public String getDeviceIp() {
            try {
                WifiManager wm = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
                if (wm != null) {
                    int ip = wm.getConnectionInfo().getIpAddress();
                    if (ip != 0) {
                        return String.format(java.util.Locale.US, "%d.%d.%d.%d",
                            (ip & 0xff), (ip >> 8 & 0xff), (ip >> 16 & 0xff), (ip >> 24 & 0xff));
                    }
                }
            } catch (Exception ignored) {}

            try {
                Enumeration<NetworkInterface> interfaces = NetworkInterface.getNetworkInterfaces();
                String fallbackIp = "";
                while (interfaces != null && interfaces.hasMoreElements()) {
                    NetworkInterface iface = interfaces.nextElement();
                    if (iface.isLoopback() || !iface.isUp()) continue;
                    String ifName = iface.getName().toLowerCase();
                    boolean isVpn = ifName.startsWith("tun") || ifName.startsWith("tap") || ifName.startsWith("ppp") || ifName.startsWith("p2p") || ifName.startsWith("dummy");
                    for (InterfaceAddress addr : iface.getInterfaceAddresses()) {
                        InetAddress inet = addr.getAddress();
                        if (inet != null && !inet.isLoopbackAddress() && inet instanceof java.net.Inet4Address) {
                            String host = inet.getHostAddress();
                            if (!isVpn && (ifName.startsWith("wlan") || ifName.startsWith("eth") || ifName.startsWith("en"))) {
                                return host; // Prioritize physical Wi-Fi or Ethernet
                            }
                            if (!isVpn && fallbackIp.isEmpty()) {
                                fallbackIp = host;
                            }
                        }
                    }
                }
                if (!fallbackIp.isEmpty()) return fallbackIp;
            } catch (Exception ignored) {}
            return "";
        }

        @JavascriptInterface
        public String getGatewayIp() {
            try {
                WifiManager wm = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
                if (wm != null && wm.getDhcpInfo() != null) {
                    int gw = wm.getDhcpInfo().gateway;
                    if (gw != 0) {
                        return String.format(java.util.Locale.US, "%d.%d.%d.%d",
                            (gw & 0xff), (gw >> 8 & 0xff), (gw >> 16 & 0xff), (gw >> 24 & 0xff));
                    }
                }
            } catch (Exception ignored) {}
            return "";
        }

        @JavascriptInterface
        public String getAllSubnets() {
            try {
                org.json.JSONArray arr = new org.json.JSONArray();
                String devIp = getDeviceIp();
                if (devIp != null && devIp.contains(".")) {
                    String sub = devIp.substring(0, devIp.lastIndexOf('.'));
                    arr.put(sub);
                }
                String gwIp = getGatewayIp();
                if (gwIp != null && gwIp.contains(".")) {
                    String sub = gwIp.substring(0, gwIp.lastIndexOf('.'));
                    boolean exists = false;
                    for (int i = 0; i < arr.length(); i++) {
                        if (arr.getString(i).equals(sub)) { exists = true; break; }
                    }
                    if (!exists) arr.put(sub);
                }
                Enumeration<NetworkInterface> interfaces = NetworkInterface.getNetworkInterfaces();
                while (interfaces != null && interfaces.hasMoreElements()) {
                    NetworkInterface iface = interfaces.nextElement();
                    if (iface.isLoopback() || !iface.isUp()) continue;
                    String ifName = iface.getName().toLowerCase();
                    if (ifName.startsWith("tun") || ifName.startsWith("tap") || ifName.startsWith("ppp") || ifName.startsWith("dummy")) continue;
                    for (InterfaceAddress addr : iface.getInterfaceAddresses()) {
                        InetAddress inet = addr.getAddress();
                        if (inet != null && !inet.isLoopbackAddress() && inet instanceof java.net.Inet4Address) {
                            String h = inet.getHostAddress();
                            if (h != null && h.contains(".")) {
                                String sub = h.substring(0, h.lastIndexOf('.'));
                                boolean exists = false;
                                for (int i = 0; i < arr.length(); i++) {
                                    if (arr.getString(i).equals(sub)) { exists = true; break; }
                                }
                                if (!exists) arr.put(sub);
                            }
                        }
                    }
                }
                return arr.toString();
            } catch (Exception ignored) {}
            return "[]";
        }

        @JavascriptInterface
        public void vibrate(long ms) {
            try {
                android.os.Vibrator v = (android.os.Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
                if (v != null && v.hasVibrator()) {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                        v.vibrate(android.os.VibrationEffect.createOneShot(Math.max(1, Math.min(500, ms)), android.os.VibrationEffect.DEFAULT_AMPLITUDE));
                    } else {
                        v.vibrate(Math.max(1, Math.min(500, ms)));
                    }
                }
            } catch (Exception e) {}
        }

        @JavascriptInterface
        public boolean hasGyroSensor() {
            return MainActivity.this.isGyroSensorAvailable();
        }

        @JavascriptInterface
        public boolean startNativeGyro() {
            return MainActivity.this.startSensorTracking();
        }

        @JavascriptInterface
        public void stopNativeGyro() {
            MainActivity.this.stopSensorTracking();
        }

        @JavascriptInterface
        public void downloadAndInstallApk(final String apkDownloadUrl) {
            new Thread(new Runnable() {
                @Override
                public void run() {
                    HttpURLConnection connection = null;
                    InputStream input = null;
                    OutputStream output = null;
                    try {
                        String currentUrl = apkDownloadUrl;
                        if (currentUrl != null && currentUrl.startsWith("https://") && currentUrl.contains(":8443/")) {
                            currentUrl = "http://" + currentUrl.substring(8).replaceFirst(":8443/", ":8000/");
                        }
                        if (currentUrl != null && !currentUrl.contains("single=1")) {
                            currentUrl += (currentUrl.contains("?") ? "&" : "?") + "single=1";
                        }
                        int redirects = 0;
                        int responseCode = -1;
                        while (redirects < 5) {
                            URL url = new URL(currentUrl);
                            connection = (HttpURLConnection) url.openConnection();
                            connection.setInstanceFollowRedirects(true);
                            connection.setRequestProperty("User-Agent", "PCDeck-Android-App/2.8.2");
                            connection.setRequestProperty("Accept-Encoding", "identity");
                            connection.setConnectTimeout(15000);
                            connection.setReadTimeout(30000);
                            connection.connect();
                            responseCode = connection.getResponseCode();
                            if (responseCode == HttpURLConnection.HTTP_MOVED_PERM ||
                                responseCode == HttpURLConnection.HTTP_MOVED_TEMP ||
                                responseCode == HttpURLConnection.HTTP_SEE_OTHER ||
                                responseCode == 307 || responseCode == 308) {
                                String location = connection.getHeaderField("Location");
                                if (location != null && !location.trim().isEmpty()) {
                                    URL nextUrl = new URL(new URL(currentUrl), location.trim());
                                    currentUrl = nextUrl.toExternalForm();
                                    connection.disconnect();
                                    redirects++;
                                    continue;
                                }
                            }
                            break;
                        }

                        final int finalCode = responseCode;
                        if (responseCode != HttpURLConnection.HTTP_OK) {
                            runOnUiThread(new Runnable() {
                                @Override
                                public void run() {
                                    if (webView != null) {
                                        webView.evaluateJavascript("window.onApkUpdateError && window.onApkUpdateError('Download failed (HTTP " + finalCode + ")');", null);
                                    }
                                    Toast.makeText(MainActivity.this, "Update download failed (HTTP " + finalCode + ")", Toast.LENGTH_SHORT).show();
                                }
                            });
                            return;
                        }

                        int fileLength = connection.getContentLength();
                        File updateDir = new File(getExternalFilesDir(null), "updates");
                        if (!updateDir.exists()) {
                            updateDir.mkdirs();
                        }
                        final File apkFile = new File(updateDir, "PCDeck_Update.apk");
                        if (apkFile.exists()) {
                            apkFile.delete();
                        }

                        input = new java.io.BufferedInputStream(connection.getInputStream(), 32768);
                        output = new java.io.BufferedOutputStream(new FileOutputStream(apkFile), 32768);

                        byte[] data = new byte[16384];
                        long total = 0;
                        int count;
                        long lastReportTime = 0;

                        while ((count = input.read(data)) != -1) {
                            total += count;
                            output.write(data, 0, count);
                            long now = System.currentTimeMillis();
                            if (fileLength > 0 && now - lastReportTime > 120) {
                                lastReportTime = now;
                                final int percent = (int) (total * 100 / fileLength);
                                runOnUiThread(new Runnable() {
                                    @Override
                                    public void run() {
                                        if (webView != null) {
                                            webView.evaluateJavascript("window.onApkUpdateProgress && window.onApkUpdateProgress(" + percent + ");", null);
                                        }
                                    }
                                });
                            }
                        }

                        output.flush();
                        if ((fileLength > 0 && total < fileLength) || total < 100000) {
                            throw new java.io.IOException("Incomplete APK download (" + total + " of " + fileLength + " bytes)");
                        }

                        runOnUiThread(new Runnable() {
                            @Override
                            public void run() {
                                if (webView != null) {
                                    webView.evaluateJavascript("window.onApkUpdateProgress && window.onApkUpdateProgress(100);", null);
                                }
                                installDownloadedApk(apkFile);
                            }
                        });

                    } catch (final Exception e) {
                        runOnUiThread(new Runnable() {
                            @Override
                            public void run() {
                                if (webView != null) {
                                    webView.evaluateJavascript("window.onApkUpdateError && window.onApkUpdateError(" + JSONObject.quote(e.getMessage()) + ");", null);
                                }
                                Toast.makeText(MainActivity.this, "Update error: " + e.getMessage(), Toast.LENGTH_LONG).show();
                            }
                        });
                    } finally {
                        try {
                            if (output != null) output.close();
                            if (input != null) input.close();
                            if (connection != null) connection.disconnect();
                        } catch (Exception ignored) {}
                    }
                }
            }).start();
        }

        @JavascriptInterface
        public void setProStatus(final boolean isPro) {
            this.isProActive = isPro;
            try {
                getSharedPreferences("pcdeck_prefs", Context.MODE_PRIVATE).edit().putBoolean("is_pro", isPro).apply();
            } catch (Exception ignored) {}
        }

        // Official release and development keystore SHA-256 certificate fingerprints
        private static final String RELEASE_CERT_SHA256 = "AC496FA0DEE511959D0F686FCEEB681A334224D6453B43F5CF19855E368A74ED";
        private static final String DEBUG_CERT_SHA256 = "3C96700B1B58F00D49F42C360360F96AEC74D97869DAC1FEB03DB14AECF91A55";

        private boolean verifyApkIntegrity() {
            try {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                    PackageInfo pInfo = getPackageManager().getPackageInfo(
                        getPackageName(),
                        PackageManager.GET_SIGNING_CERTIFICATES
                    );
                    if (pInfo.signingInfo != null) {
                        Signature[] signatures = pInfo.signingInfo.getApkContentsSigners();
                        for (Signature sig : signatures) {
                            if (isTrustedSignature(sig)) return true;
                        }
                    }
                } else {
                    @SuppressWarnings("deprecation")
                    PackageInfo pInfo = getPackageManager().getPackageInfo(
                        getPackageName(),
                        PackageManager.GET_SIGNATURES
                    );
                    if (pInfo.signatures != null) {
                        for (Signature sig : pInfo.signatures) {
                            if (isTrustedSignature(sig)) return true;
                        }
                    }
                }
            } catch (Exception ignored) {}
            return false;
        }

        private boolean isTrustedSignature(Signature signature) {
            try {
                MessageDigest md = MessageDigest.getInstance("SHA-256");
                byte[] digest = md.digest(signature.toByteArray());
                StringBuilder sb = new StringBuilder();
                for (byte b : digest) {
                    sb.append(String.format("%02X", b));
                }
                String hash = sb.toString();
                return RELEASE_CERT_SHA256.equalsIgnoreCase(hash) || DEBUG_CERT_SHA256.equalsIgnoreCase(hash);
            } catch (Exception e) {
                return false;
            }
        }

        public boolean isProUser() {
            return true; // Pro Unlocked for testing & evaluation
        }

        @JavascriptInterface
        public void setOrientation(final String mode) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    if ("landscape".equalsIgnoreCase(mode)) {
                        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE);
                    } else if ("portrait".equalsIgnoreCase(mode)) {
                        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_PORTRAIT);
                    } else if ("sensor".equalsIgnoreCase(mode)) {
                        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_SENSOR);
                    }
                }
            });
        }

        @JavascriptInterface
        public void toggleOrientation() {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    int currentOrientation = getResources().getConfiguration().orientation;
                    if (currentOrientation == Configuration.ORIENTATION_LANDSCAPE) {
                        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_PORTRAIT);
                    } else {
                        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE);
                    }
                }
            });
        }

        @JavascriptInterface
        public String getOrientation() {
            int currentOrientation = getResources().getConfiguration().orientation;
            return currentOrientation == Configuration.ORIENTATION_LANDSCAPE ? "landscape" : "portrait";
        }

        private volatile HttpURLConnection mCurrentDownloadConn = null;
        private volatile boolean mDownloadCancelled = false;
        private final Object mDownloadLock = new Object();

        @JavascriptInterface
        public void cancelDownload() {
            mDownloadCancelled = true;
            final HttpURLConnection conn = mCurrentDownloadConn;
            if (conn != null) {
                new Thread(new Runnable() {
                    @Override
                    public void run() {
                        try {
                            conn.disconnect();
                        } catch (Exception ignored) {}
                    }
                }).start();
            }
        }

        @JavascriptInterface
        public void saveFileToDownloads(final String fileUrl, final String fileName) {
            new Thread(new Runnable() {
                @Override
                public void run() {
                    synchronized (mDownloadLock) {
                        mDownloadCancelled = false;
                        acquireTransferLocks();
                        java.io.OutputStream output = null;
                        Uri insertedUri = null;
                        File writtenFile = null;
                        File targetFile = null;
                        boolean isDirectFile = false;
                        long total = 0;
                        long fileLength = -1;

                        try {
                            if (Build.VERSION.SDK_INT >= 33) {
                                if (checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED) {
                                    runOnUiThread(new Runnable() {
                                        @Override
                                        public void run() {
                                            requestNotificationPermissionIfNeeded();
                                        }
                                    });
                                }
                            }

                            File dir = new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), "PCDeck");
                            if (!dir.exists()) dir.mkdirs();
                            targetFile = new File(dir, fileName);

                            // Test if direct file writing is possible, fallback to MediaStore on Android 10+ scoped storage
                            try {
                                if (targetFile.exists() || targetFile.createNewFile()) {
                                    writtenFile = targetFile;
                                    isDirectFile = true;
                                } else {
                                    throw new Exception("Cannot create direct file");
                                }
                            } catch (Exception eDirect) {
                                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                                    ContentValues values = new ContentValues();
                                    values.put(MediaStore.MediaColumns.DISPLAY_NAME, fileName);
                                    values.put(MediaStore.MediaColumns.MIME_TYPE, getMimeType(fileName));
                                    values.put(MediaStore.MediaColumns.RELATIVE_PATH, "Download/PCDeck");
                                    values.put(MediaStore.MediaColumns.IS_PENDING, 1);
                                    insertedUri = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
                                    if (insertedUri == null) {
                                        throw new Exception("Cannot create download storage stream");
                                    }
                                    isDirectFile = false;
                                } else {
                                    throw eDirect;
                                }
                            }

                            int maxRetries = 4;
                            int retryCount = 0;
                            boolean downloadCompleted = false;
                            long startTime = System.currentTimeMillis();
                            long lastWebUpdate = startTime;
                            long lastNotifUpdate = startTime;

                            while (retryCount < maxRetries && !downloadCompleted && !mDownloadCancelled) {
                                HttpURLConnection conn = null;
                                java.io.InputStream input = null;
                                try {
                                    URL url = new URL(fileUrl);
                                    conn = (HttpURLConnection) url.openConnection();
                                    mCurrentDownloadConn = conn;
                                    conn.setRequestProperty("Connection", "close");
                                    conn.setRequestProperty("Accept-Encoding", "identity");
                                    conn.setRequestProperty("User-Agent", "PCDeck/2.7");
                                    conn.setConnectTimeout(10000);
                                    conn.setReadTimeout(25000);

                                    if (total > 0) {
                                        conn.setRequestProperty("Range", "bytes=" + total + "-");
                                        final int resumeProg = (fileLength > 0) ? (int)(total * 100 / fileLength) : 0;
                                        updateTransferNotification("Resuming " + fileName, "Auto-reconnecting at " + formatSize(total) + " (" + resumeProg + "%)...", resumeProg, true);
                                    } else {
                                        updateTransferNotification("Downloading " + fileName, "Connecting to PC...", 0, true);
                                    }

                                    conn.connect();
                                    if (mDownloadCancelled) break;

                                    int responseCode = conn.getResponseCode();
                                    if (responseCode != 200 && responseCode != 206) {
                                        throw new Exception("HTTP " + responseCode);
                                    }

                                    // If server returns HTTP 200 on a resume attempt, it sent the whole file from 0!
                                    // Reset total and reopen output in overwrite mode
                                    if (responseCode == 200 && total > 0) {
                                        total = 0;
                                        if (output != null) {
                                            try { output.close(); } catch (Exception ignored) {}
                                            output = null;
                                        }
                                    }

                                    if (fileLength <= 0) {
                                        long cl = (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) ? conn.getContentLengthLong() : conn.getContentLength();
                                        if (cl > 0) {
                                            fileLength = (responseCode == 206) ? (cl + total) : cl;
                                        }
                                    }

                                    // Open or reopen output stream safely
                                    if (output == null) {
                                        if (isDirectFile && targetFile != null) {
                                            output = new java.io.BufferedOutputStream(new FileOutputStream(targetFile, total > 0), 131072);
                                        } else if (insertedUri != null) {
                                            if (total > 0) {
                                                ParcelFileDescriptor pfd = null;
                                                try {
                                                    pfd = getContentResolver().openFileDescriptor(insertedUri, "rw");
                                                    if (pfd != null) {
                                                        ParcelFileDescriptor.AutoCloseOutputStream acos = new ParcelFileDescriptor.AutoCloseOutputStream(pfd);
                                                        pfd = null; // Owned and closed by AutoCloseOutputStream
                                                        acos.getChannel().position(total);
                                                        output = new java.io.BufferedOutputStream(acos, 131072);
                                                    } else {
                                                        output = new java.io.BufferedOutputStream(getContentResolver().openOutputStream(insertedUri, "wa"), 131072);
                                                    }
                                                } catch (Exception eAppend) {
                                                    if (pfd != null) {
                                                        try { pfd.close(); } catch (Exception ignored) {}
                                                    }
                                                    output = new java.io.BufferedOutputStream(getContentResolver().openOutputStream(insertedUri, "wa"), 131072);
                                                }
                                            } else {
                                                output = new java.io.BufferedOutputStream(getContentResolver().openOutputStream(insertedUri, "w"), 131072);
                                            }
                                        }
                                    }

                                    input = new java.io.BufferedInputStream(conn.getInputStream(), 65536);
                                    byte[] data = new byte[65536]; // 64KB responsive buffer for USB 2.4GHz Wi-Fi
                                    int count;

                                    while ((count = input.read(data)) != -1) {
                                        if (mDownloadCancelled) break;
                                        total += count;
                                        if (output != null) output.write(data, 0, count);

                                        final int progress = fileLength > 0 ? (int) (total * 100 / fileLength) : 0;
                                        final long currentTotal = total;
                                        final long finalFileLength = fileLength;

                                        long now = System.currentTimeMillis();
                                        boolean isFinished = (progress == 100 || (fileLength > 0 && total >= fileLength));

                                        if (now - lastWebUpdate > 250 || isFinished) {
                                            lastWebUpdate = now;
                                            runOnUiThread(new Runnable() {
                                                @Override
                                                public void run() {
                                                    if (webView != null) {
                                                        webView.evaluateJavascript("if(window.onNativeDownloadProgress) window.onNativeDownloadProgress(" + progress + ", " + currentTotal + ", " + finalFileLength + ");", null);
                                                    }
                                                }
                                            });
                                        }

                                        if (now - lastNotifUpdate > 1200 || isFinished) {
                                            lastNotifUpdate = now;
                                            double elapsedSec = (now - startTime) / 1000.0;
                                            double speedMb = elapsedSec > 0.2 ? (total / 1048576.0) / elapsedSec : 0;
                                            final String speedStr = speedMb > 0 ? String.format(java.util.Locale.US, "%.1f MB/s", speedMb) : "--";

                                            updateTransferNotification(
                                                "Downloading " + fileName,
                                                progress + "% (" + formatSize(currentTotal) + " of " + formatSize(fileLength) + ") • " + speedStr,
                                                progress,
                                                true
                                            );
                                        }
                                    }

                                    if (output != null) {
                                        output.flush();
                                    }

                                    if (mDownloadCancelled) {
                                        break;
                                    }

                                    if (fileLength <= 0 || total >= fileLength) {
                                        downloadCompleted = true;
                                        break;
                                    } else {
                                        // Stream closed prematurely; auto-resume remaining bytes
                                        retryCount++;
                                        android.util.Log.w("PCDeck-Download", "Stream ended before complete: read " + total + " of " + fileLength + ". Auto-resuming (" + retryCount + "/" + maxRetries + ")...");
                                        try { Thread.sleep(400); } catch (InterruptedException ignored) {}
                                    }
                                } catch (Exception err) {
                                    if (mDownloadCancelled) break;
                                    retryCount++;
                                    android.util.Log.w("PCDeck-Download", "Download interrupted at " + total + " bytes (" + err.getMessage() + "). Auto-resuming (" + retryCount + "/" + maxRetries + ")...");
                                    if (output != null) {
                                        try { output.flush(); output.close(); } catch (Exception ignored) {}
                                        output = null; // force clean reopen on next attempt
                                    }
                                    if (retryCount >= maxRetries) {
                                        throw err;
                                    }
                                    try { Thread.sleep(600); } catch (InterruptedException ignored) {}
                                } finally {
                                    mCurrentDownloadConn = null;
                                    if (input != null) {
                                        try { input.close(); } catch (Exception ignored) {}
                                    }
                                    if (conn != null) {
                                        try { conn.disconnect(); } catch (Exception ignored) {}
                                    }
                                }
                            }

                            if (mDownloadCancelled) {
                                if (output != null) {
                                    try { output.close(); } catch (Exception ignored) {}
                                    output = null;
                                }
                                if (insertedUri != null) {
                                    try { getContentResolver().delete(insertedUri, null, null); } catch (Exception ignored) {}
                                } else if (targetFile != null && targetFile.exists() && (fileLength <= 0 || total < fileLength)) {
                                    try { targetFile.delete(); } catch (Exception ignored) {}
                                }
                                updateTransferNotification("Transfer Cancelled", "Download of " + fileName + " was cancelled", 0, false);
                                return;
                            }

                            if (!downloadCompleted && fileLength > 0 && total < fileLength) {
                                throw new Exception("Download incomplete after " + maxRetries + " resume attempts (" + total + "/" + fileLength + " bytes)");
                            }

                            if (output != null) {
                                output.flush();
                                output.close();
                                output = null;
                            }

                            // Complete pending MediaStore entry or scan file
                            if (insertedUri != null && Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                                try {
                                    ContentValues values = new ContentValues();
                                    values.put(MediaStore.MediaColumns.IS_PENDING, 0);
                                    getContentResolver().update(insertedUri, values, null, null);
                                } catch (Exception ignored) {}
                            }

                            if (writtenFile != null && writtenFile.exists()) {
                                try {
                                    android.media.MediaScannerConnection.scanFile(
                                        MainActivity.this,
                                        new String[]{writtenFile.getAbsolutePath()},
                                        new String[]{getMimeType(fileName)},
                                        null
                                    );
                                } catch (Exception ignored) {}
                            }

                            final boolean verified = (fileLength <= 0 || total >= fileLength);
                            updateTransferNotification(
                                "Download Verified & Saved",
                                "Saved " + fileName + " (" + formatSize(total) + ")",
                                100,
                                false
                            );

                            runOnUiThread(new Runnable() {
                                @Override
                                public void run() {
                                    Toast.makeText(MainActivity.this, "Saved to Downloads/PCDeck/" + fileName + " (Verified)", Toast.LENGTH_SHORT).show();
                                    if (webView != null) {
                                        webView.evaluateJavascript("if(window.onNativeDownloadComplete) window.onNativeDownloadComplete(" + JSONObject.quote(fileName) + ", " + verified + ");", null);
                                    }
                                }
                            });
                        } catch (final Exception e) {
                            if (mDownloadCancelled) return;
                            if (output != null) {
                                try { output.close(); } catch (Exception ignored) {}
                                output = null;
                            }
                            if (insertedUri != null) {
                                try { getContentResolver().delete(insertedUri, null, null); } catch (Exception ignored) {}
                            } else if (targetFile != null && targetFile.exists() && (fileLength <= 0 || total < fileLength)) {
                                try { targetFile.delete(); } catch (Exception ignored) {}
                            }
                            updateTransferNotification("Download Failed", "Error on " + fileName + ": " + e.getMessage(), 0, false);
                            runOnUiThread(new Runnable() {
                                @Override
                                public void run() {
                                    Toast.makeText(MainActivity.this, "Download error: " + e.getMessage(), Toast.LENGTH_SHORT).show();
                                    if (webView != null) {
                                        String errMsg = e.getMessage() != null ? e.getMessage() : "Download error";
                                        webView.evaluateJavascript("if(window.onNativeDownloadError) window.onNativeDownloadError(" + JSONObject.quote(errMsg) + ");", null);
                                    }
                                }
                            });
                        } finally {
                            mCurrentDownloadConn = null;
                            releaseTransferLocks();
                            try { if (output != null) output.close(); } catch (Exception ignored) {}
                        }
                    }
                }
            }, "PCDeck-NativeDownload").start();
        }

        private String getMimeType(String fileName) {
            String ext = "";
            int i = fileName.lastIndexOf('.');
            if (i > 0) ext = fileName.substring(i + 1).toLowerCase();
            String mime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext);
            return (mime != null) ? mime : "application/octet-stream";
        }

        @JavascriptInterface
        public boolean hasStoragePermission() {
            return MainActivity.this.hasStorageAccessPermission();
        }

        @JavascriptInterface
        public void requestStoragePermission() {
            MainActivity.this.requestAllStorageAccess();
        }

        @JavascriptInterface
        public String getPhonePlaces() {
            try {
                JSONArray arr = new JSONArray();

                JSONObject p1 = new JSONObject();
                p1.put("name", "Received from PC");
                p1.put("path", "default");
                p1.put("icon", "📥");
                arr.put(p1);

                JSONObject p2 = new JSONObject();
                p2.put("name", "Internal Storage");
                p2.put("path", "root");
                p2.put("icon", "📱");
                arr.put(p2);

                JSONObject p3 = new JSONObject();
                p3.put("name", "Camera / DCIM");
                p3.put("path", "dcim");
                p3.put("icon", "📸");
                arr.put(p3);

                JSONObject p4 = new JSONObject();
                p4.put("name", "Pictures");
                p4.put("path", "pictures");
                p4.put("icon", "🖼️");
                arr.put(p4);

                JSONObject p5 = new JSONObject();
                p5.put("name", "Videos & Movies");
                p5.put("path", "movies");
                p5.put("icon", "🎬");
                arr.put(p5);

                JSONObject p6 = new JSONObject();
                p6.put("name", "Downloads");
                p6.put("path", "downloads");
                p6.put("icon", "⬇️");
                arr.put(p6);

                JSONObject p7 = new JSONObject();
                p7.put("name", "Documents");
                p7.put("path", "documents");
                p7.put("icon", "📄");
                arr.put(p7);

                JSONObject p8 = new JSONObject();
                p8.put("name", "Music");
                p8.put("path", "music");
                p8.put("icon", "🎵");
                arr.put(p8);

                return arr.toString();
            } catch (Exception e) {
                return "[]";
            }
        }

        @JavascriptInterface
        public void openDownloadsFolder() {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    try {
                        Intent intent = new Intent(DownloadManager.ACTION_VIEW_DOWNLOADS);
                        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                        startActivity(intent);
                    } catch (Exception e) {
                        try {
                            Intent intent = new Intent(Intent.ACTION_VIEW);
                            File dir = new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), "PCDeck");
                            if (!dir.exists()) dir.mkdirs();
                            Uri uri = Uri.parse(dir.getAbsolutePath());
                            intent.setDataAndType(uri, "*/*");
                            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                            startActivity(intent);
                        } catch (Exception e2) {
                            Toast.makeText(MainActivity.this, "Open your File Manager -> Downloads -> PCDeck to view files", Toast.LENGTH_LONG).show();
                        }
                    }
                }
            });
        }

        @JavascriptInterface
        public String listPhoneDirectory(final String reqPath) {
            try {
                File rootStorage = Environment.getExternalStorageDirectory();
                File targetDir;
                String displayName = "";
                String categoryType = "";

                if (reqPath == null || reqPath.trim().isEmpty() || reqPath.equals("default") || reqPath.equals("transfers")) {
                    targetDir = new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), "PCDeck");
                    if (!targetDir.exists()) {
                        targetDir.mkdirs();
                    }
                    displayName = "Received from PC";
                    categoryType = "transfers";
                } else if ("root".equalsIgnoreCase(reqPath) || "storage".equalsIgnoreCase(reqPath) || "internal".equalsIgnoreCase(reqPath) || "/".equals(reqPath)) {
                    targetDir = rootStorage;
                    displayName = "Internal Storage";
                    categoryType = "root";
                } else if ("downloads".equalsIgnoreCase(reqPath)) {
                    targetDir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS);
                    displayName = "Downloads";
                    categoryType = "downloads";
                } else if ("dcim".equalsIgnoreCase(reqPath) || "camera".equalsIgnoreCase(reqPath)) {
                    targetDir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DCIM);
                    displayName = "Camera / DCIM";
                    categoryType = "dcim";
                } else if ("pictures".equalsIgnoreCase(reqPath) || "images".equalsIgnoreCase(reqPath) || "photos".equalsIgnoreCase(reqPath)) {
                    targetDir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_PICTURES);
                    displayName = "Pictures";
                    categoryType = "pictures";
                } else if ("movies".equalsIgnoreCase(reqPath) || "videos".equalsIgnoreCase(reqPath)) {
                    targetDir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_MOVIES);
                    displayName = "Videos & Movies";
                    categoryType = "movies";
                } else if ("documents".equalsIgnoreCase(reqPath) || "docs".equalsIgnoreCase(reqPath)) {
                    targetDir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOCUMENTS);
                    displayName = "Documents";
                    categoryType = "documents";
                } else if ("music".equalsIgnoreCase(reqPath) || "audio".equalsIgnoreCase(reqPath)) {
                    targetDir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_MUSIC);
                    displayName = "Music";
                    categoryType = "music";
                } else if (reqPath.startsWith("/")) {
                    targetDir = new File(reqPath);
                    displayName = targetDir.getName();
                } else {
                    targetDir = new File(rootStorage, reqPath);
                    displayName = targetDir.getName();
                }

                if (!targetDir.exists()) {
                    targetDir.mkdirs();
                }

                String currentPath = targetDir.getAbsolutePath();
                String parentPath = targetDir.getParent();
                if (parentPath == null || targetDir.equals(rootStorage) || targetDir.getAbsolutePath().equals(rootStorage.getAbsolutePath())) {
                    parentPath = "";
                }

                if (displayName == null || displayName.isEmpty()) {
                    displayName = targetDir.getName();
                    if (displayName == null || displayName.isEmpty() || displayName.equals("0") || displayName.equals("emulated")) {
                        displayName = "Internal Storage";
                    }
                }

                JSONObject res = new JSONObject();
                res.put("status", "ok");
                res.put("current_path", currentPath);
                res.put("parent_path", parentPath);
                res.put("name", displayName);
                res.put("has_permission", hasStorageAccessPermission());

                JSONArray foldersArr = new JSONArray();
                JSONArray filesArr = new JSONArray();
                Set<String> addedPaths = new HashSet<String>();

                List<JSONObject> rawFolders = new ArrayList<JSONObject>();
                List<JSONObject> rawFiles = new ArrayList<JSONObject>();

                File[] items = targetDir.listFiles();
                if (items != null) {
                    for (File f : items) {
                        if (f.getName().startsWith(".")) continue;
                        if (f.isDirectory()) {
                            JSONObject fo = new JSONObject();
                            fo.put("name", f.getName());
                            fo.put("path", f.getAbsolutePath());
                            File[] sub = f.listFiles();
                            fo.put("item_count", sub != null ? sub.length : 0);
                            fo.put("modified", f.lastModified() / 1000);
                            rawFolders.add(fo);
                        } else if (f.isFile()) {
                            JSONObject fi = new JSONObject();
                            fi.put("name", f.getName());
                            fi.put("path", f.getAbsolutePath());
                            long sz = f.length();
                            fi.put("size", sz);
                            fi.put("size_formatted", formatSize(sz));
                            String ext = "";
                            int dot = f.getName().lastIndexOf('.');
                            if (dot > 0) ext = f.getName().substring(dot + 1).toLowerCase();
                            fi.put("ext", ext);
                            fi.put("modified", f.lastModified() / 1000);
                            fi.put("mime", getMimeType(f.getName()));
                            rawFiles.add(fi);
                            addedPaths.add(f.getAbsolutePath());
                        }
                    }
                }

                // Check MediaStore for items if directory or Category matches
                if (!categoryType.isEmpty() || "dcim".equalsIgnoreCase(targetDir.getName()) || "pictures".equalsIgnoreCase(targetDir.getName()) || "movies".equalsIgnoreCase(targetDir.getName()) || "download".equalsIgnoreCase(targetDir.getName()) || "downloads".equalsIgnoreCase(targetDir.getName()) || "pcdeck".equalsIgnoreCase(targetDir.getName()) || "pcdeck_pro".equalsIgnoreCase(targetDir.getName())) {
                    queryMediaStoreForDirectory(targetDir, categoryType, rawFiles, addedPaths);
                }

                // Sort Folders Alphabetically
                Collections.sort(rawFolders, new Comparator<JSONObject>() {
                    @Override
                    public int compare(JSONObject a, JSONObject b) {
                        return a.optString("name", "").compareToIgnoreCase(b.optString("name", ""));
                    }
                });

                // Sort Files by Newest Modified First
                Collections.sort(rawFiles, new Comparator<JSONObject>() {
                    @Override
                    public int compare(JSONObject a, JSONObject b) {
                        long modA = a.optLong("modified", 0);
                        long modB = b.optLong("modified", 0);
                        if (modB != modA) {
                            return Long.compare(modB, modA);
                        }
                        return a.optString("name", "").compareToIgnoreCase(b.optString("name", ""));
                    }
                });

                for (JSONObject fo : rawFolders) foldersArr.put(fo);
                for (JSONObject fi : rawFiles) filesArr.put(fi);

                res.put("folders", foldersArr);
                res.put("files", filesArr);
                res.put("total_items", foldersArr.length() + filesArr.length());
                return res.toString();
            } catch (Exception e) {
                try {
                    JSONObject err = new JSONObject();
                    err.put("status", "error");
                    err.put("error", e.getMessage());
                    return err.toString();
                } catch (Exception ignored) {
                    return "{\"status\":\"error\"}";
                }
            }
        }

        private void queryMediaStoreForDirectory(File targetDir, String categoryType, List<JSONObject> filesList, Set<String> addedPaths) {
            try {
                ContentResolver cr = getContentResolver();
                Uri contentUri;
                if ("dcim".equalsIgnoreCase(categoryType) || "pictures".equalsIgnoreCase(categoryType)) {
                    contentUri = MediaStore.Images.Media.EXTERNAL_CONTENT_URI;
                } else if ("movies".equalsIgnoreCase(categoryType)) {
                    contentUri = MediaStore.Video.Media.EXTERNAL_CONTENT_URI;
                } else if ("music".equalsIgnoreCase(categoryType)) {
                    contentUri = MediaStore.Audio.Media.EXTERNAL_CONTENT_URI;
                } else if ("transfers".equalsIgnoreCase(categoryType) || "downloads".equalsIgnoreCase(categoryType)) {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                        contentUri = MediaStore.Downloads.EXTERNAL_CONTENT_URI;
                    } else {
                        contentUri = MediaStore.Files.getContentUri("external");
                    }
                } else {
                    contentUri = MediaStore.Files.getContentUri("external");
                }

                String[] projection = new String[]{
                    MediaStore.MediaColumns._ID,
                    MediaStore.MediaColumns.DISPLAY_NAME,
                    MediaStore.MediaColumns.DATA,
                    MediaStore.MediaColumns.SIZE,
                    MediaStore.MediaColumns.DATE_MODIFIED,
                    MediaStore.MediaColumns.MIME_TYPE
                };

                Cursor cursor = cr.query(contentUri, projection, null, null, MediaStore.MediaColumns.DATE_MODIFIED + " DESC");
                if (cursor != null) {
                    int idCol = cursor.getColumnIndex(MediaStore.MediaColumns._ID);
                    int nameCol = cursor.getColumnIndex(MediaStore.MediaColumns.DISPLAY_NAME);
                    int dataCol = cursor.getColumnIndex(MediaStore.MediaColumns.DATA);
                    int sizeCol = cursor.getColumnIndex(MediaStore.MediaColumns.SIZE);
                    int dateCol = cursor.getColumnIndex(MediaStore.MediaColumns.DATE_MODIFIED);
                    int mimeCol = cursor.getColumnIndex(MediaStore.MediaColumns.MIME_TYPE);

                    int count = 0;
                    while (cursor.moveToNext() && count < 300) {
                        String path = dataCol >= 0 ? cursor.getString(dataCol) : null;
                        String name = nameCol >= 0 ? cursor.getString(nameCol) : null;
                        long size = sizeCol >= 0 ? cursor.getLong(sizeCol) : 0;
                        long mod = dateCol >= 0 ? cursor.getLong(dateCol) : 0;
                        String mime = mimeCol >= 0 ? cursor.getString(mimeCol) : "";

                        if (path == null && idCol >= 0) {
                            long id = cursor.getLong(idCol);
                            path = ContentUris.withAppendedId(contentUri, id).toString();
                        }

                        if (name == null && path != null && !path.startsWith("content://")) {
                            name = new File(path).getName();
                        }
                        if (name == null || name.isEmpty() || name.startsWith(".")) continue;
                        if (path == null) path = targetDir.getAbsolutePath() + "/" + name;

                        if (addedPaths.contains(path) || addedPaths.contains(name)) continue;
                        addedPaths.add(path);
                        addedPaths.add(name);

                        JSONObject fi = new JSONObject();
                        fi.put("name", name);
                        fi.put("path", path);
                        fi.put("size", size);
                        fi.put("size_formatted", formatSize(size));
                        String ext = "";
                        int dot = name.lastIndexOf('.');
                        if (dot > 0) ext = name.substring(dot + 1).toLowerCase();
                        fi.put("ext", ext);
                        fi.put("modified", mod);
                        fi.put("mime", mime != null && !mime.isEmpty() ? mime : getMimeType(name));
                        filesList.add(fi);
                        count++;
                    }
                    cursor.close();
                }
            } catch (Exception ignored) {}
        }

        private String formatSize(long bytes) {
            if (bytes <= 0) return "0 B";
            if (bytes < 1024) return bytes + " B";
            if (bytes < 1048576) return String.format("%.1f KB", bytes / 1024.0);
            if (bytes < 1073741824L) return String.format("%.1f MB", bytes / 1048576.0);
            return String.format("%.2f GB", bytes / 1073741824.0);
        }

        @JavascriptInterface
        public boolean deletePhoneFile(String filePath) {
            try {
                if (filePath == null || filePath.isEmpty()) return false;
                if (filePath.startsWith("content://")) {
                    Uri uri = Uri.parse(filePath);
                    return getContentResolver().delete(uri, null, null) > 0;
                }
                File f = new File(filePath);
                if (f.exists()) {
                    if (f.isDirectory()) {
                        deleteRecursive(f);
                        return true;
                    } else {
                        return f.delete();
                    }
                }
                return false;
            } catch (Exception e) {
                return false;
            }
        }

        private void deleteRecursive(File fileOrDirectory) {
            if (fileOrDirectory.isDirectory()) {
                File[] files = fileOrDirectory.listFiles();
                if (files != null) {
                    for (File child : files) {
                        deleteRecursive(child);
                    }
                }
            }
            fileOrDirectory.delete();
        }

        @JavascriptInterface
        public void openPhoneFile(final String filePath) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    try {
                        if (filePath == null || filePath.isEmpty()) {
                            Toast.makeText(MainActivity.this, "Invalid file path", Toast.LENGTH_SHORT).show();
                            return;
                        }
                        if (filePath.startsWith("content://")) {
                            Uri contentUri = Uri.parse(filePath);
                            Intent intent = new Intent(Intent.ACTION_VIEW);
                            intent.setDataAndType(contentUri, "*/*");
                            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
                            startActivity(intent);
                            return;
                        }
                        File file = new File(filePath);
                        if (!file.exists()) {
                            Toast.makeText(MainActivity.this, "File does not exist on phone", Toast.LENGTH_SHORT).show();
                            return;
                        }
                        Intent intent = new Intent(Intent.ACTION_VIEW);
                        String mime = getMimeType(file.getName());
                        if (mime == null || mime.isEmpty()) mime = "*/*";

                        Uri contentUri = GenericFileProvider.getUriForFile(file);
                        intent.setDataAndType(contentUri, mime);
                        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                        intent.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION);

                        PackageManager pm = getPackageManager();
                        List<ResolveInfo> resInfoList = pm.queryIntentActivities(intent, PackageManager.MATCH_DEFAULT_ONLY);
                        if (resInfoList.isEmpty()) {
                            intent.setDataAndType(contentUri, "*/*");
                            resInfoList = pm.queryIntentActivities(intent, PackageManager.MATCH_DEFAULT_ONLY);
                        }

                        for (ResolveInfo resolveInfo : resInfoList) {
                            String packageName = resolveInfo.activityInfo.packageName;
                            grantUriPermission(packageName, contentUri, Intent.FLAG_GRANT_READ_URI_PERMISSION);
                        }

                        Intent chooser = Intent.createChooser(intent, "Open " + file.getName());
                        chooser.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                        startActivity(chooser);
                    } catch (Exception e) {
                        Toast.makeText(MainActivity.this, "Opening file: " + e.getMessage(), Toast.LENGTH_SHORT).show();
                    }
                }
            });
        }

        @JavascriptInterface
        public boolean createPhoneFolder(String parentPath, String folderName) {
            try {
                File parent = new File(parentPath);
                if (!parent.exists()) parent.mkdirs();
                File newDir = new File(parent, folderName);
                return newDir.mkdirs();
            } catch (Exception e) {
                return false;
            }
        }

        @JavascriptInterface
        public void uploadPhoneFileToPc(final String filePath, final String pcDestDir, final String serverUrl) {
            new Thread(new Runnable() {
                @Override
                public void run() {
                    acquireTransferLocks();
                    HttpURLConnection conn = null;
                    InputStream inputStream = null;
                    OutputStream outputStream = null;
                    Uri resolvedResumeUri = null;
                    File resolvedResumeFile = null;
                    String fileName = "";
                    try {
                        long totalBytes = 0;

                        if (filePath.startsWith("content://")) {
                            Uri uri = Uri.parse(filePath);
                            resolvedResumeUri = uri;
                            try {
                                Intent curIntent = getIntent();
                                if (curIntent != null && (curIntent.getFlags() & Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION) != 0) {
                                    getContentResolver().takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION);
                                }
                            } catch (Exception ignored) {}
                            try {
                                inputStream = getContentResolver().openInputStream(uri);
                            } catch (Exception ignored) {}
                            try {
                                ParcelFileDescriptor pfd = getContentResolver().openFileDescriptor(uri, "r");
                                if (pfd != null) {
                                    totalBytes = pfd.getStatSize();
                                    pfd.close();
                                }
                            } catch (Exception ignored) {}
                            Cursor cursor = null;
                            try {
                                cursor = getContentResolver().query(uri, null, null, null, null);
                                if (cursor != null && cursor.moveToFirst()) {
                                    int nameIdx = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                                    int sizeIdx = cursor.getColumnIndex(OpenableColumns.SIZE);
                                    if (nameIdx >= 0) fileName = cursor.getString(nameIdx);
                                    if (sizeIdx >= 0 && totalBytes <= 0) totalBytes = cursor.getLong(sizeIdx);
                                }
                            } catch (Exception ignored) {}
                            finally {
                                if (cursor != null) cursor.close();
                            }
                            if (fileName == null || fileName.isEmpty() || !fileName.contains(".")) {
                                try {
                                    String mime = getContentResolver().getType(uri);
                                    if (mime != null) {
                                        String ext = MimeTypeMap.getSingleton().getExtensionFromMimeType(mime);
                                        if (ext != null && !ext.isEmpty()) {
                                            if (fileName == null || fileName.isEmpty()) {
                                                fileName = "shared_" + System.currentTimeMillis() + "." + ext;
                                            } else if (!fileName.contains(".")) {
                                                fileName = fileName + "." + ext;
                                            }
                                        }
                                    }
                                } catch (Exception ignored) {}
                            }
                        } else {
                            String actualPath = filePath;
                            if (actualPath.startsWith("file://")) {
                                try {
                                    actualPath = Uri.parse(actualPath).getPath();
                                } catch (Exception ignored) {}
                            }
                            File file = new File(actualPath != null ? actualPath : filePath);
                            if (file.exists() && file.isFile()) {
                                try {
                                    inputStream = new FileInputStream(file);
                                    resolvedResumeFile = file;
                                    totalBytes = file.length();
                                    fileName = file.getName();
                                } catch (Exception ignored) {}
                            }

                            if (inputStream == null) {
                                try {
                                    Uri fileUri = Uri.fromFile(file);
                                    inputStream = getContentResolver().openInputStream(fileUri);
                                    if (inputStream != null) resolvedResumeUri = fileUri;
                                    if (file.exists()) {
                                        if (totalBytes <= 0) totalBytes = file.length();
                                        if (fileName == null || fileName.isEmpty()) fileName = file.getName();
                                    }
                                } catch (Exception ignored) {}
                            }

                            // Fallback to ContentResolver query via MediaStore if direct File access was restricted
                            if (inputStream == null) {
                                Cursor c = null;
                                try {
                                    Uri mediaUri = MediaStore.Files.getContentUri("external");
                                    c = getContentResolver().query(mediaUri, new String[]{MediaStore.MediaColumns._ID, MediaStore.MediaColumns.DISPLAY_NAME, MediaStore.MediaColumns.SIZE}, MediaStore.MediaColumns.DATA + "=?", new String[]{filePath}, null);
                                    if (c != null && c.moveToFirst()) {
                                        long id = c.getLong(c.getColumnIndex(MediaStore.MediaColumns._ID));
                                        int nameCol = c.getColumnIndex(MediaStore.MediaColumns.DISPLAY_NAME);
                                        int sizeCol = c.getColumnIndex(MediaStore.MediaColumns.SIZE);
                                        if (nameCol >= 0) fileName = c.getString(nameCol);
                                        if (sizeCol >= 0 && totalBytes <= 0) totalBytes = c.getLong(sizeCol);
                                        Uri contentUri = ContentUris.withAppendedId(mediaUri, id);
                                        inputStream = getContentResolver().openInputStream(contentUri);
                                        if (inputStream != null) resolvedResumeUri = contentUri;
                                    }
                                } catch (Exception ignored) {}
                                finally {
                                    if (c != null) c.close();
                                }
                            }
                        }

                        if (inputStream != null) {
                            inputStream = new java.io.BufferedInputStream(inputStream, 131072);
                        }

                        if (fileName == null || fileName.isEmpty()) {
                            int slash = filePath.lastIndexOf('/');
                            fileName = (slash >= 0) ? filePath.substring(slash + 1) : filePath;
                        }

                        if (inputStream == null) {
                            final String errName = fileName;
                            runOnUiThread(new Runnable() {
                                @Override
                                public void run() {
                                    Toast.makeText(MainActivity.this, "Cannot access file on phone: " + errName, Toast.LENGTH_SHORT).show();
                                    if (webView != null) {
                                        webView.evaluateJavascript("if(window.onPhoneUploadError) window.onPhoneUploadError(" + JSONObject.quote(filePath != null ? filePath : "") + ", 'Access denied');", null);
                                    }
                                }
                            });
                            return;
                        }

                        String safeFileName = (fileName != null && !fileName.trim().isEmpty()) ? fileName.trim() : "upload.dat";
                        safeFileName = safeFileName.replace(':', '-').replaceAll("[<>\"/\\\\|?*\\x00-\\x1f]", "_").trim();
                        if (safeFileName.isEmpty() || safeFileName.equals(".") || safeFileName.equals("..")) {
                            safeFileName = "upload.dat";
                        }
                        final String finalFileName = safeFileName;
                        final long finalTotalBytes = totalBytes;
                        final String charset = "UTF-8";

                        // Sanitize serverUrl to prevent duplicate slashes and 307 redirect issues
                        String baseServer = (serverUrl != null) ? serverUrl.trim() : "";
                        while (baseServer.endsWith("/")) {
                            baseServer = baseServer.substring(0, baseServer.length() - 1);
                        }

                        // Check if file partially exists on PC to support instant resume
                        long resumeOffset = 0;
                        if (finalTotalBytes > 10485760) { // Check resume for files > 10MB
                            try {
                                String verifyUrl = baseServer + "/api/fs/verify?filename=" + java.net.URLEncoder.encode(finalFileName, charset);
                                if (pcDestDir != null && !pcDestDir.isEmpty()) {
                                    verifyUrl += "&dest_dir=" + java.net.URLEncoder.encode(pcDestDir, charset);
                                }
                                URL vUrl = new URL(verifyUrl);
                                HttpURLConnection vConn = (HttpURLConnection) vUrl.openConnection();
                                if (mLastPairingToken != null && !mLastPairingToken.isEmpty()) {
                                    vConn.setRequestProperty("X-PCDeck-Token", mLastPairingToken);
                                }
                                vConn.setConnectTimeout(800);
                                vConn.setReadTimeout(800);
                                if (vConn.getResponseCode() == 200) {
                                    java.io.BufferedReader reader = new java.io.BufferedReader(new java.io.InputStreamReader(vConn.getInputStream()));
                                    StringBuilder sb = new StringBuilder();
                                    String line;
                                    while ((line = reader.readLine()) != null) sb.append(line);
                                    reader.close();
                                    JSONObject statObj = new JSONObject(sb.toString());
                                    if (statObj.optBoolean("exists", false)) {
                                        long remoteSize = statObj.optLong("size", 0);
                                        if (remoteSize > 0 && remoteSize < finalTotalBytes) {
                                            resumeOffset = remoteSize;
                                            long remaining = resumeOffset;
                                            while (remaining > 0) {
                                                long s = inputStream.skip(remaining);
                                                if (s > 0) {
                                                    remaining -= s;
                                                } else {
                                                    int b = inputStream.read();
                                                    if (b < 0) break;
                                                    remaining--;
                                                }
                                            }
                                            if (remaining != 0) {
                                                resumeOffset = 0; // Reopen fresh stream instead of uploading from wrong offset
                                                try { inputStream.close(); } catch (Exception ignored) {}
                                                inputStream = null;
                                                if (resolvedResumeFile != null && resolvedResumeFile.exists()) {
                                                    inputStream = new java.io.BufferedInputStream(new FileInputStream(resolvedResumeFile), 131072);
                                                } else if (resolvedResumeUri != null) {
                                                    InputStream fresh = getContentResolver().openInputStream(resolvedResumeUri);
                                                    if (fresh != null) {
                                                        inputStream = new java.io.BufferedInputStream(fresh, 131072);
                                                    }
                                                }
                                                if (inputStream == null) {
                                                    throw new java.io.IOException("Unable to rewind upload stream after skip mismatch");
                                                }
                                            }
                                        }
                                    }
                                }
                                vConn.disconnect();
                            } catch (Exception ignored) {}
                        }

                        if (Build.VERSION.SDK_INT >= 33) {
                            if (checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED) {
                                runOnUiThread(new Runnable() {
                                    @Override
                                    public void run() {
                                        requestNotificationPermissionIfNeeded();
                                    }
                                });
                            }
                        }

                        // Stream directly to /api/fs/upload-stream for ultra-fast zero-tempfile transfer
                        String targetUrl = baseServer + "/api/fs/upload-stream?filename=" + java.net.URLEncoder.encode(finalFileName, charset);
                        if (pcDestDir != null && !pcDestDir.isEmpty()) {
                            targetUrl += "&dest_dir=" + java.net.URLEncoder.encode(pcDestDir, charset);
                        }
                        if (resumeOffset > 0) {
                            targetUrl += "&offset=" + resumeOffset;
                        }

                        URL url = new URL(targetUrl);
                        conn = (HttpURLConnection) url.openConnection();
                        conn.setUseCaches(false);
                        conn.setDoOutput(true);
                        conn.setDoInput(true);
                        conn.setInstanceFollowRedirects(false);
                        conn.setRequestMethod("POST");
                        conn.setRequestProperty("Connection", "close");
                        conn.setRequestProperty("Accept-Encoding", "identity");
                        conn.setRequestProperty("Content-Type", "application/octet-stream");
                        conn.setRequestProperty("X-File-Name", java.net.URLEncoder.encode(finalFileName, charset));
                        if (pcDestDir != null && !pcDestDir.isEmpty()) {
                            conn.setRequestProperty("X-Dest-Dir", java.net.URLEncoder.encode(pcDestDir, charset));
                        }
                        if (resumeOffset > 0) {
                            conn.setRequestProperty("X-File-Offset", String.valueOf(resumeOffset));
                        }
                        if (finalTotalBytes > 0) {
                            conn.setRequestProperty("X-File-Size", String.valueOf(finalTotalBytes));
                        }
                        conn.setRequestProperty("User-Agent", "PCDeckPro/2.1");
                        if (mLastPairingToken != null && !mLastPairingToken.isEmpty()) {
                            conn.setRequestProperty("X-PCDeck-Token", mLastPairingToken);
                        }
                        conn.setConnectTimeout(15000);
                        conn.setReadTimeout(30000); // 30s timeout preventing indefinite hangs

                        // Use exact Content-Length only for verified filesystem File objects; content:// URIs use chunked streaming to prevent size-mismatch hangs
                        long remainingUploadBytes = (resolvedResumeFile != null && finalTotalBytes > resumeOffset) ? (finalTotalBytes - resumeOffset) : -1;
                        if (remainingUploadBytes > 0) {
                            conn.setFixedLengthStreamingMode(remainingUploadBytes);
                        } else {
                            conn.setChunkedStreamingMode(131072);
                        }

                        final long initOffset = resumeOffset;
                        runOnUiThread(new Runnable() {
                            @Override
                            public void run() {
                                if (webView != null) {
                                    int startPercent = finalTotalBytes > 0 ? (int)((initOffset * 100) / finalTotalBytes) : 0;
                                    webView.evaluateJavascript("if(window.onPhoneUploadProgress) window.onPhoneUploadProgress(" + startPercent + ", " + initOffset + ", " + finalTotalBytes + ", " + JSONObject.quote(finalFileName) + ");", null);
                                }
                            }
                        });

                        outputStream = new java.io.BufferedOutputStream(conn.getOutputStream(), 131072);
                        byte[] buffer = new byte[131072]; // 128KB buffer
                        long totalRead = resumeOffset;
                        int bytesRead;
                        long startTime = System.currentTimeMillis();
                        long lastWebUpdate = startTime;
                        long lastNotifUpdate = startTime;

                        final boolean isPro = isProUser();
                        final long maxBytesPerSec = isPro ? 0 : 10485760L; // Free: 10 MB/s, Pro: Uncapped Turbo

                        while ((bytesRead = inputStream.read(buffer)) != -1) {
                            outputStream.write(buffer, 0, bytesRead);
                            totalRead += bytesRead;

                            if (maxBytesPerSec > 0) {
                                long bytesSent = totalRead - resumeOffset;
                                long expectedMs = (bytesSent * 1000L) / maxBytesPerSec;
                                long elapsedMs = System.currentTimeMillis() - startTime;
                                if (expectedMs > elapsedMs) {
                                    long sleepMs = expectedMs - elapsedMs;
                                    if (sleepMs > 0 && sleepMs <= 500) {
                                        try { Thread.sleep(sleepMs); } catch (InterruptedException ignored) {}
                                    }
                                }
                            }

                            long now = System.currentTimeMillis();
                            boolean isFinished = (finalTotalBytes > 0 && totalRead == finalTotalBytes);

                            if (now - lastWebUpdate > 250 || isFinished) {
                                lastWebUpdate = now;
                                // Cap streaming bar at 99% until server confirms HTTP 200 & file written on PC
                                final int percent = finalTotalBytes > 0 ? Math.min(99, (int) ((totalRead * 100) / finalTotalBytes)) : 0;
                                final long loaded = totalRead;
                                runOnUiThread(new Runnable() {
                                    @Override
                                    public void run() {
                                        if (webView != null) {
                                            webView.evaluateJavascript("if(window.onPhoneUploadProgress) window.onPhoneUploadProgress(" + percent + ", " + loaded + ", " + finalTotalBytes + ", " + JSONObject.quote(finalFileName) + ");", null);
                                        }
                                    }
                                });
                            }

                            if (now - lastNotifUpdate > 1200 || isFinished) {
                                lastNotifUpdate = now;
                                final int percent = finalTotalBytes > 0 ? (int) ((totalRead * 100) / finalTotalBytes) : 0;
                                final long loaded = totalRead;
                                double elapsedSec = (now - startTime) / 1000.0;
                                double speedMb = elapsedSec > 0.2 ? ((totalRead - resumeOffset) / 1048576.0) / elapsedSec : 0;
                                final String speedStr = speedMb > 0 ? String.format("%.1f MB/s", speedMb) : "--";

                                updateTransferNotification(
                                    "📤 Uploading " + finalFileName,
                                    percent + "% (" + formatSize(loaded) + " of " + formatSize(finalTotalBytes) + ") • " + speedStr,
                                    percent,
                                    true
                                );
                            }
                        }

                        outputStream.flush();
                        outputStream.close();
                        outputStream = null;

                        if (inputStream != null) {
                            inputStream.close();
                            inputStream = null;
                        }

                        final int responseCode = conn.getResponseCode();
                        final boolean success = (responseCode >= 200 && responseCode < 300);

                        long serverReportedSize = 0;
                        // Read response payload to verify exact bytes on PC
                        java.io.InputStream respStream = success ? conn.getInputStream() : conn.getErrorStream();
                        if (respStream != null) {
                            java.io.BufferedReader respReader = new java.io.BufferedReader(new java.io.InputStreamReader(respStream));
                            StringBuilder respSb = new StringBuilder();
                            String rLine;
                            while ((rLine = respReader.readLine()) != null) respSb.append(rLine);
                            respReader.close();
                            try {
                                JSONObject jsonResp = new JSONObject(respSb.toString());
                                serverReportedSize = jsonResp.optLong("size", 0);
                            } catch (Exception ignored) {}
                        }

                        final boolean verified = (finalTotalBytes <= 0 || serverReportedSize == finalTotalBytes || totalRead == finalTotalBytes);

                        runOnUiThread(new Runnable() {
                            @Override
                            public void run() {
                                if (success) {
                                    updateTransferNotification("✅ Upload Verified & Complete", "Saved " + finalFileName + " (" + formatSize(finalTotalBytes) + ") to PC", 100, false);
                                    Toast.makeText(MainActivity.this, "Uploaded " + finalFileName + (verified ? " (Verified)" : ""), Toast.LENGTH_SHORT).show();
                                    if (webView != null) {
                                        webView.evaluateJavascript("if(window.onPhoneUploadComplete) window.onPhoneUploadComplete(" + JSONObject.quote(finalFileName) + ", " + verified + ");", null);
                                    }
                                } else {
                                    updateTransferNotification("❌ Upload Failed", "HTTP " + responseCode + " on " + finalFileName, 0, false);
                                    Toast.makeText(MainActivity.this, "Upload failed (HTTP " + responseCode + ")", Toast.LENGTH_SHORT).show();
                                    if (webView != null) {
                                        webView.evaluateJavascript("if(window.onPhoneUploadError) window.onPhoneUploadError(" + JSONObject.quote(finalFileName) + ", 'HTTP " + responseCode + "');", null);
                                    }
                                }
                            }
                        });
                    } catch (final Exception e) {
                        final String errMsg = e.getMessage() != null ? e.getMessage() : "Upload error";
                        updateTransferNotification("❌ Upload Failed", "Error on " + fileName + ": " + errMsg, 0, false);
                        runOnUiThread(new Runnable() {
                            @Override
                            public void run() {
                                Toast.makeText(MainActivity.this, "Upload error: " + errMsg, Toast.LENGTH_SHORT).show();
                                if (webView != null) {
                                    webView.evaluateJavascript("if(window.onPhoneUploadError) window.onPhoneUploadError(" + JSONObject.quote(filePath != null ? filePath : "") + ", " + JSONObject.quote(errMsg) + ");", null);
                                }
                            }
                        });
                    } finally {
                        releaseTransferLocks();
                        try { if (inputStream != null) inputStream.close(); } catch (Exception ignored) {}
                        try { if (outputStream != null) outputStream.close(); } catch (Exception ignored) {}
                        try { if (conn != null) conn.disconnect(); } catch (Exception ignored) {}
                    }
                }
            }).start();
        }

        @JavascriptInterface
        public String getPendingSharedFiles() {
            synchronized (mPendingSharedUris) {
                if (mPendingSharedUris.isEmpty()) return "[]";
                JSONArray arr = new JSONArray(mPendingSharedUris);
                mPendingSharedUris.clear();
                return arr.toString();
            }
        }

        @JavascriptInterface
        public void clearPendingSharedFiles() {
            synchronized (mPendingSharedUris) {
                mPendingSharedUris.clear();
            }
        }

        @JavascriptInterface
        public void setStreamingMode(final boolean active) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    if (active) {
                        acquireStreamingWifiLock();
                    } else {
                        releaseStreamingWifiLock();
                    }
                }
            });
        }

        @JavascriptInterface
        public void setLowLatencyWifiEnabled(final boolean active) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    if (active) {
                        acquireStreamingWifiLock();
                    } else {
                        releaseStreamingWifiLock();
                    }
                }
            });
        }

        @JavascriptInterface
        public boolean isAccessibilityEnabled() {
            return PCDeckAccessibilityService.isRunning();
        }

        @JavascriptInterface
        public void openAccessibilitySettings() {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    try {
                        Intent intent = new Intent(android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS);
                        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                        startActivity(intent);
                        Toast.makeText(MainActivity.this, "Please enable 'PCDeck Pro' in Accessibility to allow PC control", Toast.LENGTH_LONG).show();
                    } catch (Exception e) {
                        Toast.makeText(MainActivity.this, "Cannot open Accessibility Settings: " + e.getMessage(), Toast.LENGTH_SHORT).show();
                    }
                }
            });
        }

        @JavascriptInterface
        public boolean dispatchPhoneTap(float x, float y) {
            PCDeckAccessibilityService service = PCDeckAccessibilityService.getInstance();
            if (service != null) {
                return service.performTap(x, y);
            }
            return false;
        }

        @JavascriptInterface
        public boolean dispatchPhoneSwipe(float x1, float y1, float x2, float y2, long duration) {
            PCDeckAccessibilityService service = PCDeckAccessibilityService.getInstance();
            if (service != null) {
                return service.performSwipe(x1, y1, x2, y2, duration);
            }
            return false;
        }

        @JavascriptInterface
        public boolean dispatchPhoneNav(String action) {
            PCDeckAccessibilityService service = PCDeckAccessibilityService.getInstance();
            if (service != null) {
                return service.performNav(action);
            }
            return false;
        }

        @JavascriptInterface
        public boolean dispatchPhoneText(String text) {
            PCDeckAccessibilityService service = PCDeckAccessibilityService.getInstance();
            if (service != null) {
                return service.typeText(text);
            }
            return false;
        }

        @JavascriptInterface
        public void showSoftKeyboard() {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    if (webView != null) {
                        webView.requestFocus();
                        InputMethodManager imm = (InputMethodManager) getSystemService(Context.INPUT_METHOD_SERVICE);
                        if (imm != null) {
                            imm.showSoftInput(webView, InputMethodManager.SHOW_IMPLICIT);
                        }
                    }
                }
            });
        }

        @JavascriptInterface
        public void hideSoftKeyboard() {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    if (webView != null) {
                        InputMethodManager imm = (InputMethodManager) getSystemService(Context.INPUT_METHOD_SERVICE);
                        if (imm != null) {
                            imm.hideSoftInputFromWindow(webView.getWindowToken(), 0);
                        }
                    }
                }
            });
        }

        @JavascriptInterface
        public void setImmersiveFullscreen(final boolean enable) {
            applyImmersiveFullscreen();
        }

        @JavascriptInterface
        public void requestFullscreen() {
            applyImmersiveFullscreen();
        }

        @JavascriptInterface
        public void openAppPermissionsSettings() {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    try {
                        Intent intent = new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS);
                        intent.setData(Uri.parse("package:" + getPackageName()));
                        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                        startActivity(intent);
                    } catch (Exception e) {
                        Toast.makeText(MainActivity.this, "Please enable Microphone in Settings > Apps > PCDeck", Toast.LENGTH_LONG).show();
                    }
                }
            });
        }

        @JavascriptInterface
        public boolean isPlayStoreBuild() {
            return BuildFlavor.IS_PLAY_STORE_BUILD;
        }

        @JavascriptInterface
        public void openUrl(final String url) {
            if (BuildFlavor.IS_PLAY_STORE_BUILD && url != null && url.contains("dodopayments.com")) {
                return;
            }
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    try {
                        Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
                        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                        startActivity(intent);
                    } catch (Exception e) {
                        Toast.makeText(MainActivity.this, "Could not open URL: " + e.getMessage(), Toast.LENGTH_SHORT).show();
                    }
                }
            });
        }

        @JavascriptInterface
        public String getDeviceCountry() {
            try {
                return java.util.Locale.getDefault().getCountry();
            } catch (Exception e) {
                return "";
            }
        }

        private AudioRecord mAudioRecord = null;
        private Thread mNativeMicThread = null;
        private volatile boolean mNativeMicActive = false;

        @JavascriptInterface
        public boolean hasMicPermission() {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                return checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED;
            }
            return true;
        }

        @JavascriptInterface
        public void requestMicPermission() {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, MIC_PERMISSION_REQUEST);
                        }
                    });
                }
            }
        }

        @JavascriptInterface
        public boolean hasCameraPermission() {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                return checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED;
            }
            return true;
        }

        @JavascriptInterface
        public void requestCameraPermission() {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            requestPermissions(new String[]{Manifest.permission.CAMERA}, CAMERA_PERMISSION_REQUEST);
                        }
                    });
                }
            }
        }

        @JavascriptInterface
        public boolean startNativeMic(final String host, final int port) {
            if (mNativeMicActive) return true;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                    mPendingMicHost = host;
                    mPendingMicPort = port;
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, MIC_PERMISSION_REQUEST);
                        }
                    });
                    return false;
                }
            }
            final int sampleRate = 48000;
            final int channelConfig = AudioFormat.CHANNEL_IN_MONO;
            final int audioFormat = AudioFormat.ENCODING_PCM_16BIT;
            final int minBuf = AudioRecord.getMinBufferSize(sampleRate, channelConfig, audioFormat);
            final int bufSize = Math.max(minBuf, 4096);

            try {
                // Prioritize VOICE_RECOGNITION for crystal-clear natural voice without aggressive DSP noise-gating
                mAudioRecord = new AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, sampleRate, channelConfig, audioFormat, bufSize);
                if (mAudioRecord.getState() != AudioRecord.STATE_INITIALIZED) {
                    try { mAudioRecord.release(); } catch (Exception ignored) {}
                    mAudioRecord = new AudioRecord(MediaRecorder.AudioSource.MIC, sampleRate, channelConfig, audioFormat, bufSize);
                }
                if (mAudioRecord.getState() != AudioRecord.STATE_INITIALIZED) {
                    return false;
                }
                mAudioRecord.startRecording();
                mNativeMicActive = true;
            } catch (Exception e) {
                android.util.Log.e("PCDeck-Mic", "Failed to start AudioRecord", e);
                return false;
            }

            mNativeMicThread = new Thread(new Runnable() {
                @Override
                public void run() {
                    java.net.Socket tcpSocket = null;
                    java.io.OutputStream tcpOut = null;
                    DatagramSocket udpSocket = null;
                    try {
                        final int targetPort = (port > 0) ? port : 8002;
                        String cleanHost = (host != null) ? host.trim() : "";
                        if (cleanHost.contains(":")) {
                            cleanHost = cleanHost.split(":")[0];
                        }
                        if (cleanHost.isEmpty() || "localhost".equalsIgnoreCase(cleanHost) || "127.0.0.1".equals(cleanHost)) {
                            try {
                                if (webView != null && webView.getUrl() != null) {
                                    java.net.URI uri = new java.net.URI(webView.getUrl());
                                    String h = uri.getHost();
                                    if (h != null && !h.isEmpty() && !"localhost".equalsIgnoreCase(h) && !"127.0.0.1".equals(h)) {
                                        cleanHost = h;
                                    }
                                }
                            } catch (Exception ignored) {}
                        }

                        // 1. Primary: Direct TCP Stream on Port 8002 (ultra-low latency, 100% reliable)
                        try {
                            tcpSocket = new java.net.Socket();
                            tcpSocket.connect(new java.net.InetSocketAddress(cleanHost, targetPort), 2000);
                            tcpSocket.setTcpNoDelay(true);
                            tcpSocket.setSendBufferSize(32768);
                            tcpOut = tcpSocket.getOutputStream();
                            android.util.Log.d("PCDeck-Mic", "Connected to direct TCP audio stream on " + cleanHost + ":" + targetPort);
                        } catch (Exception tcpEx) {
                            android.util.Log.w("PCDeck-Mic", "Direct TCP stream connect failed, falling back to UDP", tcpEx);
                        }

                        // 2. Secondary: UDP datagram fallback
                        try {
                            udpSocket = new DatagramSocket();
                        } catch (Exception udpEx) {
                            android.util.Log.w("PCDeck-Mic", "UDP socket init failed", udpEx);
                        }

                        byte[] buffer = new byte[1024];
                        InetAddress dest = (udpSocket != null) ? InetAddress.getByName(cleanHost) : null;
                        int vuSkip = 0;

                        while (mNativeMicActive && mAudioRecord != null) {
                            int read = mAudioRecord.read(buffer, 0, buffer.length);
                            if (read > 0) {
                                // Strict failover: Send over TCP if available, otherwise UDP (never both to prevent duplicate gating!)
                                if (tcpOut != null) {
                                    try {
                                        tcpOut.write(buffer, 0, read);
                                        tcpOut.flush();
                                    } catch (Exception writeErr) {
                                        tcpOut = null;
                                    }
                                } else if (udpSocket != null && dest != null) {
                                    try {
                                        DatagramPacket packet = new DatagramPacket(buffer, read, dest, targetPort);
                                        udpSocket.send(packet);
                                    } catch (Exception ignored) {}
                                }

                                // Throttle VU meter updates to ~19 FPS (~53ms) to prevent UI thread lag
                                if (++vuSkip >= 5) {
                                    vuSkip = 0;
                                    long sum = 0;
                                    for (int i = 0; i < read - 1; i += 2) {
                                        short val = (short) ((buffer[i] & 0xFF) | (buffer[i + 1] << 8));
                                        sum += Math.abs(val);
                                    }
                                    final int avg = (int) (sum / (read / 2));
                                    final int pct = Math.min(100, (avg * 100) / 10000);
                                    runOnUiThread(new Runnable() {
                                        @Override
                                        public void run() {
                                            if (webView != null) {
                                                webView.evaluateJavascript("if(window.onNativeMicVu)window.onNativeMicVu(" + pct + ");", null);
                                            }
                                        }
                                    });
                                }
                            }
                        }
                    } catch (Exception e) {
                        android.util.Log.w("PCDeck-Mic", "Native mic stream loop ended", e);
                    } finally {
                        if (tcpOut != null) {
                            try { tcpOut.close(); } catch (Exception ignored) {}
                        }
                        if (tcpSocket != null) {
                            try { tcpSocket.close(); } catch (Exception ignored) {}
                        }
                        if (udpSocket != null) {
                            try { udpSocket.close(); } catch (Exception ignored) {}
                        }
                    }
                }
            }, "PCDeck-NativeMicStreamer");
            mNativeMicThread.start();
            return true;
        }

        @JavascriptInterface
        public void stopNativeMic() {
            mNativeMicActive = false;
            if (mAudioRecord != null) {
                try {
                    mAudioRecord.stop();
                    mAudioRecord.release();
                } catch (Exception ignored) {}
                mAudioRecord = null;
            }
            if (mNativeMicThread != null) {
                try { mNativeMicThread.interrupt(); } catch (Exception ignored) {}
                mNativeMicThread = null;
            }
        }

        @JavascriptInterface
        public void setPairingToken(final String token) {
            if (token != null) {
                String clean = token.trim();
                if (clean.matches("^[A-Za-z0-9_-]{0,128}$")) {
                    mLastPairingToken = clean;
                }
            }
        }

        private volatile boolean mNativeAudioActive = false;
        private final java.util.concurrent.atomic.AtomicInteger mNativeAudioGen = new java.util.concurrent.atomic.AtomicInteger(0);
        private Thread mNativeAudioThread = null;
        private volatile AudioTrack mNativeAudioTrack = null;
        private volatile java.net.Socket mNativeAudioSocket = null;
        private final Object mNativeAudioLock = new Object();

        private void notifyNativeAudioState(final String stateName, final String detail) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    if (webView != null) {
                        String safeState = JSONObject.quote(stateName != null ? stateName : "");
                        String safeDetail = JSONObject.quote(detail != null ? detail : "");
                        webView.evaluateJavascript(
                            "if(window.onNativeAudioState)window.onNativeAudioState(" + safeState + "," + safeDetail + ");",
                            null
                        );
                    }
                }
            });
        }

        @JavascriptInterface
        public boolean startNativeAudioStream(final String host, final int port) {
            if (mNativeAudioActive) return true;
            Thread oldThread = mNativeAudioThread;
            if (oldThread != null && oldThread.isAlive()) {
                stopNativeAudioStream();
            }
            final int myGen = mNativeAudioGen.incrementAndGet();
            mNativeAudioActive = true;

            mNativeAudioThread = new Thread(new Runnable() {
                @Override
                public void run() {
                    android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_URGENT_AUDIO);
                    java.net.Socket sock = null;
                    AudioTrack localTrack = null;
                    try {
                        final int targetPort = (port > 0) ? port : 8003;
                        String cleanHost = (host != null) ? host.trim() : "";
                        if (cleanHost.contains(":")) {
                            cleanHost = cleanHost.split(":")[0];
                        }
                        if (cleanHost.isEmpty() || "localhost".equalsIgnoreCase(cleanHost) || "127.0.0.1".equals(cleanHost)) {
                            try {
                                if (webView != null && webView.getUrl() != null) {
                                    java.net.URI uri = new java.net.URI(webView.getUrl());
                                    String h = uri.getHost();
                                    if (h != null && !h.isEmpty() && !"localhost".equalsIgnoreCase(h) && !"127.0.0.1".equals(h)) {
                                        cleanHost = h;
                                    }
                                }
                            } catch (Exception ignored) {}
                        }

                        sock = new java.net.Socket();
                        synchronized (mNativeAudioLock) {
                            if (!mNativeAudioActive || mNativeAudioGen.get() != myGen) {
                                return;
                            }
                            mNativeAudioSocket = sock;
                        }
                        sock.connect(new java.net.InetSocketAddress(cleanHost, targetPort), 3000);
                        sock.setTcpNoDelay(true);
                        sock.setReceiveBufferSize(16384);
                        // Prevent silent Wi-Fi drops from hanging in.read() forever with mNativeAudioActive=true
                        sock.setSoTimeout(2500);

                        final int sampleRate = 48000;
                        final int channelConfig = AudioFormat.CHANNEL_OUT_STEREO;
                        final int audioFormat = AudioFormat.ENCODING_PCM_16BIT;
                        final int minBufSize = AudioTrack.getMinBufferSize(sampleRate, channelConfig, audioFormat);
                        final int bufSize = Math.max(minBufSize, 12288);

                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                            localTrack = new AudioTrack.Builder()
                                .setAudioAttributes(new AudioAttributes.Builder()
                                    .setUsage(AudioAttributes.USAGE_MEDIA)
                                    .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
                                    .build())
                                .setAudioFormat(new AudioFormat.Builder()
                                    .setEncoding(audioFormat)
                                    .setSampleRate(sampleRate)
                                    .setChannelMask(channelConfig)
                                    .build())
                                .setBufferSizeInBytes(bufSize)
                                .setPerformanceMode(AudioTrack.PERFORMANCE_MODE_LOW_LATENCY)
                                .build();
                        } else {
                            localTrack = new AudioTrack(
                                AudioManager.STREAM_MUSIC,
                                sampleRate,
                                channelConfig,
                                audioFormat,
                                bufSize,
                                AudioTrack.MODE_STREAM
                            );
                        }
                        if (localTrack == null || localTrack.getState() != AudioTrack.STATE_INITIALIZED) {
                            throw new IllegalStateException("AudioTrack failed to initialize");
                        }
                        synchronized (mNativeAudioLock) {
                            if (!mNativeAudioActive || mNativeAudioGen.get() != myGen) {
                                return;
                            }
                            mNativeAudioTrack = localTrack;
                        }

                        java.io.InputStream in = sock.getInputStream();
                        byte[] chunk = new byte[2048]; // 512 stereo 16-bit frames (~10.6ms)

                        // 1. Pre-buffer initial cushion to eliminate startup underrun jitter (~21ms)
                        int prebuffered = 0;
                        final int prebufferTarget = 4096;
                        byte[] pendingFrame = new byte[4];
                        int pendingLen = 0;
                        byte[] alignedBuf = new byte[2052];
                        while (mNativeAudioActive && mNativeAudioGen.get() == myGen && prebuffered < prebufferTarget && !Thread.currentThread().isInterrupted()) {
                            int r = in.read(chunk, 0, Math.min(chunk.length, prebufferTarget - prebuffered));
                            if (r < 0) break;
                            if (r > 0 && mNativeAudioActive) {
                                if (pendingLen > 0) {
                                    System.arraycopy(pendingFrame, 0, alignedBuf, 0, pendingLen);
                                }
                                System.arraycopy(chunk, 0, alignedBuf, pendingLen, r);
                                int total = pendingLen + r;
                                int alignedLen = total & ~3;
                                pendingLen = total - alignedLen;
                                if (pendingLen > 0) {
                                    System.arraycopy(alignedBuf, alignedLen, pendingFrame, 0, pendingLen);
                                }
                                if (alignedLen > 0) {
                                    localTrack.write(alignedBuf, 0, alignedLen);
                                    prebuffered += alignedLen;
                                }
                            }
                        }

                        if (mNativeAudioActive && mNativeAudioGen.get() == myGen && localTrack.getState() == AudioTrack.STATE_INITIALIZED) {
                            localTrack.play();
                            notifyNativeAudioState("live", cleanHost + ":" + targetPort);
                        }
                        android.util.Log.d("PCDeck-Audio", "Native AudioTrack active on " + cleanHost + ":" + targetPort);

                        int audioVuSkip = 0;
                        boolean cleanEof = false;
                        while (mNativeAudioActive && mNativeAudioGen.get() == myGen && !Thread.currentThread().isInterrupted()) {
                            int read = in.read(chunk, 0, chunk.length);
                            if (read < 0) {
                                cleanEof = true;
                                break;
                            }
                            if (read > 0 && mNativeAudioActive) {
                                // Enforce 4-byte frame alignment (16-bit stereo PCM) so fragmented TCP reads never swap L/R or corrupt samples
                                if (pendingLen > 0) {
                                    System.arraycopy(pendingFrame, 0, alignedBuf, 0, pendingLen);
                                }
                                System.arraycopy(chunk, 0, alignedBuf, pendingLen, read);
                                int total = pendingLen + read;
                                int alignedLen = total & ~3;
                                pendingLen = total - alignedLen;
                                if (pendingLen > 0) {
                                    System.arraycopy(alignedBuf, alignedLen, pendingFrame, 0, pendingLen);
                                }
                                if (alignedLen <= 0) continue;

                                localTrack.write(alignedBuf, 0, alignedLen);

                                // Throttle VU meter updates to ~20 FPS (~50ms) to keep UI thread perfectly smooth
                                if (++audioVuSkip >= 5) {
                                    audioVuSkip = 0;
                                    long sum = 0;
                                    for (int i = 0; i < alignedLen - 1; i += 2) {
                                        short val = (short) ((alignedBuf[i] & 0xFF) | (alignedBuf[i + 1] << 8));
                                        sum += Math.abs(val);
                                    }
                                    final int avg = (int) (sum / (alignedLen / 2));
                                    final int pct = Math.min(100, (avg * 100) / 9000);
                                    runOnUiThread(new Runnable() {
                                        @Override
                                        public void run() {
                                            if (webView != null) {
                                                webView.evaluateJavascript("if(window.onNativeAudioVu)window.onNativeAudioVu(" + pct + ");", null);
                                            }
                                        }
                                    });
                                }
                            }
                        }
                        if (cleanEof && mNativeAudioActive && mNativeAudioGen.get() == myGen) {
                            notifyNativeAudioState("ended", "eof");
                        }
                    } catch (Exception e) {
                        android.util.Log.w("PCDeck-Audio", "Native audio stream ended: " + e.getMessage());
                        if (mNativeAudioActive && mNativeAudioGen.get() == myGen) {
                            notifyNativeAudioState("error", e.getMessage() != null ? e.getMessage() : "connect_failed");
                        }
                    } finally {
                        runOnUiThread(new Runnable() {
                            @Override
                            public void run() {
                                if (webView != null) {
                                    webView.evaluateJavascript("if(window.onNativeAudioVu)window.onNativeAudioVu(0);", null);
                                }
                            }
                        });
                        synchronized (mNativeAudioLock) {
                            if (mNativeAudioTrack == localTrack) {
                                mNativeAudioTrack = null;
                            }
                            if (mNativeAudioSocket == sock) {
                                mNativeAudioSocket = null;
                            }
                        }
                        if (localTrack != null) {
                            try {
                                if (localTrack.getState() == AudioTrack.STATE_INITIALIZED) {
                                    localTrack.stop();
                                }
                            } catch (Exception ignored) {}
                            try {
                                localTrack.release();
                            } catch (Exception ignored) {}
                        }
                        if (sock != null) {
                            try { sock.close(); } catch (Exception ignored) {}
                        }
                        if (mNativeAudioGen.get() == myGen) {
                            mNativeAudioActive = false;
                        }
                    }
                }
            }, "PCDeck-NativeAudioPlayer");

            mNativeAudioThread.start();
            return true;
        }

        @JavascriptInterface
        public void stopNativeAudioStream() {
            mNativeAudioGen.incrementAndGet();
            mNativeAudioActive = false;
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    if (webView != null) {
                        webView.evaluateJavascript("if(window.onNativeAudioVu)window.onNativeAudioVu(0);", null);
                    }
                }
            });
            java.net.Socket sockToClose;
            AudioTrack trackToStop;
            Thread threadToJoin;
            synchronized (mNativeAudioLock) {
                sockToClose = mNativeAudioSocket;
                mNativeAudioSocket = null;
                trackToStop = mNativeAudioTrack;
                threadToJoin = mNativeAudioThread;
                mNativeAudioThread = null;
            }
            if (sockToClose != null) {
                try { sockToClose.close(); } catch (Exception ignored) {}
            }
            if (trackToStop != null) {
                try {
                    if (trackToStop.getState() == AudioTrack.STATE_INITIALIZED) {
                        trackToStop.stop();
                    }
                } catch (Exception ignored) {}
            }
            if (threadToJoin != null) {
                try { threadToJoin.interrupt(); } catch (Exception ignored) {}
                if (threadToJoin != Thread.currentThread()) {
                    try { threadToJoin.join(350); } catch (InterruptedException ignored) {}
                }
            }
        }
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        createNotificationChannel();

        // Keep screen awake while using trackpad/screen controller
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        // Allow drawing into notch cutout area in landscape mode (Android P / API 28+)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            getWindow().getAttributes().layoutInDisplayCutoutMode =
                WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
        }

        // Apply true edge-to-edge immersive fullscreen (hiding status bar, battery, time, nav bar)
        applyImmersiveFullscreen();

        setContentView(R.layout.activity_main);
        webView = findViewById(R.id.webview);

        // Disable strict mode death on file uri exposure for seamless third-party app viewing
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) {
            try {
                java.lang.reflect.Method m = android.os.StrictMode.class.getMethod("disableDeathOnFileUriExposure");
                m.invoke(null);
            } catch (Exception ignored) {}
        }

        setupWebView();

        // Check if launched via Universal Connect deep link (e.g. https://pcdeck.vercel.app/connect?ip=... or http://10.189.70.215:8000/connect)
        String initialUrl = "file:///android_asset/index.html";
        Uri intentData = getIntent() != null ? getIntent().getData() : null;
        if (intentData != null) {
            String ipParam = intentData.getQueryParameter("ip");
            if (ipParam == null || ipParam.isEmpty()) {
                String host = intentData.getHost();
                int port = intentData.getPort();
                if (host != null && !host.isEmpty() && !host.contains("vercel.app")) {
                    ipParam = host + (port > 0 && port != 80 ? ":" + port : (port == 80 ? "" : ":8000"));
                }
            }
            String tokParam = intentData.getQueryParameter("token");
            if (tokParam == null || tokParam.isEmpty()) {
                tokParam = intentData.getQueryParameter("t");
            }
            if (ipParam != null && !ipParam.isEmpty()) {
                initialUrl += "?ip=" + Uri.encode(ipParam);
                if (tokParam != null && !tokParam.isEmpty()) {
                    initialUrl += "&token=" + Uri.encode(tokParam);
                }
            }
        }

        // Start zero-config UDP background discovery for instant connection
        startUdpDiscovery();

        // Load local bundled web assets with full UI
        webView.loadUrl(initialUrl);

        // Handle incoming system share intents (Share sheet -> PCDeck)
        handleShareIntent(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        if (intent != null && intent.getData() != null) {
            String ipParam = intent.getData().getQueryParameter("ip");
            if (ipParam == null || ipParam.isEmpty()) {
                String host = intent.getData().getHost();
                int port = intent.getData().getPort();
                if (host != null && !host.isEmpty() && !host.contains("vercel.app")) {
                    ipParam = host + (port > 0 && port != 80 ? ":" + port : (port == 80 ? "" : ":8000"));
                }
            }
            if (ipParam != null && !ipParam.isEmpty()) {
                Uri nData = intent.getData();
                String fullUri = nData != null ? nData.toString() : "";
                final String payload = (fullUri != null && (fullUri.contains("?") || fullUri.startsWith("http"))) ? fullUri : ipParam;
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        if (webView != null) {
                            webView.evaluateJavascript("if (window.parseQrAndConnect) { window.parseQrAndConnect(" + JSONObject.quote(payload) + "); }", null);
                        }
                    }
                });
            }
        }
        handleShareIntent(intent);
    }

    private final List<String> mPendingSharedUris = new ArrayList<String>();

    private void handleShareIntent(Intent intent) {
        if (intent == null) return;
        String action = intent.getAction();
        if (Intent.ACTION_SEND.equals(action) || Intent.ACTION_SEND_MULTIPLE.equals(action)) {
            final List<String> uris = new ArrayList<String>();

            if (Intent.ACTION_SEND.equals(action)) {
                Uri streamUri = null;
                try {
                    streamUri = intent.getParcelableExtra(Intent.EXTRA_STREAM);
                } catch (Exception ignored) {}

                if (streamUri != null) {
                    uris.add(streamUri.toString());
                } else if (intent.getClipData() != null && intent.getClipData().getItemCount() > 0) {
                    Uri clipUri = intent.getClipData().getItemAt(0).getUri();
                    if (clipUri != null) uris.add(clipUri.toString());
                } else if (intent.hasExtra(Intent.EXTRA_TEXT)) {
                    final String text = intent.getStringExtra(Intent.EXTRA_TEXT);
                    if (text != null && !text.trim().isEmpty()) {
                        runOnUiThread(new Runnable() {
                            @Override
                            public void run() {
                                if (webView != null) {
                                    webView.evaluateJavascript("if (typeof window.handleSharedText === 'function') { window.handleSharedText(" + JSONObject.quote(text) + "); }", null);
                                }
                            }
                        });
                        return;
                    }
                }
            } else if (Intent.ACTION_SEND_MULTIPLE.equals(action)) {
                ArrayList<Uri> extraUris = null;
                try {
                    extraUris = intent.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
                } catch (Exception ignored) {}

                if (extraUris != null && !extraUris.isEmpty()) {
                    for (Uri u : extraUris) {
                        if (u != null) uris.add(u.toString());
                    }
                } else if (intent.getClipData() != null) {
                    int count = intent.getClipData().getItemCount();
                    for (int i = 0; i < count; i++) {
                        Uri clipUri = intent.getClipData().getItemAt(i).getUri();
                        if (clipUri != null) uris.add(clipUri.toString());
                    }
                }
            }

            if (!uris.isEmpty()) {
                synchronized (mPendingSharedUris) {
                    mPendingSharedUris.clear();
                    mPendingSharedUris.addAll(uris);
                }

                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        Toast.makeText(MainActivity.this, "PCDeck: Sending " + uris.size() + " shared file(s) to PC...", Toast.LENGTH_SHORT).show();
                        JSONArray jsonArr = new JSONArray(uris);
                        if (webView != null) {
                            webView.evaluateJavascript("if (typeof switchTab === 'function') { try { switchTab('tab-files'); } catch(e){} } if (typeof window.handleSharedFiles === 'function') { window.handleSharedFiles(" + jsonArr.toString() + "); }", null);
                        }
                    }
                });
            }
        }
    }

    private void setupWebView() {
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        webView.clearCache(true);
        settings.setAllowFileAccess(true);
        settings.setAllowContentAccess(true);
        settings.setAllowFileAccessFromFileURLs(true);
        settings.setAllowUniversalAccessFromFileURLs(true);
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setLoadWithOverviewMode(true);
        settings.setUseWideViewPort(true);
        settings.setSupportZoom(false);
        settings.setBuiltInZoomControls(false);
        settings.setDisplayZoomControls(false);

        // Ensure webview can receive keyboard and touch input focus
        webView.setFocusable(true);
        webView.setFocusableInTouchMode(true);

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
            settings.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        }

        // Enable hardware acceleration
        webView.setLayerType(View.LAYER_TYPE_HARDWARE, null);
        webView.setBackgroundColor(Color.parseColor("#0a0e17"));
        webView.setLongClickable(false);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.KITKAT) {
            WebView.setWebContentsDebuggingEnabled(true);
        }
        webView.setOnLongClickListener(new View.OnLongClickListener() {
            @Override
            public boolean onLongClick(View v) {
                return true;
            }
        });

        // Register JS interface for hardware/native control
        webAppInterface = new WebAppInterface(this);
        webView.addJavascriptInterface(webAppInterface, "AndroidApp");
        webView.addJavascriptInterface(webAppInterface, "AndroidBridge");
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageFinished(WebView view, String url) {
                super.onPageFinished(view, url);
                synchronized (mPendingSharedUris) {
                    if (!mPendingSharedUris.isEmpty()) {
                        final JSONArray arr = new JSONArray(mPendingSharedUris);
                        mPendingSharedUris.clear();
                        view.postDelayed(new Runnable() {
                            @Override
                            public void run() {
                                if (webView != null) {
                                    webView.evaluateJavascript("if (typeof switchTab === 'function') { try { switchTab('tab-files'); } catch(e){} } if (typeof window.handleSharedFiles === 'function') { window.handleSharedFiles(" + arr.toString() + "); }", null);
                                }
                            }
                        }, 500);
                    }
                }
            }

            @SuppressWarnings("deprecation")
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                return handleExternalUri(url != null ? Uri.parse(url) : null);
            }

            @TargetApi(Build.VERSION_CODES.N)
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return request != null && handleExternalUri(request.getUrl());
            }

            private boolean handleExternalUri(Uri uri) {
                if (uri == null) return false;
                String scheme = uri.getScheme();
                if ("mailto".equalsIgnoreCase(scheme)) {
                    try {
                        Intent intent = new Intent(Intent.ACTION_SENDTO, uri);
                        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                        startActivity(Intent.createChooser(intent, "Send Email..."));
                        return true;
                    } catch (Exception e) {
                        try {
                            Intent fallback = new Intent(Intent.ACTION_VIEW, uri);
                            fallback.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                            startActivity(fallback);
                            return true;
                        } catch (Exception ignored) {}
                    }
                    return true;
                }
                String host = uri.getHost();
                if (host != null) {
                    host = host.toLowerCase(java.util.Locale.US);
                    if (host.contains("reddit.com") || host.contains("github.com") || host.contains("google.com") || host.contains("vercel.app") || !isLocalOrLanHost(host)) {
                        try {
                            Intent intent = new Intent(Intent.ACTION_VIEW, uri);
                            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                            startActivity(intent);
                            return true;
                        } catch (Exception ignored) {}
                    }
                }
                return false;
            }
        });
        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onShowCustomView(View view, CustomViewCallback callback) {
                if (mCustomView != null) {
                    onHideCustomView();
                    return;
                }
                mCustomView = view;
                mCustomViewCallback = callback;
                if (webView != null) webView.setVisibility(View.GONE);
                FrameLayout decor = (FrameLayout) getWindow().getDecorView();
                decor.addView(mCustomView, new FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
                setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
                applyImmersiveFullscreen();
            }

            @Override
            public void onHideCustomView() {
                if (mCustomView == null) return;
                FrameLayout decor = (FrameLayout) getWindow().getDecorView();
                decor.removeView(mCustomView);
                mCustomView = null;
                if (webView != null) webView.setVisibility(View.VISIBLE);
                if (mCustomViewCallback != null) {
                    try { mCustomViewCallback.onCustomViewHidden(); } catch (Exception ignored) {}
                    mCustomViewCallback = null;
                }
                setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED);
                applyImmersiveFullscreen();
            }

            @Override
            public boolean onConsoleMessage(android.webkit.ConsoleMessage consoleMessage) {
                android.util.Log.d("PCDeck-JS", "[" + consoleMessage.messageLevel() + "] " + consoleMessage.message() + " (" + consoleMessage.sourceId() + ":" + consoleMessage.lineNumber() + ")");
                return true;
            }

            @Override
            public void onPermissionRequest(final PermissionRequest request) {
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
                            List<String> osPermsNeeded = new ArrayList<String>();
                            for (String resource : request.getResources()) {
                                if (PermissionRequest.RESOURCE_VIDEO_CAPTURE.equals(resource)) {
                                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M &&
                                        checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
                                        osPermsNeeded.add(Manifest.permission.CAMERA);
                                    }
                                } else if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(resource)) {
                                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M &&
                                        checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                                        osPermsNeeded.add(Manifest.permission.RECORD_AUDIO);
                                    }
                                }
                            }

                            if (osPermsNeeded.isEmpty()) {
                                try {
                                    request.grant(request.getResources());
                                } catch (Exception e) {
                                    android.util.Log.w("PCDeck-Perm", "Could not grant web permissions", e);
                                }
                            } else {
                                mPendingWebPermissionRequest = request;
                                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                                    requestPermissions(osPermsNeeded.toArray(new String[0]), WEB_PERMISSION_REQUEST);
                                } else {
                                    try {
                                        request.grant(request.getResources());
                                    } catch (Exception ignored) {}
                                }
                            }
                        }
                    }
                });
            }

            @Override
            public boolean onShowFileChooser(WebView webView, ValueCallback<Uri[]> filePathCallback, FileChooserParams fileChooserParams) {
                if (mUploadMessage != null) {
                    mUploadMessage.onReceiveValue(null);
                    mUploadMessage = null;
                }
                mUploadMessage = filePathCallback;

                Intent intent = new Intent(Intent.ACTION_GET_CONTENT);
                intent.addCategory(Intent.CATEGORY_OPENABLE);
                intent.setType("*/*");
                try {
                    startActivityForResult(Intent.createChooser(intent, "Select File to Send to PC"), FILE_CHOOSER_REQUEST);
                } catch (Exception e) {
                    mUploadMessage = null;
                    Toast.makeText(MainActivity.this, "Cannot open file picker", Toast.LENGTH_SHORT).show();
                    return false;
                }
                return true;
            }
        });

        // Handle file downloads directly via DownloadManager
        webView.setDownloadListener(new DownloadListener() {
            @Override
            public void onDownloadStart(String url, String userAgent, String contentDisposition, String mimetype, long contentLength) {
                try {
                    DownloadManager.Request request = new DownloadManager.Request(Uri.parse(url));
                    String filename = URLUtil.guessFileName(url, contentDisposition, mimetype);
                    request.setTitle(filename);
                    request.setDescription("Downloading file from PC...");
                    request.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                    request.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, filename);

                    DownloadManager dm = (DownloadManager) getSystemService(DOWNLOAD_SERVICE);
                    if (dm != null) {
                        dm.enqueue(request);
                        Toast.makeText(MainActivity.this, "Downloading " + filename + " to Downloads folder", Toast.LENGTH_SHORT).show();
                    }
                } catch (Exception e) {
                    Toast.makeText(MainActivity.this, "Download error: " + e.getMessage(), Toast.LENGTH_SHORT).show();
                }
            }
        });
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == FILE_CHOOSER_REQUEST) {
            if (mUploadMessage == null) return;
            Uri[] results = null;
            if (resultCode == Activity.RESULT_OK && data != null) {
                String dataString = data.getDataString();
                if (dataString != null) {
                    results = new Uri[]{Uri.parse(dataString)};
                } else if (data.getClipData() != null) {
                    int count = data.getClipData().getItemCount();
                    results = new Uri[count];
                    for (int i = 0; i < count; i++) {
                        results[i] = data.getClipData().getItemAt(i).getUri();
                    }
                }
            }
            mUploadMessage.onReceiveValue(results);
            mUploadMessage = null;
        } else if (requestCode == STORAGE_PERMISSION_REQUEST) {
            boolean hasStorage = hasStorageAccessPermission();
            if (hasStorage) {
                Toast.makeText(this, "Storage access granted", Toast.LENGTH_SHORT).show();
            }
            if (webView != null) {
                webView.evaluateJavascript("if(window.onStoragePermissionChanged) window.onStoragePermissionChanged();", null);
            }
        }
    }

    public void applyImmersiveFullscreen() {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                try {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                        WindowInsetsController insetsController = getWindow().getInsetsController();
                        if (insetsController != null) {
                            insetsController.hide(WindowInsets.Type.statusBars() | WindowInsets.Type.navigationBars());
                            insetsController.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
                        }
                    } else {
                        View decorView = getWindow().getDecorView();
                        int flags = View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                                  | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                                  | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                                  | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                                  | View.SYSTEM_UI_FLAG_FULLSCREEN
                                  | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY;
                        decorView.setSystemUiVisibility(flags);
                    }
                } catch (Exception e) {
                    getWindow().setFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN, WindowManager.LayoutParams.FLAG_FULLSCREEN);
                }
            }
        });
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) {
            applyImmersiveFullscreen();
        }
    }

    @Override
    public void onConfigurationChanged(Configuration newConfig) {
        super.onConfigurationChanged(newConfig);
        applyImmersiveFullscreen();
        if (webView != null) {
            String orientation = (newConfig.orientation == Configuration.ORIENTATION_LANDSCAPE) ? "landscape" : "portrait";
            webView.evaluateJavascript("window.onScreenOrientationChange && window.onScreenOrientationChange('" + orientation + "');", null);
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == WEB_PERMISSION_REQUEST) {
            if (mPendingWebPermissionRequest != null && Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
                List<String> grantedResources = new ArrayList<String>();
                for (String res : mPendingWebPermissionRequest.getResources()) {
                    if (PermissionRequest.RESOURCE_VIDEO_CAPTURE.equals(res)) {
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                            if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
                                grantedResources.add(res);
                            }
                        } else {
                            grantedResources.add(res);
                        }
                    } else if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(res)) {
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                                grantedResources.add(res);
                            }
                        } else {
                            grantedResources.add(res);
                        }
                    } else {
                        grantedResources.add(res);
                    }
                }
                if (!grantedResources.isEmpty()) {
                    try {
                        mPendingWebPermissionRequest.grant(grantedResources.toArray(new String[0]));
                    } catch (Exception e) {
                        android.util.Log.e("PCDeck-Perm", "Error granting web permission", e);
                    }
                } else {
                    try {
                        mPendingWebPermissionRequest.deny();
                    } catch (Exception ignored) {}
                }
                mPendingWebPermissionRequest = null;
            }
        } else if (requestCode == MIC_PERMISSION_REQUEST) {
            boolean micGranted = false;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                micGranted = checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED;
            } else {
                micGranted = true;
            }
            if (micGranted) {
                Toast.makeText(this, "Microphone access granted", Toast.LENGTH_SHORT).show();
                if (mPendingMicHost != null && webAppInterface != null) {
                    final String h = mPendingMicHost;
                    final int p = mPendingMicPort;
                    mPendingMicHost = null;
                    new Thread(new Runnable() {
                        @Override
                        public void run() {
                            webAppInterface.startNativeMic(h, p);
                            runOnUiThread(new Runnable() {
                                @Override
                                public void run() {
                                    if (webView != null) {
                                        webView.evaluateJavascript("if(window.onNativeMicPermissionResult) window.onNativeMicPermissionResult(true);", null);
                                    }
                                }
                            });
                        }
                    }).start();
                } else if (webView != null) {
                    webView.evaluateJavascript("if(window.onNativeMicPermissionResult) window.onNativeMicPermissionResult(true);", null);
                }
            } else {
                mPendingMicHost = null;
                Toast.makeText(this, "Microphone permission is required for voice input", Toast.LENGTH_SHORT).show();
                if (webView != null) {
                    webView.evaluateJavascript("if(window.onNativeMicPermissionResult) window.onNativeMicPermissionResult(false);", null);
                }
            }
        } else if (requestCode == CAMERA_PERMISSION_REQUEST) {
            boolean camGranted = false;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                camGranted = checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED;
            } else {
                camGranted = true;
            }
            if (camGranted) {
                Toast.makeText(this, "Camera access granted", Toast.LENGTH_SHORT).show();
                if (webView != null) {
                    webView.evaluateJavascript("if(window.onCameraPermissionResult) window.onCameraPermissionResult(true);", null);
                }
            } else {
                Toast.makeText(this, "Camera permission is required for camera features", Toast.LENGTH_SHORT).show();
                if (webView != null) {
                    webView.evaluateJavascript("if(window.onCameraPermissionResult) window.onCameraPermissionResult(false);", null);
                }
            }
        } else if (requestCode == STORAGE_PERMISSION_REQUEST) {
            boolean hasStorage = hasStorageAccessPermission();
            if (hasStorage) {
                Toast.makeText(this, "Storage access granted", Toast.LENGTH_SHORT).show();
            }
            if (webView != null) {
                webView.evaluateJavascript("if(window.onStoragePermissionChanged) window.onStoragePermissionChanged();", null);
            }
        } else if (requestCode == NOTIF_PERMISSION_REQUEST) {
            // Notifications are optional for transfer progress; no error toast needed
        }
    }

    private static boolean isLocalOrLanHost(String host) {
        if (host == null || host.isEmpty()) return false;
        String h = host.toLowerCase(java.util.Locale.US);
        if ("localhost".equals(h) || "127.0.0.1".equals(h) || "::1".equals(h) || h.endsWith(".local")) {
            return true;
        }
        return h.matches("^(127\\.\\d{1,3}\\.\\d{1,3}\\.\\d{1,3}|10\\.\\d{1,3}\\.\\d{1,3}\\.\\d{1,3}|192\\.168\\.\\d{1,3}\\.\\d{1,3}|172\\.(1[6-9]|2\\d|3[0-1])\\.\\d{1,3}\\.\\d{1,3})$");
    }

    @Override
    protected void onPause() {
        super.onPause();
        releaseStreamingWifiLock();
        if (webView != null) {
            try {
                webView.evaluateJavascript("if(window.onAppPause) window.onAppPause();", null);
            } catch (Exception ignored) {}
        }
        if (mSensorManager != null && mSensorListener != null) {
            try {
                mSensorManager.unregisterListener(mSensorListener);
            } catch (Exception ignored) {}
        }
    }

    @Override
    protected void onDestroy() {
        mNativeGyroActive = false;
        if (webAppInterface != null) {
            try { webAppInterface.stopNativeAudioStream(); } catch (Exception ignored) {}
            try { webAppInterface.stopNativeMic(); } catch (Exception ignored) {}
        }
        if (mSensorManager != null && mSensorListener != null) {
            try { mSensorManager.unregisterListener(mSensorListener); } catch (Exception ignored) {}
        }
        releaseStreamingWifiLock();
        releaseTransferLocks();
        if (mPendingWebPermissionRequest != null) {
            try { mPendingWebPermissionRequest.deny(); } catch (Exception ignored) {}
            mPendingWebPermissionRequest = null;
        }
        if (webView != null) {
            try {
                webView.stopLoading();
                webView.removeJavascriptInterface("AndroidApp");
                webView.destroy();
            } catch (Exception ignored) {}
            webView = null;
        }
        super.onDestroy();
    }

    @Override
    protected void onResume() {
        super.onResume();
        acquireStreamingWifiLock();
        if (mNativeGyroActive && mSensorManager != null) {
            try {
                if (mRotationSensor != null) mSensorManager.registerListener(mSensorListener, mRotationSensor, SensorManager.SENSOR_DELAY_GAME);
                if (mGyroSensor != null) mSensorManager.registerListener(mSensorListener, mGyroSensor, SensorManager.SENSOR_DELAY_GAME);
            } catch (Exception ignored) {}
        }
        startUdpDiscovery();
        if (webView != null) {
            webView.evaluateJavascript("if(window.onAppResume) window.onAppResume(); if(window.onStoragePermissionChanged) window.onStoragePermissionChanged();", null);
        }
    }

    @Override
    public void onBackPressed() {
        if (mCustomView != null) {
            FrameLayout decor = (FrameLayout) getWindow().getDecorView();
            decor.removeView(mCustomView);
            mCustomView = null;
            if (webView != null) webView.setVisibility(View.VISIBLE);
            if (mCustomViewCallback != null) {
                try { mCustomViewCallback.onCustomViewHidden(); } catch (Exception ignored) {}
                mCustomViewCallback = null;
            }
            setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED);
            applyImmersiveFullscreen();
            return;
        }
        if (webView != null) {
            webView.evaluateJavascript("try { (typeof window.handleAndroidBackPressed === 'function' && window.handleAndroidBackPressed()) ? 'handled' : 'default'; } catch(e) { 'default'; }", new ValueCallback<String>() {
                @Override
                public void onReceiveValue(String value) {
                    if ("\"handled\"".equals(value)) {
                        return;
                    }
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            if (webView != null && webView.canGoBack()) {
                                webView.goBack();
                            } else {
                                MainActivity.super.onBackPressed();
                            }
                        }
                    });
                }
            });
            return;
        }
        super.onBackPressed();
    }
}
