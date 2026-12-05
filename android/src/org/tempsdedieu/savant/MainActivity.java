package org.tempsdedieu.savant;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.view.View;
import android.view.Window;
import android.webkit.CookieManager;
import android.webkit.PermissionRequest;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import androidx.webkit.JavaScriptReplyProxy;
import androidx.webkit.WebMessageCompat;
import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewFeature;

import java.util.Collections;

/**
 * Temps de DIEU Savant — application Android.
 * Ouvre tempsdedieu.org en plein écran : micro pour la conversation vocale, session du compte conservée,
 * bouton retour qui ferme d'abord les panneaux ouverts, liens externes (sources) ouverts dans le navigateur.
 *
 * Sécurité (1.0.2) : seule l'origine https://tempsdedieu.org est chargée dans l'application, reçoit le micro
 * et peut parler à l'application ; tout le reste est refusé ou ouvert dans le navigateur.
 */
public class MainActivity extends Activity {
    private static final String HOTE = "tempsdedieu.org";
    private static final String ORIGINE = "https://" + HOTE;
    private static final String SITE = ORIGINE + "/";
    private static final int DEMANDE_MICRO = 1;

    /** Nom de l'objet injecté dans la page et seule commande acceptée. */
    private static final String PONT = "TempsDeDieuApp";
    private static final String COMMANDE_SAUVEGARDE = "enregistrer-session";
    /** Extra réservé aux versions de test (FLAG_DEBUGGABLE) : simule une WebView sans écouteur de messages. */
    private static final String TEST_SANS_PONT = "tdd_test_sans_pont";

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
    private boolean detruite;
    /** Augmente à chaque navigation du cadre principal : une demande de micro d'une page quittée n'est jamais accordée. */
    private int generation;
    private PermissionRequest demandeMicro;
    private int generationDemande;

    private final Handler minuterie = new Handler(Looper.getMainLooper());
    /** Le cookie de session doit survivre même si Android ferme l'application sans prévenir. */
    private final Runnable enregistrementPeriodique = new Runnable() {
        @Override public void run() {
            CookieManager.getInstance().flush();
            minuterie.postDelayed(this, 15000);
        }
    };
    private final Runnable enregistrement = new Runnable() {
        @Override public void run() { CookieManager.getInstance().flush(); }
    };
    private boolean sauvegardePrevue;
    private final Runnable sauvegardeDemandee = new Runnable() {
        @Override public void run() {
            sauvegardePrevue = false;
            CookieManager.getInstance().flush();
        }
    };
    /** Sauvegarde native après une requête de compte (connexion, inscription, déconnexion), sans aide de la page. */
    private final Runnable suiviCompte = new Runnable() {
        @Override public void run() {
            minuterie.removeCallbacks(enregistrement);
            minuterie.postDelayed(enregistrement, 1500);
            minuterie.postDelayed(enregistrement, 4000);
            minuterie.postDelayed(enregistrement, 10000);
        }
    };

    // ---------- adresses de confiance ----------

    /** https, hôte tempsdedieu.org exactement, port par défaut ou 443, aucun identifiant dans l'adresse. */
    static boolean adresseDeConfiance(Uri u) {
        if (u == null || u.isOpaque() || !u.isHierarchical() || !caracteresSurs(u.toString())) return false;
        if (!"https".equals(u.getScheme())) return false;
        String autorite = u.getEncodedAuthority();
        if (!HOTE.equals(autorite) && !(HOTE + ":443").equals(autorite)) return false;
        int port = u.getPort();
        return HOTE.equals(u.getHost()) && u.getUserInfo() == null && (port == -1 || port == 443);
    }

    /** Ni « \ » ni espace ni caractère de contrôle : Android et Chromium ne les analysent pas toujours de la même façon. */
    private static boolean caracteresSurs(String s) {
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '\\' || c <= 0x20 || c == 0x7f) return false;
        }
        return true;
    }

    static boolean adresseDeConfiance(String url) {
        return url != null && adresseDeConfiance(Uri.parse(url));
    }

    /** L'origine canonique seule (https://tempsdedieu.org, éventuellement suivie de « / ») : micro et pont. */
    static boolean origineDeConfiance(Uri o) {
        if (!adresseDeConfiance(o)) return false;
        String chemin = o.getEncodedPath();
        return (chemin == null || chemin.isEmpty() || "/".equals(chemin))
            && o.getEncodedQuery() == null && o.getEncodedFragment() == null;
    }

    /** Adresse reconstruite à partir de ses parties validées (sans port explicite ni identifiants). */
    static String canonique(Uri u) {
        String chemin = u.getEncodedPath();
        return new Uri.Builder().scheme("https").encodedAuthority(HOTE)
            .encodedPath(chemin == null || chemin.isEmpty() ? "/" : chemin)
            .encodedQuery(u.getEncodedQuery()).encodedFragment(u.getEncodedFragment())
            .build().toString();
    }

    /** Lien entrant accepté (ACTION_VIEW vers une adresse de confiance) ou null s'il faut l'écarter. */
    private static String lienEntrant(Intent i) {
        if (i == null || !Intent.ACTION_VIEW.equals(i.getAction())) return null;
        Uri u = i.getData();
        return adresseDeConfiance(u) ? canonique(u) : null;
    }

    private boolean estDebogable() {
        return (getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0;
    }

    /** Journal des décisions de sécurité, seulement dans les versions de test. */
    private void journal(String message) {
        if (estDebogable()) Log.d("TempsDeDieu", message);
    }

    // ---------- cycle de vie ----------

    @Override
    protected void onCreate(Bundle etat) {
        super.onCreate(etat);
        // Débogage de la WebView uniquement dans les versions de test (--debug-mode) ; jamais en release.
        WebView.setWebContentsDebuggingEnabled(estDebogable());
        web = new WebView(this);
        setContentView(web);
        couleursSysteme();

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);   // la voix de Temps de DIEU démarre sans toucher l'écran
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setSupportMultipleWindows(false);
        s.setUserAgentString(s.getUserAgentString() + " TempsDeDieuApp/" + nomVersion());

        CookieManager cookies = CookieManager.getInstance();
        cookies.setAcceptCookie(true);                    // session du compte
        cookies.setAcceptThirdPartyCookies(web, false);

        Intent depart = getIntent();
        boolean sansPont = estDebogable() && depart != null && depart.getBooleanExtra(TEST_SANS_PONT, false);
        if (!sansPont) installerPont();
        else journal("test : pont désactivé (repli natif)");

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if (adresseDeConfiance(u)) return false;
                // Hors de tempsdedieu.org : jamais dans l'application. Un clic de l'utilisateur sur un lien https
                // du cadre principal (les sources) s'ouvre dans le navigateur ; tout le reste est bloqué.
                if (r.isForMainFrame() && r.hasGesture() && !r.isRedirect()) ouvrirDansNavigateur(u);
                return true;
            }

            @Override
            public void onPageStarted(WebView v, String url, Bitmap icone) {
                generation++;
                invaliderDemandeMicro();
                verifierPage(v, url);
            }

            @Override
            public void doUpdateVisitedHistory(WebView v, String url, boolean rechargement) {
                verifierPage(v, url);
            }

            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                // Appelé hors du fil principal : on ne fait que repérer les requêtes de compte, sans rien intercepter.
                Uri u = r.getUrl();
                String chemin = u != null ? u.getPath() : null;
                if ("POST".equals(r.getMethod()) && adresseDeConfiance(u) && chemin != null && chemin.startsWith("/api/compte/")) {
                    journal("sauvegarde native : requête de compte " + chemin);
                    minuterie.post(suiviCompte);
                }
                return null;
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame()) v.loadDataWithBaseURL(null, HORS_LIGNE, "text/html", "utf-8", null);
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                CookieManager.getInstance().flush();
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(final PermissionRequest r) {
                runOnUiThread(new Runnable() { @Override public void run() { traiterDemandeMicro(r); } });
            }

            @Override
            public void onPermissionRequestCanceled(final PermissionRequest r) {
                runOnUiThread(new Runnable() { @Override public void run() {
                    if (r == demandeMicro) {
                        journal("micro : demande annulée par la page");
                        demandeMicro = null;
                    }
                } });
            }
        });

        // L'historique sauvegardé (restoreState) ne peut pas être validé avant son chargement : on ne le restaure
        // pas et on repart de l'accueil officiel (ou du lien entrant s'il est valide).
        String lien = lienEntrant(depart);
        web.loadUrl(lien != null ? lien : SITE);
    }

    private String nomVersion() {
        try {
            return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
        } catch (PackageManager.NameNotFoundException e) {
            return "?";
        }
    }

    /** Filet de sécurité : si le cadre principal se retrouve hors de tempsdedieu.org, on revient à l'accueil. */
    private void verifierPage(WebView v, String url) {
        if (url == null || url.startsWith("data:") || "about:blank".equals(url)) return;   // page hors ligne locale
        if (adresseDeConfiance(url)) return;
        journal("page hors de tempsdedieu.org, retour à l'accueil : " + url);
        v.stopLoading();
        v.loadUrl(SITE);
    }

    private void ouvrirDansNavigateur(Uri u) {
        if (!"https".equals(u.getScheme()) || u.isOpaque() || u.getHost() == null || u.getUserInfo() != null) return;
        Intent i = new Intent(Intent.ACTION_VIEW, u);
        i.addCategory(Intent.CATEGORY_BROWSABLE);
        try { startActivity(i); } catch (ActivityNotFoundException ignore) { }
    }

    // ---------- pont avec la page : une seule commande, origine exacte, cadre principal ----------

    private void installerPont() {
        try {
            if (!WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) return;   // repli : sauvegarde native
            WebViewCompat.addWebMessageListener(web, PONT, Collections.singleton(ORIGINE),
                new WebViewCompat.WebMessageListener() {
                    @Override
                    public void onPostMessage(WebView v, WebMessageCompat message, Uri origine,
                                              boolean cadrePrincipal, JavaScriptReplyProxy reponse) {
                        if (!cadrePrincipal || !origineDeConfiance(origine) || message == null) return;
                        if (message.getType() != WebMessageCompat.TYPE_STRING) return;
                        if (!COMMANDE_SAUVEGARDE.equals(message.getData())) return;
                        journal("pont : sauvegarde demandée");
                        demanderSauvegarde();
                    }
                });
        } catch (RuntimeException e) {
            // WebView incompatible malgré l'annonce : la sauvegarde native (périodique et après les requêtes de compte) reste active
        }
    }

    /** Regroupe les appels rapprochés : une seule écriture sur le disque toutes les 250 ms au plus. */
    private void demanderSauvegarde() {
        if (sauvegardePrevue) return;
        sauvegardePrevue = true;
        minuterie.postDelayed(sauvegardeDemandee, 250);
    }

    // ---------- micro : origine et ressource vérifiées avant le dialogue Android et avant grant() ----------

    private boolean demandeMicroValide(PermissionRequest r) {
        if (detruite || r == null) return false;
        String[] ressources = r.getResources();
        if (ressources == null || ressources.length == 0) return false;
        for (String res : ressources) {
            if (!PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(res)) return false;   // micro seulement
        }
        if (!origineDeConfiance(r.getOrigin())) return false;
        return adresseDeConfiance(web.getUrl());
    }

    private void traiterDemandeMicro(PermissionRequest r) {
        if (!demandeMicroValide(r)) {
            journal("micro refusé : " + r.getOrigin());
            r.deny();
            return;
        }
        if (demandeMicro != null) {   // une seule demande en attente à la fois
            journal("micro refusé : une demande est déjà en attente");
            r.deny();
            return;
        }
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
            accorderMicro(r);
            return;
        }
        journal("micro : dialogue Android pour " + r.getOrigin());
        demandeMicro = r;
        generationDemande = generation;
        requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, DEMANDE_MICRO);
    }

    private void accorderMicro(PermissionRequest r) {
        if (demandeMicroValide(r)) {
            journal("micro accordé : " + r.getOrigin());
            r.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
        } else {
            journal("micro refusé à la seconde vérification : " + r.getOrigin());
            r.deny();
        }
    }

    private void invaliderDemandeMicro() {
        PermissionRequest r = demandeMicro;
        demandeMicro = null;
        if (r != null) {
            journal("micro : demande en attente invalidée");
            try { r.deny(); } catch (RuntimeException ignore) { }
        }
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] permissions, int[] resultats) {
        super.onRequestPermissionsResult(code, permissions, resultats);
        if (code != DEMANDE_MICRO) return;
        PermissionRequest r = demandeMicro;
        demandeMicro = null;
        if (r == null) {                             // annulée ou invalidée entre-temps
            journal("micro : réponse du dialogue ignorée (plus de demande en attente)");
            return;
        }
        boolean accorde = resultats.length > 0 && resultats[0] == PackageManager.PERMISSION_GRANTED;
        if (accorde && generationDemande == generation) accorderMicro(r);
        else r.deny();
    }

    // ---------- reste de l'activité ----------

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
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        String lien = lienEntrant(intent);
        if (lien != null) web.loadUrl(lien);   // lien non valide : écarté, la page en cours reste affichée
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
    protected void onResume() {
        super.onResume();
        minuterie.removeCallbacks(enregistrementPeriodique);
        minuterie.postDelayed(enregistrementPeriodique, 15000);
    }

    @Override
    protected void onPause() {
        super.onPause();
        minuterie.removeCallbacks(enregistrementPeriodique);
        CookieManager.getInstance().flush();
    }

    @Override
    protected void onStop() {
        super.onStop();
        CookieManager.getInstance().flush();
    }

    @Override
    protected void onDestroy() {
        detruite = true;
        invaliderDemandeMicro();
        minuterie.removeCallbacksAndMessages(null);
        CookieManager.getInstance().flush();
        if (web != null) {
            web.stopLoading();
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }
}
