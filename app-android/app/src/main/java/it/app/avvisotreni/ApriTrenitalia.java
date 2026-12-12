package it.app.avvisotreni;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;

/**
 * Aperta dal link "avvisotreni://trenitalia" della notifica ntfy:
 * apre subito l'app Trenitalia (o, se manca, il sito lefrecce.it).
 */
public class ApriTrenitalia extends Activity {

    private static final String PACCHETTO = "com.lynxspa.prontotreno";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        try {
            Intent app = getPackageManager().getLaunchIntentForPackage(PACCHETTO);
            if (app != null) {
                app.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(app);
            } else {
                startActivity(new Intent(Intent.ACTION_VIEW,
                        Uri.parse("https://www.lefrecce.it/Channels.Website.WEB/")));
            }
        } catch (Exception ignorato) {
        }
        finish();
    }
}
