"""Processo de tradução que fica ligado: python -m kuroko.operario (quem abre é a interface).

Carregar bibliotecas e modelos leva mais tempo que redesenhar uma página. Aqui eles são carregados uma vez
e servem às tarefas seguintes. Cada linha da entrada é um pedido {"id", "args"} com os mesmos argumentos
de `kuroko.batch`; a saída é o registro normal e, no fim, uma linha MARCA + id + código.

A interface abre dois destes: um traduz os capítulos e o outro atende o editor (pedidos {"id", "fn", "kw"}, ver
estudio.py), para a página aberta responder na hora mesmo com uma tradução longa rodando.
"""
import json, os, queue, sys, threading, traceback

from .limites import LimiteIA

MARCA = "\x1ekuroko-fim"
ESPERA = 3.0        # s parado antes de fazer o que foi adiado (PDF de prova)


def _entrada():
    """Guarda a entrada só para os pedidos: os programas chamados pela tradução (claude, codex) não a herdam."""
    fd = os.dup(0); nulo = os.open(os.devnull, os.O_RDONLY); os.dup2(nulo, 0); os.close(nulo)
    return os.fdopen(fd, encoding="utf-8")


def _executar(fn):
    try:
        fn(); return 0
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, flush=True); return 1
        return e.code or 0
    except (ValueError, LimiteIA) as e:        # recusa explicada (o editor mostra esta linha)
        traceback.print_exc(file=sys.stdout); print(e, flush=True); return 1
    except Exception:
        traceback.print_exc(file=sys.stdout); return 1


def main():
    entrada = _entrada()
    from . import config
    config.terminal_utf8()
    fila = queue.Queue(); ocupado = threading.Event()

    def ler():
        for linha in entrada:
            ocupado.set(); fila.put(linha)
        if ocupado.is_set():        # a interface fechou no meio da tarefa: para já (ela volta como interrompida)
            os._exit(1)
        fila.put(None)
    threading.Thread(target=ler, daemon=True).start()
    adiados = {}                               # arquivo -> função (várias edições seguidas geram um PDF só)
    while True:
        try:
            linha = fila.get(timeout=ESPERA if adiados else None)
        except queue.Empty:
            _executar(adiados.pop(next(iter(adiados)))); continue
        if linha is None:
            break
        ped = json.loads(linha); base = dict(os.environ); saida = {}

        def tarefa():
            if "fn" in ped:
                from . import estudio
                saida["r"] = estudio.FUNCOES[ped["fn"]](**ped["kw"])
            else:
                from . import batch
                batch.main(ped["args"], adiar=adiados)
        try:
            cod = _executar(tarefa)
        finally:                               # idioma, leitura etc. são por obra: não vazam para a próxima
            os.environ.clear(); os.environ.update(base)
        ocupado.clear()
        print(f"\n{MARCA} {ped['id']} {cod} {json.dumps(saida.get('r'))}", flush=True)
    for fn in adiados.values():
        _executar(fn)


if __name__ == "__main__":
    main()
