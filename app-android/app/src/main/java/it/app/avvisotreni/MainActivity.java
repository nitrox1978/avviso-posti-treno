package it.app.avvisotreni;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/**
 * L'interfaccia e' una pagina HTML (assets/index.html).
 * Questa classe fa solo da "ponte": salva la chiave GitHub sul telefono
 * e fa le richieste a GitHub per conto della pagina.
 */
public class MainActivity extends Activity {

    private WebView web;
    private SharedPreferences prefs;
    private final Handler principale = new Handler(Looper.getMainLooper());

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences("impostazioni", MODE_PRIVATE);

        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#F4F5F7"));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                if (url.startsWith("http")) {
                    apriLink(url);
                    return true;
                }
                return false;
            }
        });
        web.setWebChromeClient(new WebChromeClient());
        web.addJavascriptInterface(new Ponte(), "Android");
        setContentView(web);
        web.loadUrl("file:///android_asset/index.html");
    }

    @Override
    public void onBackPressed() {
        web.evaluateJavascript("indietro()", valore -> {
            if (!"true".equals(valore)) MainActivity.super.onBackPressed();
        });
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (web != null) web.evaluateJavascript("if (window.alRitorno) alRitorno()", null);
    }

    private void apriLink(String url) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
        } catch (Exception ignorato) {
        }
    }

    private class Ponte {

        @JavascriptInterface
        public String leggi(String chiave) {
            return prefs.getString(chiave, "");
        }

        @JavascriptInterface
        public void salva(String chiave, String valore) {
            prefs.edit().putString(chiave, valore).apply();
        }

        @JavascriptInterface
        public void apriTrenitalia() {
            principale.post(() -> {
                try {
                    Intent app = getPackageManager().getLaunchIntentForPackage("com.lynxspa.prontotreno");
                    if (app != null) {
                        startActivity(app);
                    } else {
                        apriLink("https://www.lefrecce.it/Channels.Website.WEB/");
                    }
                } catch (Exception ignorato) {
                }
            });
        }

        @JavascriptInterface
        public void apri(String url) {
            principale.post(() -> apriLink(url));
        }

        /** Lettura da ViaggiaTreno (andamento treni), senza chiave GitHub. */
        @JavascriptInterface
        public void leggiWeb(final String id, final String url) {
            new Thread(() -> {
                int stato;
                String testo;
                try {
                    if (!url.startsWith("http://www.viaggiatreno.it/")) throw new Exception("indirizzo non ammesso");
                    HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
                    c.setConnectTimeout(15000);
                    c.setReadTimeout(20000);
                    c.setRequestProperty("User-Agent", "Mozilla/5.0 (Android) AvvisoTreni");
                    stato = c.getResponseCode();
                    InputStream in = stato >= 400 ? c.getErrorStream() : c.getInputStream();
                    testo = in == null ? "" : leggiTutto(in);
                } catch (Exception e) {
                    stato = 0;
                    testo = String.valueOf(e.getMessage());
                }
                final String js = "rispostaAndroid(" + JSONObject.quote(id) + "," + stato + ","
                        + JSONObject.quote(testo) + ")";
                principale.post(() -> web.evaluateJavascript(js, null));
            }).start();
        }

        /** Richiesta a GitHub; la risposta arriva in JS a rispostaAndroid(id, stato, testo). */
        @JavascriptInterface
        public void richiesta(final String id, final String metodo, final String url, final String corpo) {
            new Thread(() -> {
                int stato;
                String testo;
                try {
                    HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
                    c.setRequestMethod(metodo);
                    c.setConnectTimeout(20000);
                    c.setReadTimeout(30000);
                    c.setRequestProperty("Accept", "application/vnd.github+json");
                    c.setRequestProperty("X-GitHub-Api-Version", "2022-11-28");
                    c.setRequestProperty("User-Agent", "AvvisoTreni-Android");
                    String token = prefs.getString("token", "").trim();
                    if (!token.isEmpty()) c.setRequestProperty("Authorization", "Bearer " + token);
                    if (corpo != null && !corpo.isEmpty()) {
                        c.setDoOutput(true);
                        c.setRequestProperty("Content-Type", "application/json");
                        try (OutputStream o = c.getOutputStream()) {
                            o.write(corpo.getBytes(StandardCharsets.UTF_8));
                        }
                    }
                    stato = c.getResponseCode();
                    InputStream in = stato >= 400 ? c.getErrorStream() : c.getInputStream();
                    testo = in == null ? "" : leggiTutto(in);
                } catch (Exception e) {
                    stato = 0;
                    testo = String.valueOf(e.getMessage());
                }
                final String js = "rispostaAndroid(" + JSONObject.quote(id) + "," + stato + ","
                        + JSONObject.quote(testo) + ")";
                principale.post(() -> web.evaluateJavascript(js, null));
            }).start();
        }
    }

    private static String leggiTutto(InputStream in) throws Exception {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) b.write(buf, 0, n);
        in.close();
        return b.toString("UTF-8");
    }
}
