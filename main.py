"""Ponto de entrada do SilkDraw.

Rode com:  python main.py
"""

import getpass
import json
import os
import re
import sys
import tempfile
import time
import traceback
from pathlib import Path

from PySide6.QtCore import (
    QEvent,
    QLibraryInfo,
    QLockFile,
    QLocale,
    QObject,
    Qt,
    QTranslator,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QMessageBox,
    QProgressBar,
    QSplashScreen,
)

from app import __version__

# Tempo minimo da tela de carregamento (loading) para o usuario ver o
# progresso com calma, mesmo quando o programa termina de carregar rapido.
SPLASH_MINIMUM_MS = 2400


def _configure_image_limits() -> None:
    """Permite carregar imagens grandes com limites proporcionais a RAM."""
    from app.memory import configure_memory_limits

    configure_memory_limits()


def _logo_path() -> Path | None:
    candidates = [Path(__file__).resolve().parent / "packaging" / "silkdraw.png"]
    bundle_root = getattr(sys, "_MEIPASS", None)
    if bundle_root:
        candidates.insert(0, Path(bundle_root) / "packaging" / "silkdraw.png")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def make_splash_pixmap() -> QPixmap:
    """Imagem da tela de carregamento (loading)."""
    width, height = 700, 420
    pixmap = QPixmap(width, height)
    pixmap.fill(QColor("#eef2f6"))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

    # Fundo com gradiente suave profissional.
    gradient = QLinearGradient(0, 0, 0, height)
    gradient.setColorAt(0.0, QColor("#f8fafc"))
    gradient.setColorAt(0.55, QColor("#eef2f6"))
    gradient.setColorAt(1.0, QColor("#e4e9f0"))
    painter.fillRect(0, 0, width, height, QBrush(gradient))

    # Faixa superior discreta em tom de acento.
    top_band = QLinearGradient(0, 0, width, 0)
    top_band.setColorAt(0.0, QColor("#4a86d8"))
    top_band.setColorAt(0.5, QColor("#6aa0e3"))
    top_band.setColorAt(1.0, QColor("#4a86d8"))
    painter.fillRect(0, 0, width, 5, QBrush(top_band))

    # Moldura externa sutil.
    painter.setPen(QPen(QColor("#c7d2df"), 1))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRect(0, 0, width - 1, height - 1)

    # Painel central claro (cartão) para dar acabamento.
    card_rect = (48, 28, width - 96, height - 96)
    painter.setPen(QPen(QColor("#d7dfe9"), 1))
    painter.setBrush(QColor("#fbfcfd"))
    painter.drawRoundedRect(*card_rect, 10, 10)

    logo_path = _logo_path()
    logo_bottom = 56
    if logo_path is not None:
        logo = QPixmap(str(logo_path))
        if not logo.isNull():
            logo = logo.scaled(
                148,
                148,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            logo_x = (width - logo.width()) // 2
            logo_y = 56
            painter.drawPixmap(logo_x, logo_y, logo)
            logo_bottom = logo_y + logo.height()

    title_font = QFont()
    title_font.setPointSize(34)
    title_font.setBold(True)
    painter.setPen(QColor("#1f2d3d"))
    painter.setFont(title_font)
    painter.drawText(
        0, logo_bottom + 10, width, 52, Qt.AlignmentFlag.AlignCenter, "SilkDraw"
    )

    subtitle_font = QFont()
    subtitle_font.setPointSize(13)
    painter.setFont(subtitle_font)
    painter.setPen(QColor("#5f6f82"))
    painter.drawText(
        0,
        logo_bottom + 60,
        width,
        28,
        Qt.AlignmentFlag.AlignCenter,
        "Editor Vetorial Profissional",
    )

    # Linha de destaque discreta sob o subtítulo.
    line_y = logo_bottom + 98
    painter.setPen(QPen(QColor("#d4dce7"), 1))
    painter.drawLine(width // 2 - 120, line_y, width // 2 + 120, line_y)
    painter.setPen(QPen(QColor("#4a86d8"), 2))
    painter.drawLine(width // 2 - 28, line_y, width // 2 + 28, line_y)

    info_font = QFont()
    info_font.setPointSize(10)
    painter.setFont(info_font)
    painter.setPen(QColor("#6b7c90"))
    painter.drawText(
        0,
        line_y + 14,
        width,
        22,
        Qt.AlignmentFlag.AlignCenter,
        f"Versão {__version__}",
    )

    footer_font = QFont()
    footer_font.setPointSize(8.5)
    painter.setFont(footer_font)
    painter.setPen(QColor("#8a96a6"))
    painter.drawText(
        0,
        height - 72,
        width,
        20,
        Qt.AlignmentFlag.AlignCenter,
        "Desenvolvido no OpenCode por Edivan Dutra — Todos os direitos reservados 2026",
    )
    painter.end()
    return pixmap


def create_splash():
    """Cria a tela de carregamento com a barra de progresso (0 a 100)."""
    pixmap = make_splash_pixmap()
    splash = QSplashScreen(pixmap)

    progress = QProgressBar(splash)
    progress.setRange(0, 100)
    progress.setValue(0)
    progress.setTextVisible(False)
    progress.setGeometry(90, pixmap.height() - 52, pixmap.width() - 180, 10)
    progress.setStyleSheet(
        "QProgressBar {"
        " background-color: #dbe3ec;"
        " border: 1px solid #c7d2df;"
        " border-radius: 5px;"
        " }"
        "QProgressBar::chunk {"
        " background-color: #4a86d8;"
        " border-radius: 4px;"
        " }"
    )
    return splash, progress


def _instance_name() -> str:
    user = getpass.getuser() or "usuario"
    return "silkdraw-" + re.sub(r"[^A-Za-z0-9_.-]+", "_", user)


def _lock_path() -> str:
    return str(Path(tempfile.gettempdir()) / f"{_instance_name()}.lock")


def _document_from_argv(argv) -> str | None:
    """Primeiro arquivo passado na linha de comando (abrir direto)."""
    for argument in list(argv)[1:]:
        if not argument or argument.startswith("-"):
            continue
        return argument
    return None


def _notify_existing_instance(name: str, document_path: str | None = None) -> bool:
    """Avisa a janela já aberta: traz para frente e, se veio um arquivo,
    manda abri-lo direto na página de desenho."""
    socket = QLocalSocket()
    socket.connectToServer(name)
    if not socket.waitForConnected(1500):
        return False
    payload = (
        {"open": str(document_path)}
        if document_path
        else {"activate": True}
    )
    socket.write((json.dumps(payload) + "\n").encode("utf-8"))
    socket.waitForBytesWritten(1200)
    socket.flush()
    socket.disconnectFromServer()
    return True


def _startup_error_log() -> Path:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if base:
            path = Path(base) / "SilkDraw" / "startup-error.log"
        else:
            path = Path.home() / "AppData" / "Local" / "SilkDraw" / "startup-error.log"
    else:
        path = Path.home() / ".local" / "state" / "SilkDraw" / "startup-error.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _report_startup_error(exc: BaseException) -> Path:
    """Registra o erro e avisa o usuário em vez de fechar em silêncio."""
    text = "".join(
        traceback.format_exception(type(exc), exc, exc.__traceback__)
    )
    log_path = _startup_error_log()
    try:
        with log_path.open("a", encoding="utf-8") as stream:
            stream.write(text + "\n")
    except OSError:
        pass
    print(text, file=sys.stderr, flush=True)
    message = (
        "O programa encontrou um erro ao abrir e não será encerrado "
        "silenciosamente.\n\n"
        f"Detalhes gravados em:\n{log_path}"
    )
    if QApplication.instance() is not None:
        QMessageBox.critical(None, "Erro ao iniciar o SilkDraw", message)
    elif os.name == "nt":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(
                None,
                message,
                "Erro ao iniciar o SilkDraw",
                0x10,
            )
        except Exception:
            pass
    return log_path


def _excepthook(exc_type, exc, tb) -> None:
    try:
        _report_startup_error(exc)
    except Exception:
        sys.__excepthook__(exc_type, exc, tb)


def _install_portuguese_translations(app) -> list:
    """Dialogos padrao do Qt (arquivos, impressao, cores, botoes) em pt-BR."""
    translators = []
    locale = QLocale(QLocale.Language.Portuguese, QLocale.Country.Brazil)
    try:
        QLocale.setDefault(locale)
    except Exception:
        pass
    candidates = []
    try:
        candidates.append(QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath))
    except Exception:
        pass
    # PySide6 wheels / PyInstaller bundle locations.
    try:
        import PySide6
        pyside_dir = Path(PySide6.__file__).resolve().parent
        candidates.append(str(pyside_dir / "translations"))
        candidates.append(str(pyside_dir / "Qt" / "translations"))
    except Exception:
        pass
    bundle_root = getattr(sys, "_MEIPASS", None)
    if bundle_root:
        base = Path(bundle_root)
        candidates.extend([
            str(base / "PySide6" / "translations"),
            str(base / "translations"),
            str(base / "Qt" / "translations"),
        ])
    seen = set()
    paths = []
    for c in candidates:
        if c and c not in seen:
            seen.add(c)
            paths.append(c)
    for prefix in ("qtbase", "qt", "qtdeclarative", "qtmultimedia"):
        loaded = False
        for path in paths:
            translator = QTranslator(app)
            if translator.load(locale, prefix, "_", path):
                app.installTranslator(translator)
                translators.append(translator)
                loaded = True
                break
        if loaded:
            continue
    # Mantem os tradutores vivos enquanto o aplicativo existir.
    app._silkdraw_translators = translators
    return translators


def _make_thumbnail_cli(argv) -> int:
    """Modo CLI chamado pelo thumbnailer do Linux (--make-thumbnail).

    Uso: silkdraw --make-thumbnail <arquivo.sdr> <saida.png> [tamanho]
    Roda sem janela (plataforma offscreen) e gera a miniatura da pagina.
    """
    import os

    # "minimal" evita a inicializacao do D-Bus do plugin offscreen: o
    # Nemo/Cinnamon roda o thumbnailer em um sandbox bwrap sem /etc/machine-id
    # e sem /run/dbus, onde o QApplication offscreen abortaria.
    os.environ["QT_QPA_PLATFORM"] = "minimal"
    args = list(argv[1:])
    size = 256
    if "--size" in args:
        index = args.index("--size")
        if index + 1 < len(args):
            try:
                size = max(16, min(1024, int(args[index + 1])))
            except ValueError:
                pass
        del args[index : index + 2]
    positional = [
        argument
        for argument in args
        if argument != "--make-thumbnail" and not argument.startswith("--")
    ]
    if len(positional) < 2:
        return 2
    source = positional[0]
    output = positional[1]
    if len(positional) >= 3:
        try:
            size = max(16, min(1024, int(positional[2])))
        except ValueError:
            pass
    if source.startswith("file://"):
        from urllib.parse import unquote, urlparse

        source = unquote(urlparse(source).path)
        if (
            os.name == "nt"
            and len(source) > 2
            and source[0] == "/"
            and source[2] == ":"
        ):
            source = source[1:].replace("/", "\\")
    if not os.path.isfile(source):
        return 1
    app = QApplication([argv[0]])
    _configure_image_limits()
    try:
        from app.thumbnails import (
            remove_failed_thumbnail,
            render_thumbnail_from_file,
        )

        image = render_thumbnail_from_file(source, max_side=size)
        if image is None or image.isNull():
            return 1
        saved = image.save(output, "PNG")
        if saved:
            remove_failed_thumbnail(source)
        return 0 if saved else 1
    except Exception:
        return 1
    finally:
        del app


def _should_continue_startup(lock, instance_name: str, document_path) -> bool:
    """Evita sair em silencio quando o bloqueio de instancia unica falha.

    Se ja existe uma janela aberta e ela responde, apenas ativa essa janela.
    Se o bloqueio estiver travado por uma instancia antiga/elevada sem
    servidor, forca a limpeza e continua abrindo o SilkDraw normalmente.
    """
    try:
        if lock.tryLock(150):
            return True
    except Exception:
        return True
    try:
        if _notify_existing_instance(instance_name, document_path):
            return False
    except Exception:
        pass
    try:
        lock.removeStaleLockFile()
    except Exception:
        pass
    try:
        Path(_lock_path()).unlink(missing_ok=True)
    except OSError:
        pass
    try:
        lock.tryLock(500)
    except Exception:
        pass
    # Mesmo que o arquivo de bloqueio continue preso (por exemplo, por um
    # processo elevado no Windows), nunca impede a janela de abrir.
    return True


class _ScreenFitFilter(QObject):
    """Mantem dialogos e janelas dentro da area visivel da tela atual."""

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.Show and isinstance(watched, QDialog):
            try:
                screen = watched.screen()
                if screen is None:
                    from PySide6.QtGui import QGuiApplication

                    screen = QGuiApplication.primaryScreen()
                if screen is not None:
                    avail = screen.availableGeometry()
                    width = min(max(220, watched.width()), max(220, avail.width() - 24))
                    height = min(max(160, watched.height()), max(160, avail.height() - 60))
                    min_size = watched.minimumSize()
                    if min_size.width() > avail.width() - 24 or min_size.height() > avail.height() - 60:
                        watched.setMinimumSize(
                            min(min_size.width(), max(220, avail.width() - 24)),
                            min(min_size.height(), max(160, avail.height() - 60)),
                        )
                    if watched.width() > width or watched.height() > height:
                        watched.resize(width, height)
                    frame = watched.frameGeometry()
                    x = max(avail.left(), min(frame.x(), avail.right() + 1 - frame.width()))
                    y = max(avail.top(), min(frame.y(), avail.bottom() + 1 - frame.height()))
                    if x != frame.x() or y != frame.y():
                        watched.move(x, y)
            except Exception:
                pass
        return False


def main() -> int:
    if "--make-thumbnail" in sys.argv:
        return _make_thumbnail_cli(sys.argv)
    document_path = _document_from_argv(sys.argv)
    from app.main_window import MainWindow

    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except Exception:
        pass
    app = QApplication(sys.argv)
    try:
        app._screen_fit_filter = _ScreenFitFilter(app)
        app.installEventFilter(app._screen_fit_filter)
    except Exception:
        pass
    sys.excepthook = _excepthook
    try:
        from app.thumbnails import cleanup_failed_sdr_thumbnails

        cleanup_failed_sdr_thumbnails()
    except Exception:
        pass
    _install_portuguese_translations(app)
    # Nome em minusculo: casa com silkdraw.desktop (icone na barra de titulo).
    app.setApplicationName("silkdraw")
    # No Wayland/X11 modernos o icone da janela e associado ao .desktop;
    # sem isso o gerenciador de janelas nao mostra a logo no canto esquerdo
    # da barra de titulo.
    app.setDesktopFileName("silkdraw")
    app.setOrganizationName("SilkDraw")
    app.setApplicationVersion(__version__)
    app.setWindowIcon(MainWindow._application_icon())
    app.setStyle("Fusion")

    # Uma única janela: clicar no ícone com o programa aberto apenas traz
    # a janela existente para a frente (sem splash duplicado piscando).
    instance_name = _instance_name()
    lock = QLockFile(_lock_path())
    if not _should_continue_startup(lock, instance_name, document_path):
        return 0
    app._silkdraw_instance_lock = lock
    holder: dict[str, object] = {}
    QLocalServer.removeServer(instance_name)
    server = QLocalServer(app)
    app._silkdraw_instance_server = server

    def _activate_existing() -> None:
        pending = server.nextPendingConnection()
        payload = {}
        if pending is not None:
            if pending.bytesAvailable() == 0:
                pending.waitForReadyRead(400)
            raw = bytes(pending.readAll()).decode("utf-8", "replace")
            for line in raw.splitlines():
                try:
                    parsed = json.loads(line)
                except Exception:
                    continue
                if isinstance(parsed, dict):
                    payload = parsed
                    break
            pending.disconnectFromServer()
            pending.deleteLater()
        window = holder.get("window")
        if window is not None:
            open_path = payload.get("open")
            if open_path:
                # Arquivo aberto pelo gerenciador de arquivos com o
                # SilkDraw ja aberto: carrega direto na pagina de desenho.
                window.open_document_file(str(open_path), confirm=True)
            window.showMaximized()
            window.raise_()
            window.activateWindow()

    server.newConnection.connect(_activate_existing)
    server.listen(instance_name)

    splash = None
    try:
        splash, progress = create_splash()
        splash.show()
        progress.setValue(20)
        app.processEvents()
        splash_started = time.monotonic()

        window = MainWindow()
        holder["window"] = window
        progress.setValue(70)
        app.processEvents()

        # Mantem a tela de loading visivel por um tempo minimo, com a
        # barra avancando suavemente ate 100%.
        minimum_seconds = max(0.5, SPLASH_MINIMUM_MS / 1000.0)
        while True:
            elapsed = time.monotonic() - splash_started
            if elapsed >= minimum_seconds:
                break
            fraction = max(0.0, min(1.0, elapsed / minimum_seconds))
            progress.setValue(int(70 + 30 * fraction))
            app.processEvents()
            time.sleep(0.02)
        progress.setValue(100)
        app.processEvents()

        window.showMaximized()
        app.processEvents()
        splash.finish(window)
        splash = None
        window.show_welcome()
        if document_path:
            # Arquivo aberto pela pasta/linha de comando: vai direto para
            # a pagina de desenho (como no CorelDRAW).
            if Path(document_path).is_file():
                window.open_document_file(document_path, confirm=False)
        # O finish() do splash pode mostrar a janela em tamanho normal;
        # maximiza de novo ao final para iniciar sempre maximizado.
        window.showMaximized()
        window.raise_()
        window.activateWindow()
        app.processEvents()
        return app.exec()
    except Exception as exc:  # nunca fechar sem explicar o motivo
        if splash is not None:
            splash.close()
        _report_startup_error(exc)
        return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except BaseException as exc:
        try:
            _report_startup_error(exc)
        except Exception:
            pass
        raise SystemExit(1)
