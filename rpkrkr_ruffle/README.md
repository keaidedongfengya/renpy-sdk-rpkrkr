# Bundled Ruffle players

The SDK adds these payloads to KiriKiri game distributions through [ruffle_package.py](../launcher/game/ruffle_package.py). Web, Android, iOS, Windows, macOS and Linux use the same self-hosted JavaScript and WebAssembly files. The desktop packages also carry the corresponding upstream standalone player. License files accompany their respective distributions. [Ruffle v0.8.0](https://github.com/ruffle-rs/ruffle/releases/tag/v0.8.0)

The Linux overlay uses a Chromium process discovered on `PATH` or specified by `RPKRKR_CHROMIUM`. It talks to the browser through private pipes and composes the frames in Ren’Py. A distribution with an already bundled Chromium Headless Shell can place it under `game/rpkrkr_ruffle/linux-x86_64/chromium/` or `game/rpkrkr_ruffle/linux-aarch64/chromium/`, with the executable named `chrome-headless-shell`.

The Windows host uses Microsoft.Web.WebView2 1.0.2903.40. Build it with the 64-bit .NET Framework C# compiler from the `windows-host` directory. The NuGet SDK provides the Core and WinForms assemblies and the x64 loader. [Microsoft.Web.WebView2 1.0.2903.40](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.2903.40)

```powershell
& "$env:WINDIR/Microsoft.NET/Framework64/v4.0.30319/csc.exe" /nologo /platform:x64 /optimize+ /target:exe /out:RuffleHost.exe /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Web.Extensions.dll /r:Microsoft.Web.WebView2.Core.dll /r:Microsoft.Web.WebView2.WinForms.dll RuffleHost.cs
```

The macOS host uses PyObjC 10.3.2 universal2 wheels for CPython 3.12. The bundled wheels are PyObjC Core, Cocoa and WebKit. [PyObjC Core 10.3.2](https://pypi.org/project/pyobjc-core/10.3.2/)
