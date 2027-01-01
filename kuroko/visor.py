"""A janela do Kuroko no Windows: python -m kuroko.visor ENDEREÇO (quem abre é janela.py).

Usa o WebView2, o motor do Edge que já vem no Windows, dentro de uma janela nossa: o ícone fica nítido, a barra de
tarefas mostra o Kuroko (e não o Edge) e o navegador não põe a janela para dormir. Pela entrada chegam "frente" (traz a
janela para a frente) e "claro"/"escuro" (a barra de título acompanha o tema). Sai com SEM_VISOR se não der para usar o WebView2; aí janela.py abre no navegador.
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


def _claro():
    t = config.ler_cfg().get("tema")
    return t == "claro" if t in ("claro", "escuro") else _tema_claro()


def pintar_barra(h, claro):
    """Barra de título na cor do topo do programa. O Windows 10 só sabe claro ou escuro; o 11 aceita a cor exata."""
    d = ctypes.windll.dwmapi; h = ctypes.c_void_p(h)
    for atr, v in ((20, int(not claro)), (35, 0xFFFFFF if claro else 0x211D1C), (36, 0x1E1B1A if claro else 0xE4EAEC)):     # BBGGRR
        d.DwmSetWindowAttribute(h, atr, ctypes.byref(ctypes.c_int(v)), 4)
    ctypes.windll.user32.SetWindowPos(h, None, 0, 0, 0, 0, 0x0037)               # redesenha a moldura sem mover nem focar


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
                                maximized=tela.width < 1500 or tela.height < 960, background_color="#F3F2EE" if _claro() else "#141517")

    def pasta(atual=""):
        """Chamado pela página (window.pywebview.api.pasta): a janela do Windows para escolher uma pasta, inclusive da rede."""
        r = jan.create_file_dialog(getattr(getattr(webview, "FileDialog", None), "FOLDER", None) or webview.FOLDER_DIALOG, directory=atual if os.path.isdir(atual or "") else "")
        return (r if isinstance(r, str) else r[0]) if r else ""
    jan.expose(pasta)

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

    def antes_de_abrir():
        pintar_barra(jan.native.Handle.ToInt64(), _claro())
    jan.events.before_show += antes_de_abrir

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
        for linha in sys.stdin:
            pronto.wait(ESPERA)
            h = jan.native.Handle.ToInt64(); u = ctypes.windll.user32
            if linha.strip() in ("claro", "escuro"):
                pintar_barra(h, linha.strip() == "claro"); continue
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
