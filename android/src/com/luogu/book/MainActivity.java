package com.luogu.book;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.os.Bundle;
import android.text.InputType;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.Toast;

/**
 * 洛谷错题本手机端：轻量 WebView 壳，连接电脑端「手机查看」服务。
 */
public class MainActivity extends Activity {

    private static final String PREFS = "config";
    private static final String KEY_URL = "server_url";

    private WebView web;
    private EditText input;
    private LinearLayout bar;
    private SharedPreferences prefs;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences(PREFS, Context.MODE_PRIVATE);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.parseColor("#141a24"));

        // 顶部地址栏
        bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        int pad = dp(8);
        bar.setPadding(pad, pad, pad, pad);

        input = new EditText(this);
        input.setSingleLine(true);
        input.setHint("http://192.168.x.x:8765/");
        input.setTextColor(Color.WHITE);
        input.setHintTextColor(Color.parseColor("#8fa0b3"));
        input.setInputType(InputType.TYPE_TEXT_VARIATION_URI);
        input.setBackgroundColor(Color.parseColor("#243040"));
        input.setTextSize(13);
        LinearLayout.LayoutParams inputParams =
                new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        bar.addView(input, inputParams);

        Button open = new Button(this);
        open.setText("打开");
        open.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                load(input.getText().toString());
            }
        });
        bar.addView(open);
        root.addView(bar);

        web = new WebView(this);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setLoadWithOverviewMode(true);
        settings.setUseWideViewPort(true);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    Toast.makeText(MainActivity.this,
                            "连不上电脑，请确认电脑端已点「手机查看」且在同一 WiFi",
                            Toast.LENGTH_LONG).show();
                }
            }
        });
        root.addView(web, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        setContentView(root);

        String saved = prefs.getString(KEY_URL, "");
        input.setText(saved);
        if (!saved.isEmpty()) {
            web.loadUrl(saved);
        } else {
            input.requestFocus();
        }
    }

    private void load(String raw) {
        String url = normalize(raw);
        if (url.isEmpty()) {
            Toast.makeText(this, "请先填写电脑上显示的地址", Toast.LENGTH_SHORT).show();
            return;
        }
        prefs.edit().putString(KEY_URL, url).apply();
        input.setText(url);
        web.loadUrl(url);
        hideKeyboard();
    }

    private String normalize(String raw) {
        String url = raw == null ? "" : raw.trim();
        if (url.isEmpty()) {
            return "";
        }
        if (!url.startsWith("http://") && !url.startsWith("https://")) {
            url = "http://" + url;
        }
        int slash = url.indexOf('/', url.indexOf("//") + 2);
        if (slash < 0 || !url.endsWith("/")) {
            url = url + "/";
        }
        return url;
    }

    private void hideKeyboard() {
        input.clearFocus();
        android.view.inputmethod.InputMethodManager imm =
                (android.view.inputmethod.InputMethodManager) getSystemService(Context.INPUT_METHOD_SERVICE);
        if (imm != null) {
            imm.hideSoftInputFromWindow(input.getWindowToken(), 0);
        }
    }

    private int dp(int value) {
        return Math.round(getResources().getDisplayMetrics().density * value);
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }
}
