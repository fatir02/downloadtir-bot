package id.downloadtir.app;

import com.getcapacitor.BridgeActivity;
import android.os.Bundle;
import id.downloadtir.app.DownloadTIRPlugin;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(DownloadTIRPlugin.class);
        super.onCreate(savedInstanceState);
    }
}
