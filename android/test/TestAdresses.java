package org.tempsdedieu.savant;
import android.net.Uri;
/** Validation des adresses de confiance, exécutée sur un appareil ou émulateur avec le vrai android.net.Uri : ./tester-adresses.sh */
public class TestAdresses {
    static int ko = 0, n = 0;
    static void adr(String u, boolean attendu) {
        n++; boolean r = MainActivity.adresseDeConfiance(u);
        if (r != attendu) { ko++; System.out.println("ECHEC adresse " + u + " -> " + r); }
    }
    static void ori(String u, boolean attendu) {
        n++; boolean r = MainActivity.origineDeConfiance(Uri.parse(u));
        if (r != attendu) { ko++; System.out.println("ECHEC origine " + u + " -> " + r); }
    }
    static void can(String u, String attendu) {
        n++; String r = MainActivity.canonique(Uri.parse(u));
        if (!attendu.equals(r)) { ko++; System.out.println("ECHEC canonique " + u + " -> " + r); }
    }
    public static void main(String[] a) {
        adr("https://tempsdedieu.org/", true);
        adr("https://tempsdedieu.org", true);
        adr("https://tempsdedieu.org:443/api/compte", true);
        adr("https://tempsdedieu.org/?q=a#b", true);
        adr("http://tempsdedieu.org/", false);
        adr("HTTPS://tempsdedieu.org/", false);
        adr("https://www.tempsdedieu.org/", false);
        adr("https://tempsdedieu.org.evil.com/", false);
        adr("https://eviltempsdedieu.org/", false);
        adr("https://tempsdedieu.org:8443/", false);
        adr("https://tempsdedieu.org:80/", false);
        adr("https://tempsdedieu.org:/", false);
        adr("https://user@tempsdedieu.org/", false);
        adr("https://user:mdp@tempsdedieu.org/", false);
        adr("https://tempsdedieu.org@evil.com/", false);
        adr("https://evil.com\\@tempsdedieu.org/", false);
        adr("https://tempsdedieu.org\\@evil.com/", false);
        adr("https://tempsdedieu.org\\evil.com/", false);
        adr("https:\\\\tempsdedieu.org/", false);
        adr("https:tempsdedieu.org", false);
        adr("https:///tempsdedieu.org/", false);
        adr("https://tempsdedieu.org./", false);
        adr("https://TempsDeDieu.org/", false);
        adr("https://tempsdedieu.org%2eevil.com/", false);
        adr(" https://tempsdedieu.org/", false);
        adr("javascript:alert(1)//https://tempsdedieu.org/", false);
        adr("intent://tempsdedieu.org/#Intent;scheme=https;end", false);
        adr("data:text/html,https://tempsdedieu.org/", false);
        adr("file:///android_asset/index.html", false);
        adr("about:blank", false);
        adr("", false);
        adr("https://tempsdedieu.org/a b", false);
        adr("https://tempsdedieu.org/\t", false);
        adr("https://tempsdedieu.org/%5C@evil.com", true);
        adr(null, false);
        ori("https://tempsdedieu.org", true);
        ori("https://tempsdedieu.org/", true);
        ori("https://tempsdedieu.org:443", true);
        ori("https://tempsdedieu.org/page", false);
        ori("https://tempsdedieu.org/?x", false);
        ori("https://www.tempsdedieu.org", false);
        ori("https://example.com", false);
        ori("null", false);
        can("https://tempsdedieu.org:443/a/b?c=d#e", "https://tempsdedieu.org/a/b?c=d#e");
        can("https://tempsdedieu.org", "https://tempsdedieu.org/");
        System.out.println("TESTS " + n + " ; echecs " + ko);
        if (ko > 0) System.exit(1);
    }
}
