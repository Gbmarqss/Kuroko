"""A janela do Kuroko no Windows: python -m kuroko.visor ENDEREÇO (quem abre é janela.py).

Usa o WebView2, o motor do Edge que já vem no Windows, dentro de uma janela nossa: o ícone fica nítido, a barra de
tarefas mostra o Kuroko (e não o Edge) e o navegador não põe a janela para dormir. Cada linha recebida na entrada traz
a janela para a frente. Sai com SEM_VISOR se não der para usar o WebView2; aí janela.py abre no navegador.
"""
import ctypes, os, sys, threading
from pathlib import Path

from . import config

ID = "Gbmarqss.Kuroko"            # o mesmo do atalho (kuroko.iss): a janela e o atalho viram um botão só na barra
SEM_VISOR = 3
ESPERA = 45                       # s para a primeira página aparecer


def _tema_claro():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return bool(winreg.QueryValueEx(k, "AppsUseLightTheme")[0])
    except OSError:
        return True


def main():
    if os.name != "nt":
        sys.exit(SEM_VISOR)
    config.terminal_utf8()
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ID)
        import webview
        from webview.platforms import winforms
        if not winforms.is_chromium:
            print("[visor] WebView2 não instalado"); sys.exit(SEM_VISOR)
    except Exception as e:
        print(f"[visor] não deu para usar o WebView2: {e}"); sys.exit(SEM_VISOR)
    webview.settings["ALLOW_DOWNLOADS"] = True
    tela = webview.screens[0]; pronto = threading.Event(); falhou = []
    jan = webview.create_window("Kuroko", sys.argv[1], width=1440, height=900, min_size=(900, 560), text_select=True, zoomable=True,
                                maximized=tela.width < 1500 or tela.height < 960, background_color="#F3F2EE" if _tema_claro() else "#141517")

    def ajustar():
        from System import Func, Type
        def fn():
            core = jan.native.webview.CoreWebView2
            core.Settings.AreDefaultContextMenusEnabled = True            # colar e corretor ortográfico com o botão direito
            from Microsoft.Web.WebView2.Core import CoreWebView2WebResourceContext as C
            core.RemoveWebResourceRequestedFilter("*", C.All)             # sem isto, cada imagem passaria pelo Python
        try:
            jan.native.Invoke(Func[Type](fn))
        except Exception as e:
            print(f"[visor] ajuste ignorado: {e}")

    def carregou():
        if not pronto.is_set():
            pronto.set(); ajustar(); print("[visor] janela pronta", flush=True)
    jan.events.loaded += carregou

    # na primeira volta de minimizada, o WebView2 pode não desenhar nada até alguém mudar o tamanho da janela
    minimizada = threading.Event(); jan.events.minimized += minimizada.set

    def redesenhar():
        from System.Windows.Forms import DockStyle
        w = jan.native.webview; w.Dock = getattr(DockStyle, "None"); w.Height -= 1; w.Dock = DockStyle.Fill

    def voltou():
        if minimizada.is_set():
            from System import Func, Type
            minimizada.clear(); jan.native.BeginInvoke(Func[Type](redesenhar))
    jan.events.restored += voltou; jan.events.maximized += voltou

    def frente():
        for _ in sys.stdin:
            pronto.wait(ESPERA)
            h = jan.native.Handle.ToInt64(); u = ctypes.windll.user32
            if u.IsIconic(ctypes.c_void_p(h)):
                u.ShowWindow(ctypes.c_void_p(h), 9)                      # SW_RESTORE
            u.SetForegroundWindow(ctypes.c_void_p(h))

    def vigiar():
        if not pronto.wait(ESPERA):
            falhou.append(1); print("[visor] o WebView2 não carregou a página"); jan.destroy()
    threading.Thread(target=vigiar, daemon=True).start(); threading.Thread(target=frente, daemon=True).start()
    webview.start(gui="edgechromium", private_mode=False, storage_path=str(config.pasta_config() / "janela"),
                  icon=str(Path(__file__).parent / "web" / "icone.ico"))
    if falhou:
        sys.stdout.flush(); os._exit(SEM_VISOR)
    os._exit(0)                                                          # não espera a thread parada na entrada


if __name__ == "__main__":
    main()
