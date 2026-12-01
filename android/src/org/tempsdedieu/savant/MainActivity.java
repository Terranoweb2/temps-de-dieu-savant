package org.tempsdedieu.savant;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.res.Configuration;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.view.Window;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

/**
 * Temps de DIEU Savant — application Android.
 * Ouvre tempsdedieu.org en plein écran : micro pour la conversation vocale, session du compte conservée,
 * bouton retour qui ferme d'abord les panneaux ouverts, liens externes (sources) ouverts dans le navigateur.
 */
public class MainActivity extends Activity {
    private static final String SITE = "https://tempsdedieu.org/";
    private static final int DEMANDE_MICRO = 1;

    /** Ferme le panneau ouvert le plus haut ; renvoie 1 si quelque chose a été fermé, 0 sinon. */
    private static final String JS_RETOUR =
        "(function(){try{" +
        "var f=document.querySelector('#fenCompte');if(f&&f.open){f.close();return 1}" +
        "var v=document.querySelector('#vocal.ouvert');if(v&&typeof vocal!=='undefined'){vocal.fermer();return 1}" +
        "if(document.querySelector('#tiroir.ouvert')&&window.fermerSources){fermerSources();return 1}" +
        "var a=document.querySelector('#app.mobile-ouvert');if(a){a.classList.remove('mobile-ouvert');return 1}" +
        "if(window.conv&&conv()&&window.nouvelle){nouvelle();return 1}" +
        "}catch(e){}return 0})()";

    private static final String HORS_LIGNE =
        "<!doctype html><html lang='fr'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>" +
        "<style>body{margin:0;min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;" +
        "padding:24px;box-sizing:border-box;background:#f7f4ee;color:#1f1b16;font:16px/1.5 sans-serif;text-align:center}" +
        "@media (prefers-color-scheme:dark){body{background:#161513;color:#efe9de}}" +
        "h1{font:500 22px/1.3 serif;margin:0}p{margin:0;color:#7b7266;max-width:320px}" +
        "a{display:inline-block;margin-top:8px;padding:12px 24px;border-radius:8px;background:#a9431c;color:#fff;text-decoration:none;font-weight:500}</style></head>" +
        "<body><h1>Pas de connexion</h1><p>Temps de DIEU a besoin d'internet pour chercher dans les sources. Vérifie ta connexion puis réessaie</p>" +
        "<a href='" + SITE + "'>Réessayer</a></body></html>";

    private WebView web;
    private PermissionRequest demandeEnAttente;
    private final Handler minuterie = new Handler(Looper.getMainLooper());
    /** Le cookie de session doit survivre même si Android ferme l'application sans prévenir. */
    private final Runnable enregistrement = new Runnable() {
        @Override public void run() {
            CookieManager.getInstance().flush();
            minuterie.postDelayed(this, 15000);
        }
    };

    /** Appelé par la page juste après une connexion ou une déconnexion. */
    public static class Pont {
        @JavascriptInterface public void enregistrer() { CookieManager.getInstance().flush(); }
    }

    @Override
    protected void onCreate(Bundle etat) {
        super.onCreate(etat);
        if ((getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0) WebView.setWebContentsDebuggingEnabled(true);
        web = new WebView(this);
        setContentView(web);
        couleursSysteme();

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);   // la voix de Temps de DIEU démarre sans toucher l'écran
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setUserAgentString(s.getUserAgentString() + " TempsDeDieuApp/1.0.1");

        CookieManager cookies = CookieManager.getInstance();
        cookies.setAcceptCookie(true);                    // session du compte
        cookies.setAcceptThirdPartyCookies(web, false);
        web.addJavascriptInterface(new Pont(), "TempsDeDieuApp");

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                String hote = u.getHost();
                if ("tempsdedieu.org".equals(hote) || "www.tempsdedieu.org".equals(hote)) return false;
                try { startActivity(new Intent(Intent.ACTION_VIEW, u)); } catch (Exception ignore) { }
                return true;
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame()) v.loadDataWithBaseURL(SITE, HORS_LIGNE, "text/html", "utf-8", null);
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                CookieManager.getInstance().flush();
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(final PermissionRequest r) {
                runOnUiThread(new Runnable() { @Override public void run() {
                    for (String res : r.getResources()) {
                        if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(res)) {
                            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                                r.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
                            } else {
                                demandeEnAttente = r;
                                requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, DEMANDE_MICRO);
                            }
                            return;
                        }
                    }
                    r.deny();
                }});
            }
        });

        Uri lien = getIntent() != null ? getIntent().getData() : null;
        if (etat != null) web.restoreState(etat);
        else web.loadUrl(lien != null && "https".equals(lien.getScheme()) ? lien.toString() : SITE);
    }

    private void couleursSysteme() {
        boolean sombre = (getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
            == Configuration.UI_MODE_NIGHT_YES;
        Window w = getWindow();
        int fond = Color.parseColor(sombre ? "#161513" : "#F7F4EE");
        w.setStatusBarColor(fond);
        w.setNavigationBarColor(fond);
        int drapeaux = 0;
        if (!sombre) {
            drapeaux |= View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            if (Build.VERSION.SDK_INT >= 26) drapeaux |= View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
        }
        w.getDecorView().setSystemUiVisibility(drapeaux);
        if (web != null) web.setBackgroundColor(fond);
    }

    @Override
    public void onConfigurationChanged(Configuration c) {
        super.onConfigurationChanged(c);
        couleursSysteme();
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] permissions, int[] resultats) {
        super.onRequestPermissionsResult(code, permissions, resultats);
        if (code != DEMANDE_MICRO || demandeEnAttente == null) return;
        if (resultats.length > 0 && resultats[0] == PackageManager.PERMISSION_GRANTED) {
            demandeEnAttente.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
        } else {
            demandeEnAttente.deny();
        }
        demandeEnAttente = null;
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        Uri lien = intent.getData();
        if (lien != null && "https".equals(lien.getScheme())) web.loadUrl(lien.toString());
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        web.evaluateJavascript(JS_RETOUR, new ValueCallback<String>() {
            @Override
            public void onReceiveValue(String valeur) {
                if ("1".equals(valeur)) return;
                if (web.canGoBack()) web.goBack();
                else finish();
            }
        });
    }

    @Override
    protected void onSaveInstanceState(Bundle etat) {
        super.onSaveInstanceState(etat);
        web.saveState(etat);
    }

    @Override
    protected void onResume() {
        super.onResume();
        minuterie.removeCallbacks(enregistrement);
        minuterie.postDelayed(enregistrement, 15000);
    }

    @Override
    protected void onPause() {
        super.onPause();
        minuterie.removeCallbacks(enregistrement);
        CookieManager.getInstance().flush();
    }

    @Override
    protected void onStop() {
        super.onStop();
        CookieManager.getInstance().flush();
    }
}
