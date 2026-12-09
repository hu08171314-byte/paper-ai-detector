# WebView JS 接口保留
-keepclassmembers class com.example.paperai.MainActivity$JsBridge {
    @android.webkit.JavascriptInterface <methods>;
}
