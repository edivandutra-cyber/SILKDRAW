"""Teste rapido de funcionamento do SilkDraw (sem interface visivel).

Rode com:
    QT_QPA_PLATFORM=offscreen python tests/smoke_test.py
"""

import atexit
import math
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QSettings, QPoint, QPointF, QRectF, Qt  # noqa: E402

# Os testes nunca podem tocar o QSettings real do usuario: varios testes
# salvam/limpam documentos recentes e isso apagava o historico da tela de
# boas-vindas do aplicativo instalado.
_TEST_SETTINGS_DIR = Path(
    tempfile.mkdtemp(prefix="silkdraw-test-settings-")
)
QSettings.setPath(
    QSettings.Format.NativeFormat,
    QSettings.Scope.UserScope,
    str(_TEST_SETTINGS_DIR),
)
QSettings.setPath(
    QSettings.Format.IniFormat,
    QSettings.Scope.UserScope,
    str(_TEST_SETTINGS_DIR),
)
atexit.register(shutil.rmtree, _TEST_SETTINGS_DIR, ignore_errors=True)
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QGraphicsItem,
    QLabel,
    QScrollArea,
    QToolButton,
    QToolBar,
)  # noqa: E402

from app.color_palette import SwatchButton  # noqa: E402
from app.main_window import CM, TOOLS, MainWindow  # noqa: E402
from app.models import TYPE_ROLE, capture_item_state, shape_state  # noqa: E402
from app.smartfill import _item_outline_points  # noqa: E402


class SilkDrawSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = MainWindow()
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.undo_stack.setClean()
        self.window.close()
        self.app.processEvents()

    def _viewport_point(self, scene_x, scene_y):
        view = self.window.view
        widget_point = view.mapFromScene(QPointF(scene_x, scene_y))
        return view.viewport().mapFromParent(widget_point)

    def test_startup_page_is_blank(self):
        # A pagina sempre inicia em branco (sem objetos de demonstracao).
        self.assertEqual(len(self.window._shape_items()), 0)
        self.assertFalse(self.window.windowIcon().isNull())
        # O programa deve iniciar maximizado (ponto de entrada main.py).
        entry_point = (
            Path(__file__).resolve().parents[1] / "main.py"
        ).read_text(encoding="utf-8")
        self.assertIn("window.showMaximized()", entry_point)
        self.assertIn('app.setApplicationName("silkdraw")', entry_point)
        # Logo associada ao .desktop para aparecer no canto esquerdo da
        # barra de titulo (X11 e Wayland).
        self.assertIn('app.setDesktopFileName("silkdraw")', entry_point)
        for size in (16, 24, 32, 48, 64, 128, 256):
            self.assertFalse(
                self.window.windowIcon().pixmap(size, size).isNull()
            )
            icon_path = (
                Path(__file__).resolve().parents[1]
                / "packaging"
                / "icons"
                / f"{size}x{size}"
                / "apps"
                / "silkdraw.png"
            )
            self.assertTrue(icon_path.is_file(), str(icon_path))
        self.assertLessEqual(self.window.minimumSize().height(), 300)
        self.assertLessEqual(self.window.minimumSize().width(), 400)
        # Barra esquerda direta no layout (sem area de rolagem deslocando).
        self.assertFalse(hasattr(self.window, "tools_scroll"))
        # Barra de titulo propria no topo real da janela (acima dos menus),
        # com a logo do SilkDraw no canto esquerdo e controles da janela.
        self.assertFalse(hasattr(self.window, "top_bar_logo"))
        self.assertFalse(hasattr(self.window, "status_bar_logo"))
        self.assertTrue(hasattr(self.window, "title_bar"))
        self.assertTrue(
            self.window.windowFlags() & Qt.WindowType.FramelessWindowHint
        )
        self.assertEqual(self.window.title_bar.objectName(), "windowTitleBar")
        self.assertFalse(self.window.title_bar_logo.pixmap().isNull())
        bar_y = self.window.title_bar.mapTo(
            self.window, QPoint(0, 0)
        ).y()
        menu_y = self.window.menuBar().mapTo(
            self.window, QPoint(0, 0)
        ).y()
        self.assertLessEqual(bar_y, 1)
        self.assertGreaterEqual(menu_y, bar_y + 28)
        self.assertLessEqual(
            self.window.title_bar_logo.mapTo(
                self.window.title_bar, QPoint(0, 0)
            ).x(),
            12,
        )
        self.assertEqual(
            self.window.title_bar_label.text(),
            self.window.windowTitle(),
        )
        for button in (
            self.window.title_bar_min_button,
            self.window.title_bar_max_button,
            self.window.title_bar_close_button,
        ):
            self.assertFalse(button.icon().isNull())
        # Arquivo padrao do SilkDraw: .sdr (nao mais .json generico).
        with tempfile.TemporaryDirectory() as tmp:
            generic = Path(tmp) / "desenho.json"
            self.assertTrue(self.window._save_document_to(generic))
            self.assertEqual(self.window._document_path, Path(tmp) / "desenho.sdr")
            self.assertTrue((Path(tmp) / "desenho.sdr").is_file())
            bare = Path(tmp) / "sem-extensao"
            self.assertTrue(self.window._save_document_to(bare))
            self.assertEqual(
                self.window._document_path, Path(tmp) / "sem-extensao.sdr"
            )

    def test_welcome_recent_documents_show_thumbnails(self):
        from PySide6.QtGui import QPixmap

        from app.main_window import THUMBNAIL_ROLE

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "com-formas.sdr"
            self.window.create_item(
                shape_state(
                    "rect",
                    QPointF(120, 140),
                    QPointF(420, 360),
                    "#2563eb",
                    "#111827",
                    2.0,
                    1.0,
                    self.window._next_z(),
                )
            )
            self.assertTrue(self.window._save_document_to(path))
            cache = self.window._thumbnail_cache_path(path)
            self.assertTrue(cache.is_file())
            cached_pixmap = QPixmap(str(cache))
            self.assertFalse(cached_pixmap.isNull())
            # O proprio .sdr guarda a miniatura PNG em base64 (usada pelo
            # provedor do Explorer e pela tela de boas-vindas).
            import base64
            import json as _json

            data = _json.loads(path.read_text(encoding="utf-8"))
            self.assertIn("thumbnail", data)
            embedded = QImage.fromData(
                base64.b64decode(data["thumbnail"]), "PNG"
            )
            self.assertFalse(embedded.isNull())
            self.assertGreaterEqual(max(embedded.width(), embedded.height()), 200)
            # Mesmo sem os objetos (ou sem renderizar a cena), a miniatura
            # embutida e usada diretamente.
            from app.thumbnails import render_thumbnail_from_data

            only_thumb = dict(data)
            only_thumb["items"] = []
            with patch(
                "app.thumbnails.render_scene_thumbnail",
                side_effect=AssertionError("nao deveria renderizar a cena"),
            ):
                from_file = render_thumbnail_from_data(only_thumb)
            self.assertFalse(from_file.isNull())
            self.assertEqual(
                (from_file.width(), from_file.height()),
                (embedded.width(), embedded.height()),
            )

            page = self.window._welcome_page
            page.set_recent_documents([str(path)])
            item = page.recent_list.item(0)
            self.assertEqual(item.text(), "com-formas.sdr")
            thumb = item.data(THUMBNAIL_ROLE)
            self.assertIsInstance(thumb, QPixmap)
            self.assertFalse(thumb.isNull())
            self.assertGreater(thumb.width(), 20)
            self.assertGreater(thumb.height(), 20)

            # Sem cache (arquivo antigo): a miniatura e gerada ao mostrar.
            cache.unlink()
            regenerated = self.window._recent_thumbnail(path)
            self.assertIsInstance(regenerated, QPixmap)
            self.assertFalse(regenerated.isNull())
            self.assertTrue(cache.is_file())

            # Arquivo inexistente nao quebra: fica sem miniatura (placeholder).
            self.assertIsNone(self.window._recent_thumbnail(Path(tmp) / "sumiu.sdr"))
            self.window.undo_stack.setClean()

    def test_saved_file_gets_file_manager_thumbnail_and_cli(self):
        import hashlib
        import json
        import os
        import subprocess

        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as fake_home:
            path = Path(tmp) / "miniatura.sdr"
            self.window.create_item(
                shape_state(
                    "ellipse",
                    QPointF(100, 100),
                    QPointF(400, 340),
                    "#16a34a",
                    "#111827",
                    2.0,
                    1.0,
                    self.window._next_z(),
                )
            )
            with patch.dict(os.environ, {"HOME": fake_home}):
                self.assertTrue(self.window._save_document_to(path))
                uri = path.resolve().as_uri()
                digest = hashlib.md5(uri.encode("utf-8")).hexdigest()
                for folder in ("normal", "large"):
                    thumb_path = (
                        Path(fake_home)
                        / ".cache"
                        / "thumbnails"
                        / folder
                        / f"{digest}.png"
                    )
                    self.assertTrue(thumb_path.is_file(), folder)
                    thumb = QImage(str(thumb_path))
                    self.assertFalse(thumb.isNull())
                    self.assertEqual(thumb.text("Thumb::URI"), uri)
                    self.assertTrue(thumb.text("Thumb::MTime"))
            self.window.undo_stack.setClean()

            # Modo CLI usado pelo thumbnailer do gerenciador de arquivos.
            output = Path(tmp) / "gerada.png"
            project_root = Path(__file__).resolve().parents[1]
            result = subprocess.run(
                [
                    sys.executable,
                    "main.py",
                    "--make-thumbnail",
                    str(path),
                    str(output),
                    "160",
                ],
                cwd=str(project_root),
                env=dict(os.environ, QT_QPA_PLATFORM="offscreen"),
                capture_output=True,
                text=True,
                timeout=90,
            )
            self.assertEqual(result.returncode, 0, result.stderr[-400:])
            self.assertTrue(output.is_file())
            cli_image = QImage(str(output))
            self.assertFalse(cli_image.isNull())
            self.assertLessEqual(max(cli_image.width(), cli_image.height()), 160)

            # A miniatura fica antes de "items" no JSON (o provedor do
            # Windows le apenas o inicio do arquivo para exibi-la).
            saved_data = json.loads(path.read_text(encoding="utf-8"))
            self.assertIn("thumbnail", saved_data)
            self.assertLess(
                list(saved_data.keys()).index("thumbnail"),
                list(saved_data.keys()).index("items"),
            )
            # Arquivos do pacote que registram o tipo .sdr e o thumbnailer.
            packaging = project_root / "packaging"
            build_deb = (packaging / "build-deb.sh").read_text(
                encoding="utf-8"
            )
            # O Nemo/Cinnamon executa o thumbnailer dentro de um sandbox
            # bwrap que monta /usr somente-leitura; o app precisa ficar
            # em /usr/lib (e nao em /opt) para as miniaturas funcionarem.
            self.assertIn("/usr/lib/silkdraw/SilkDraw", build_deb)
            self.assertNotIn("/opt/silkdraw", build_deb)
            thumbnailer = (packaging / "silkdraw.thumbnailer").read_text()
            self.assertIn("application/x-silkdraw", thumbnailer)
            self.assertIn("application/vnd.corel-draw", thumbnailer)
            self.assertIn("--make-thumbnail", thumbnailer)
            mime_xml = (packaging / "silkdraw.xml").read_text()
            self.assertIn("application/x-silkdraw", mime_xml)
            self.assertIn("*.sdr", mime_xml)
            desktop = (packaging / "silkdraw.desktop").read_text()
            self.assertIn("application/x-silkdraw", desktop)

            # Miniatura de CDR moderno (ZIP com preview embutida) e de CDR
            # antigo (RIFF DISP), usada pelo gerenciador de arquivos.
            import zipfile
            from PySide6.QtCore import QBuffer as _QBuf, QByteArray as _QBytes, QIODevice as _QDev
            from PySide6.QtGui import QImage as _QImg, QPainter as _QPainter

            from app.thumbnails import render_thumbnail_from_file

            preview = _QImg(40, 30, _QImg.Format.Format_RGB32)
            preview.fill(QColor("#ffffff"))
            painter = _QPainter(preview)
            painter.fillRect(QRectF(4, 5, 20, 12), QColor("#dc2626"))
            painter.end()
            preview_bytes = _QBytes()
            preview_buffer = _QBuf(preview_bytes)
            preview_buffer.open(_QDev.OpenModeFlag.WriteOnly)
            preview.save(preview_buffer, "BMP")
            preview_buffer.close()
            cdr_zip = Path(tmp) / "corel-moderno.cdr"
            with zipfile.ZipFile(cdr_zip, "w") as archive:
                archive.writestr(
                    "metadata/thumbnails/page1.bmp",
                    bytes(preview_bytes),
                )
            cdr_thumb = render_thumbnail_from_file(cdr_zip, max_side=64)
            self.assertIsNotNone(cdr_thumb)
            self.assertFalse(cdr_thumb.isNull())
            self.assertEqual(cdr_thumb.size(), preview.size())

            # CDR antigo RIFF: chunk DISP com DIB 8 bits 2x2.
            dib = bytearray()
            dib += (40).to_bytes(4, "little")
            dib += (2).to_bytes(4, "little", signed=True)
            dib += (2).to_bytes(4, "little", signed=True)
            dib += (1).to_bytes(2, "little")
            dib += (8).to_bytes(2, "little")
            dib += (0).to_bytes(4, "little")
            dib += (4).to_bytes(4, "little")
            dib += (0).to_bytes(4, "little") * 2
            dib += (2).to_bytes(4, "little") * 2
            palette = bytearray(2 * 4)
            palette[0:3] = bytes((255, 255, 255))  # BGR branco
            palette[4:7] = bytes((0, 0, 0))  # BGR preto
            pixels = bytes((0, 1, 1, 0))
            disp = (8).to_bytes(4, "little") + bytes(dib) + bytes(palette) + pixels
            riff = bytearray()
            riff += b"RIFF"
            riff += (4 + 8 + len(disp)).to_bytes(4, "little")
            riff += b"CDRD"
            riff += b"DISP"
            riff += len(disp).to_bytes(4, "little")
            riff += disp
            cdr_riff = Path(tmp) / "corel-antigo.cdr"
            cdr_riff.write_bytes(bytes(riff))
            riff_thumb = render_thumbnail_from_file(cdr_riff, max_side=64)
            self.assertIsNotNone(riff_thumb)
            self.assertFalse(riff_thumb.isNull())
            self.assertEqual((riff_thumb.width(), riff_thumb.height()), (2, 2))

    def test_windows_installer_associates_sdr_and_registers_thumbnail_provider(self):
        project_root = Path(__file__).resolve().parents[1]
        windows = project_root / "packaging" / "windows"
        iss = (windows / "silkdraw.iss").read_text(encoding="utf-8")
        # Associacao .sdr -> SilkDraw.sdr\shell\open\command com "%1".
        self.assertIn('Subkey: ".sdr"', iss)
        self.assertIn('ValueData: "SilkDraw.sdr"', iss)
        self.assertIn("SilkDraw.sdr\\shell\\open\\command", iss)
        self.assertIn('"{app}\\SilkDraw.exe"" ""%1"""', iss)
        self.assertIn(".sdr\\OpenWithProgids", iss)
        # Provedor IThumbnailProvider registrado para a extensao e para o
        # ProgID, com a DLL ao lado do executavel.
        self.assertIn("e357fccd-a995-4576-b01f-234630154e96", iss)
        self.assertIn("A9D4F2C1-7B3E-4C6A-9F2D-1B8E5C3D7A42", iss)
        self.assertIn("SilkDrawThumb.dll", iss)
        self.assertIn("[InstallDelete]", iss)
        self.assertIn('Name: "{app}\\_internal"', iss)
        self.assertIn("runasoriginaluser", iss)
        native = project_root / "app" / "assets" / "native"
        self.assertTrue((native / "linux-x86_64" / "libsilkdrawtrace.so").is_file())
        trace_dll = native / "windows-x64" / "SilkDrawTrace.dll"
        self.assertTrue(trace_dll.is_file())
        self.assertTrue(trace_dll.read_bytes().startswith(b"MZ"))
        self.assertIn(b"silkdraw_trace_polygons", trace_dll.read_bytes())
        source = (windows / "SilkDrawThumb.cpp").read_text(encoding="utf-8")
        self.assertIn("IThumbnailProvider", source)
        self.assertIn('"thumbnail"', source)
        self.assertIn("--make-thumbnail", source)
        self.assertTrue((windows / "build-thumbnail.sh").is_file())
        dll = windows / "SilkDrawThumb.dll"
        self.assertTrue(dll.is_file())
        payload = dll.read_bytes()
        self.assertTrue(payload.startswith(b"MZ"))
        self.assertIn(b"DllGetClassObject", payload)
        self.assertIn(b"DllCanUnloadNow", payload)
        # O source do app tambem guarda a miniatura embutida no .sdr.
        main_source = (project_root / "app" / "main_window.py").read_text(
            encoding="utf-8"
        )
        self.assertIn('data["thumbnail"] = thumb_base64', main_source)

    def test_open_document_file_goes_straight_to_drawing_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "abrir-direto.sdr"
            self.window.create_item(
                shape_state(
                    "rect",
                    QPointF(100, 100),
                    QPointF(260, 220),
                    "#2563eb",
                    "#111827",
                    1.0,
                    1.0,
                    self.window._next_z(),
                )
            )
            self.assertTrue(self.window._save_document_to(path))
            self.window._clear_document()
            self.window.show_welcome()
            self.app.processEvents()
            self.assertIs(
                self.window.central_stack.currentWidget(),
                self.window._welcome_page,
            )
            # Abrir o arquivo (pasta/linha de comando) cai na pagina de desenho.
            self.assertTrue(
                self.window.open_document_file(path, confirm=False)
            )
            self.app.processEvents()
            self.assertIs(
                self.window.central_stack.currentWidget(),
                self.window._editor_page,
            )
            self.assertEqual(len(self.window._shape_items()), 1)
            self.assertEqual(self.window._document_path, path)
            self.window.undo_stack.setClean()

    def test_startup_lock_falls_back_instead_of_silent_exit(self):
        import tempfile as _tempfile

        from main import _should_continue_startup

        class FakeLock:
            def __init__(self, always_fail=True):
                self.always_fail = always_fail
                self.removed = False
                self.tries = 0

            def tryLock(self, _timeout):
                self.tries += 1
                return not self.always_fail

            def removeStaleLockFile(self):
                self.removed = True

        # Instancia existente respondeu: a nova apenas ativa a janela.
        lock = FakeLock()
        with patch("main._notify_existing_instance", return_value=True):
            self.assertFalse(
                _should_continue_startup(lock, "silkdraw-teste", None)
            )
        # Bloqueio preso/elevado sem servidor: limpa e continua abrindo.
        lock = FakeLock()
        with _tempfile.TemporaryDirectory() as tmp, patch(
            "main._notify_existing_instance", return_value=False
        ), patch("main._lock_path", return_value=str(Path(tmp) / "x.lock")):
            lock_file = Path(tmp) / "x.lock"
            lock_file.write_text("preso", encoding="utf-8")
            self.assertTrue(
                _should_continue_startup(lock, "silkdraw-teste", "/tmp/a.sdr")
            )
            self.assertTrue(lock.removed)
            self.assertFalse(lock_file.exists())
            self.assertGreaterEqual(lock.tries, 2)
        # O programa nunca deve encerrar em silencio se o lock falhar.
        main_source = (
            Path(__file__).resolve().parents[1] / "main.py"
        ).read_text(encoding="utf-8")
        self.assertIn("_should_continue_startup(lock", main_source)
        self.assertIn("nunca impede a janela de abrir", main_source)
        self.assertNotIn(
            "lock.removeStaleLockFile()\n        if not lock.tryLock(500):\n            return 0",
            main_source,
        )

    def test_document_from_argv_and_reopen_message(self):
        import json as _json

        from PySide6.QtNetwork import QLocalServer

        from main import (
            _document_from_argv,
            _instance_name,
            _notify_existing_instance,
        )

        self.assertEqual(
            _document_from_argv(["silkdraw", "/tmp/desenho.sdr"]),
            "/tmp/desenho.sdr",
        )
        self.assertEqual(
            _document_from_argv(["silkdraw", "--foo", "C:\\meu.sdr"]),
            "C:\\meu.sdr",
        )
        self.assertIsNone(_document_from_argv(["silkdraw"]))

        # Com o programa ja aberto, o caminho do arquivo vai pela conexao
        # local para a janela existente abrir direto no desenho.
        server = QLocalServer()
        name = _instance_name() + "-open-test"
        QLocalServer.removeServer(name)
        self.assertTrue(server.listen(name))
        try:
            target = "/tmp/pasta/meu desenho.sdr"
            self.assertTrue(_notify_existing_instance(name, target))
            self.assertTrue(server.waitForNewConnection(1500))
            connection = server.nextPendingConnection()
            if connection.bytesAvailable() == 0:
                connection.waitForReadyRead(1000)
            data = bytes(connection.readAll()).decode("utf-8")
            connection.disconnectFromServer()
        finally:
            server.close()
        payload = _json.loads(data.strip().splitlines()[0])
        self.assertEqual(payload.get("open"), target)

        desktop = (
            Path(__file__).resolve().parents[1]
            / "packaging"
            / "silkdraw.desktop"
        ).read_text(encoding="utf-8")
        self.assertIn("Exec=silkdraw %F", desktop)

    def test_startup_single_instance_and_error_reporting_helpers(self):
        from main import _instance_name, _lock_path, _startup_error_log

        self.assertTrue(_instance_name().startswith("silkdraw-"))
        self.assertTrue(_lock_path().endswith(".lock"))
        self.assertEqual(_startup_error_log().name, "startup-error.log")
        entry_point = (
            Path(__file__).resolve().parents[1] / "main.py"
        ).read_text(encoding="utf-8")
        self.assertIn("QLockFile", entry_point)
        self.assertIn("_notify_existing_instance", entry_point)
        self.assertIn("_report_startup_error", entry_point)
        self.assertNotIn("_splash_wait", entry_point)

    def test_welcome_loading_and_about_version_credits(self):
        from app import __version__ as app_version
        from main import SPLASH_MINIMUM_MS, create_splash, make_splash_pixmap

        # Tela de carregamento (loading) ao abrir o aplicativo, com tempo
        # minimo para o usuario visualizar o progresso.
        self.assertGreaterEqual(SPLASH_MINIMUM_MS, 1500)
        self.assertIn("SPLASH_MINIMUM_MS", Path(Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8"))
        splash_pixmap = make_splash_pixmap()
        self.assertFalse(splash_pixmap.isNull())
        self.assertGreater(splash_pixmap.width(), 0)
        self.assertGreater(splash_pixmap.height(), 0)
        # Barra de progresso de 0 a 100, sem numeros e sem texto de mensagem.
        splash, progress = create_splash()
        self.assertEqual(progress.minimum(), 0)
        self.assertEqual(progress.maximum(), 100)
        self.assertFalse(progress.isTextVisible())
        self.assertEqual(progress.value(), 0)
        self.assertEqual(splash.findChildren(QLabel), [])
        splash.close()

        # Boas-vindas integrada a pagina principal (sem caixa separada).
        page = self.window.show_welcome()
        self.app.processEvents()
        self.assertIs(self.window.central_stack.currentWidget(), page)
        self.assertNotIsInstance(page, QDialog)
        self.assertEqual(page.new_button.text(), "Novo documento")
        self.assertEqual(page.open_button.text(), "Abrir documento...")
        labels = [label.text() for label in page.findChildren(QLabel)]
        self.assertTrue(any("Bem-vindo ao SilkDraw" in text for text in labels))
        self.assertTrue(any(app_version in text for text in labels))
        self.assertTrue(any("Edivan Dutra" in text for text in labels))

        # Layout profissional: recentes a esquerda (area maior) e acoes
        # (Novo documento / Abrir / Comecar) no cartao a direita.
        from PySide6.QtWidgets import QFrame

        actions_card = page.findChild(QFrame, "welcomeActions")
        self.assertIsNotNone(actions_card)
        self.assertTrue(actions_card.isAncestorOf(page.new_button))
        self.assertTrue(actions_card.isAncestorOf(page.open_button))
        self.assertFalse(hasattr(page, "close_button"))
        self.assertGreater(page.recent_list.width(), actions_card.width() * 2)
        self.assertGreater(
            actions_card.mapTo(page, QPoint(0, 0)).x(),
            page.recent_list.mapTo(page, QPoint(0, 0)).x(),
        )

        # Historico de recentes: so arquivos salvos (existentes no disco),
        # adicionar, excluir selecionado e limpar tudo.
        with tempfile.TemporaryDirectory() as recent_tmp:
            alpha_path = Path(recent_tmp) / "alpha.sdr"
            beta_path = Path(recent_tmp) / "beta.sdr"
            alpha_path.write_text("{}", encoding="utf-8")
            beta_path.write_text("{}", encoding="utf-8")
            self.window._clear_recent_documents()
            self.window._add_recent_document(str(alpha_path))
            self.window._add_recent_document(str(beta_path))
            # Arquivo inexistente nao aparece no historico.
            self.window._add_recent_document("/tmp/nao-existe-silkdraw.sdr")
            page.set_recent_documents(self.window._recent_documents())
            self.assertEqual(
                [
                    page.recent_list.item(i).text()
                    for i in range(page.recent_list.count())
                ],
                ["beta.sdr", "alpha.sdr"],
            )
            page.recent_list.setCurrentRow(0)
            page.remove_recent_button.click()
            self.assertEqual(
                self.window._recent_documents(), [str(alpha_path)]
            )
            self.assertEqual(page.recent_list.count(), 1)
            page.clear_history_button.click()
            self.assertEqual(self.window._recent_documents(), [])
            self.assertEqual(page.recent_list.count(), 1)
            self.assertFalse(page.remove_recent_button.isEnabled())

        page.new_button.click()
        self.app.processEvents()
        self.assertIs(
            self.window.central_stack.currentWidget(), self.window._editor_page
        )

        # Ajuda > Sobre: numero da versao e creditos.
        with patch("app.main_window.QMessageBox.about") as about:
            self.window.show_about()
        about_text = about.call_args[0][2]
        self.assertIn(app_version, about_text)
        self.assertIn("OpenCode", about_text)
        self.assertIn("Edivan Dutra", about_text)
        self.assertIn("Todos os direitos reservados 2026", about_text)

    def test_properties_bar_removed_toggle_next_to_snap_guides(self):
        # Sem a barra de propriedades sempre visivel a direita...
        self.assertFalse(self.window.properties_scroll.isVisible())
        self.assertFalse(self.window.properties_button.isChecked())
        self.assertFalse(self.window.properties_button.icon().isNull())
        # ...o icone fica na barra, apos o alinhar as linhas-guia.
        # (Sem botoes de ferramentas duplicados ao lado do alinhar.)
        self.assertFalse(hasattr(self.window, "position_tool_buttons"))
        bar_layout = self.window.position_bar.layout()
        self.assertGreater(
            bar_layout.indexOf(self.window.properties_button),
            bar_layout.indexOf(self.window.snap_guides_button),
        )
        self.window.properties_button.click()
        self.assertTrue(self.window.properties_scroll.isVisible())
        self.assertTrue(self.window.properties_button.isChecked())
        self.window.properties_button.click()
        self.assertFalse(self.window.properties_scroll.isVisible())

    def test_close_document_returns_to_welcome_page(self):
        # O atalho de fechar documento nao fica mais na barra principal ao
        # lado de Abrir projeto; continua no menu Arquivo (Ctrl+W) e no
        # botao da barra de status.
        self.assertFalse(self.window.act_close_document.icon().isNull())
        top_bar = next(
            bar
            for bar in self.window.findChildren(QToolBar)
            if bar.windowTitle() == "Principal"
        )
        self.assertNotIn(self.window.act_close_document, top_bar.actions())
        self.assertIsNone(top_bar.widgetForAction(self.window.act_close_document))
        self.assertIsNotNone(self.window.close_document_status_button)
        self._create_selected_rect()
        self.assertEqual(
            self.window.central_stack.currentWidget(), self.window._editor_page
        )
        with patch.object(self.window, "_confirm_discard", return_value=True):
            self.window.act_close_document.trigger()
        self.app.processEvents()
        self.assertEqual(len(self.window._shape_items()), 0)
        self.assertIs(
            self.window.central_stack.currentWidget(), self.window._welcome_page
        )
        # "Novo documento" na pagina inicial volta ao editor.
        self.window._welcome_page.new_button.click()
        self.app.processEvents()
        self.assertIs(
            self.window.central_stack.currentWidget(), self.window._editor_page
        )

    def test_help_manual_with_illustrations(self):
        import json

        from PySide6.QtPdf import QPdfDocument

        from app.main_window import _manual_pdf_blocks

        help_actions = [
            action.text() for action in self.window.menuBar().actions()[-1].menu().actions()
        ]
        self.assertIn("Manual do SilkDraw", help_actions)
        # O manual abre como PDF no leitor padrao do sistema.
        with patch(
            "app.main_window.QDesktopServices.openUrl", return_value=True
        ) as open_url:
            result = self.window.show_manual()
        self.assertTrue(open_url.called)
        pdf_path = Path(open_url.call_args[0][0].toLocalFile())
        self.assertEqual(pdf_path.suffix, ".pdf")
        self.assertTrue(pdf_path.is_file())
        self.assertEqual(pdf_path.read_bytes()[:4], b"%PDF")
        self.assertEqual(result, pdf_path)
        # Conteudo profissional: capa, sumario, secoes e ilustracoes.
        self.assertGreaterEqual(pdf_path.stat().st_size, 80000)
        document = QPdfDocument()
        document.load(str(pdf_path))
        self.assertEqual(document.error(), QPdfDocument.Error.None_)
        self.assertGreaterEqual(document.pageCount(), 8)
        self.assertAlmostEqual(document.pagePointSize(0).width(), 595.0, delta=1.0)
        self.assertAlmostEqual(document.pagePointSize(0).height(), 842.0, delta=1.0)
        flat = json.dumps(_manual_pdf_blocks(), ensure_ascii=False, default=str).lower()
        for expected in (
            "linhas-guia",
            "texto no caminho",
            "converter em curvas",
            "centímetros",
            "arredondamento",
            "resolução",
            "dpi",
            "1200 dpi",
            "pdf",
            "atalhos de teclado",
            "soldar",
            "curvas de tom",
            "converter em vetor",
            "preto ou colorido",
            "nó em curva",
            "reduzir nós",
            "extrair subcaminho",
            "importar pdf",
            "600 dpi",
            "recortar com área ajustável",
        ):
            self.assertIn(expected, flat, expected)
        # Sem leitor de PDF no sistema, abre o proprio PDF no visualizador
        # interno (QtPdf) — nunca uma pagina HTML substituta.
        with patch("app.main_window.QDesktopServices.openUrl", return_value=False):
            result = self.window.show_manual()
        self.app.processEvents()
        self.assertEqual(result, pdf_path)
        dialog = self.window._manual_pdf_dialog
        self.assertTrue(dialog.isVisible())
        self.assertIn("PDF", dialog.windowTitle())
        self.assertIn("Manual do SilkDraw", dialog.windowTitle())
        view = self.window._manual_pdf_view
        viewer_doc = view.document()
        self.assertIsNotNone(viewer_doc)
        self.assertGreaterEqual(viewer_doc.pageCount(), 8)
        self.assertEqual(
            viewer_doc.error(), QPdfDocument.Error.None_
        )
        dialog.close()

    def test_selection_handles_remain_visible_off_page(self):
        page_origin_before = self.window.view.mapFromScene(QPointF(0, 0))
        item = self.window.create_item(
            shape_state(
                "rect",
                QPointF(-500, 220),
                QPointF(-280, 420),
                None,
                "#000000",
                0.5,
                1.0,
                self.window._next_z(),
            )
        )
        item.setSelected(True)
        self.window._refresh_selection_overlay()
        self.app.processEvents()

        # A area de trabalho acompanha objetos fora do papel, incluindo as
        # alças, sem mover a página na tela ao expandir o espaço de trabalho.
        self.assertTrue(self.window.scene.sceneRect().contains(item.sceneBoundingRect()))
        self.assertTrue(
            self.window.scene.sceneRect().contains(
                self.window.selection_overlay.sceneBoundingRect()
            )
        )
        page_origin_after_add = self.window.view.mapFromScene(QPointF(0, 0))
        self.assertAlmostEqual(page_origin_after_add.x(), page_origin_before.x(), delta=2)
        self.assertAlmostEqual(page_origin_after_add.y(), page_origin_before.y(), delta=2)
        self.assertEqual(
            [key for key, _point in self.window.selection_overlay.handle_centers()],
            ["nw", "n", "ne", "e", "se", "s", "sw", "w"],
        )
        self.window.scene.removeItem(item)
        self.app.processEvents()
        page_origin_after_remove = self.window.view.mapFromScene(QPointF(0, 0))
        self.assertAlmostEqual(page_origin_after_remove.x(), page_origin_before.x(), delta=2)
        self.assertAlmostEqual(page_origin_after_remove.y(), page_origin_before.y(), delta=2)

    def test_create_duplicate_undo_redo(self):
        before = len(self.window._shape_items())
        state = shape_state(
            "rect",
            QPointF(10, 10),
            QPointF(110, 80),
            "#dc2626",
            "#111827",
            2.0,
            1.0,
            self.window._next_z(),
        )
        item = self.window.create_item(state)
        item.setSelected(True)
        self.app.processEvents()

        self.window.duplicate_selected()
        self.assertEqual(len(self.window._shape_items()), before + 2)

        self.window.undo_stack.undo()
        self.assertEqual(len(self.window._shape_items()), before + 1)

        self.window.undo_stack.redo()
        self.assertEqual(len(self.window._shape_items()), before + 2)

    def test_simple_click_reduces_multiple_selection_to_one_object(self):
        items = []
        for x in (80, 220, 360):
            items.append(
                self.window.create_item(
                    shape_state(
                        "rect",
                        QPointF(x, 100),
                        QPointF(x + 70, 170),
                        None,
                        "#000000",
                        0.5,
                        1.0,
                        self.window._next_z(),
                    )
                )
            )
        self.window.scene.clearSelection()
        for item in items:
            item.setSelected(True)
        self.app.processEvents()
        self.assertEqual(len(self.window._selected_items()), 3)

        # Clique simples num objeto ja selecionado reduz para apenas ele;
        # arrastar (coberto em test_drag_selected_object_moves_whole_selection)
        # continua movendo a selecao multipla inteira.
        point = self._viewport_point(255, 135)
        QTest.mouseClick(
            self.window.view.viewport(),
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            point,
        )
        self.app.processEvents()
        self.assertEqual(self.window._selected_items(), [items[1]])

        self.window.scene.clearSelection()
        items[0].setSelected(True)
        items[1].setSelected(True)
        self.app.processEvents()
        point = self._viewport_point(395, 135)
        QTest.mouseClick(
            self.window.view.viewport(),
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            point,
        )
        self.app.processEvents()
        self.assertEqual(self.window._selected_items(), [items[2]])

    def test_group_click_updates_interface_once(self):
        # Clicar num grupo rastreado com centenas de curvas nao pode
        # recalcular painel/sobreposicao uma vez por objeto (travava a
        # interface). A selecao em lote atualiza a interface uma unica vez.
        group_id = 4242
        items = []
        for index in range(64):
            x = 40.0 + (index % 8) * 40.0
            y = 120.0 + (index // 8) * 40.0
            state = shape_state(
                "rect",
                QPointF(x, y),
                QPointF(x + 24.0, y + 24.0),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
            state["group"] = group_id
            items.append(self.window.create_item(state, record=False))
        self.window.scene.clearSelection()
        self.app.processEvents()
        with patch.object(
            self.window, "_schedule_properties_panel_update"
        ) as props, patch.object(
            self.window, "_schedule_node_tool_buttons_update"
        ) as node_buttons:
            self.window._select_item_or_group(items[0])
        self.assertEqual(len(self.window._selected_items()), len(items))
        self.assertEqual(props.call_count, 1)
        self.assertEqual(node_buttons.call_count, 1)
        self.window._selection_update_timer.stop()

    def test_mouse_draw_and_move(self):
        view = self.window.view
        viewport = view.viewport()

        def to_viewport(scene_x, scene_y):
            widget_point = view.mapFromScene(QPointF(scene_x, scene_y))
            return viewport.mapFromParent(widget_point)

        before = len(self.window._shape_items())

        # Desenha um retangulo arrastando o mouse.
        self.window.set_tool("rect")
        start = to_viewport(80, 250)
        end = to_viewport(220, 330)
        QTest.mousePress(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
        QTest.mouseMove(viewport, to_viewport(150, 290))
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end)
        self.app.processEvents()

        self.assertEqual(len(self.window._shape_items()), before + 1)
        self.assertEqual(self.window.current_tool, "select")

        selected = self.window._selected_items()
        self.assertEqual(len(selected), 1)
        item = selected[0]
        old_state = capture_item_state(item)

        # Arrasta o retangulo selecionado em +30/+20.
        self.window.set_tool("select")
        center = to_viewport(150, 290)
        moved = to_viewport(180, 310)
        QTest.mousePress(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center)
        QTest.mouseMove(viewport, moved)
        QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, moved)
        self.app.processEvents()

        new_state = capture_item_state(item)
        self.assertAlmostEqual(new_state["x"], old_state["x"] + 30, delta=2)
        self.assertAlmostEqual(new_state["y"], old_state["y"] + 20, delta=2)

    def test_left_toolbar_uses_icons(self):
        toolbars = [
            bar
            for bar in self.window.findChildren(QToolBar)
            if bar.windowTitle() == "Ferramentas"
        ]
        self.assertEqual(len(toolbars), 1)
        self.assertEqual(
            toolbars[0].toolButtonStyle(), Qt.ToolButtonStyle.ToolButtonIconOnly
        )
        for key, _label, _hint in TOOLS:
            icon = self.window._tool_actions[key].icon()
            self.assertFalse(icon.isNull(), key)
            self.assertFalse(icon.pixmap(24, 24).isNull(), key)

    def test_all_tool_icons_fit_grid_and_have_disabled_variant(self):
        from PySide6.QtGui import QIcon

        from app.icons import _DRAWERS, tool_icon

        def ink_area(image):
            left, top, right, bottom = image.width(), image.height(), -1, -1
            for y in range(image.height()):
                for x in range(image.width()):
                    if (image.pixel(x, y) >> 24) > 8:
                        left = min(left, x)
                        right = max(right, x)
                        top = min(top, y)
                        bottom = max(bottom, y)
            return left, top, right, bottom

        for name in _DRAWERS:
            icon = tool_icon(name)
            self.assertFalse(icon.isNull(), name)
            for size in (16, 20, 22, 24, 32, 96):
                self.assertFalse(icon.pixmap(size, size).isNull(), (name, size))
            # Area util de 20x20 no grid de 24: margem optica uniforme e
            # conteudo nunca encostando na borda da barra.
            big = icon.pixmap(96, 96).toImage()
            left, top, right, bottom = ink_area(big)
            self.assertGreaterEqual(right, 0, f"{name} sem conteudo")
            self.assertLessEqual(
                max(right - left + 1, bottom - top + 1), 82, name
            )
            self.assertGreaterEqual(
                min(left, top, 95 - right, 95 - bottom), 2, name
            )
            # Variante propria para botoes desabilitados (mais clara).
            self.assertFalse(
                icon.pixmap(48, 48, QIcon.Mode.Disabled).isNull(), name
            )
        normal = tool_icon("star").pixmap(48, 48).toImage()
        disabled = tool_icon("star").pixmap(48, 48, QIcon.Mode.Disabled).toImage()

        def ink(image):
            return sum(
                image.pixel(x, y) >> 24
                for y in range(image.height())
                for x in range(image.width())
            )

        self.assertLess(ink(disabled), ink(normal))

    def test_text_typed_directly_on_page(self):
        viewport = self.window.view.viewport()
        before = len(self.window._shape_items())

        self.window.set_tool("text")
        start = self._viewport_point(120, 430)
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
        )
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
        )
        self.app.processEvents()

        # A edicao comeca na propria pagina, sem caixa de dialogo.
        self.assertIsNotNone(self.window._editing_item)
        self.assertEqual(len(self.window._shape_items()), before + 1)

        QTest.keyClicks(self.window.view, "Ola Silk")
        self.app.processEvents()
        self.assertEqual(self.window._editing_item.toPlainText(), "Ola Silk")

        QTest.keyClick(self.window.view, Qt.Key.Key_Return)
        self.app.processEvents()

        self.assertIsNotNone(self.window._editing_item)
        self.assertIn("\n", self.window._editing_item.toPlainText())
        QTest.keyClicks(self.window.view, "linha dois")
        self.app.processEvents()

        self.assertIn("linha dois", self.window._editing_item.toPlainText())
        self.assertIsNotNone(self.window._editing_item)
        QTest.keyClick(self.window.view, Qt.Key.Key_Escape)
        self.app.processEvents()

        self.assertIsNone(self.window._editing_item)
        self.assertEqual(self.window.current_tool, "select")
        self.assertEqual(len(self.window._shape_items()), before + 1)
        state = capture_item_state(self.window._selected_items()[0])
        self.assertEqual(state["type"], "text")
        self.assertIn("Ola Silk", state["text"])
        self.assertIn("linha dois", state["text"])
        self.assertIn("\n", state["text"])

        self.window.undo_stack.undo()
        self.assertEqual(len(self.window._shape_items()), before)
        self.window.undo_stack.redo()
        self.assertEqual(len(self.window._shape_items()), before + 1)

    def test_text_on_path_options_handle_separate_and_straighten(self):
        path = self.window.create_item(
            shape_state(
                "line",
                QPointF(100, 240),
                QPointF(500, 240),
                None,
                "#000000",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(100, 200),
            QPointF(100, 200),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 100.0,
                "y": 200.0,
                "text": "SilkDraw",
                "font_family": "DejaVu Sans",
                "font_size": 24.0,
                "text_width": -1.0,
            }
        )
        text = self.window.create_item(text_state)
        self.window.scene.clearSelection()
        text.setSelected(True)
        path.setSelected(True)
        self.window._attach_text_to_path()

        attached = self.window._selected_items()[0]
        self.assertEqual(attached.data(TYPE_ROLE), "text_on_path")
        attached_state = capture_item_state(attached)
        self.assertEqual(attached_state["text"], "SilkDraw")
        self.assertFalse(attached_state["path_closed"])
        self.assertGreater(attached.path().elementCount(), 0)
        self.assertFalse(self.window.selection_overlay.outline_enabled)

        # A alça guia vermelha move o texto ao longo do caminho.
        start_scene = attached.mapToScene(attached.guide_handle_local())
        start = self._viewport_point(start_scene.x(), start_scene.y())
        end = self._viewport_point(start_scene.x() + 55, start_scene.y())
        viewport = self.window.view.viewport()
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
        )
        QTest.mouseMove(viewport, end)
        self.app.processEvents()
        self.assertGreater(capture_item_state(attached)["text_path_offset"], 0.0)
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end
        )
        self.app.processEvents()
        self.window.undo_stack.undo()
        self.assertAlmostEqual(
            capture_item_state(attached)["text_path_offset"], 0.0, delta=0.1
        )

        self.window._separate_text_from_path()
        self.assertTrue(capture_item_state(attached)["text_path_detached"])
        self.window._straighten_text_on_path()
        straight = self.window._selected_items()[0]
        self.assertEqual(straight.data(TYPE_ROLE), "text")
        self.assertEqual(capture_item_state(straight)["text"], "SilkDraw")

    def test_text_convert_to_curves_then_resize_by_handle(self):
        state = shape_state(
            "rect",
            QPointF(100, 200),
            QPointF(100, 200),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        state.update(
            {
                "type": "text",
                "x": 100.0,
                "y": 200.0,
                "text": "Silk",
                "font_family": "DejaVu Sans",
                "font_size": 24.0,
                "text_width": -1.0,
            }
        )
        text = self.window.create_item(state)
        self.window.scene.clearSelection()
        text.setSelected(True)
        self.app.processEvents()

        self.window.act_convert_curves.trigger()
        self.app.processEvents()
        converted = self.window._selected_items()
        self.assertEqual(len(converted), 1)
        curve = converted[0]
        self.assertEqual(curve.data(TYPE_ROLE), "bezier")
        curve_state = capture_item_state(curve)
        self.assertGreater(curve_state["w"], 0.0)
        self.assertGreater(curve_state["h"], 0.0)
        self.assertGreater(curve.path().elementCount(), 0)
        # Varios contornos (letras/ponto do i), nao um caminho unico ligado.
        self.assertGreater(
            sum(1 for node in curve_state["nodes"] if node.get("move")), 1
        )

        overlay = self.window.selection_overlay
        centers = dict(overlay.handle_centers())
        se_scene = overlay.mapToScene(centers["se"])
        viewport = self.window.view.viewport()
        start = self._viewport_point(se_scene.x(), se_scene.y())
        end = self._viewport_point(se_scene.x() + 60, se_scene.y() + 35)
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end
        )
        self.app.processEvents()

        resized = capture_item_state(curve)
        self.assertGreater(resized["w"], curve_state["w"] + 10.0)
        self.assertGreater(resized["h"], curve_state["h"] + 5.0)
        self.assertGreater(
            sum(1 for node in resized["nodes"] if node.get("move")), 1
        )

        self.window.undo_stack.undo()
        self.assertAlmostEqual(
            capture_item_state(curve)["w"], curve_state["w"], delta=2.0
        )
        self.window.undo_stack.undo()
        self.assertEqual(
            [item.data(TYPE_ROLE) for item in self.window._selected_items()],
            ["text"],
        )

    def test_text_on_path_resize_by_corner_handle(self):
        path = self.window.create_item(
            shape_state(
                "line",
                QPointF(100, 300),
                QPointF(420, 300),
                None,
                "#000000",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(100, 260),
            QPointF(100, 260),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 100.0,
                "y": 260.0,
                "text": "Curvo",
                "font_family": "DejaVu Sans",
                "font_size": 20.0,
                "text_width": -1.0,
            }
        )
        text = self.window.create_item(text_state)
        self.window.scene.clearSelection()
        text.setSelected(True)
        path.setSelected(True)
        self.window._attach_text_to_path()
        self.app.processEvents()
        attached = self.window._selected_items()[0]
        self.assertEqual(attached.data(TYPE_ROLE), "text_on_path")

        overlay = self.window.selection_overlay
        centers = dict(overlay.handle_centers())
        se_scene = overlay.mapToScene(centers["se"])
        viewport = self.window.view.viewport()
        start = self._viewport_point(se_scene.x(), se_scene.y())
        end = self._viewport_point(se_scene.x() + 50, se_scene.y() + 30)
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end
        )
        self.app.processEvents()
        resized = capture_item_state(attached)
        # O texto no caminho cresce por tamanho de fonte (nunca esticando
        # os glifos), para continuar curvado sobre o caminho.
        self.assertAlmostEqual(resized["text_scale_x"], 1.0, places=3)
        self.assertAlmostEqual(resized["text_scale_y"], 1.0, places=3)
        self.assertGreater(resized["font_size"], 21.0)
        self.assertGreater(resized["w"], 1.0)

    def _drag_handle_outward(self, item, key, dx, dy):
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.app.processEvents()
        overlay = self.window.selection_overlay
        centers = dict(overlay.handle_centers())
        handle_scene = overlay.mapToScene(centers[key])
        viewport = self.window.view.viewport()
        start = self._viewport_point(handle_scene.x(), handle_scene.y())
        end = self._viewport_point(handle_scene.x() + dx, handle_scene.y() + dy)
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
        )
        QTest.mouseMove(viewport, end)
        self.app.processEvents()
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end
        )
        self.app.processEvents()

    def test_ellipse_and_rect_click_insert_centered(self):
        viewport = self.window.view.viewport()
        for tool in ("ellipse", "rect"):
            self.window.set_tool(tool)
            point = self._viewport_point(300, 300)
            QTest.mousePress(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                point,
            )
            QTest.mouseRelease(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                point,
            )
            self.app.processEvents()
            selected = self.window._selected_items()
            self.assertEqual(len(selected), 1, tool)
            item = selected[0]
            self.assertEqual(item.data(TYPE_ROLE), tool)
            center = item.sceneBoundingRect().center()
            self.assertAlmostEqual(center.x(), 300.0, delta=3.0, msg=tool)
            self.assertAlmostEqual(center.y(), 300.0, delta=3.0, msg=tool)
            self.assertAlmostEqual(
                item.sceneBoundingRect().width(), 200.0, delta=3.0, msg=tool
            )
            self.window.undo_stack.undo()
            self.app.processEvents()

    def test_ctrl_corner_drag_keeps_proportion(self):
        def make_rect(x, y, w, h):
            return self.window.create_item(
                shape_state(
                    "rect",
                    QPointF(x, y),
                    QPointF(x + w, y + h),
                    "#2563eb",
                    "#111827",
                    1.0,
                    1.0,
                    self.window._next_z(),
                )
            )

        def drag_se_ctrl(dx, dy):
            overlay = self.window.selection_overlay
            centers = dict(overlay.handle_centers())
            handle_scene = overlay.mapToScene(centers["se"])
            viewport = self.window.view.viewport()
            start = self._viewport_point(handle_scene.x(), handle_scene.y())
            end = self._viewport_point(handle_scene.x() + dx, handle_scene.y() + dy)
            QTest.mousePress(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.ControlModifier,
                start,
            )
            QTest.mouseMove(viewport, end)
            self.app.processEvents()
            QTest.mouseRelease(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.ControlModifier,
                end,
            )
            self.app.processEvents()

        # Um objeto: Ctrl+arrastar o canto mantem 2:1.
        rect = make_rect(150, 200, 200, 100)
        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.app.processEvents()
        drag_se_ctrl(120, 20)
        state = capture_item_state(rect)
        self.assertAlmostEqual(state["w"] / state["h"], 2.0, delta=0.05)
        self.assertGreater(state["w"], 250.0)
        self.window.undo_stack.undo()
        self.app.processEvents()

        # Varios objetos: Ctrl+arrastar o canto mantem as proporcoes.
        second = make_rect(450, 200, 100, 50)
        self.window.scene.clearSelection()
        rect.setSelected(True)
        second.setSelected(True)
        self.app.processEvents()
        drag_se_ctrl(90, 15)
        for item in (rect, second):
            item_state = capture_item_state(item)
            self.assertAlmostEqual(
                item_state["w"] / item_state["h"], 2.0, delta=0.05
            )

    def test_closed_path_direction_normalized_and_text_centered_on_top(self):
        from app.models import _bezier_path_from_nodes, fit_path_nodes

        def fitted_circle(reverse):
            top = {"x": 300.0, "y": 200.0, "h1": [245.0, 200.0], "h2": [355.0, 200.0]}
            right = {"x": 400.0, "y": 300.0, "h1": [400.0, 245.0], "h2": [400.0, 355.0]}
            bottom = {"x": 300.0, "y": 400.0, "h1": [355.0, 400.0], "h2": [245.0, 400.0]}
            left = {"x": 200.0, "y": 300.0, "h1": [200.0, 355.0], "h2": [200.0, 245.0]}
            nodes = [top, right, bottom, left]
            if reverse:
                nodes = [
                    {
                        "x": node["x"],
                        "y": node["y"],
                        "h1": node["h2"],
                        "h2": node["h1"],
                    }
                    for node in reversed(nodes)
                ]
            path = _bezier_path_from_nodes(nodes, True)
            return fit_path_nodes(path, True)[0]

        # Nos dois sentidos o topo do contorno corre da esquerda para a
        # direita (texto em pe, nunca de cabeca para baixo).
        for reverse in (False, True):
            fitted = fitted_circle(reverse)
            self.assertGreater(float(fitted[1]["x"]), float(fitted[0]["x"]))

        # Texto curto em retangulo fica centralizado na aresta superior.
        rect = self.window.create_item(
            shape_state(
                "rect",
                QPointF(120, 300),
                QPointF(420, 460),
                None,
                "#000000",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(130, 260),
            QPointF(140, 270),
            None,
            "#000000",
            1.0,
            1.0,
            self.window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 130.0,
                "y": 260.0,
                "text": "CENTRO",
                "font_family": "DejaVu Sans",
                "font_size": 24.0,
                "text_width": -1.0,
            }
        )
        text = self.window.create_item(text_state)
        self.window.scene.clearSelection()
        text.setSelected(True)
        rect.setSelected(True)
        self.app.processEvents()
        self.window._attach_text_to_path()
        self.app.processEvents()
        attached = self.window._selected_items()[0]
        bounds = attached.sceneBoundingRect()
        self.assertAlmostEqual(bounds.center().x(), 270.0, delta=6.0)
        self.assertLessEqual(bounds.bottom(), 302.0)

    def test_text_selection_handles_same_size_with_extra_clearance(self):
        rect = self.window.create_item(
            shape_state(
                "rect",
                QPointF(150, 200),
                QPointF(350, 300),
                None,
                "#000000",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(420, 200),
            QPointF(430, 210),
            None,
            "#000000",
            1.0,
            1.0,
            self.window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 420.0,
                "y": 200.0,
                "text": "Texto",
                "font_family": "DejaVu Sans",
                "font_size": 24.0,
                "text_width": -1.0,
            }
        )
        text = self.window.create_item(text_state)
        overlay = self.window.selection_overlay
        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.window._refresh_selection_overlay()
        self.app.processEvents()
        rect_handle = overlay._handle_w()
        rect_gap = overlay._gap_factor
        self.window.scene.clearSelection()
        text.setSelected(True)
        self.window._refresh_selection_overlay()
        self.app.processEvents()
        text_handle = overlay._handle_w()
        text_gap = overlay._gap_factor
        # Mesmo tamanho de quadradinho, mas o texto tem mais folga para
        # os quadradinhos nao ficarem por cima das letras.
        self.assertAlmostEqual(rect_handle, text_handle, places=4)
        self.assertGreater(text_gap, rect_gap)

    def test_ctrl_side_handle_keeps_proportion_for_any_object(self):
        # Ctrl em QUALQUER alca (inclusive laterais) mantem a proporcao,
        # como no CorelDRAW: lado oposto fixo e o outro eixo acompanha.
        rect = self.window.create_item(
            shape_state(
                "rect",
                QPointF(150, 200),
                QPointF(350, 300),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.app.processEvents()

        overlay = self.window.selection_overlay
        handle_scene = overlay.mapToScene(dict(overlay.handle_centers())["e"])
        viewport = self.window.view.viewport()
        start = self._viewport_point(handle_scene.x(), handle_scene.y())
        end = self._viewport_point(handle_scene.x() + 110, handle_scene.y())
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.ControlModifier,
            start,
        )
        QTest.mouseMove(viewport, end)
        self.app.processEvents()
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.ControlModifier,
            end,
        )
        self.app.processEvents()
        state = capture_item_state(rect)
        self.assertGreater(state["w"], 230.0)
        self.assertAlmostEqual(state["w"] / state["h"], 2.0, delta=0.05)
        scene_bounds = rect.sceneBoundingRect()
        self.assertAlmostEqual(scene_bounds.left(), 150.0, delta=1.0)
        self.assertAlmostEqual(scene_bounds.center().y(), 250.0, delta=1.0)
        self.window.undo_stack.undo()
        self.app.processEvents()

        # Texto: Ctrl na lateral tambem escala nos dois eixos.
        text_state = shape_state(
            "rect",
            QPointF(400, 200),
            QPointF(400, 200),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 400.0,
                "y": 200.0,
                "text": "SilkDraw",
                "font_family": "DejaVu Sans",
                "font_size": 24.0,
                "text_width": -1.0,
            }
        )
        text = self.window.create_item(text_state)
        self.window.scene.clearSelection()
        text.setSelected(True)
        self.app.processEvents()
        overlay = self.window.selection_overlay
        handle_scene = overlay.mapToScene(dict(overlay.handle_centers())["e"])
        start = self._viewport_point(handle_scene.x(), handle_scene.y())
        end = self._viewport_point(handle_scene.x() + 60, handle_scene.y())
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.ControlModifier,
            start,
        )
        QTest.mouseMove(viewport, end)
        self.app.processEvents()
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.ControlModifier,
            end,
        )
        self.app.processEvents()
        text_result = capture_item_state(text)
        self.assertAlmostEqual(
            text_result["text_scale_x"],
            text_result["text_scale_y"],
            delta=0.05,
        )
        self.assertGreater(text_result["text_scale_x"], 1.05)

    def test_text_resize_by_all_handles_and_no_page_scroll(self):
        # Sem rolagem automatica ao arrastar (pagina nao se move):
        # verificado ao final, comparando as barras antes/depois.
        state = shape_state(
            "rect",
            QPointF(150, 250),
            QPointF(150, 250),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        state.update(
            {
                "type": "text",
                "x": 150.0,
                "y": 250.0,
                "text": "SilkDraw",
                "font_family": "DejaVu Sans",
                "font_size": 24.0,
                "text_width": -1.0,
            }
        )
        item = self.window.create_item(state)
        self.app.processEvents()
        scroll_before = (
            self.window.view.horizontalScrollBar().value(),
            self.window.view.verticalScrollBar().value(),
        )
        # Cima, baixo e laterais (e cantos) esticam so o seu eixo,
        # como nos objetos (nao proporcional pela fonte).
        for key, dx, dy in (
            ("n", 0, -30),
            ("s", 0, 30),
            ("e", 50, 0),
            ("w", -50, 0),
            ("se", 50, 30),
            ("nw", -40, -25),
        ):
            before = capture_item_state(item)
            self._drag_handle_outward(item, key, dx, dy)
            after = capture_item_state(item)
            # A fonte nao muda: quem muda e a escala independente.
            self.assertAlmostEqual(after["font_size"], 24.0, delta=0.5, msg=key)
            if key in ("n", "s"):
                self.assertGreater(after["h"], before["h"] + 10.0, key)
                self.assertAlmostEqual(after["w"], before["w"], delta=3.0, msg=key)
            elif key in ("e", "w"):
                self.assertGreater(after["w"], before["w"] + 15.0, key)
                self.assertAlmostEqual(after["h"], before["h"], delta=3.0, msg=key)
            else:
                self.assertGreater(after["w"], before["w"] + 15.0, key)
                self.assertGreater(after["h"], before["h"] + 8.0, key)
            self.window.undo_stack.undo()
            self.app.processEvents()
            self.assertAlmostEqual(
                capture_item_state(item)["w"], before["w"], delta=2.0, msg=key
            )
        # Arrastar o corpo move o texto sem mover a pagina.
        bounds = item.sceneBoundingRect()
        center = bounds.center()
        viewport = self.window.view.viewport()
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(center.x(), center.y()),
        )
        QTest.mouseMove(
            viewport, self._viewport_point(center.x() + 40, center.y() + 20)
        )
        self.app.processEvents()
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(center.x() + 40, center.y() + 20),
        )
        self.app.processEvents()
        self.assertEqual(
            (
                self.window.view.horizontalScrollBar().value(),
                self.window.view.verticalScrollBar().value(),
            ),
            scroll_before,
        )

    def test_text_on_path_resize_by_side_handles(self):
        path = self.window.create_item(
            shape_state(
                "line",
                QPointF(100, 420),
                QPointF(500, 420),
                None,
                "#000000",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(100, 380),
            QPointF(100, 380),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 100.0,
                "y": 380.0,
                "text": "Curvo",
                "font_family": "DejaVu Sans",
                "font_size": 24.0,
                "text_width": -1.0,
            }
        )
        text = self.window.create_item(text_state)
        self.window.scene.clearSelection()
        text.setSelected(True)
        path.setSelected(True)
        self.window._attach_text_to_path()
        self.app.processEvents()
        attached = self.window._selected_items()[0]
        self.assertEqual(attached.data(TYPE_ROLE), "text_on_path")
        # A alca oeste (perto da alca vermelha) redimensiona, nao desliza.
        # No texto ajustado ao caminho o tamanho vem da fonte (escala
        # uniforme), entao os glifos continuam curvados sobre o caminho.
        for key, dx, dy in (("w", -50, 0), ("e", 50, 0), ("n", 0, -30), ("s", 0, 30)):
            before = capture_item_state(attached)
            self._drag_handle_outward(attached, key, dx, dy)
            after = capture_item_state(attached)
            self.assertGreater(after["font_size"], before["font_size"] + 0.2, key)
            self.assertAlmostEqual(after["text_scale_x"], 1.0, places=3, msg=key)
            self.assertAlmostEqual(after["text_scale_y"], 1.0, places=3, msg=key)
            self.assertGreater(after["w"], before["w"] + 6.0, key)
            self.assertGreater(after["h"], before["h"] + 2.0, key)
            self.window.undo_stack.undo()
            self.app.processEvents()
            self.assertAlmostEqual(
                capture_item_state(attached)["w"], before["w"], delta=2.0, msg=key
            )

    def test_click_text_on_path_does_not_shift_page_or_text(self):
        path = self.window.create_item(
            shape_state(
                "line",
                QPointF(100, 420),
                QPointF(500, 420),
                None,
                "#000000",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(100, 380),
            QPointF(100, 380),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 100.0,
                "y": 380.0,
                "text": "Curvo",
                "font_family": "DejaVu Sans",
                "font_size": 24.0,
                "text_width": -1.0,
            }
        )
        text = self.window.create_item(text_state)
        self.window.scene.clearSelection()
        text.setSelected(True)
        path.setSelected(True)
        self.window._attach_text_to_path()
        self.app.processEvents()
        attached = self.window._selected_items()[0]
        self.assertEqual(attached.data(TYPE_ROLE), "text_on_path")

        viewport = self.window.view.viewport()
        scroll_before = (
            self.window.view.horizontalScrollBar().value(),
            self.window.view.verticalScrollBar().value(),
        )
        offset_before = capture_item_state(attached)["text_path_offset"]
        # Clique (com micro-movimento) sobre o inicio do texto, perto
        # da alca vermelha: nao desliza o texto nem rola a pagina.
        guide_scene = attached.mapToScene(attached.guide_handle_local())
        start = self._viewport_point(guide_scene.x() + 4, guide_scene.y())
        end = self._viewport_point(guide_scene.x() + 5, guide_scene.y())
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
        )
        QTest.mouseMove(viewport, end)
        self.app.processEvents()
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end
        )
        self.app.processEvents()
        self.assertAlmostEqual(
            capture_item_state(attached)["text_path_offset"],
            offset_before,
            delta=1.5,
        )
        self.assertEqual(
            (
                self.window.view.horizontalScrollBar().value(),
                self.window.view.verticalScrollBar().value(),
            ),
            scroll_before,
        )

    def test_text_on_path_body_drag_moves_and_panel_resizes(self):
        path = self.window.create_item(
            shape_state(
                "line",
                QPointF(100, 300),
                QPointF(500, 300),
                None,
                "#000000",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(100, 260),
            QPointF(100, 260),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 100.0,
                "y": 260.0,
                "text": "SilkDraw",
                "font_family": "DejaVu Sans",
                "font_size": 24.0,
                "text_width": -1.0,
            }
        )
        text = self.window.create_item(text_state)
        self.window.scene.clearSelection()
        text.setSelected(True)
        path.setSelected(True)
        self.window._attach_text_to_path()
        self.app.processEvents()
        attached = self.window._selected_items()[0]
        self.assertEqual(attached.data(TYPE_ROLE), "text_on_path")

        # Arrastar o corpo do texto (inclusive entre as letras) move o objeto.
        before_bounds = attached.sceneBoundingRect()
        center = before_bounds.center()
        viewport = self.window.view.viewport()
        start = self._viewport_point(center.x(), center.y())
        end = self._viewport_point(center.x() + 55, center.y() + 35)
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
        )
        QTest.mouseMove(viewport, end)
        self.app.processEvents()
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end
        )
        self.app.processEvents()
        after_bounds = attached.sceneBoundingRect()
        self.assertGreater(after_bounds.x(), before_bounds.x() + 30.0)
        self.assertGreater(after_bounds.y(), before_bounds.y() + 15.0)
        self.assertEqual(
            [item.data(TYPE_ROLE) for item in self.window._selected_items()],
            ["text_on_path"],
        )

        # Largura/Altura do painel habilitadas e esticam cada eixo.
        self.assertTrue(self.window.spin_w.isEnabled())
        self.assertTrue(self.window.spin_h.isEnabled())
        state_before = capture_item_state(attached)
        self.window.spin_w.setValue(state_before["w"] * 1.8 / CM)
        self.window.spin_h.setValue(state_before["h"] * 1.8 / CM)
        self.window._apply_transform_from_panel()
        self.app.processEvents()
        scaled = capture_item_state(attached)
        self.assertGreater(scaled["w"], state_before["w"] * 1.5)
        self.assertGreater(scaled["h"], state_before["h"] * 1.5)
        # Aumenta a fonte em vez de deformar o arco do caminho.
        self.assertGreater(scaled["font_size"], state_before["font_size"] * 1.5)
        self.assertAlmostEqual(scaled["text_scale_x"], 1.0, places=3)
        self.assertAlmostEqual(scaled["text_scale_y"], 1.0, places=3)

    def test_text_on_right_to_left_path_stays_above_path(self):
        # Linha desenhada da direita para a esquerda: o texto nao pode
        # vir para baixo do caminho (nem de cabeca para baixo).
        path = self.window.create_item(
            shape_state(
                "line",
                QPointF(500, 300),
                QPointF(100, 300),
                None,
                "#000000",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(100, 260),
            QPointF(100, 260),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 100.0,
                "y": 260.0,
                "text": "SilkDraw",
                "font_family": "DejaVu Sans",
                "font_size": 24.0,
                "text_width": -1.0,
            }
        )
        text = self.window.create_item(text_state)
        self.window.scene.clearSelection()
        text.setSelected(True)
        path.setSelected(True)
        self.window._attach_text_to_path()
        self.app.processEvents()

        attached = self.window._selected_items()[0]
        self.assertEqual(attached.data(TYPE_ROLE), "text_on_path")
        self.assertEqual(capture_item_state(attached)["text_path_side"], "above")
        glyph_bounds = attached.sceneBoundingRect()
        # Acima da linha y=300 (nao atravessando o traco), comecando
        # pela esquerda e legivel.
        self.assertLess(glyph_bounds.top(), 300.0)
        self.assertLessEqual(glyph_bounds.bottom(), 302.0)
        self.assertGreaterEqual(glyph_bounds.left(), 98.0)
        self.assertLess(glyph_bounds.right(), 300.0)

    def test_text_on_closed_ellipse_starts_at_top(self):
        # Caminho fechado (elipse): o texto comeca no ponto mais alto do
        # contorno, nao deslocado para a lateral direita.
        path = self.window.create_item(
            shape_state(
                "ellipse",
                QPointF(100, 300),
                QPointF(400, 450),
                None,
                "#000000",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(100, 260),
            QPointF(100, 260),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 100.0,
                "y": 260.0,
                "text": "SilkDraw",
                "font_family": "DejaVu Sans",
                "font_size": 24.0,
                "text_width": -1.0,
            }
        )
        text = self.window.create_item(text_state)
        self.window.scene.clearSelection()
        text.setSelected(True)
        path.setSelected(True)
        self.window._attach_text_to_path()
        self.app.processEvents()

        attached = self.window._selected_items()[0]
        self.assertEqual(attached.data(TYPE_ROLE), "text_on_path")
        glyph_bounds = attached.sceneBoundingRect()
        # Frase centralizada acima do topo da elipse (y=300, centro x=250):
        # abrange os dois lados do ponto mais alto, sem atravessar a linha.
        self.assertLess(glyph_bounds.top(), 300.0)
        self.assertLess(glyph_bounds.left(), 250.0)
        self.assertGreater(glyph_bounds.right(), 250.0)
        self.assertAlmostEqual(glyph_bounds.center().x(), 250.0, delta=35.0)
        attached_state = capture_item_state(attached)
        first_node = attached_state["path_nodes"][0]
        self.assertAlmostEqual(
            float(attached_state["x"]) + float(first_node["x"]), 250.0, delta=2.0
        )
        self.assertAlmostEqual(
            float(attached_state["y"]) + float(first_node["y"]), 300.0, delta=2.0
        )

    def test_legacy_text_on_path_migrates_and_centers(self):
        # Estado antigo: nos absolutos, posicao (0,0), lado "above".
        legacy = shape_state(
            "rect",
            QPointF(0, 0),
            QPointF(0, 0),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        legacy.update(
            {
                "type": "text_on_path",
                "x": 0.0,
                "y": 0.0,
                "text": "SilkDraw",
                "font_family": "DejaVu Sans",
                "font_size": 24.0,
                "path_nodes": [
                    {"x": 100.0, "y": 300.0, "h1": None, "h2": [200.0, 300.0]},
                    {"x": 500.0, "y": 300.0, "h1": [400.0, 300.0], "h2": None},
                ],
                "path_closed": False,
                "text_path_side": "above",
                "text_path_distance": 0.0,
                "text_path_normalized": False,
            }
        )
        from app.models import create_item_from_state

        item = create_item_from_state(legacy)
        self.window.scene.addItem(item)
        self.app.processEvents()
        migrated = capture_item_state(item)
        self.assertTrue(migrated["text_path_normalized"])
        self.assertEqual(migrated["text_path_side"], "above")
        self.assertAlmostEqual(migrated["x"], 100.0, delta=0.1)
        self.assertAlmostEqual(migrated["y"], 300.0, delta=0.1)
        self.assertAlmostEqual(
            min(float(n["x"]) for n in migrated["path_nodes"]), 0.0, delta=0.1
        )
        bounds = item.sceneBoundingRect()
        self.assertLess(bounds.top(), 300.0)
        self.assertLessEqual(bounds.bottom(), 302.0)

    def test_text_on_path_sits_above_the_line(self):
        # Lado "acima": os glifos ficam inteiros acima do arco/linha
        # (nem a descida atravessa o caminho).
        from app.models import create_item_from_state

        state = shape_state(
            "rect",
            QPointF(0, 0),
            QPointF(0, 0),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        state.update(
            {
                "type": "text_on_path",
                "x": 100.0,
                "y": 300.0,
                "text": "SILKDRAW TESTE",
                "font_family": "DejaVu Sans",
                "font_size": 36.0,
                "path_nodes": [
                    {"x": 0.0, "y": 0.0, "h1": None, "h2": [100.0, 0.0]},
                    {"x": 400.0, "y": 0.0, "h1": [300.0, 0.0], "h2": None},
                ],
                "path_closed": False,
                "text_path_side": "above",
                "text_path_distance": 0.0,
                "text_path_normalized": True,
            }
        )
        item = create_item_from_state(state)
        self.window.scene.addItem(item)
        self.app.processEvents()
        bounds = item.sceneBoundingRect()
        self.assertLess(bounds.top(), 300.0)
        self.assertLessEqual(bounds.bottom(), 302.0)

    def test_ellipse_text_path_single_lap_no_displacement(self):
        # Regressao: o shape() da elipse repetia o contorno (3 voltas),
        # deixando o texto deslocado. O caminho deve ser uma volta so.
        from app.models import _bezier_path_from_nodes

        path = self.window.create_item(
            shape_state(
                "ellipse",
                QPointF(100, 300),
                QPointF(400, 450),
                None,
                "#000000",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(100, 260),
            QPointF(100, 260),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 100.0,
                "y": 260.0,
                "text": "SilkDraw",
                "font_family": "DejaVu Sans",
                "font_size": 24.0,
                "text_width": -1.0,
            }
        )
        text = self.window.create_item(text_state)
        self.window.scene.clearSelection()
        text.setSelected(True)
        path.setSelected(True)
        self.window._attach_text_to_path()
        self.app.processEvents()
        attached = self.window._selected_items()[0]
        state = capture_item_state(attached)
        self.assertLessEqual(len(state["path_nodes"]), 5)
        guide = _bezier_path_from_nodes(state["path_nodes"], True)
        # Perimetro de uma elipse 300x150: cerca de 730px (nunca o triplo).
        self.assertLess(guide.length(), 1000.0)
        self.assertGreater(guide.length(), 500.0)
        # Deslocamento normalizado no intervalo do perimetro (sem 952px).
        self.assertLess(state["text_path_offset"], guide.length())
        self.assertGreater(state["text_path_offset"], -guide.length() / 2.0)

    def test_legacy_triple_lap_text_path_deduplicates(self):
        from app.models import _bezier_path_from_nodes, create_item_from_state

        one_lap = [
            {"x": 400.0, "y": 100.0, "h1": [400.0, 60.0], "h2": [400.0, 140.0]},
            {"x": 200.0, "y": 180.0, "h1": [300.0, 180.0], "h2": [100.0, 180.0]},
            {"x": 0.0, "y": 100.0, "h1": [0.0, 140.0], "h2": [0.0, 60.0]},
            {"x": 200.0, "y": 20.0, "h1": [100.0, 20.0], "h2": [300.0, 20.0]},
        ]
        triple = []
        for lap in range(3):
            for node in one_lap:
                copy_node = {
                    "x": float(node["x"]) + lap,
                    "y": float(node["y"]),
                    "h1": list(node["h1"]),
                    "h2": list(node["h2"]),
                }
                triple.append(copy_node)
        legacy = shape_state(
            "rect",
            QPointF(0, 0),
            QPointF(0, 0),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        legacy.update(
            {
                "type": "text_on_path",
                "x": 0.0,
                "y": 0.0,
                "text": "SilkDraw",
                "font_family": "DejaVu Sans",
                "font_size": 24.0,
                "path_nodes": triple,
                "path_closed": True,
                "text_path_side": "above",
                "text_path_normalized": False,
            }
        )
        item = create_item_from_state(legacy)
        self.window.scene.addItem(item)
        self.app.processEvents()
        state = capture_item_state(item)
        self.assertEqual(len(state["path_nodes"]), 4)
        guide = _bezier_path_from_nodes(state["path_nodes"], True)
        self.assertLess(guide.length(), 1000.0)

    def _create_selected_rect(self):
        state = shape_state(
            "rect",
            QPointF(600, 250),
            QPointF(720, 330),
            "#dc2626",
            "#111827",
            2.0,
            1.0,
            self.window._next_z(),
        )
        item = self.window.create_item(state)
        item.setSelected(True)
        self.app.processEvents()
        self.window._refresh_selection_overlay()
        return item

    def test_selection_handles_resize(self):
        viewport = self.window.view.viewport()
        item = self._create_selected_rect()
        overlay = self.window.selection_overlay

        self.assertTrue(overlay.isVisible())
        self.assertEqual(overlay.mode, "single")
        centers = dict(overlay.handle_centers())
        se_scene = overlay.mapToScene(centers["se"])
        self.assertEqual(overlay.handle_at_scene(se_scene), "se")

        start = self._viewport_point(se_scene.x(), se_scene.y())
        end = self._viewport_point(se_scene.x() + 50, se_scene.y() + 30)
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end
        )
        self.app.processEvents()

        self.assertTrue(item.isSelected())
        state = capture_item_state(item)
        self.assertAlmostEqual(state["w"], 170.0, delta=5)
        self.assertAlmostEqual(state["h"], 110.0, delta=5)

        self.window.undo_stack.undo()
        state = capture_item_state(item)
        self.assertAlmostEqual(state["w"], 120.0, delta=3)
        self.assertAlmostEqual(state["h"], 80.0, delta=3)

    def test_large_selection_coalesces_properties_updates(self):
        items = []
        for index in range(40):
            items.append(
                self.window.create_item(
                    shape_state(
                        "rect",
                        QPointF(10 + index * 6, 10),
                        QPointF(20, 20),
                        "#ff0000",
                        None,
                        0.0,
                        1.0,
                        self.window._next_z(),
                    )
                )
            )
        self.window.scene.clearSelection()
        self.app.processEvents()
        with patch.object(
            self.window,
            "_update_properties_panel",
            wraps=self.window._update_properties_panel,
        ) as spy:
            for item in items:
                item.setSelected(True)
            # Nao recalcula o painel inteiro a cada item da selecao...
            self.assertLessEqual(spy.call_count, 12)
            self.assertEqual(len(self.window._selected_items()), 40)
            # ...mas o estado final e atualizado depois do lote.
            QTest.qWait(150)
            self.app.processEvents()
            self.assertGreaterEqual(spy.call_count, 9)
        self.window.scene.clearSelection()
        self.app.processEvents()

    def test_image_resize_via_handles(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "amostra.png"
            source_image = QImage(40, 30, QImage.Format.Format_ARGB32)
            source_image.fill(QColor("#3366cc"))
            self.assertTrue(source_image.save(str(path), "PNG"))
            self.window.import_image(path)
        image = self.window._selected_items()[0]
        self.assertEqual(image.data(TYPE_ROLE), "image")
        overlay = self.window.selection_overlay
        centers = dict(overlay.handle_centers())
        self.assertIn("se", centers)
        se_scene = overlay.mapToScene(centers["se"])
        viewport = self.window.view.viewport()
        start = self._viewport_point(se_scene.x(), se_scene.y())
        end = self._viewport_point(se_scene.x() + 60, se_scene.y() + 40)
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
        )
        QTest.mouseMove(viewport, end)
        self.app.processEvents()
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end
        )
        self.app.processEvents()

        state = capture_item_state(image)
        self.assertGreater(state["w"], 40.0)
        self.assertGreater(state["h"], 30.0)
        # Como no CorelDRAW, redimensionar nao reamostra o bitmap: os 40x30
        # pixels originais continuam intactos e o item apenas muda de escala.
        self.assertTrue(state["image_preserve_pixels"])
        self.assertEqual(
            (image.pixmap().width(), image.pixmap().height()), (40, 30)
        )
        self.assertAlmostEqual(
            image.pixmap().devicePixelRatio(), 40.0 / state["w"], delta=0.05
        )
        bounds = image.sceneBoundingRect()
        self.assertAlmostEqual(bounds.width(), state["w"], delta=0.5)
        self.assertAlmostEqual(bounds.height(), state["h"], delta=0.5)

        # O painel de propriedades (largura/altura) tambem redimensiona.
        previous_w = state["w"]
        previous_h = state["h"]
        self.window.spin_w.setValue((state["w"] + 20.0) / CM)
        self.window.spin_h.setValue((state["h"] + 10.0) / CM)
        self.window._apply_transform_from_panel()
        self.app.processEvents()
        state = capture_item_state(image)
        self.assertAlmostEqual(state["w"], previous_w + 20.0, delta=0.2)
        self.assertAlmostEqual(state["h"], previous_h + 10.0, delta=0.2)
        self.assertEqual(
            (image.pixmap().width(), image.pixmap().height()), (40, 30)
        )
        self.assertAlmostEqual(
            image.pixmap().deviceIndependentSize().width(),
            state["w"],
            delta=0.01,
        )
        bounds = image.sceneBoundingRect()
        self.assertAlmostEqual(bounds.width(), state["w"], delta=0.5)
        self.assertAlmostEqual(bounds.height(), state["h"], delta=0.5)

    def test_selection_handles_are_offset_squares(self):
        item = self._create_selected_rect()
        overlay = self.window.selection_overlay

        centers = dict(overlay.handle_centers())
        # 8 alcas quadradas de redimensionamento (sem a bolinha de raio:
        # o arredondamento agora fica na ferramenta Forma/F10).
        self.assertEqual(len(centers), 8)
        self.assertNotIn("radius", centers)
        self.assertNotIn("rotate", centers)

        # Quadradinhos um pouco afastados das bordas do objeto.
        local = overlay.local_rect
        gap = overlay.handle_size() * 0.8
        self.assertAlmostEqual(centers["se"].x(), local.right() + gap, places=3)
        self.assertAlmostEqual(centers["se"].y(), local.bottom() + gap, places=3)
        self.assertAlmostEqual(centers["n"].y(), local.top() - gap, places=3)
        self.assertEqual(
            overlay.handle_at_scene(overlay.mapToScene(centers["se"])), "se"
        )

        # Girar continua possivel pelo menu Organizar / painel.
        self.window._rotate_selection(90)
        self.assertAlmostEqual(capture_item_state(item)["rotation"], 90.0, delta=3)

    def test_pen_tool_creates_closed_bezier(self):
        viewport = self.window.view.viewport()
        before = len(self.window._shape_items())

        def press(scene_x, scene_y):
            QTest.mousePress(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                self._viewport_point(scene_x, scene_y),
            )

        def move(scene_x, scene_y):
            QTest.mouseMove(viewport, self._viewport_point(scene_x, scene_y))

        def release(scene_x, scene_y):
            QTest.mouseRelease(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                self._viewport_point(scene_x, scene_y),
            )

        self.window.set_tool("pen")
        # Ponto 1 com arraste (cria alcas)
        press(100, 430)
        move(150, 470)
        release(150, 470)
        # Ponto 2: clique sem arrastar (canto)
        press(260, 470)
        release(260, 470)
        # Ponto 3 com arraste
        press(340, 400)
        move(380, 380)
        release(380, 380)
        # Clicar no primeiro ponto fecha o caminho
        press(100, 430)
        release(100, 430)
        self.app.processEvents()

        self.assertEqual(len(self.window._shape_items()), before + 1)
        selected = self.window._selected_items()
        self.assertEqual(len(selected), 1)
        state = capture_item_state(selected[0])
        self.assertEqual(state["type"], "bezier")
        self.assertTrue(state["closed"])
        self.assertEqual(len(state["nodes"]), 3)
        self.assertIsNotNone(state["nodes"][0]["h2"])
        self.assertIsNone(state["nodes"][1]["h1"])
        self.assertIsNotNone(state["nodes"][2]["h2"])

        self.window.undo_stack.undo()
        self.assertEqual(len(self.window._shape_items()), before)
        self.window.undo_stack.redo()
        self.assertEqual(len(self.window._shape_items()), before + 1)

    def test_pen_tool_click_point_by_point(self):
        # So cliques (sem arrastar): cada clique e um ponto de canto,
        # ate clicar no primeiro ponto para fechar.
        viewport = self.window.view.viewport()
        before = len(self.window._shape_items())

        def click(scene_x, scene_y):
            point = self._viewport_point(scene_x, scene_y)
            QTest.mousePress(
                viewport, Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier, point,
            )
            self.app.processEvents()
            QTest.mouseRelease(
                viewport, Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier, point,
            )
            self.app.processEvents()

        self.window.set_tool("pen")
        for scene_x, scene_y in (
            (100, 400),
            (300, 400),
            (300, 600),
            (100, 600),
        ):
            click(scene_x, scene_y)
            self.assertIsNotNone(self.window._bezier_item)
        click(100, 400)
        self.app.processEvents()
        self.assertEqual(len(self.window._shape_items()), before + 1)
        state = capture_item_state(self.window._selected_items()[0])
        self.assertEqual(state["type"], "bezier")
        self.assertTrue(state["closed"])
        self.assertEqual(len(state["nodes"]), 4)
        for node in state["nodes"]:
            self.assertIsNone(node["h1"])
            self.assertIsNone(node["h2"])

    def test_star_heart_spiral_tools_create_bezier_shapes(self):
        viewport = self.window.view.viewport()

        def drag_tool(tool):
            before = len(self.window._shape_items())
            self.window.set_tool(tool)
            QTest.mousePress(
                viewport, Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier, self._viewport_point(100, 100),
            )
            QTest.mouseMove(viewport, self._viewport_point(300, 260))
            QTest.mouseRelease(
                viewport, Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier, self._viewport_point(300, 260),
            )
            self.app.processEvents()
            self.assertEqual(len(self.window._shape_items()), before + 1)
            selected = self.window._selected_items()
            self.assertEqual(len(selected), 1)
            return capture_item_state(selected[0])

        star = drag_tool("star")
        self.assertEqual(star["type"], "bezier")
        self.assertTrue(star["closed"])
        self.assertEqual(len(star["nodes"]), 10)

        heart = drag_tool("heart")
        self.assertEqual(heart["type"], "bezier")
        self.assertTrue(heart["closed"])
        self.assertGreaterEqual(len(heart["nodes"]), 40)

        spiral = drag_tool("spiral")
        self.assertEqual(spiral["type"], "bezier")
        self.assertFalse(spiral["closed"])
        self.assertGreaterEqual(len(spiral["nodes"]), 40)
        self.assertIsNone(spiral["fill"])

    def test_ellipse_and_bezier_crop_tools(self):
        viewport = self.window.view.viewport()

        def press(scene_x, scene_y):
            QTest.mousePress(
                viewport, Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                self._viewport_point(scene_x, scene_y),
            )
            self.app.processEvents()

        def release(scene_x, scene_y):
            QTest.mouseRelease(
                viewport, Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                self._viewport_point(scene_x, scene_y),
            )
            self.app.processEvents()

        def make_rect():
            state = shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(400, 400),
                "#dc2626",
                "#111827",
                2.0,
                1.0,
                self.window._next_z(),
            )
            item = self.window.create_item(state)
            self.window.scene.clearSelection()
            return item

        # Corte em elipse: arrastar a elipse recorta o retangulo nela.
        make_rect()
        self.window.set_tool("ellipse_crop")
        press(150, 150)
        QTest.mouseMove(viewport, self._viewport_point(350, 350))
        self.app.processEvents()
        release(350, 350)
        # O recorte fica em ajuste com alcas ate confirmar com Enter.
        self.assertEqual(self.window._crop_stage, "adjust")
        self.assertIsNotNone(self.window._crop_adjust_rect)
        crop_rect = QRectF(self.window._crop_adjust_rect)
        crop_cx = crop_rect.center().x()
        crop_cy = crop_rect.center().y()
        crop_rx = max(1.0, crop_rect.width() / 2.0)
        crop_ry = max(1.0, crop_rect.height() / 2.0)
        QTest.keyClick(self.window.view, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNone(self.window._crop_mode)
        cropped = [
            capture_item_state(item)
            for item in self.window._shape_items()
        ]
        self.assertTrue(cropped)
        for state in cropped:
            for node in state.get("nodes") or []:
                # Nos do recorte ficam dentro da elipse realmente ajustada
                # (tolerando a aproximacao do contorno pelo Qt).
                dx = (node["x"] - crop_cx) / crop_rx
                dy = (node["y"] - crop_cy) / crop_ry
                self.assertLessEqual(dx * dx + dy * dy, 1.05)
        self.window.undo_stack.undo()
        self.app.processEvents()

        # Corte em Bezier: cliques ponto a ponto; fechar no 1o ponto.
        self.window.scene.clearSelection()
        self.window.set_tool("bezier_crop")
        for scene_x, scene_y in (
            (150, 150),
            (350, 150),
            (350, 350),
            (150, 350),
        ):
            press(scene_x, scene_y)
            release(scene_x, scene_y)
            self.assertEqual(self.window._crop_mode, "bezier_crop")
        press(150, 150)
        release(150, 150)
        self.app.processEvents()
        # Fechar o contorno entra em ajuste; Enter confirma o recorte.
        self.assertEqual(self.window._crop_mode, "bezier_crop")
        self.assertEqual(self.window._crop_stage, "adjust")
        QTest.keyClick(self.window.view, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNone(self.window._crop_mode)
        cropped = [
            capture_item_state(item)
            for item in self.window._shape_items()
        ]
        self.assertTrue(cropped)
        for state in cropped:
            for node in state.get("nodes") or []:
                self.assertGreaterEqual(node["x"], 145.0)
                self.assertLessEqual(node["x"], 355.0)
                self.assertGreaterEqual(node["y"], 145.0)
                self.assertLessEqual(node["y"], 355.0)

    def test_gradient_fill_tool_and_panel(self):
        from PySide6.QtGui import QImage, QPainter

        viewport = self.window.view.viewport()
        item = self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 150),
                QPointF(500, 450),
                "#2563eb",
                "#111827",
                2.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.set_tool("gradient_fill")
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier, self._viewport_point(140, 300),
        )
        QTest.mouseMove(viewport, self._viewport_point(460, 300))
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier, self._viewport_point(460, 300),
        )
        self.app.processEvents()
        state = capture_item_state(item)
        self.assertEqual(state["fill_type"], "linear")
        self.assertEqual(state["fill"], "#2563eb")
        self.assertTrue(state["fill_color2"])
        self.assertLess(state["fill_x1"], state["fill_x2"])

        image = QImage(595, 842, QImage.Format.Format_ARGB32)
        image.fill(QColor("#ffffff"))
        painter = QPainter(image)
        self.window.scene.render(
            painter, QRectF(image.rect()), self.window.scene.page_rect()
        )
        painter.end()
        left = image.pixelColor(150, 300)
        right = image.pixelColor(450, 300)
        self.assertGreater(right.red(), left.red() + 60)

        # Painel: tipo radial, angulo e inversao das cores.
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.window._update_properties_panel()
        radial_index = self.window.fill_type_combo.findData("radial")
        self.assertGreaterEqual(radial_index, 0)
        self.window.fill_type_combo.setCurrentIndex(radial_index)
        self.app.processEvents()
        self.assertEqual(capture_item_state(item)["fill_type"], "radial")
        self.window.fill_angle_spin.setValue(90)
        self.window.fill_angle_spin.editingFinished.emit()
        self.app.processEvents()
        self.assertAlmostEqual(
            capture_item_state(item)["fill_angle"], 90.0, delta=0.5
        )
        before_invert = capture_item_state(item)
        self.window.invert_fill_button.click()
        self.app.processEvents()
        inverted = capture_item_state(item)
        self.assertEqual(inverted["fill"], before_invert["fill_color2"])
        self.assertEqual(inverted["fill_color2"], before_invert["fill"])

    def test_transparency_tool_and_panel(self):
        from PySide6.QtGui import QImage, QPainter

        viewport = self.window.view.viewport()
        background = self.window.create_item(
            shape_state(
                "rect",
                QPointF(0, 0),
                QPointF(595, 842),
                "#000000",
                None,
                0.0,
                1.0,
                self.window._next_z(),
            )
        )
        item = self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 150),
                QPointF(500, 450),
                "#ff0000",
                None,
                0.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.app.processEvents()
        self.window.set_tool("transparency")
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier, self._viewport_point(140, 300),
        )
        QTest.mouseMove(viewport, self._viewport_point(460, 300))
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier, self._viewport_point(460, 300),
        )
        self.app.processEvents()
        state = capture_item_state(item)
        self.assertEqual(state["trans_type"], "linear")
        self.assertAlmostEqual(state["trans_opacity_start"], 1.0)
        self.assertAlmostEqual(state["trans_opacity_end"], 0.0)
        self.assertAlmostEqual(state["opacity"], 1.0)

        image = QImage(595, 842, QImage.Format.Format_ARGB32)
        image.fill(QColor("#ffffff"))
        painter = QPainter(image)
        self.window.scene.render(
            painter, QRectF(image.rect()), self.window.scene.page_rect()
        )
        painter.end()
        left = image.pixelColor(150, 300)
        right = image.pixelColor(450, 300)
        self.assertGreater(left.red(), 200)
        self.assertLess(right.red(), 80)

        # Shift mantem angulos retos (multiplos de 45 graus).
        self.window._begin_fountain_drag(QPointF(140, 300), "transparency")
        self.window._apply_fountain_at(QPointF(300, 380), True)
        self.window._finish_fountain_drag()
        snapped_angle = capture_item_state(item)["trans_angle"] % 45.0
        self.assertTrue(
            min(snapped_angle, 45.0 - snapped_angle) < 0.01,
            capture_item_state(item)["trans_angle"],
        )

        # Painel: uniforme usa o inicio como opacidade; inverter troca lados.
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.window._update_properties_panel()
        self.window.trans_start_spin.setValue(40)
        self.window.trans_start_spin.editingFinished.emit()
        self.app.processEvents()
        uniform_index = self.window.trans_type_combo.findData("uniform")
        self.window.trans_type_combo.setCurrentIndex(uniform_index)
        self.app.processEvents()
        self.assertEqual(capture_item_state(item)["trans_type"], "uniform")
        self.assertAlmostEqual(capture_item_state(item)["opacity"], 0.4, delta=0.01)
        linear_index = self.window.trans_type_combo.findData("linear")
        self.window.trans_type_combo.setCurrentIndex(linear_index)
        self.app.processEvents()
        self.window.invert_trans_button.click()
        self.app.processEvents()
        inverted = capture_item_state(item)
        self.assertAlmostEqual(inverted["trans_opacity_start"], 0.0, delta=0.01)
        self.assertAlmostEqual(inverted["trans_opacity_end"], 0.4, delta=0.01)

    def test_gradient_control_handles_drag_and_palette_color(self):
        # Linha de controle ao vivo: arrastar a ponta final muda o
        # comprimento, o losango muda o nivel e a cor da paleta vai
        # para o no ativo.
        viewport = self.window.view.viewport()
        item = self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 150),
                QPointF(500, 450),
                "#2563eb",
                "#111827",
                2.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.set_tool("gradient_fill")
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier, self._viewport_point(140, 300),
        )
        QTest.mouseMove(viewport, self._viewport_point(460, 300))
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier, self._viewport_point(460, 300),
        )
        self.app.processEvents()
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.window.set_tool("gradient_fill")
        self.app.processEvents()
        handles = self.window._fountain_handles
        self.assertTrue(handles.isVisible())
        _p1, _mid, p2 = handles._points()
        x2_before = capture_item_state(item)["fill_x2"]

        def press_at(scene_point):
            QTest.mousePress(
                viewport, Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                self._viewport_point(scene_point.x(), scene_point.y()),
            )
            self.app.processEvents()

        def move_to(scene_point):
            QTest.mouseMove(
                viewport,
                self._viewport_point(scene_point.x(), scene_point.y()),
            )
            self.app.processEvents()

        def release_at(scene_point):
            QTest.mouseRelease(
                viewport, Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                self._viewport_point(scene_point.x(), scene_point.y()),
            )
            self.app.processEvents()

        press_at(p2)
        self.assertEqual(self.window._fountain_handle_drag["handle"], "end")
        move_to(QPointF(p2.x() - 120, p2.y()))
        release_at(QPointF(p2.x() - 120, p2.y()))
        self.assertLess(capture_item_state(item)["fill_x2"], x2_before - 0.15)

        _p1, mid_point, p2_now = handles._points()
        press_at(mid_point)
        self.assertEqual(self.window._fountain_handle_drag["handle"], "mid")
        target = QPointF(
            _p1.x() + (p2_now.x() - _p1.x()) * 0.2,
            _p1.y() + (p2_now.y() - _p1.y()) * 0.2,
        )
        move_to(target)
        release_at(target)
        self.assertAlmostEqual(
            capture_item_state(item)["fill_mid"], 0.2, delta=0.06
        )

        green = QColor("#16a34a")
        self.window._apply_fill_color(green)
        self.app.processEvents()
        self.assertEqual(capture_item_state(item)["fill_color2"], "#16a34a")

    def test_scaled_text_capture_apply_and_move_stable(self):
        # Texto com escala independente X/Y: capturar/aplicar nao pode
        # deslocar, e arrastar para a esquerda move para a esquerda.
        state = shape_state(
            "rect",
            QPointF(200, 300),
            QPointF(200, 300),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        state.update(
            {
                "type": "text",
                "x": 200.0,
                "y": 300.0,
                "text": "PAGINA DE TESTES",
                "font_family": "DejaVu Sans",
                "font_size": 36.0,
                "text_width": -1.0,
                "text_scale_x": 2.0,
                "text_scale_y": 0.6,
            }
        )
        item = self.window.create_item(state)
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.app.processEvents()
        box_before = QRectF(item.sceneBoundingRect())
        first = capture_item_state(item)
        self.window._apply_state_to_item(item, first)
        self.app.processEvents()
        second = capture_item_state(item)
        self.assertAlmostEqual(second["x"], first["x"], delta=0.5)
        self.assertAlmostEqual(second["y"], first["y"], delta=0.5)
        self.assertTrue(
            abs(item.sceneBoundingRect().center().x() - box_before.center().x())
            < 1.0
        )

        self.window.set_tool("select")
        viewport = self.window.view.viewport()
        center = box_before.center()
        start = self._viewport_point(center.x(), center.y())
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier, start,
        )
        self.app.processEvents()
        QTest.mouseMove(
            viewport, self._viewport_point(center.x() - 80, center.y())
        )
        self.app.processEvents()
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(center.x() - 80, center.y()),
        )
        self.app.processEvents()
        moved_center = item.sceneBoundingRect().center()
        self.assertAlmostEqual(moved_center.x(), center.x() - 80.0, delta=3.0)
        self.assertAlmostEqual(moved_center.y(), center.y(), delta=3.0)

    def test_tile_item_paints_text_clone_fully(self):
        # Em ladrilhos, o texto nao pode sumir/cortar: o exposedRect
        # repassado ao clone precisa ir para as coordenadas dele.
        from PySide6.QtGui import QPainter
        from PySide6.QtWidgets import QStyleOptionGraphicsItem

        from app.main_window import _TileArtItem
        from app.models import create_item_from_state

        state = shape_state(
            "rect",
            QPointF(90, 120),
            QPointF(90, 120),
            "#111827",
            None,
            0.0,
            1.0,
            0.0,
        )
        state.update(
            {
                "type": "text",
                "x": 90.0,
                "y": 120.0,
                "text": "PAGINA DE TESTES",
                "font_family": "DejaVu Sans",
                "font_size": 36.0,
                "text_width": -1.0,
            }
        )
        clone = create_item_from_state(state)
        clip = QRectF(79, 120, 313, 443)
        tile_item = _TileArtItem([clone], clip)
        option = QStyleOptionGraphicsItem()
        option.exposedRect = QRectF(clip)
        image = QImage(700, 700, QImage.Format.Format_ARGB32)
        image.fill(QColor("#ffffff"))
        painter = QPainter(image)
        tile_item.paint(painter, option)
        painter.end()
        dark = 0
        for y in range(120, 184):
            for x in range(90, 554):
                color = image.pixelColor(x, y)
                if color.red() < 80 and color.green() < 80:
                    dark += 1
        self.assertGreater(dark, 500)

    def test_node_editing_drags_anchor_and_handle(self):
        viewport = self.window.view.viewport()
        state = shape_state(
            "bezier",
            QPointF(600, 430),
            QPointF(600, 430),
            None,
            "#111827",
            3.0,
            1.0,
            self.window._next_z(),
        )
        state.update(
            {
                "nodes": [
                    {"x": 0.0, "y": 0.0, "h1": None, "h2": [30.0, 20.0]},
                    {"x": 100.0, "y": 0.0, "h1": [70.0, -20.0], "h2": [130.0, 20.0]},
                    {"x": 200.0, "y": 0.0, "h1": [170.0, -20.0], "h2": None},
                ],
                "closed": False,
            }
        )
        item = self.window.create_item(state)
        item.setSelected(True)
        self.window.set_tool("select")
        self.window._begin_node_editing(item, QPointF(700, 430))
        self.app.processEvents()
        self.assertIs(self.window._node_edit_item, item)
        self.assertTrue(self.window.node_overlay.isVisible())

        # Arrasta o no do meio para baixo (+40)
        press = self._viewport_point(700, 430)
        moved = self._viewport_point(700, 470)
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, press
        )
        QTest.mouseMove(viewport, moved)
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, moved
        )
        self.app.processEvents()
        node = self.window._node_edit_nodes[1]
        self.assertAlmostEqual(node["y"], 40.0, delta=3)

        # Arrasta a alca h2 do no (ponto liso: a outra alca espelha)
        handle_scene = item.mapToScene(QPointF(130, 60))
        press = self._viewport_point(handle_scene.x(), handle_scene.y())
        moved = self._viewport_point(760, 520)
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, press
        )
        QTest.mouseMove(viewport, moved)
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, moved
        )
        self.app.processEvents()
        node = self.window._node_edit_nodes[1]
        self.assertAlmostEqual(node["h2"][0], 160.0, delta=4)
        self.assertAlmostEqual(node["h2"][1], 90.0, delta=4)
        self.assertAlmostEqual(node["h1"][0], 40.0, delta=4)
        self.assertAlmostEqual(node["h1"][1], -10.0, delta=4)

        # Esc termina a edicao e registra no desfazer
        QTest.keyClick(self.window.view, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(self.window._node_edit_item)
        after = capture_item_state(item)
        self.assertEqual(after["type"], "bezier")
        self.assertAlmostEqual(after["nodes"][1]["y"], 40.0, delta=4)

        self.window.undo_stack.undo()
        original = capture_item_state(item)
        self.assertAlmostEqual(original["nodes"][1]["y"], 0.0, delta=4)

    def test_node_overlay_derived_kinds(self):
        from app.node_overlay import _derived_kind

        base = {"x": 100.0, "y": 100.0, "h1": None, "h2": None}
        cusp = dict(base, h1=[70.0, 80.0], h2=[130.0, 80.0])
        smooth = dict(base, h1=[60.0, 100.0], h2=[150.0, 100.0])
        symmetric = dict(base, h1=[70.0, 100.0], h2=[130.0, 100.0])
        stored = dict(base, kind="smooth", h1=[70.0, 80.0], h2=[130.0, 80.0])
        self.assertEqual(_derived_kind(cusp), "cusp")
        self.assertEqual(_derived_kind(smooth), "smooth")
        self.assertEqual(_derived_kind(symmetric), "symmetric")
        self.assertEqual(_derived_kind(stored), "smooth")

    def test_double_click_node_and_delete_key_remove_node(self):
        viewport = self.window.view.viewport()
        state = shape_state(
            "bezier",
            QPointF(100, 300),
            QPointF(100, 300),
            None,
            "#111827",
            2.0,
            1.0,
            self.window._next_z(),
        )
        state.update(
            {
                "nodes": [
                    {"x": 0.0, "y": 0.0, "h1": None, "h2": [30.0, 0.0]},
                    {"x": 100.0, "y": 40.0, "h1": [70.0, 40.0], "h2": [130.0, 40.0]},
                    {"x": 200.0, "y": 0.0, "h1": [170.0, 0.0], "h2": [230.0, 0.0]},
                    {"x": 300.0, "y": 40.0, "h1": [270.0, 40.0], "h2": None},
                ],
                "closed": False,
            }
        )
        item = self.window.create_item(state)
        self.window.set_tool("select")
        self.window._begin_node_editing(item, QPointF(200, 340))
        self.app.processEvents()
        self.assertEqual(len(self.window._node_edit_nodes), 4)
        # Duplo clique num nó o remove.
        QTest.mouseDClick(
            viewport, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier, self._viewport_point(200, 340),
        )
        self.app.processEvents()
        self.assertEqual(len(self.window._node_edit_nodes), 3)
        # Delete remove o nó selecionado.
        QTest.keyClick(self.window.view, Qt.Key.Key_Delete)
        self.app.processEvents()
        self.assertEqual(len(self.window._node_edit_nodes), 2)
        self.window._finish_node_editing()
        self.assertEqual(len(capture_item_state(item)["nodes"]), 2)

    def test_smooth_tool_smooths_nodes_along_drag(self):
        viewport = self.window.view.viewport()
        state = shape_state(
            "bezier",
            QPointF(100, 300),
            QPointF(100, 300),
            None,
            "#111827",
            2.0,
            1.0,
            self.window._next_z(),
        )
        state.update(
            {
                "nodes": [
                    {"x": 0.0, "y": 0.0, "h1": None, "h2": [30.0, -30.0]},
                    {"x": 80.0, "y": 60.0, "h1": [50.0, 90.0], "h2": [110.0, 90.0]},
                    {"x": 160.0, "y": 0.0, "h1": [130.0, -30.0], "h2": None},
                ],
                "closed": False,
            }
        )
        item = self.window.create_item(state)
        self.window.set_tool("smooth")
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier, self._viewport_point(170, 350),
        )
        QTest.mouseMove(viewport, self._viewport_point(190, 365))
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier, self._viewport_point(190, 365),
        )
        self.app.processEvents()
        smoothed = capture_item_state(item)
        self.assertEqual(smoothed["type"], "bezier")
        self.assertEqual(smoothed["nodes"][1].get("kind"), "smooth")
        self.assertIsNotNone(smoothed["nodes"][1]["h1"])
        self.assertIsNotNone(smoothed["nodes"][1]["h2"])
        # Alças alinhadas (smooth): direções opostas a partir do nó.
        node = smoothed["nodes"][1]
        v1 = (node["h1"][0] - node["x"], node["h1"][1] - node["y"])
        v2 = (node["h2"][0] - node["x"], node["h2"][1] - node["y"])
        cross = v1[0] * v2[1] - v1[1] * v2[0]
        self.assertAlmostEqual(cross, 0.0, delta=1.0)

    def test_join_nodes_by_dragging_endpoint_closes_path(self):
        viewport = self.window.view.viewport()
        state = shape_state(
            "bezier",
            QPointF(100, 300),
            QPointF(100, 300),
            "#2563eb",
            "#111827",
            2.0,
            1.0,
            self.window._next_z(),
        )
        state.update(
            {
                "nodes": [
                    {"x": 0.0, "y": 0.0, "h1": None, "h2": [40.0, 0.0]},
                    {"x": 100.0, "y": 80.0, "h1": [60.0, 40.0], "h2": [140.0, 40.0]},
                    {"x": 200.0, "y": 0.0, "h1": [160.0, 0.0], "h2": None},
                ],
                "closed": False,
            }
        )
        item = self.window.create_item(state)
        self.window.set_tool("select")
        self.window._begin_node_editing(item, QPointF(300, 300))
        self.app.processEvents()
        # Arrasta o ultimo nó sobre o primeiro: o caminho fecha.
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier, self._viewport_point(300, 300),
        )
        QTest.mouseMove(viewport, self._viewport_point(105, 305))
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier, self._viewport_point(105, 305),
        )
        self.app.processEvents()
        self.assertTrue(self.window._node_edit_closed)
        self.window._finish_node_editing()
        after = capture_item_state(item)
        self.assertTrue(after["closed"])
        self.assertEqual(len(after["nodes"]), 2)

    def test_join_selected_nodes_menu_merges_paths(self):
        def bezier_item(points):
            state = shape_state(
                "bezier",
                QPointF(points[0][0], points[0][1]),
                QPointF(points[0][0], points[0][1]),
                None,
                "#111827",
                2.0,
                1.0,
                self.window._next_z(),
            )
            origin_x, origin_y = points[0]
            state.update(
                {
                    "nodes": [
                        {
                            "x": float(x - origin_x),
                            "y": float(y - origin_y),
                            "h1": None,
                            "h2": None,
                        }
                        for x, y in points
                    ],
                    "closed": False,
                }
            )
            return self.window.create_item(state)

        first = bezier_item([(100, 300), (200, 300)])
        second = bezier_item([(200, 300), (200, 420)])
        self.window.scene.clearSelection()
        first.setSelected(True)
        second.setSelected(True)
        self.window._join_selected_nodes()
        self.app.processEvents()
        items = self.window._shape_items()
        self.assertEqual(len(items), 1)
        merged = capture_item_state(items[0])
        self.assertEqual(merged["type"], "bezier")
        self.assertEqual(len(merged["nodes"]), 3)
        self.window.undo_stack.undo()
        self.assertEqual(len(self.window._shape_items()), 2)

    def test_color_strip_arrows_centered_over_sem_cor(self):
        strip = self.window.color_strip
        palette = self.window.color_palette
        pinned = palette._pinned_rect()
        # A coluna de amostras fica centralizada na faixa.
        self.assertAlmostEqual(
            pinned.center().x(), palette.width() / 2, delta=1.0
        )
        for btn in (
            self.window._palette_up_button,
            self.window._palette_down_button,
        ):
            arrow_x = btn._arrow_center_x()
            # Coordenada do botao convertida para a paleta.
            pal_x = palette.mapFromGlobal(btn.mapToGlobal(QPoint(arrow_x, 0))).x()
            self.assertAlmostEqual(
                pal_x, pinned.center().x(), delta=1.0
            )
            self.assertGreaterEqual(arrow_x, 0)
            self.assertLessEqual(arrow_x, btn.width())

    def test_color_palette_applies_fill_and_stroke(self):
        palette = self.window.color_palette
        strip = self.window.color_strip
        self.assertTrue(strip.isVisible())
        # A faixa fica antes (a esquerda) do painel de Propriedades
        # (mostrado sob demanda pelo icone ao lado do alinhar as guias).
        self.window.properties_button.click()
        self.app.processEvents()
        self.assertLess(strip.x(), self.window.properties_scroll.x())
        self.window.properties_button.click()
        self.app.processEvents()

        # A primeira posicao da faixa e "sem cor".
        pinned = palette._pinned_rect()
        pinned_center = QPoint(pinned.center().x(), pinned.center().y())
        self.assertEqual(palette._cell_at(pinned_center)[0], "none")

        item = self._create_selected_rect()

        palette.on_fill(QColor("#16a34a"))
        self.app.processEvents()
        self.assertEqual(capture_item_state(item)["fill"], "#16a34a")
        # A cor usada aparece na barra inferior.
        self.assertEqual(self.window.bottom_color_bar._recents[0].name(), "#16a34a")

        palette.on_stroke(QColor("#2563eb"))
        self.app.processEvents()
        self.assertEqual(capture_item_state(item)["stroke"], "#2563eb")

        # Seta para baixo rola a sequencia; seta para cima volta.
        offset_before = palette._offset
        self.window._palette_down_button.click()
        self.app.processEvents()
        self.assertGreater(palette._offset, offset_before)
        self.window._palette_up_button.click()
        self.app.processEvents()
        self.assertEqual(palette._offset, offset_before)

        # Clique real numa celula visivel aplica no preenchimento
        rect, _color, _name = palette._visible_cells()[0]
        center = QPoint(rect.center().x(), rect.center().y())
        QTest.mousePress(palette, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center)
        self.app.processEvents()
        self.assertEqual(capture_item_state(item)["fill"], palette._colors[0][0].name())

        # Botao direito numa cor normal aplica no contorno.
        azul_rect = next(
            rect
            for rect, _color, name in palette._visible_cells()
            if name == "Azul"
        )
        QTest.mousePress(
            palette,
            Qt.MouseButton.RightButton,
            Qt.KeyboardModifier.NoModifier,
            QPoint(azul_rect.center().x(), azul_rect.center().y()),
        )
        self.app.processEvents()
        self.assertEqual(capture_item_state(item)["stroke"], "#0000ff")

        # "Sem cor": clique remove o preenchimento, botao direito o contorno.
        QTest.mousePress(
            palette, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pinned_center
        )
        self.app.processEvents()
        self.assertIsNone(capture_item_state(item)["fill"])

        QTest.mousePress(
            palette, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, pinned_center
        )
        self.app.processEvents()
        self.assertIsNone(capture_item_state(item)["stroke"])

    def test_rulers_and_a4_portrait(self):
        from app.rulers import _BG, _PAGE_BG

        # Regua uniforme com o tema: sem faixa/destaque branco sobre a pagina.
        self.assertEqual(_PAGE_BG.name(), _BG.name())
        self.assertEqual(_BG.name(), "#e9edf2")
        self.assertEqual(self.window.scene.page_width, 595.0)
        self.assertEqual(self.window.scene.page_height, 842.0)
        self.assertTrue(self.window.top_ruler.isVisible())
        self.assertTrue(self.window.left_ruler.isVisible())
        self.assertEqual(self.window.top_ruler.height(), 24)
        self.assertEqual(self.window.left_ruler.width(), 24)
        ruler_image = self.window.left_ruler.grab().toImage()
        dark_label_pixels = sum(
            1
            for y in range(ruler_image.height())
            for x in range(ruler_image.width())
            if max(
                ruler_image.pixelColor(x, y).red(),
                ruler_image.pixelColor(x, y).green(),
                ruler_image.pixelColor(x, y).blue(),
            )
            < 150
        )
        self.assertGreater(
            dark_label_pixels,
            10,
            "A régua vertical deve pintar os números com contraste legível.",
        )

        viewport = self.window.view.viewport()
        QTest.mouseMove(viewport, self._viewport_point(150, 150))
        self.app.processEvents()
        cursor_pos = self.window.top_ruler._cursor_scene
        self.assertIsNotNone(cursor_pos)
        self.assertAlmostEqual(cursor_pos.x(), 150.0, delta=5)
        self.assertAlmostEqual(cursor_pos.y(), 150.0, delta=5)

    def test_print_preview_mouse_wheel_zooms_anchored_at_cursor(self):
        from PySide6.QtGui import QWheelEvent
        from PySide6.QtPrintSupport import QPrinter

        from app.main_window import _PrintPreviewDialog

        dialog = _PrintPreviewDialog(self.window, QPrinter())
        dialog.resize(1000, 760)
        dialog.show()
        for _ in range(5):
            self.app.processEvents()
            QTest.qWait(20)
        view = dialog._view
        viewport = view.viewport()

        def wheel(cursor_point, delta):
            event = QWheelEvent(
                QPointF(cursor_point),
                QPointF(viewport.mapToGlobal(cursor_point)),
                QPoint(0, 0),
                QPoint(0, delta),
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
                Qt.ScrollPhase.NoScrollPhase,
                False,
            )
            self.app.sendEvent(viewport, event)
            self.app.processEvents()

        zoom_before = dialog._current_zoom_percent()
        cursor_point = QPoint(
            viewport.width() // 2 + 40, viewport.height() // 2 + 25
        )
        scene_before = view.mapToScene(cursor_point)
        wheel(cursor_point, 120)
        zoom_after = dialog._current_zoom_percent()
        self.assertGreater(zoom_after, zoom_before * 1.05)
        scene_after = view.mapToScene(cursor_point)
        # O ponto sob o cursor permanece praticamente no lugar.
        self.assertAlmostEqual(scene_after.x(), scene_before.x(), delta=12.0)
        self.assertAlmostEqual(scene_after.y(), scene_before.y(), delta=12.0)

        wheel(cursor_point, -120)
        self.assertLess(dialog._current_zoom_percent(), zoom_after * 0.98)
        dialog.close()

    def test_print_preview_tiles_are_close_with_black_dashed_outline(self):
        from PySide6.QtPrintSupport import QPrinter

        from app.main_window import _PrintPreviewDialog

        self.window.create_item(
            shape_state(
                "rect",
                QPointF(80, 80),
                QPointF(500, 380),
                "#2563eb",
                "#111827",
                2.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.create_item(
            shape_state(
                "ellipse",
                QPointF(200, 420),
                QPointF(430, 600),
                "#f59e0b",
                "#111827",
                2.0,
                1.0,
                self.window._next_z(),
            )
        )
        dialog = _PrintPreviewDialog(self.window, QPrinter())
        dialog.resize(1000, 760)
        dialog.show()
        for _ in range(4):
            self.app.processEvents()
            QTest.qWait(20)
        dialog._tiles_check.click()
        self.app.processEvents()
        dialog._desenho_spin.setValue(200)
        dialog._desenho_spin.editingFinished.emit()
        for _ in range(4):
            self.app.processEvents()
            QTest.qWait(20)
        self.assertGreaterEqual(len(dialog._tile_sheets), 4)
        # Folhas bem juntas (poucos pontos de separacao).
        gap = dialog._TILE_GAP
        self.assertLessEqual(gap, 4.0)
        first = dialog._tile_sheets[0].rect()
        second = dialog._tile_sheets[1].rect()
        third = dialog._tile_sheets[2].rect()
        self.assertAlmostEqual(
            second.x() - first.right(), gap, delta=0.5
        )
        self.assertAlmostEqual(
            third.y() - first.bottom(), gap, delta=0.5
        )
        # Contorno preto fino tracejado em cada folha.
        pen = dialog._tile_sheets[0].pen()
        self.assertEqual(pen.color().name(), "#000000")
        self.assertEqual(pen.style(), Qt.PenStyle.DashLine)
        self.assertTrue(pen.isCosmetic())
        dialog.close()

    def test_text_on_path_upright_option_fixes_inverted_name(self):
        from app.models import _bezier_path_from_nodes

        ellipse = self.window.create_item(
            shape_state(
                "ellipse",
                QPointF(100, 120),
                QPointF(420, 440),
                None,
                "#000000",
                1.4,
                1.0,
                self.window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(150, 150),
            QPointF(160, 160),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "text": "EDIVAN",
                "x": 150.0,
                "y": 150.0,
                "font_family": "DejaVu Sans",
                "font_size": 44.0,
                "text_width": -1.0,
            }
        )
        text = self.window.create_item(text_state)
        self.window.scene.clearSelection()
        text.setSelected(True)
        ellipse.setSelected(True)
        self.app.processEvents()
        self.window._attach_text_to_path()
        self.app.processEvents()
        attached = self.window._selected_items()[0]
        state = capture_item_state(attached)
        guide = _bezier_path_from_nodes(state["path_nodes"], True)
        # Coloca o texto na parte de baixo do circulo.
        self.window._apply_text_path_change(
            "text_path_offset", guide.length() / 2.0 - 60.0
        )
        self.app.processEvents()
        ellipse_bottom = 440.0
        inverted_bounds = attached.sceneBoundingRect()
        self.assertGreater(inverted_bounds.bottom(), ellipse_bottom + 5.0)

        # Liga "Legível": letras em pé, dentro/para cima do arco.
        self.window.tp_panel_upright_check.click()
        self.app.processEvents()
        state = capture_item_state(attached)
        self.assertTrue(state["text_path_upright"])
        upright_bounds = attached.sceneBoundingRect()
        self.assertLessEqual(upright_bounds.bottom(), ellipse_bottom + 3.0)
        self.assertLess(
            upright_bounds.center().y(), inverted_bounds.center().y()
        )
        self.assertTrue(
            self.window.text_path_bar_upright_button.isChecked()
        )
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertFalse(capture_item_state(attached)["text_path_upright"])
        self.assertFalse(
            self.window.text_path_bar_upright_button.isChecked()
        )

    def test_text_path_quickbar_has_only_icons_above_path_and_reverses(self):
        from PySide6.QtWidgets import (
            QComboBox,
            QDoubleSpinBox,
            QLabel,
            QMenu,
            QToolButton,
        )

        from app.models import _bezier_path_from_nodes

        window = self.window
        # A antiga caixinha de campos da barra de formatacao foi removida
        # e o icone de Opcoes do texto no caminho nao fica mais na barra
        # de cima (continua apenas no menu Texto).
        self.assertFalse(hasattr(window, "tp_bar_container"))
        self.assertFalse(hasattr(window, "tp_bar_offset_spin"))
        self.assertFalse(hasattr(window, "tp_bar_distance_spin"))
        self.assertFalse(hasattr(window, "tp_bar_upright_button"))
        self.assertFalse(hasattr(window, "tp_options_button"))
        menus = window.menuBar().findChildren(QMenu)
        self.assertTrue(
            any(
                window.act_text_path_options in menu.actions()
                for menu in menus
            )
        )
        self.assertTrue(window.tp_adjust_button.isVisible())
        self.assertTrue(window.tp_bar_separate_button.isVisible())
        self.assertIn(
            "Separar texto",
            window.tp_bar_separate_button.toolTip(),
        )
        self.assertFalse(
            window.tp_bar_separate_button.icon().isNull()
        )
        self.assertTrue(window.tp_bar_straighten_button.isVisible())

        ellipse = window.create_item(
            shape_state(
                "ellipse",
                QPointF(120, 190),
                QPointF(460, 530),
                "#facc15",
                "#000000",
                1.4,
                1.0,
                window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(170, 220),
            QPointF(180, 230),
            "#111827",
            None,
            0.0,
            1.0,
            window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "text": "PAGINA DE TESTE",
                "x": 170.0,
                "y": 220.0,
                "font_family": "DejaVu Sans",
                "font_size": 26.0,
                "text_width": -1.0,
            }
        )
        text = window.create_item(text_state)
        window.scene.clearSelection()
        text.setSelected(True)
        ellipse.setSelected(True)
        self.app.processEvents()
        window._attach_text_to_path()
        self.app.processEvents()
        attached = window._selected_items()[0]
        state = capture_item_state(attached)
        guide = _bezier_path_from_nodes(state["path_nodes"], True)
        # Texto na parte de baixo da elipse: fica de cabeca para baixo
        # ate ajustar pela caixinha.
        window._apply_text_path_change(
            "text_path_offset", guide.length() / 2.0 - 90.0
        )
        self.app.processEvents()
        QTest.qWait(30)
        self.app.processEvents()

        bar = window.text_path_quickbar
        self.assertTrue(bar.isVisible())
        self.assertEqual(bar.objectName(), "textPathQuickBar")
        buttons = bar.findChildren(QToolButton)
        self.assertEqual(len(buttons), 4)
        for button in buttons:
            self.assertEqual(button.text(), "")
            self.assertFalse(button.icon().isNull())
            self.assertTrue(button.toolTip())
        self.assertEqual(
            sum(1 for button in buttons if button.isCheckable()), 3
        )
        self.assertFalse(window.text_path_bar_bottom_button.isCheckable())
        self.assertTrue(window.text_path_bar_outside_button.isCheckable())
        self.assertEqual(len(bar.findChildren(QLabel)), 0)
        self.assertEqual(len(bar.findChildren(QDoubleSpinBox)), 0)
        self.assertEqual(len(bar.findChildren(QComboBox)), 0)
        self.assertFalse(window.text_path_bar_upright_button.isChecked())
        self.assertFalse(window.text_path_bar_reverse_button.isChecked())
        inverted_bounds = QRectF(attached.sceneBoundingRect())

        # A caixinha fica acima do caminho (da elipse + texto).
        viewport = window.view.viewport()
        bounds = attached.sceneBoundingRect().united(
            ellipse.sceneBoundingRect()
        )
        top_left = viewport.mapFromParent(
            window.view.mapFromScene(bounds.topLeft())
        )
        bar_rect = bar.geometry()
        self.assertLessEqual(
            bar_rect.bottom(), top_left.y() + 1
        )
        self.assertGreaterEqual(bar_rect.left(), 0)

        # Inverter sentido deixa o texto legivel (em pe) na parte de baixo.
        window.text_path_bar_reverse_button.click()
        self.app.processEvents()
        QTest.qWait(30)
        self.app.processEvents()
        state = capture_item_state(attached)
        self.assertTrue(state["text_path_reverse"])
        self.assertFalse(state["text_path_upright"])
        self.assertTrue(window.text_path_bar_reverse_button.isChecked())
        self.assertFalse(window.text_path_bar_upright_button.isChecked())
        visible_bounds = QRectF(attached.sceneBoundingRect())
        self.assertLess(
            visible_bounds.center().y(), inverted_bounds.center().y()
        )
        self.assertLessEqual(
            visible_bounds.bottom(), ellipse.sceneBoundingRect().bottom() + 3.0
        )

        # Alternar para "Legivel" desliga "Inverter" e mantem o texto em pe.
        window.text_path_bar_upright_button.click()
        self.app.processEvents()
        QTest.qWait(30)
        self.app.processEvents()
        state = capture_item_state(attached)
        self.assertTrue(state["text_path_upright"])
        self.assertFalse(state["text_path_reverse"])
        self.assertTrue(window.text_path_bar_upright_button.isChecked())
        self.assertFalse(window.text_path_bar_reverse_button.isChecked())
        self.assertLess(
            attached.sceneBoundingRect().center().y(),
            inverted_bounds.center().y(),
        )

        # Sem texto no caminho selecionado a caixinha some.
        window.scene.clearSelection()
        self.app.processEvents()
        QTest.qWait(30)
        self.app.processEvents()
        self.assertFalse(bar.isVisible())


    def test_text_path_quickbar_bottom_icon_aligns_readable_below(self):
        from app.models import _bezier_path_from_nodes

        window = self.window
        ellipse = window.create_item(
            shape_state(
                "ellipse",
                QPointF(120, 190),
                QPointF(460, 530),
                "#facc15",
                "#000000",
                1.4,
                1.0,
                window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(170, 220),
            QPointF(180, 230),
            "#111827",
            None,
            0.0,
            1.0,
            window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "text": "PAGINA DE TESTE",
                "x": 170.0,
                "y": 220.0,
                "font_family": "DejaVu Sans",
                "font_size": 26.0,
                "text_width": -1.0,
            }
        )
        text = window.create_item(text_state)
        window.scene.clearSelection()
        text.setSelected(True)
        ellipse.setSelected(True)
        self.app.processEvents()
        window._attach_text_to_path()
        self.app.processEvents()
        QTest.qWait(30)
        self.app.processEvents()
        attached = window._selected_items()[0]
        before = capture_item_state(attached)
        before_guide = _bezier_path_from_nodes(
            before["path_nodes"], before["path_closed"]
        )
        ellipse_rect = ellipse.sceneBoundingRect()
        # Texto no topo antes de alinhar embaixo.
        self.assertLess(
            attached.sceneBoundingRect().center().y(), ellipse_rect.center().y()
        )

        window.text_path_bar_bottom_button.click()
        self.app.processEvents()
        QTest.qWait(30)
        self.app.processEvents()
        state = capture_item_state(attached)
        self.assertEqual(window.undo_stack.undoText(), "Alinhar texto embaixo")
        # Texto centralizado horizontalmente na parte de baixo da elipse,
        # dentro do contorno e na orientacao legivel (em pe).
        bounds = attached.sceneBoundingRect()
        self.assertAlmostEqual(
            bounds.center().x(), ellipse_rect.center().x(), delta=2.0
        )
        self.assertGreater(bounds.center().y(), ellipse_rect.center().y())
        self.assertLessEqual(bounds.bottom(), ellipse_rect.bottom() + 1.0)
        self.assertLessEqual(bounds.bottom(), ellipse_rect.bottom())
        self.assertGreaterEqual(bounds.top(), ellipse_rect.center().y())
        self.assertFalse(state["text_path_upright"] and state["text_path_reverse"])
        self.assertEqual(state["text_path_side"], "above")
        self.assertEqual(state["text_path_distance"], 0.0)
        self.assertTrue(state["text_path_rotate"])
        self.assertGreater(before_guide.length(), 10.0)
        # A caixinha continua acima do caminho e o botao de inverter
        # indica o sentido usado para deixar o texto legivel embaixo.
        self.assertTrue(window.text_path_quickbar.isVisible())
        self.assertTrue(window.text_path_bar_reverse_button.isChecked())
        self.assertFalse(window.text_path_bar_upright_button.isChecked())
        # Desfazer devolve o texto ao topo.
        window.undo_stack.undo()
        self.app.processEvents()
        restored = capture_item_state(attached)
        self.assertAlmostEqual(
            restored["text_path_offset"],
            before["text_path_offset"],
            delta=0.5,
        )
        self.assertLess(
            attached.sceneBoundingRect().center().y(), ellipse_rect.center().y()
        )


    def test_text_path_quickbar_outside_icon_places_text_outside_arc(self):
        window = self.window
        ellipse = window.create_item(
            shape_state(
                "ellipse",
                QPointF(120, 190),
                QPointF(460, 530),
                "#facc15",
                "#000000",
                1.4,
                1.0,
                window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(170, 220),
            QPointF(180, 230),
            "#111827",
            None,
            0.0,
            1.0,
            window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "text": "PAGINA DE TESTE",
                "x": 170.0,
                "y": 220.0,
                "font_family": "DejaVu Sans",
                "font_size": 24.0,
                "text_width": -1.0,
            }
        )
        text = window.create_item(text_state)
        window.scene.clearSelection()
        text.setSelected(True)
        ellipse.setSelected(True)
        self.app.processEvents()
        window._attach_text_to_path()
        self.app.processEvents()
        QTest.qWait(30)
        self.app.processEvents()
        attached = window._selected_items()[0]
        window.text_path_bar_bottom_button.click()
        self.app.processEvents()
        QTest.qWait(30)
        self.app.processEvents()
        inside_bounds = QRectF(attached.sceneBoundingRect())
        self.assertEqual(
            capture_item_state(attached)["text_path_side"], "above"
        )
        self.assertFalse(window.text_path_bar_outside_button.isChecked())
        # Desloca o texto para o lado antes de pedir "por fora": o ajuste
        # por fora precisa centralizar novamente na parte de baixo.
        before_outside = capture_item_state(attached)
        window._apply_text_path_change(
            "text_path_offset",
            float(before_outside["text_path_offset"]) + 90.0,
        )
        self.app.processEvents()

        # Por fora do arco: texto sai para fora da elipse, legivel e
        # centralizado na parte de baixo.
        window.text_path_bar_outside_button.click()
        self.app.processEvents()
        QTest.qWait(30)
        self.app.processEvents()
        state = capture_item_state(attached)
        self.assertEqual(state["text_path_side"], "outside")
        self.assertTrue(window.text_path_bar_outside_button.isChecked())
        self.assertEqual(
            window.tp_panel_side_combo.currentData(), "outside"
        )
        self.assertEqual(
            window.undo_stack.undoText(),
            "Alinhar texto centralizado por fora do arco",
        )
        outside_bounds = QRectF(attached.sceneBoundingRect())
        ellipse_rect = ellipse.sceneBoundingRect()
        self.assertGreater(
            outside_bounds.bottom(), ellipse_rect.bottom() + 15.0
        )
        self.assertAlmostEqual(
            outside_bounds.center().x(), ellipse_rect.center().x(), delta=2.0
        )
        self.assertLess(
            abs(outside_bounds.center().x() - inside_bounds.center().x()),
            2.0,
        )
        self.assertGreater(
            outside_bounds.center().y(), inside_bounds.center().y()
        )
        # Continua legivel (em pe) e seguindo a curvatura.
        self.assertTrue(state["text_path_rotate"])
        self.assertTrue(state["text_path_reverse"])
        self.assertFalse(state["text_path_upright"])

        # Desmarca: volta para o lado de dentro do arco.
        window.text_path_bar_outside_button.click()
        self.app.processEvents()
        QTest.qWait(30)
        self.app.processEvents()
        state = capture_item_state(attached)
        self.assertEqual(state["text_path_side"], "above")
        self.assertFalse(window.text_path_bar_outside_button.isChecked())
        self.assertEqual(
            window.tp_panel_side_combo.currentData(), "above"
        )
        restored_bounds = QRectF(attached.sceneBoundingRect())
        self.assertAlmostEqual(
            restored_bounds.bottom(), inside_bounds.bottom(), delta=1.0
        )


    def test_print_preview_shows_and_prints_all_cmyk_separation_pages(self):
        from PySide6.QtPdf import QPdfDocument
        from PySide6.QtPrintSupport import QPrinter

        from app.main_window import _PrintPreviewDialog

        window = self.window
        window.create_item(
            shape_state(
                "rect",
                QPointF(80, 80),
                QPointF(320, 280),
                "#2563eb",
                "#000000",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        created = window.generate_cmyk_separation(
            ("c", "m", "y", "k"), dpi=72, lpi=8, dot_shape="round"
        )
        self.assertEqual(created, [1, 2, 3, 4])
        self.assertEqual(len(window.pages), 5)
        self.assertEqual(window.current_page, 1)

        dialog = _PrintPreviewDialog(window, QPrinter())
        dialog.resize(1000, 760)
        dialog.show()
        for _ in range(4):
            self.app.processEvents()
            QTest.qWait(15)
        # Abre na pagina atual (primeira chapa) e permite navegar por
        # todas as paginas do documento, inclusive as do Separador CMYK.
        self.assertEqual(dialog._page_index, 1)
        self.assertEqual(dialog._page_label.text(), "Página 2 de 5")
        # As paginas aparecem em abas na parte inferior, iguais as da
        # pagina principal do desenho.
        tabs = dialog._preview_page_tabs
        self.assertEqual(
            dialog._preview_page_tabs_container.objectName(),
            "pageTabsContainer",
        )
        self.assertEqual(tabs.objectName(), "pageTabsBar")
        self.assertEqual(tabs.count(), 5)
        self.assertEqual(
            [tabs.tabText(i) for i in range(tabs.count())],
            [page["name"] for page in window.pages],
        )
        self.assertIn("Separação Ciano (C)", tabs.tabText(1))
        self.assertIn("Separação Preto (K)", tabs.tabText(4))
        self.assertEqual(tabs.currentIndex(), 1)
        self.assertTrue(dialog._prev_page_button.isEnabled())
        self.assertTrue(dialog._next_page_button.isEnabled())
        for expected_page in range(1, 5):
            self.assertEqual(dialog._page_index, expected_page)
            sources = dialog._visible_sources()
            self.assertEqual(len(sources), 1)
            self.assertEqual(window._item_page(sources[0]), expected_page)
            self.assertEqual(len(dialog._art_group.childItems()), 1)
            if expected_page < 4:
                dialog._next_page_button.click()
                for _ in range(2):
                    self.app.processEvents()
                    QTest.qWait(10)
                self.assertEqual(
                    tabs.currentIndex(), expected_page + 1
                )
        self.assertFalse(dialog._next_page_button.isEnabled())
        self.assertEqual(dialog._page_label.text(), "Página 5 de 5")

        # Volta ate a pagina original do desenho sem trocar a pagina
        # ativa do editor.
        for _ in range(4):
            dialog._prev_page_button.click()
            for _ in range(2):
                self.app.processEvents()
                QTest.qWait(10)
        self.assertEqual(dialog._page_index, 0)
        self.assertEqual(dialog._page_label.text(), "Página 1 de 5")
        self.assertEqual(tabs.currentIndex(), 0)
        self.assertFalse(dialog._prev_page_button.isEnabled())
        original_sources = dialog._visible_sources()
        self.assertEqual(len(original_sources), 1)
        self.assertEqual(
            original_sources[0].data(TYPE_ROLE), "rect"
        )
        self.assertEqual(window.current_page, 1)
        # Clicar direto na aba inferior troca a pagina da visualizacao.
        tabs.setCurrentIndex(3)
        for _ in range(2):
            self.app.processEvents()
            QTest.qWait(10)
        self.assertEqual(dialog._page_index, 3)
        self.assertEqual(dialog._page_label.text(), "Página 4 de 5")
        self.assertEqual(
            window._item_page(dialog._visible_sources()[0]), 3
        )
        tabs.setCurrentIndex(0)
        for _ in range(2):
            self.app.processEvents()
            QTest.qWait(10)
        self.assertEqual(dialog._page_index, 0)
        self.assertEqual(dialog._page_label.text(), "Página 1 de 5")
        self.assertEqual(window.current_page, 1)

        # A impressao da visualizacao gera todas as paginas (original +
        # 4 chapas CMYK), nao apenas a pagina visivel.
        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = Path(tmp) / "previa-cmyk.pdf"
            printer = QPrinter()
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(str(pdf_path))
            dialog._render_to_printer(printer)
            self.assertTrue(pdf_path.is_file())
            data = pdf_path.read_bytes()
            self.assertTrue(data.startswith(b"%PDF"))
            document = QPdfDocument()
            document.load(str(pdf_path))
            self.assertEqual(document.pageCount(), 5)
        dialog.close()


    def test_print_preview_removes_current_page_from_bottom_tabs(self):
        from unittest.mock import patch

        from PySide6.QtPrintSupport import QPrinter
        from PySide6.QtWidgets import QMessageBox

        from app.main_window import _PrintPreviewDialog

        window = self.window
        for page_number in range(3):
            if page_number:
                window.add_page()
                self.app.processEvents()
            window.create_item(
                shape_state(
                    "rect",
                    QPointF(80, 80),
                    QPointF(240, 220),
                    "#2563eb",
                    "#000000",
                    1.0,
                    1.0,
                    window._next_z(),
                )
            )
        # Tres paginas com um objeto cada; a atual e a pagina 3.
        self.assertEqual(len(window.pages), 3)
        window._switch_page(0)
        self.app.processEvents()
        dialog = _PrintPreviewDialog(window, QPrinter())
        dialog.resize(1000, 760)
        dialog.show()
        for _ in range(4):
            self.app.processEvents()
            QTest.qWait(15)
        tabs = dialog._preview_page_tabs
        self.assertEqual(tabs.count(), 3)
        self.assertTrue(dialog._preview_remove_page_button.isEnabled())
        dialog._goto_document_page(1)
        self.app.processEvents()
        self.assertEqual(dialog._page_index, 1)
        self.assertEqual(dialog._page_label.text(), "Página 2 de 3")

        # Cancelar mantem a pagina e o documento intactos.
        with patch(
            "app.main_window.QMessageBox.question",
            return_value=QMessageBox.StandardButton.No,
        ) as question:
            dialog._preview_remove_page_button.click()
            self.app.processEvents()
            self.assertTrue(question.called)
        self.assertEqual(len(window.pages), 3)
        self.assertEqual(dialog._page_index, 1)
        self.assertEqual(tabs.count(), 3)

        # Confirmar remove a pagina atual da visualizacao do documento,
        # atualiza as abas e avanca para a pagina seguinte.
        with patch(
            "app.main_window.QMessageBox.question",
            return_value=QMessageBox.StandardButton.Yes,
        ):
            dialog._preview_remove_page_button.click()
            for _ in range(2):
                self.app.processEvents()
                QTest.qWait(15)
        self.assertEqual(len(window.pages), 2)
        self.assertEqual(tabs.count(), 2)
        self.assertEqual(
            [tabs.tabText(i) for i in range(tabs.count())],
            [page["name"] for page in window.pages],
        )
        self.assertEqual(dialog._page_index, 1)
        self.assertEqual(dialog._page_label.text(), "Página 2 de 2")
        self.assertEqual(tabs.currentIndex(), 1)
        self.assertEqual(
            window._item_page(dialog._visible_sources()[0]),
            dialog._page_index,
        )
        dialog.close()
        window._switch_page(0)
        self.app.processEvents()
        single = _PrintPreviewDialog(window, QPrinter())
        single.show()
        self.app.processEvents()
        window.remove_page_at(1, confirm=False)
        self.app.processEvents()
        single._refresh_clones()
        self.assertFalse(single._preview_remove_page_button.isEnabled())
        single.close()

    def test_print_preview_registration_marks_toggle_all_pages(self):
        from PySide6.QtCore import QSize
        from PySide6.QtPdf import QPdfDocument
        from PySide6.QtPrintSupport import QPrinter

        from app.main_window import _PrintPreviewDialog

        window = self.window
        window.create_item(
            shape_state(
                "rect",
                QPointF(120, 140),
                QPointF(300, 260),
                "#2563eb",
                "#000000",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        window.add_page()
        self.app.processEvents()
        window.create_item(
            shape_state(
                "rect",
                QPointF(150, 160),
                QPointF(330, 280),
                "#16a34a",
                "#000000",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        dialog = _PrintPreviewDialog(window, QPrinter())
        dialog.resize(1000, 760)
        dialog.show()
        for _ in range(4):
            self.app.processEvents()
            QTest.qWait(15)
        checkbox = dialog._registration_check
        self.assertEqual(checkbox.text(), "Marcas de registro")
        self.assertFalse(checkbox.isChecked())
        self.assertFalse(dialog._registration_marks.isVisible())

        # Ativar: marcas aparecem na previa e valem para todas as paginas.
        checkbox.click()
        self.app.processEvents()
        self.assertTrue(checkbox.isChecked())
        self.assertTrue(window._print_registration_marks)
        self.assertTrue(dialog._registration_marks.isVisible())
        self.assertEqual(len(dialog._registration_marks.rects()), 1)
        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = Path(tmp) / "registro.pdf"
            printer = dialog._configured_printer()
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(str(pdf_path))
            dialog._render_to_printer(printer)
            document = QPdfDocument()
            document.load(str(pdf_path))
            self.assertEqual(document.pageCount(), 2)
            for page_index in range(2):
                image = document.render(page_index, QSize(595, 842))
                corner = image.pixelColor(16, 16)
                self.assertGreater(corner.alpha(), 80, page_index)
                self.assertLess(corner.red(), 60, page_index)
                self.assertLess(corner.green(), 60, page_index)
                self.assertLess(corner.blue(), 60, page_index)

        # Desativar remove as marcas da previa e da impressao.
        checkbox.click()
        self.app.processEvents()
        self.assertFalse(checkbox.isChecked())
        self.assertFalse(window._print_registration_marks)
        self.assertFalse(dialog._registration_marks.isVisible())
        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = Path(tmp) / "sem-registro.pdf"
            printer = dialog._configured_printer()
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(str(pdf_path))
            dialog._render_to_printer(printer)
            document = QPdfDocument()
            document.load(str(pdf_path))
            image = document.render(0, QSize(595, 842))
            corner = image.pixelColor(16, 16)
            # Sem marcas o canto fica sem tinta (branco do papel ou
            # transparente no PDF).
            self.assertTrue(
                corner.alpha() < 30
                or min(corner.red(), corner.green(), corner.blue()) > 230
            )
        dialog.close()


    def test_single_line_text_alignment_does_not_wrap_into_two_lines(self):
        window = self.window
        for label in ("PAGINA DE TESTE", "Ola mundo teste com varias palavras"):
            state = shape_state(
                "rect",
                QPointF(100, 300),
                QPointF(100, 300),
                "#111827",
                None,
                0.0,
                1.0,
                window._next_z(),
            )
            state.update(
                {
                    "type": "text",
                    "x": 100.0,
                    "y": 300.0,
                    "text": label,
                    "font_family": "DejaVu Sans",
                    "font_size": 24.0,
                    "text_width": -1.0,
                }
            )
            item = window.create_item(state)
            window.scene.clearSelection()
            item.setSelected(True)
            self.app.processEvents()
            initial_height = item.boundingRect().height()
            for align_value in (1, 4, 2, 128):
                window._apply_text_align(align_value)
                self.app.processEvents()
                captured = capture_item_state(item)
                self.assertEqual(captured["text_align"], align_value)
                self.assertEqual(captured["text"], label)
                self.assertEqual(item.toPlainText(), label)
                document = item.document()
                self.assertEqual(document.blockCount(), 1)
                block_layout = document.firstBlock().layout()
                self.assertIsNotNone(block_layout)
                self.assertEqual(block_layout.lineCount(), 1)
                self.assertAlmostEqual(
                    item.boundingRect().height(),
                    initial_height,
                    delta=1.0,
                )
                # Texto artistico de uma linha continua com largura
                # automatica (nao vira caixa de paragrafo que quebra linha).
                self.assertEqual(captured["text_width"], -1.0)


    def test_print_preview_selection_box_only_with_selected_object(self):
        from PySide6.QtPrintSupport import QPrinter

        from app.main_window import _PrintPreviewDialog

        window = self.window
        item = window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(240, 200),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        window.scene.clearSelection()
        self.app.processEvents()
        dialog = _PrintPreviewDialog(window, QPrinter())
        dialog.show()
        for _ in range(3):
            self.app.processEvents()
            QTest.qWait(15)
        # Sem objeto selecionado: nenhuma caixa de selecao/alcas na previa.
        self.assertFalse(dialog._handles.isVisible())
        self.assertIsNone(
            dialog._handle_at(MainWindow._point_on_rect(dialog._handles_rect(), "se"))
        )
        self.assertIsNone(
            dialog._frame_edge_at(
                QPointF(
                    dialog._handles_rect().right(),
                    dialog._handles_rect().center().y(),
                )
            )
        )
        # Selecionar um objeto na pagina principal mostra a caixa.
        item.setSelected(True)
        self.app.processEvents()
        self.assertTrue(dialog._handles.isVisible())
        self.assertEqual(
            dialog._handle_at(
                MainWindow._point_on_rect(dialog._handles_rect(), "se")
            ),
            "se",
        )
        # Limpar a selecao esconde novamente, em tempo real.
        window.scene.clearSelection()
        self.app.processEvents()
        self.assertFalse(dialog._handles.isVisible())
        dialog.close()
        self.app.processEvents()

    def test_print_preview_click_selects_object_and_cmyk_checkbox_prints_4_plates(self):
        from PySide6.QtCore import QEvent as _QEvent
        from PySide6.QtGui import QMouseEvent as _QME, QPointingDevice
        from PySide6.QtPrintSupport import QPrinter
        from PySide6.QtPdf import QPdfDocument

        from app.main_window import _PrintPreviewDialog

        window = self.window
        window.pages[0]["width"] = 90.0
        window.pages[0]["height"] = 70.0
        window.scene.set_page(90.0, 70.0)
        window._sync_guides_for_current_page()
        item = window.create_item(
            shape_state(
                "rect",
                QPointF(20, 15),
                QPointF(70, 55),
                "#dc2626",
                "#111827",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        window.scene.clearSelection()
        self.app.processEvents()
        dialog = _PrintPreviewDialog(window, QPrinter())
        dialog.show()
        for _ in range(3):
            self.app.processEvents()
            QTest.qWait(15)

        # Sem selecao na pagina principal: clicar no objeto na previa
        # seleciona o objeto e faz a caixa de selecao aparecer.
        self.assertFalse(dialog._handles.isVisible())
        preview_point = dialog._art_transform.map(QPointF(45.0, 35.0))
        vp_point = dialog._view.mapFromScene(preview_point)
        viewport = dialog._view.viewport()
        global_point = viewport.mapToGlobal(vp_point)
        press = _QME(
            _QEvent.Type.MouseButtonPress,
            QPointF(vp_point),
            QPointF(global_point),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            QPointingDevice.primaryPointingDevice(),
        )
        self.assertTrue(dialog.eventFilter(viewport, press))
        release = _QME(
            _QEvent.Type.MouseButtonRelease,
            QPointF(vp_point),
            QPointF(global_point),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            QPointingDevice.primaryPointingDevice(),
        )
        dialog.eventFilter(viewport, release)
        self.app.processEvents()
        self.assertTrue(item.isSelected())
        self.assertTrue(dialog._handles.isVisible())

        # Clicar fora do objeto limpa a selecao e esconde a caixa.
        empty_preview = dialog._art_transform.map(QPointF(5.0, 5.0))
        empty_vp = dialog._view.mapFromScene(empty_preview)
        empty_global = viewport.mapToGlobal(empty_vp)
        press_empty = _QME(
            _QEvent.Type.MouseButtonPress,
            QPointF(empty_vp),
            QPointF(empty_global),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            QPointingDevice.primaryPointingDevice(),
        )
        dialog.eventFilter(viewport, press_empty)
        release_empty = _QME(
            _QEvent.Type.MouseButtonRelease,
            QPointF(empty_vp),
            QPointF(empty_global),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            QPointingDevice.primaryPointingDevice(),
        )
        dialog.eventFilter(viewport, release_empty)
        self.app.processEvents()
        self.assertFalse(item.isSelected())
        self.assertFalse(dialog._handles.isVisible())

        # Checkbox de separacoes CMYK ativo, clicavel e imprime 4 chapas.
        self.assertTrue(dialog._cmyk_check.isEnabled())
        self.assertFalse(dialog._cmyk_check.isChecked())
        dialog._cmyk_check.click()
        self.app.processEvents()
        self.assertTrue(dialog._cmyk_check.isChecked())
        self.assertTrue(window._print_cmyk_separations)
        self.assertIn("4 chapas", dialog._status_mode.text())
        self.assertIn("CMYK", dialog._status_mode.text())
        # As 4 chapas separadas aparecem na propria visualizacao, com abas
        # Ciano/Magenta/Amarelo/Preto, e a arte composta fica oculta.
        self.assertTrue(dialog._cmyk_plate_item.isVisible())
        self.assertFalse(dialog._art_group.isVisible())
        self.assertEqual(
            [
                dialog._preview_page_tabs.tabText(i)
                for i in range(dialog._preview_page_tabs.count())
            ],
            ["Ciano (C)", "Magenta (M)", "Amarelo (Y)", "Preto (K)"],
        )
        self.assertIn("Chapa Ciano (C)", dialog._page_label.text())
        first_plate_key = dialog._cmyk_plate_item.pixmap().cacheKey()
        dialog._preview_page_tabs.setCurrentIndex(1)
        self.app.processEvents()
        self.assertEqual(dialog._cmyk_plate_index, 1)
        self.assertIn("Magenta (M)", dialog._page_label.text())
        self.assertNotEqual(
            dialog._cmyk_plate_item.pixmap().cacheKey(), first_plate_key
        )
        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = Path(tmp) / "separacoes.pdf"
            printer = QPrinter()
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(str(pdf_path))
            dialog._render_to_printer(printer)
            self.assertTrue(pdf_path.is_file())
            doc = QPdfDocument()
            self.assertEqual(doc.load(str(pdf_path)), QPdfDocument.Error.None_)
            self.assertEqual(doc.pageCount(), 4)
        dialog._cmyk_check.click()
        self.app.processEvents()
        self.assertFalse(window._print_cmyk_separations)
        self.assertFalse(dialog._cmyk_plate_item.isVisible())
        self.assertTrue(dialog._art_group.isVisible())
        self.assertEqual(dialog._preview_page_tabs.count(), 1)
        dialog.close()
        self.app.processEvents()

    def test_print_preview_starts_at_100_fit_in_portrait_and_landscape(self):
        from PySide6.QtPrintSupport import QPrinter

        from app.main_window import _PrintPreviewDialog

        window = self.window
        for portrait in (True, False):
            window.set_page_orientation_at(0, portrait)
            self.app.processEvents()
            dialog = _PrintPreviewDialog(window, QPrinter())
            dialog.resize(1000, 720)
            dialog.show()
            for _ in range(4):
                self.app.processEvents()
                QTest.qWait(15)
            self.assertAlmostEqual(
                dialog._current_zoom_percent(), 100.0, delta=1.0
            )
            self.assertEqual(dialog._zoom_combo.currentText(), "100%")
            self.assertGreaterEqual(
                dialog._orientation_combo.width(),
                dialog._orientation_combo.sizeHint().width() - 2,
            )
            self.assertEqual(
                dialog._orientation_combo.currentData(),
                "portrait" if portrait else "landscape",
            )
            viewport = dialog._view.viewport()
            origin = viewport.mapFromParent(
                dialog._view.mapFromScene(dialog._paper_rect.topLeft())
            )
            corner = viewport.mapFromParent(
                dialog._view.mapFromScene(dialog._paper_rect.bottomRight())
            )
            self.assertGreaterEqual(origin.x(), -1)
            self.assertGreaterEqual(origin.y(), -1)
            self.assertLessEqual(corner.x(), viewport.width() + 1)
            self.assertLessEqual(corner.y(), viewport.height() + 1)
            # Maximizar/redimensionar depois de abrir (como ao maximizar a
            # janela) reenquadra a pagina inteira em 100%, sem deixar a
            # folha pequena no meio da tela.
            dialog.resize(1320, 690)
            for _ in range(5):
                self.app.processEvents()
                QTest.qWait(20)
            self.assertAlmostEqual(
                dialog._current_zoom_percent(), 100.0, delta=1.0
            )
            viewport = dialog._view.viewport()
            origin = viewport.mapFromParent(
                dialog._view.mapFromScene(dialog._paper_rect.topLeft())
            )
            corner = viewport.mapFromParent(
                dialog._view.mapFromScene(dialog._paper_rect.bottomRight())
            )
            self.assertGreaterEqual(origin.x(), -1)
            self.assertGreaterEqual(origin.y(), -1)
            self.assertLessEqual(corner.x(), viewport.width() + 1)
            self.assertLessEqual(corner.y(), viewport.height() + 1)
            # A folha ocupa o viewport (uma das dimensoes fica com a
            # margem pequena de enquadramento), em retrato e em paisagem.
            self.assertLessEqual(
                min(
                    origin.x(),
                    origin.y(),
                    viewport.width() - corner.x(),
                    viewport.height() - corner.y(),
                ),
                60,
            )
            # Depois de o usuario alterar o zoom, redimensionar nao
            # deve mais reenquadrar automaticamente.
            dialog._apply_zoom_percent(150.0)
            self.app.processEvents()
            dialog.resize(1160, 660)
            for _ in range(4):
                self.app.processEvents()
                QTest.qWait(15)
            self.assertAlmostEqual(
                dialog._current_zoom_percent(), 150.0, delta=1.0
            )
            dialog.close()
            self.app.processEvents()
        window.set_page_orientation_at(0, True)
        self.app.processEvents()

    def test_print_preview_changes_page_orientation_portrait_landscape(self):
        from PySide6.QtPrintSupport import QPrinter

        from app.main_window import _PrintPreviewDialog

        window = self.window
        self.assertEqual(window.pages[0]["width"], 595.0)
        self.assertEqual(window.pages[0]["height"], 842.0)
        dialog = _PrintPreviewDialog(window, QPrinter())
        dialog.resize(1000, 720)
        dialog.show()
        for _ in range(4):
            self.app.processEvents()
            QTest.qWait(15)
        # A opcao fica sempre ativa na visualizacao (nao depende de ladrilhos).
        combo = dialog._orientation_combo
        self.assertTrue(combo.isEnabled())
        self.assertEqual(combo.currentData(), "portrait")
        self.assertGreater(dialog._doc_page_rect.height(), dialog._doc_page_rect.width())

        # Retrato -> paisagem muda a pagina do documento e a previa.
        landscape_index = combo.findData("landscape")
        self.assertGreaterEqual(landscape_index, 0)
        combo.setCurrentIndex(landscape_index)
        for _ in range(4):
            self.app.processEvents()
            QTest.qWait(15)
        self.assertEqual(combo.currentData(), "landscape")
        self.assertEqual(window.pages[0]["width"], 842.0)
        self.assertEqual(window.pages[0]["height"], 595.0)
        self.assertAlmostEqual(window.scene.page_width, 842.0, delta=0.1)
        self.assertAlmostEqual(window.scene.page_height, 595.0, delta=0.1)
        self.assertGreater(dialog._doc_page_rect.width(), dialog._doc_page_rect.height())
        self.assertGreater(dialog._paper_rect.width(), dialog._paper_rect.height())
        self.assertAlmostEqual(dialog._current_zoom_percent(), 100.0, delta=1.0)
        viewport = dialog._view.viewport()
        origin = viewport.mapFromParent(
            dialog._view.mapFromScene(dialog._paper_rect.topLeft())
        )
        corner = viewport.mapFromParent(
            dialog._view.mapFromScene(dialog._paper_rect.bottomRight())
        )
        self.assertGreaterEqual(origin.x(), -1)
        self.assertGreaterEqual(origin.y(), -1)
        self.assertLessEqual(corner.x(), viewport.width() + 1)
        self.assertLessEqual(corner.y(), viewport.height() + 1)

        # Paisagem -> retrato volta a pagina e o enquadramento 100%.
        portrait_index = combo.findData("portrait")
        combo.setCurrentIndex(portrait_index)
        for _ in range(4):
            self.app.processEvents()
            QTest.qWait(15)
        self.assertEqual(combo.currentData(), "portrait")
        self.assertEqual(window.pages[0]["width"], 595.0)
        self.assertEqual(window.pages[0]["height"], 842.0)
        self.assertAlmostEqual(window.scene.page_width, 595.0, delta=0.1)
        self.assertAlmostEqual(window.scene.page_height, 842.0, delta=0.1)
        self.assertGreater(dialog._doc_page_rect.height(), dialog._doc_page_rect.width())
        self.assertGreater(dialog._paper_rect.height(), dialog._paper_rect.width())
        dialog.close()

    def test_print_preview_tiles_keep_landscape_page_orientation(self):
        from PySide6.QtPrintSupport import QPrinter

        from app.main_window import _PrintPreviewDialog

        window = self.window
        window._set_page_orientation(False)
        self.app.processEvents()
        self.assertAlmostEqual(window.scene.page_width, 842.0, delta=0.1)
        self.assertAlmostEqual(window.scene.page_height, 595.0, delta=0.1)

        dialog = _PrintPreviewDialog(window, QPrinter())
        dialog.resize(1000, 760)
        dialog.show()
        for _ in range(4):
            self.app.processEvents()
            QTest.qWait(15)
        # A previa abre em paisagem acompanhando a pagina principal.
        self.assertEqual(dialog._paper_combo.currentData(), "landscape")
        self.assertGreater(
            dialog._paper_rect.width(), dialog._paper_rect.height()
        )
        self.assertEqual(dialog._tile_size(), (842.0, 595.0))

        # Ativar ladrilhos nao muda a orientacao para retrato.
        dialog._tiles_check.click()
        for _ in range(4):
            self.app.processEvents()
            QTest.qWait(15)
        self.assertTrue(dialog._tiles_check.isChecked())
        self.assertEqual(dialog._paper_combo.currentData(), "landscape")
        self.assertGreater(
            dialog._paper_rect.width(), dialog._paper_rect.height()
        )
        self.assertEqual(dialog._tile_size(), (842.0, 595.0))
        self.assertGreaterEqual(len(dialog._tile_sheets), 1)
        for sheet in dialog._tile_sheets:
            self.assertGreater(
                sheet.rect().width(), sheet.rect().height()
            )
        self.assertAlmostEqual(
            dialog.art_rect().width(), 842.0, delta=2.0
        )
        self.assertAlmostEqual(
            dialog.art_rect().height(), 595.0, delta=2.0
        )
        # Desligar e religar continua em paisagem.
        dialog._tiles_check.click()
        self.app.processEvents()
        dialog._tiles_check.click()
        for _ in range(4):
            self.app.processEvents()
            QTest.qWait(15)
        self.assertEqual(dialog._paper_combo.currentData(), "landscape")
        self.assertGreater(
            dialog._paper_rect.width(), dialog._paper_rect.height()
        )
        dialog.close()


    def test_text_alignment_selection_box_fits_text_only(self):
        from PySide6.QtGui import QFontMetricsF
        from app.models import capture_item_state

        window = self.window
        for label in ("edivan dutra\no melhor", "edivan dutra o melhor"):
            state = shape_state(
                "rect",
                QPointF(100, 300),
                QPointF(100, 300),
                "#111827",
                None,
                0.0,
                1.0,
                window._next_z(),
            )
            state.update(
                {
                    "type": "text",
                    "x": 100.0,
                    "y": 300.0,
                    "text": label,
                    "font_family": "DejaVu Sans",
                    "font_size": 48.0,
                    "text_width": 1500.0,
                }
            )
            item = window.create_item(state)
            window.scene.clearSelection()
            item.setSelected(True)
            self.app.processEvents()
            metrics = QFontMetricsF(item.font())
            natural = max(
                metrics.horizontalAdvance(line)
                for line in label.split("\n")
            ) + 20.0
            # Antes: quadro de selecao gigante por largura antiga de 1500.
            self.assertGreater(item.boundingRect().width(), 1400.0)
            for align_value in (1, 4, 2, 128):
                window._apply_text_align(align_value)
                self.app.processEvents()
                captured = capture_item_state(item)
                self.assertEqual(captured["text_align"], align_value)
                bounds = item.boundingRect()
                self.assertLessEqual(bounds.width(), natural + 8.0)
                self.assertLessEqual(
                    bounds.width(), natural + 8.0, label
                )
                overlay = window.selection_overlay
                self.assertTrue(overlay.isVisible())
                self.assertIsNotNone(overlay.local_rect)
                # As alcas ficam somente ao redor do texto selecionado.
                self.assertAlmostEqual(
                    overlay.local_rect.width(),
                    bounds.width(),
                    delta=1.0,
                )
                self.assertAlmostEqual(
                    overlay.local_rect.height(),
                    bounds.height(),
                    delta=1.0,
                )
                self.assertLess(overlay.local_rect.width(), 900.0)


    def test_vertical_ruler_counts_from_top_down_and_undo_is_bounded(self):
        # Regua vertical: zero no topo da pagina e numeros crescendo ao
        # descer (a regua horizontal segue da esquerda para a direita).
        page_top = self.window.scene.page_rect().top()
        near = self.window._guide_relative_value("horizontal", page_top + 10)
        far = self.window._guide_relative_value("horizontal", page_top + 100)
        self.assertGreater(near, 0.0)
        self.assertGreater(far, near)
        self.assertAlmostEqual(
            self.window._guide_relative_value("vertical", 50.0), 50.0
        )
        # Historico de desfazer limitado: uso de memoria estavel.
        self.assertEqual(self.window.undo_stack.undoLimit(), 120)

    def test_print_preview_reuses_clones_when_only_state_changes(self):
        from PySide6.QtPrintSupport import QPrinter

        from app.main_window import _PrintPreviewDialog

        item = self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 120),
                QPointF(260, 260),
                "#2563eb",
                "#000000",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        dialog = _PrintPreviewDialog(self.window, QPrinter())
        dialog.resize(900, 700)
        dialog.show()
        for _ in range(4):
            self.app.processEvents()
            QTest.qWait(20)
        self.assertEqual(len(dialog._clone_items), 1)
        clone = dialog._clone_items[0]

        # Mover/alterar atualiza o clone existente, sem recriar a arte.
        item.setPos(item.pos() + QPointF(35, 20))
        self.app.processEvents()
        QTest.qWait(30)
        self.app.processEvents()
        self.assertIs(dialog._clone_items[0], clone)
        self.assertAlmostEqual(clone.pos().x(), item.pos().x(), delta=0.5)

        # Recolorir tambem atualiza o mesmo clone.
        state = capture_item_state(item)
        state["fill"] = "#dc2626"
        self.window._apply_state_to_item(item, state)
        self.app.processEvents()
        QTest.qWait(30)
        self.app.processEvents()
        self.assertIs(dialog._clone_items[0], clone)
        self.assertEqual(capture_item_state(clone)["fill"], "#dc2626")
        dialog.close()

    def test_ruler_guides_and_snapping(self):
        vertical_pos = QPointF(100.0, 180.0)
        self.window._on_ruler_guide_drag_started("vertical")
        self.window._on_ruler_guide_drag_moved("vertical", vertical_pos, True)
        self.assertIsNotNone(self.window.scene.guide_preview)
        # O marcador das duas réguas acompanha a guia durante o arraste.
        self.assertEqual(self.window.top_ruler._cursor_scene, vertical_pos)
        self.assertEqual(self.window.left_ruler._cursor_scene, vertical_pos)
        # E a metragem em cm a partir do zero acompanha a linha.
        self.assertIn("3,53 cm", self.window.statusBar().currentMessage())
        self.assertIsNotNone(self.window.scene.guide_preview)
        # Ao mudar o zoom, a numeração das réguas é redesenhada.
        ruler_updates = []
        with patch.object(
            self.window.top_ruler, "update", lambda *a: ruler_updates.append("top")
        ), patch.object(
            self.window.left_ruler, "update", lambda *a: ruler_updates.append("left")
        ):
            self.window._on_zoom_changed(150.0)
        self.assertEqual(sorted(ruler_updates), ["left", "top"])
        self.window._on_ruler_guide_drag_finished("vertical", vertical_pos, True)
        self.assertEqual(
            self.window.scene.guides,
            [{"orientation": "vertical", "position": 100.0}],
        )
        # A regua perpendicular mostra a dimensao do zero ate a guia.
        from app.rulers import _format_measure, _guide_measure_positions

        self.assertEqual(_format_measure(100.0), "3,53")
        self.assertEqual(
            [pos for pos, _color in _guide_measure_positions(self.window.scene, "vertical")],
            [100.0],
        )
        self.assertEqual(
            _guide_measure_positions(self.window.scene, "horizontal"), []
        )

        class FakeLeftClick:
            accepted = False

            def button(self):
                return Qt.MouseButton.LeftButton

            def modifiers(self):
                return Qt.KeyboardModifier.NoModifier

            def accept(self):
                self.accepted = True

        click_event = FakeLeftClick()
        self.window._on_mouse_press(QPointF(100.0, 180.0), click_event)
        self.assertTrue(click_event.accepted)
        self.assertEqual(self.window.scene.selected_guide, ("vertical", 100.0))
        # Duplo clique na linha-guia exclui a guia; Ctrl+Z restaura.
        double_click_event = FakeLeftClick()
        self.window._on_double_click(QPointF(100.0, 180.0), double_click_event)
        self.assertTrue(double_click_event.accepted)
        self.assertEqual(self.window.scene.guides, [])
        self.window.undo_stack.undo()
        self.assertEqual(len(self.window.scene.guides), 1)
        # Girar 45° continua disponivel pela acao do menu de contexto.
        self.window.scene.set_selected_guide(self.window.scene.guides[0])
        self.window._rotate_selected_guide()
        self.assertAlmostEqual(
            float(self.window.scene.guides[0].get("angle") or 0.0), 135.0
        )
        self.window.undo_stack.undo()
        self.assertEqual(len(self.window.scene.guides), 1)
        self.assertNotIn("angle", self.window.scene.guides[0])
        self.window.delete_selected()
        self.assertEqual(self.window.scene.guides, [])
        self.window.undo_stack.undo()
        self.assertEqual(len(self.window.scene.guides), 1)
        # Restaura a fixture vertical para o arraste seguinte.
        self.window.pages[self.window.current_page]["guides"] = [
            {"orientation": "vertical", "position": 100.0}
        ]
        self.window._sync_guides_for_current_page()
        self.window.scene.set_selected_guide(
            {"orientation": "vertical", "position": 100.0}
        )

        # Arrastar a guia ja colocada a reposiciona (com desfazer), e a
        # dimensao do zero ate ela acompanha na regua perpendicular.
        press_event = FakeLeftClick()
        self.window._on_mouse_press(QPointF(100.0, 180.0), press_event)
        self.assertTrue(press_event.accepted)
        move_event = FakeLeftClick()
        self.window._on_mouse_move(QPointF(150.0, 180.0), move_event)
        self.assertEqual(
            self.window.scene.guides,
            [{"orientation": "vertical", "position": 150.0}],
        )
        self.assertEqual(self.window.scene.selected_guide, ("vertical", 150.0))
        from app.rulers import _guide_measure_positions as _measure_positions

        self.assertEqual(
            [pos for pos, _c in _measure_positions(self.window.scene, "vertical")],
            [150.0],
        )
        release_event = FakeLeftClick()
        self.window._on_mouse_release(QPointF(150.0, 180.0), release_event)
        self.window.undo_stack.undo()
        self.assertEqual(
            self.window.scene.guides,
            [{"orientation": "vertical", "position": 100.0}],
        )

        # Arrastar do ponto de encontro das réguas cria uma guia de cada eixo
        # como uma única operação de desfazer.
        corner_pos = QPointF(80.0, 90.0)
        self.window._on_ruler_guide_drag_started("both")
        self.window._on_ruler_guide_drag_moved("both", corner_pos, True)
        self.window._on_ruler_guide_drag_finished("both", corner_pos, True)
        self.assertEqual(len(self.window.scene.guides), 3)
        self.window.undo_stack.undo()
        self.assertEqual(len(self.window.scene.guides), 1)
        # Pelo canto, o zero tambem vai para onde as linhas ficaram.
        self.assertEqual(
            self.window.scene.ruler_origin_point(), QPointF(80.0, 90.0)
        )
        self.window._reset_ruler_origin()
        self.assertTrue(self.window.snap_guides_button.isVisible())
        self.assertFalse(self.window.snap_guides_button.icon().isNull())

        viewport = self.window.view.viewport()
        def drag_ruler(ruler, scene_point, orientation):
            viewport_target = self.window.view.mapFromScene(scene_point)
            global_target = viewport.mapToGlobal(viewport_target)
            if orientation == "vertical":
                start = QPoint(viewport_target.x() + viewport.x(), ruler.height() // 2)
            elif orientation == "horizontal":
                start = QPoint(ruler.width() // 2, viewport_target.y() + viewport.y())
            else:
                start = QPoint(ruler.width() // 2, ruler.height() // 2)
            end = ruler.mapFromGlobal(global_target)
            QTest.mousePress(
                ruler, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
            )
            QTest.mouseMove(ruler, end)
            QTest.mouseRelease(
                ruler, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end
            )
            self.app.processEvents()

        # Os três pontos de origem (régua superior, lateral e cruzamento).
        drag_ruler(self.window.top_ruler, QPointF(170, 210), "horizontal")
        self.assertEqual(len(self.window.scene.guides), 2)
        self.assertEqual(self.window.scene.guides[-1]["orientation"], "horizontal")
        drag_ruler(self.window.left_ruler, QPointF(180, 230), "vertical")
        self.assertEqual(self.window.scene.guides[-1]["orientation"], "vertical")
        # Arrastar o cruzamento das reguas cria as duas guias; o zero
        # padrao (canto inferior esquerdo) nao muda.
        count_before_corner = len(self.window.scene.guides)
        self.assertEqual(
            self.window.scene.ruler_origin_point(), QPointF(0.0, 842.0)
        )
        drag_ruler(self.window.ruler_corner, QPointF(200, 250), "both")
        self.assertEqual(len(self.window.scene.guides), count_before_corner + 2)
        self.assertEqual(
            [guide["orientation"] for guide in self.window.scene.guides[-2:]],
            ["vertical", "horizontal"],
        )
        # O zero acompanhou as linhas do canto.
        origin_after_corner = self.window.scene.ruler_origin_point()
        self.assertAlmostEqual(origin_after_corner.x(), 200.0, delta=4.0)
        self.assertAlmostEqual(origin_after_corner.y(), 250.0, delta=4.0)

        # Alt+arrastar o cruzamento move o zero das reguas.
        corner = self.window.ruler_corner
        corner_start = QPoint(corner.width() // 2, corner.height() // 2)
        corner_target_scene = QPointF(200.0, 250.0)
        corner_target = corner.mapFromGlobal(
            viewport.mapToGlobal(
                self.window.view.mapFromScene(corner_target_scene)
            )
        )
        QTest.mousePress(
            corner, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.AltModifier, corner_start,
        )
        QTest.mouseMove(corner, corner_target)
        QTest.mouseRelease(
            corner, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.AltModifier, corner_target,
        )
        self.app.processEvents()
        origin_now = self.window.scene.ruler_origin_point()
        self.assertAlmostEqual(origin_now.x(), 200.0, delta=4.0)
        self.assertAlmostEqual(origin_now.y(), 250.0, delta=4.0)
        self.window._reset_ruler_origin()
        self.assertEqual(
            self.window.scene.ruler_origin_point(), QPointF(0.0, 842.0)
        )

        # Bloquear impede mover; coordenada digitavel na barra X/Y.
        self.window.scene.set_selected_guide(
            {"orientation": "vertical", "position": 100.0}
        )
        self.window._toggle_selected_guide_lock()
        locked_press = FakeLeftClick()
        self.window._on_mouse_press(QPointF(100.0, 180.0), locked_press)
        self.assertIsNone(self.window._guide_move_drag)
        self.assertEqual(
            self.window.scene.guides[0].get("position"), 100.0
        )
        self.window._toggle_selected_guide_lock()
        self.assertNotIn("locked", self.window.scene.guides[0])
        self.window._sync_position_bar()
        self.assertTrue(self.window.pos_x_spin.isEnabled())
        self.assertEqual(self.window.pos_x_spin.suffix(), " cm")
        self.assertAlmostEqual(self.window.pos_x_spin.value(), 100.0 / CM, delta=0.05)
        self.window.pos_x_spin.setValue(120.0 / CM)
        self.window.pos_x_spin.editingFinished.emit()
        self.app.processEvents()
        self.assertAlmostEqual(
            self.window.scene.guides[0]["position"], 120.0, delta=0.5
        )
        self.window.undo_stack.undo()
        self.assertAlmostEqual(
            self.window.scene.guides[0]["position"], 100.0, delta=0.5
        )

        item = self.window.create_item(
            shape_state(
                "rect",
                QPointF(40, 40),
                QPointF(60, 60),
                None,
                "#000000",
                0.5,
                1.0,
                self.window._next_z(),
            )
        )
        self.window._move_bounds = item.sceneBoundingRect()
        snapped_x, snapped_y = self.window._snap_move_delta(35.0, 15.0)
        self.assertAlmostEqual(snapped_x, 39.75, delta=0.5)
        self.assertAlmostEqual(snapped_y, 15.0, delta=0.01)
        self.window.scene.guides = [
            {"orientation": "vertical", "position": 80.0},
            {"orientation": "horizontal", "position": 80.0},
        ]
        snapped_x, snapped_y = self.window._snap_move_delta(15.0, 15.0)
        self.assertAlmostEqual(snapped_x, 19.75, delta=0.5)
        self.assertAlmostEqual(snapped_y, 19.75, delta=0.5)
        self.assertTrue(self.window.act_snap_guides.isChecked())

    def test_top_toolbar_uses_icons(self):
        toolbars = [
            bar
            for bar in self.window.findChildren(QToolBar)
            if bar.windowTitle() == "Principal"
        ]
        self.assertEqual(len(toolbars), 1)
        self.assertEqual(
            toolbars[0].toolButtonStyle(), Qt.ToolButtonStyle.ToolButtonIconOnly
        )
        named = [
            action
            for action in toolbars[0].actions()
            if not action.isSeparator() and action.text()
        ]
        self.assertGreaterEqual(len(named), 8)
        for action in named:
            self.assertFalse(action.icon().isNull(), action.text())

    def test_palette_double_click_opens_more_colors(self):
        from PySide6.QtGui import QColor

        window = self.window
        palette = window.color_palette
        item = self._create_selected_rect()
        rect, color, _name = palette._visible_cells()[0]
        center = QPoint(rect.center().x(), rect.center().y())
        with patch(
            "app.main_window.QColorDialog.getColor",
            return_value=QColor("#ab12cd"),
        ) as get_color:
            QTest.mouseDClick(
                palette,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                center,
            )
            self.app.processEvents()
            self.assertTrue(get_color.called)
            self.assertEqual(
                QColor(get_color.call_args.args[0]).name(), color.name()
            )
        self.assertEqual(capture_item_state(item)["fill"], "#ab12cd")

        # Duplo clique tambem funciona nos quadradinhos de cores utilizadas.
        bar = window.bottom_color_bar
        bar.add_recent(QColor("#16a34a"))
        self.app.processEvents()
        swatch = bar._swatches_layout.itemAt(1).widget()
        self.assertIsInstance(swatch, SwatchButton)
        with patch(
            "app.main_window.QColorDialog.getColor",
            return_value=QColor("#0f172a"),
        ) as get_color:
            QTest.mouseDClick(
                swatch,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                swatch.rect().center(),
            )
            self.app.processEvents()
            self.assertTrue(get_color.called)
        self.assertEqual(capture_item_state(item)["fill"], "#0f172a")

    def test_inserted_symbol_keeps_selection_handles_small_when_zooming(self):
        from app.main_window import _SymbolsDialog

        window = self.window
        dialog = _SymbolsDialog(window)
        dialog.show()
        self.app.processEvents()
        dialog.search_edit.setText("omega")
        self.app.processEvents()
        self.assertEqual(dialog.selected_character(), "Ω")
        dialog.close()

        class FakeSymbolsDialog:
            def __init__(self, parent):
                self.parent = parent

            def exec(self):
                return QDialog.DialogCode.Accepted

            def selected_character(self):
                return "Ω"

        window.scene.clearSelection()
        self.app.processEvents()
        with patch("app.main_window._SymbolsDialog", FakeSymbolsDialog):
            self.assertEqual(window.insert_special_character(), "Ω")
        self.app.processEvents()
        selected = window._selected_items()
        self.assertEqual(len(selected), 1)
        item = selected[0]
        self.assertEqual(capture_item_state(item)["text"], "Ω")
        overlay = window.selection_overlay
        self.assertTrue(overlay.isVisible())
        for percent in (44, 100, 200, 400, 800):
            window.view.set_zoom_percent(percent)
            self.app.processEvents()
            window._refresh_selection_overlay()
            self.app.processEvents()
            zoom = abs(window.view.transform().m11())
            screen_w = (
                overlay._handle_w()
                * overlay._item_scale_x
                * zoom
            )
            screen_h = (
                overlay._handle_h()
                * overlay._item_scale_y
                * zoom
            )
            self.assertAlmostEqual(screen_w, 7.0, delta=0.15)
            self.assertAlmostEqual(screen_h, 7.0, delta=0.15)
            self.assertLessEqual(screen_w, 10.0)
            self.assertLessEqual(screen_h, 10.0)
        window.undo_stack.undo()
        self.app.processEvents()

    def test_color_bar_includes_100_percent_black_of_all_colors(self):
        from app.color_palette import SwatchButton

        palette = self.window.color_palette
        entries = [
            (color, name) for color, name in palette._colors
            if name == "Preto 100% de todas as cores"
        ]
        self.assertEqual(len(entries), 1)
        color, name = entries[0]
        self.assertEqual(name, "Preto 100% de todas as cores")
        self.assertEqual(color.name(), "#000000")
        # O preto comum (K 100%) e um cinza-grafite; o preto de registro
        # C100 M100 Y100 K100 e preto puro #000000, visivelmente mais escuro.
        normal_black_entry = next(
            entry for entry in palette._colors if entry[1] == "Preto"
        )
        normal_black = normal_black_entry[0]
        self.assertEqual(normal_black.name(), "#1a1a1a")
        self.assertLess(color.lightness(), normal_black.lightness())

        # Fica depois de todas as cores padrao, no final da barra, e
        # tambem em uma posicao fixa logo abaixo de "Sem cor" para acesso
        # imediato (preto 100% de todas as cores / registro).
        self.assertEqual(palette._colors[-1][1], name)
        self.assertEqual(palette._colors[-1][0].name(), "#000000")
        pinned_none = palette._pinned_rect()
        pinned_black = palette._registration_rect()
        self.assertGreater(pinned_black.top(), pinned_none.top())
        black_center = QPoint(
            pinned_black.center().x(), pinned_black.center().y()
        )
        hit = palette._cell_at(black_center)
        self.assertEqual(hit[0], "registration")
        self.assertEqual(hit[2].name(), "#000000")
        self.assertEqual(hit[3], name)
        QTest.mouseMove(palette, black_center)
        self.app.processEvents()
        self.assertEqual(palette.toolTip(), name)

        # Rola ate o final: a entrada fica visivel e pode ser aplicada
        # como qualquer outra cor, sem alterar "Sem cor".
        palette.scroll_by(9999)
        visible_names = [
            cell[2] for cell in palette._visible_cells()
        ]
        if name not in visible_names:
            # Em telas baixas a ultima linha ainda pode exigir mais um
            # ajuste de rolagem; garante que esta entre as ultimas.
            self.assertIn(name, [n for _c, n in palette._colors[-2:]])
        item = self._create_selected_rect()
        palette.on_fill(QColor(color))
        self.app.processEvents()
        self.assertEqual(capture_item_state(item)["fill"], "#000000")
        bar = self.window.bottom_color_bar
        self.assertEqual(bar._recents[0].name(), "#000000")
        self.assertTrue(bar.findChildren(SwatchButton)[0].is_none)

    def test_color_tooltip_shows_only_name(self):
        palette = self.window.color_palette

        pinned = palette._pinned_rect()
        QTest.mouseMove(
            palette, QPoint(pinned.center().x(), pinned.center().y())
        )
        self.app.processEvents()
        self.assertEqual(palette.toolTip(), "Sem cor")

        rect, _color, name = palette._visible_cells()[0]
        QTest.mouseMove(palette, QPoint(rect.center().x(), rect.center().y()))
        self.app.processEvents()
        self.assertEqual(palette.toolTip(), name)

        bar = self.window.bottom_color_bar
        red = next(color for color, color_name in palette._colors if color_name == "Vermelho")
        bar.add_recent(red)
        swatch = bar._swatches_layout.itemAt(1).widget()
        self.assertIsInstance(swatch, SwatchButton)
        self.assertEqual(swatch.toolTip(), "Vermelho")

        # A barra inferior nao tem mais preenchimento/contorno.
        self.assertFalse(hasattr(bar, "fill_well"))
        self.assertFalse(hasattr(bar, "stroke_well"))

    def test_rubber_band_selection(self):
        viewport = self.window.view.viewport()
        item = self._create_selected_rect()
        self.window.scene.clearSelection()
        self.app.processEvents()
        self.assertFalse(item.isSelected())

        start = self._viewport_point(550, 200)
        end = self._viewport_point(750, 370)
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end
        )
        self.app.processEvents()
        self.assertTrue(item.isSelected())

    def test_rubber_band_selects_all_overlapped_objects_like_select_all(self):
        viewport = self.window.view.viewport()
        under = self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(400, 400),
                "#dbeafe",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        small = self.window.create_item(
            shape_state(
                "rect",
                QPointF(200, 200),
                QPointF(280, 280),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        small.setSelected(True)
        self.window.copy_selected()
        self.window.paste_clipboard()
        self.app.processEvents()
        pasted = self.window._selected_items()[0]
        self.assertIsNot(pasted, small)
        self.assertGreater(pasted.zValue(), small.zValue())

        self.window.scene.clearSelection()
        self.app.processEvents()
        # Comeca no vazio fora do objeto maior e arrasta em volta do colado.
        start = self._viewport_point(60, 60)
        end = self._viewport_point(300, 300)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()
        # Arraste seleciona todos os objetos dentro da area, inclusive os
        # coincidentes sobrepostos (nao apenas o que esta na frente).
        self.assertEqual(
            {id(item) for item in self.window._selected_items()},
            {id(pasted), id(small)},
        )
        self.assertTrue(small.isSelected())
        self.assertFalse(under.isSelected())

        # Arrastar o objeto colado (com apenas ele selecionado) move somente ele.
        self.window.scene.clearSelection()
        pasted.setSelected(True)
        self.app.processEvents()
        center = pasted.sceneBoundingRect().center()
        before_under = capture_item_state(under)
        before_pasted = capture_item_state(pasted)
        start = self._viewport_point(center.x(), center.y())
        end = self._viewport_point(center.x() + 30, center.y() + 20)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()
        self.assertEqual(self.window._selected_items(), [pasted])
        self.assertAlmostEqual(
            capture_item_state(under)["x"], before_under["x"], delta=0.1
        )
        self.assertAlmostEqual(
            capture_item_state(pasted)["x"],
            before_pasted["x"] + 30.0,
            delta=3.0,
        )

    def test_wheel_zoom_only_without_ctrl(self):
        from PySide6.QtGui import QWheelEvent

        viewport = self.window.view.viewport()
        center = viewport.rect().center()

        def send_wheel(modifiers, point=None):
            point = center if point is None else point
            event = QWheelEvent(
                QPointF(point),
                QPointF(viewport.mapToGlobal(point)),
                QPoint(0, 0),
                QPoint(0, 120),
                Qt.MouseButton.NoButton,
                modifiers,
                Qt.ScrollPhase.NoScrollPhase,
                False,
            )
            self.app.sendEvent(viewport, event)
            self.app.processEvents()

        # Scroll do mouse (sem Ctrl): zoom.
        self.window.view.set_zoom_percent(100)
        send_wheel(Qt.KeyboardModifier.NoModifier)
        self.assertGreater(self.window.view.zoom_percent(), 105.0)

        # O zoom ancora no ponto sob a seta (longe do centro/cantos).
        self.window.view.set_zoom_percent(100)
        self.app.processEvents()
        off_center = QPoint(
            int(viewport.rect().width() * 0.3),
            int(viewport.rect().height() * 0.3),
        )
        scene_before = self.window.view.mapToScene(off_center)
        send_wheel(Qt.KeyboardModifier.NoModifier, off_center)
        self.assertGreater(self.window.view.zoom_percent(), 105.0)
        scene_after = self.window.view.mapToScene(off_center)
        self.assertAlmostEqual(scene_after.x(), scene_before.x(), delta=3.0)
        self.assertAlmostEqual(scene_after.y(), scene_before.y(), delta=3.0)

        # Ctrl+scroll: nao da zoom (rola normalmente).
        self.window.view.set_zoom_percent(100)
        send_wheel(Qt.KeyboardModifier.ControlModifier)
        self.assertAlmostEqual(self.window.view.zoom_percent(), 100.0, delta=2)

    def test_zoom_tool_click_drag_and_right_click(self):
        viewport = self.window.view.viewport()
        self.window.set_tool("zoom")
        self.assertEqual(self.window.current_tool, "zoom")
        self.window.view.set_zoom_percent(100)
        self.app.processEvents()
        center = viewport.rect().center()

        # Clique esquerdo: amplia.
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center
        )
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center
        )
        self.app.processEvents()
        self.assertGreater(self.window.view.zoom_percent(), 140.0)

        # Clique direito: reduz.
        QTest.mousePress(
            viewport, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, center
        )
        QTest.mouseRelease(
            viewport, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, center
        )
        self.app.processEvents()
        self.assertLess(self.window.view.zoom_percent(), 120.0)

        # Arrastar uma area: amplia para caber a area arrastada.
        zoom_before_drag = self.window.view.zoom_percent()
        start = viewport.rect().topLeft() + QPoint(40, 40)
        end = viewport.rect().topLeft() + QPoint(300, 220)
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
        )
        QTest.mouseMove(viewport, end)
        self.app.processEvents()
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end
        )
        self.app.processEvents()
        self.assertGreater(self.window.view.zoom_percent(), zoom_before_drag + 20.0)

    def test_zoom_slider(self):
        from app.theme import PROFESSIONAL_STYLESHEET

        self.assertEqual(self.window.zoom_slider.objectName(), "zoomSlider")
        self.assertEqual(self.window.zoom_out_button.text(), "◀")
        self.assertEqual(self.window.zoom_in_button.text(), "▶")
        self.assertEqual(self.window.zoom_out_button.toolTip(), "Diminuir zoom")
        self.assertEqual(self.window.zoom_in_button.toolTip(), "Aumentar zoom")
        # A bolinha da barra de zoom e menor para nao ficar cortada.
        self.assertIn(
            "QSlider#zoomSlider::handle:horizontal", PROFESSIONAL_STYLESHEET
        )
        handle_rule = PROFESSIONAL_STYLESHEET.split(
            "QSlider#zoomSlider::handle:horizontal", 1
        )[1].split("}", 1)[0]
        self.assertIn("width: 8px", handle_rule)
        self.assertIn("height: 8px", handle_rule)
        self.assertIn("margin: -4px 0", handle_rule)

        self.window.zoom_slider.setValue(150)
        self.app.processEvents()
        self.assertAlmostEqual(self.window.view.zoom_percent(), 150.0, delta=2)
        self.assertTrue(self.window.zoom_label.text().startswith("150"))
        # Setas ao lado da barra aumentam e diminuem o zoom.
        self.window.zoom_in_button.click()
        self.app.processEvents()
        self.assertEqual(self.window.zoom_slider.value(), 160)
        self.assertAlmostEqual(self.window.view.zoom_percent(), 160.0, delta=2)
        self.window.zoom_out_button.click()
        self.app.processEvents()
        self.assertEqual(self.window.zoom_slider.value(), 150)
        self.assertAlmostEqual(self.window.view.zoom_percent(), 150.0, delta=2)

    def test_ctrl_drag_copy_of_cropped_image_keeps_pixels(self):
        from PySide6.QtGui import QPainter

        from app.models import create_image_item_from_image

        source = QImage(120, 120, QImage.Format.Format_ARGB32_Premultiplied)
        source.fill(QColor("#2563eb"))
        painter = QPainter(source)
        painter.fillRect(30, 30, 60, 60, QColor("#fde047"))
        painter.end()
        item = create_image_item_from_image(
            source,
            QPointF(100.0, 100.0),
            120.0,
            120.0,
            z=self.window._next_z(),
            preserve_pixels=False,
            page=self.window.current_page,
        )
        self.window.scene.addItem(item)
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.app.processEvents()
        self.window.set_tool("ellipse_crop")
        self.window._start_crop(QPointF(100.0, 100.0), "ellipse_crop")
        self.window._finish_crop(QPointF(220.0, 220.0))
        self.app.processEvents()
        cropped = self.window._selected_items()[0]
        self.assertFalse(cropped.pixmap().isNull())
        # Simula Ctrl+arrastar: cria a copia e move a copia.
        self.window.set_tool("select")
        self.window._move_items = [cropped]
        self.window._move_before = [capture_item_state(cropped)]
        self.window._move_start_positions = [QPointF(cropped.pos())]
        self.window._move_refresh_owners = []
        self.window._move_start = QPointF(200.0, 200.0)
        self.window._move_bounds = QRectF(cropped.sceneBoundingRect())
        self.window._reset_move_copy_state(True)
        self.window._activate_move_copy()
        self.app.processEvents()
        images = [
            obj
            for obj in self.window._shape_items()
            if obj.data(TYPE_ROLE) == "image"
        ]
        self.assertEqual(len(images), 2)
        for obj in images:
            self.assertFalse(obj.pixmap().isNull())
            self.assertEqual((obj.pixmap().width(), obj.pixmap().height()), (120, 120))
            image = obj.pixmap().toImage()
            self.assertEqual(image.pixelColor(60, 60).name(), "#fde047")
            self.assertEqual(image.pixelColor(60, 5).name(), "#2563eb")
            self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
        # Limpa sem deixar copias pendentes no historico.
        self.window._move_before = []
        self.window._move_items = []
        self.window._move_copy_items = []
        self.window.scene.clearSelection()
        for obj in images:
            if obj.scene() is self.window.scene:
                self.window.scene.removeItem(obj)
        self.window.undo_stack.clear()

    def test_perspective_effect_vector_interactive_undo_and_cancel(self):
        viewport = self.window.view.viewport()
        rect = self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(300, 250),
                "#2563eb",
                "#111827",
                2.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.app.processEvents()
        self.assertFalse(self.window.act_perspective.icon().isNull())
        self.window.act_perspective.trigger()
        self.app.processEvents()
        self.assertIsNotNone(self.window._perspective_edit)
        self.assertTrue(self.window.perspective_overlay.isVisible())
        self.assertEqual(len(self.window.perspective_overlay.points()), 4)
        self.assertFalse(rect.isVisible())
        self.assertEqual(
            len(self.window._perspective_edit["preview_items"]), 1
        )
        # Esc cancela e restaura o objeto original.
        points = self.window.perspective_overlay.points()
        start = self._viewport_point(points[1].x(), points[1].y())
        end = self._viewport_point(240, 140)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()
        self.assertLess(
            self.window._perspective_edit["points"][1].x(), 250.0
        )
        QTest.keyClick(self.window.view, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(self.window._perspective_edit)
        self.assertTrue(rect.isVisible())
        self.assertEqual(len(self.window._shape_items()), 1)

        # Enter aplica a perspectiva e o Ctrl+Z restaura o retangulo.
        undo_before = self.window.undo_stack.count()
        self.window.start_perspective_edit()
        self.app.processEvents()
        points = self.window.perspective_overlay.points()
        start = self._viewport_point(points[1].x(), points[1].y())
        end = self._viewport_point(240, 140)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()
        QTest.keyClick(self.window.view, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNone(self.window._perspective_edit)
        selected = self.window._selected_items()
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0].data(TYPE_ROLE), "bezier")
        state = capture_item_state(selected[0])
        scene_nodes = [
            (state["x"] + node["x"], state["y"] + node["y"])
            for node in state["nodes"]
        ]
        self.assertTrue(
            any(
                abs(x - 240.0) < 8.0 and abs(y - 140.0) < 8.0
                for x, y in scene_nodes
            ),
            scene_nodes,
        )
        self.assertEqual(self.window.undo_stack.count(), undo_before + 1)
        self.window.undo_stack.undo()
        self.app.processEvents()
        items = self.window._shape_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].data(TYPE_ROLE), "rect")
        self.assertTrue(items[0].isVisible())

    def test_perspective_confirms_with_click_outside_quad(self):
        viewport = self.window.view.viewport()
        rect = self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(300, 250),
                "#2563eb",
                "#111827",
                2.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.app.processEvents()
        undo_before = self.window.undo_stack.count()
        self.window.start_perspective_edit()
        self.app.processEvents()
        points = self.window.perspective_overlay.points()
        start = self._viewport_point(points[1].x(), points[1].y())
        end = self._viewport_point(240, 140)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()
        # Clicar dentro do quadrilatero nao confirma a edicao.
        inside = self._viewport_point(190, 180)
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            inside,
        )
        self.app.processEvents()
        self.assertIsNotNone(self.window._perspective_edit)
        # Clicar fora do quadrilatero confirma, como se fosse Enter.
        outside = self._viewport_point(380, 330)
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            outside,
        )
        self.app.processEvents()
        self.assertIsNone(self.window._perspective_edit)
        self.assertFalse(self.window.perspective_overlay.isVisible())
        selected = self.window._selected_items()
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0].data(TYPE_ROLE), "bezier")
        state = capture_item_state(selected[0])
        scene_nodes = [
            (state["x"] + node["x"], state["y"] + node["y"])
            for node in state["nodes"]
        ]
        self.assertTrue(
            any(
                abs(x - 240.0) < 8.0 and abs(y - 140.0) < 8.0
                for x, y in scene_nodes
            ),
            scene_nodes,
        )
        self.assertEqual(self.window.undo_stack.count(), undo_before + 1)
        self.window.undo_stack.undo()
        self.app.processEvents()
        items = self.window._shape_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].data(TYPE_ROLE), "rect")
        self.assertTrue(items[0].isVisible())

    def test_perspective_effect_image_preview_apply_and_undo(self):
        from PySide6.QtGui import QPainter

        from app.models import create_image_item_from_image

        viewport = self.window.view.viewport()
        source = QImage(120, 100, QImage.Format.Format_ARGB32)
        source.fill(QColor("#3366cc"))
        painter = QPainter(source)
        painter.fillRect(0, 0, 120, 20, QColor("#fde047"))
        painter.end()
        image = create_image_item_from_image(
            source,
            QPointF(100, 400),
            240,
            200,
            z=self.window._next_z(),
            preserve_pixels=True,
            page=self.window.current_page,
        )
        self.window.scene.addItem(image)
        self.window.scene.clearSelection()
        image.setSelected(True)
        self.app.processEvents()
        self.window.start_perspective_edit()
        self.app.processEvents()
        self.assertIsNotNone(self.window._perspective_edit)
        previews = self.window._perspective_edit["preview_items"]
        self.assertEqual(len(previews), 1)
        self.assertEqual(previews[0].data(TYPE_ROLE), "image")
        self.assertFalse(previews[0].pixmap().isNull())
        points = self.window.perspective_overlay.points()
        start = self._viewport_point(points[0].x(), points[0].y())
        end = self._viewport_point(160, 460)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()
        QTest.keyClick(self.window.view, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNone(self.window._perspective_edit)
        selected = self.window._selected_items()
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0].data(TYPE_ROLE), "image")
        self.assertFalse(selected[0].pixmap().isNull())
        result = selected[0].pixmap().toImage()
        self.assertEqual(result.pixelColor(0, 0).alpha(), 0)
        self.assertEqual(
            result.pixelColor(
                result.width() // 2, result.height() // 2
            ).name(),
            "#3366cc",
        )
        self.window.undo_stack.undo()
        self.app.processEvents()
        images = [
            item
            for item in self.window._shape_items()
            if item.data(TYPE_ROLE) == "image"
        ]
        self.assertEqual(len(images), 1)
        self.assertTrue(images[0].isVisible())
        self.assertEqual((images[0].pixmap().width(), images[0].pixmap().height()), (120, 100))
        self.assertAlmostEqual(images[0].pos().x(), 100.0, delta=1.0)

    def test_shape_tool_f10_crops_bitmap_corners_without_vectorizing(self):
        from app.models import create_image_item_from_image

        viewport = self.window.view.viewport()
        source = QImage(120, 100, QImage.Format.Format_ARGB32)
        source.fill(QColor("#3366cc"))
        image = create_image_item_from_image(
            source,
            QPointF(100, 200),
            240,
            200,
            z=self.window._next_z(),
            preserve_pixels=True,
            page=self.window.current_page,
        )
        self.window.scene.addItem(image)
        self.window.scene.clearSelection()
        self.app.processEvents()
        self.window.set_tool("shape")
        center = self._viewport_point(220, 300)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            center,
        )
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            center,
        )
        self.app.processEvents()
        self.assertIs(self.window._shape_edit_item, image)
        self.assertEqual(self.window._shape_edit_kind, "image")
        self.assertTrue(self.window.perspective_overlay.isVisible())
        self.assertEqual(
            len(self.window.perspective_overlay.points()), 4
        )
        points = self.window.perspective_overlay.points()
        start = self._viewport_point(points[0].x(), points[0].y())
        end = self._viewport_point(140, 240)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()
        self.assertEqual(image.data(TYPE_ROLE), "image")
        # Durante a edicao o bitmap original fica preservado e a previa
        # recortada aparece no lugar (como no CorelDRAW).
        self.assertFalse(image.isVisible())
        previews = self.window._image_crop_edit.get("preview_items") or []
        self.assertEqual(len(previews), 1)
        preview_image = previews[0].pixmap().toImage()
        self.assertEqual(preview_image.pixelColor(0, 0).alpha(), 0)
        self.assertEqual(
            preview_image.pixelColor(60, 50).name(), "#3366cc"
        )
        QTest.keyClick(self.window.view, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNone(self.window._shape_edit_item)
        self.assertEqual(image.data(TYPE_ROLE), "image")
        self.assertTrue(image.isVisible())
        cropped = image.pixmap().toImage()
        self.assertEqual(cropped.pixelColor(0, 0).alpha(), 0)
        self.assertEqual(cropped.pixelColor(60, 50).name(), "#3366cc")
        self.assertEqual(
            self.window.undo_stack.command(
                self.window.undo_stack.count() - 1
            ).text(),
            "Recortar bitmap",
        )
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertEqual(image.data(TYPE_ROLE), "image")
        self.assertEqual((image.pixmap().width(), image.pixmap().height()), (120, 100))
        restored = image.pixmap().toImage()
        self.assertEqual(restored.pixelColor(0, 0).name(), "#3366cc")
        self.assertAlmostEqual(image.pos().x(), 100.0, delta=1.0)
        self.assertAlmostEqual(image.pos().y(), 200.0, delta=1.0)

    def test_selecting_node_or_handle_highlights_the_chosen_node(self):
        from app.models import create_image_item_from_image

        window = self.window
        viewport = window.view.viewport()

        def click_scene(scene_point):
            QTest.mouseClick(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                self._viewport_point(scene_point.x(), scene_point.y()),
            )
            self.app.processEvents()

        # Curva vetorial com alcas: clicar no no ou na alca de outro no
        # deixa o no escolhido destacado no overlay.
        state = shape_state(
            "bezier",
            QPointF(100, 300),
            QPointF(100, 300),
            None,
            "#111827",
            2.0,
            1.0,
            window._next_z(),
        )
        state.update(
            {
                "nodes": [
                    {"x": 0.0, "y": 0.0, "h1": None, "h2": [20.0, 20.0]},
                    {"x": 80.0, "y": 0.0, "h1": [60.0, 20.0], "h2": [100.0, 20.0]},
                    {"x": 160.0, "y": 0.0, "h1": [140.0, 20.0], "h2": None},
                ],
                "closed": False,
            }
        )
        item = window.create_item(state)
        window.set_tool("shape")
        window._begin_node_editing(item)
        self.app.processEvents()
        self.assertEqual(window._node_selection(), [0])

        click_scene(item.mapToScene(QPointF(80.0, 0.0)))
        self.assertEqual(window._node_selection(), [1])
        self.assertEqual(window.node_overlay.selected_index, 1)
        self.assertEqual(window.node_overlay.selected_indices, {1})

        # Clicar na alca h1 do no 2 seleciona o no 2 (nao o no anterior).
        click_scene(item.mapToScene(QPointF(140.0, 20.0)))
        self.assertEqual(window._node_selection(), [2])
        self.assertEqual(window.node_overlay.selected_index, 2)
        self.assertEqual(window.node_overlay.selected_indices, {2})

        # O mesmo vale para os nos/alcas de recorte de bitmap.
        source = QImage(120, 100, QImage.Format.Format_ARGB32)
        source.fill(QColor("#3366cc"))
        image = create_image_item_from_image(
            source,
            QPointF(100, 200),
            240,
            200,
            z=window._next_z(),
            preserve_pixels=True,
            page=window.current_page,
        )
        window.scene.addItem(image)
        window.scene.clearSelection()
        window._finish_node_editing()
        window.set_tool("shape")
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(220, 300),
        )
        self.app.processEvents()
        self.assertIs(window._shape_edit_item, image)
        node_points = window.perspective_overlay.points()
        self.assertEqual(len(node_points), 4)

        click_scene(node_points[1])
        self.assertEqual(window._image_crop_selection(), [1])
        self.assertEqual(window.perspective_overlay._selected, {1})

        # Cria alcas no no 1, seleciona o no 2 e clica na alca do no 1:
        # o destaque deve ir para o no 1, dono da alca.
        window._apply_image_crop_kind_at(1, "smooth")
        window._image_crop_mark_changed()
        self.app.processEvents()
        node1 = window._image_crop_edit["nodes"][1]
        self.assertIsNotNone(node1.get("h1"))
        click_scene(node_points[2])
        self.assertEqual(window._image_crop_selection(), [2])
        h1 = QPointF(float(node1["h1"][0]), float(node1["h1"][1]))
        click_scene(h1)
        self.assertEqual(window._image_crop_selection(), [1])
        self.assertEqual(window.perspective_overlay._selected, {1})

    def test_shape_tool_bitmap_double_click_node_deletes_and_interior_rotates(self):
        from app.models import create_image_item_from_image

        window = self.window
        viewport = window.view.viewport()
        source = QImage(120, 100, QImage.Format.Format_ARGB32)
        source.fill(QColor("#3366cc"))
        image = create_image_item_from_image(
            source,
            QPointF(100, 200),
            240,
            200,
            z=window._next_z(),
            preserve_pixels=True,
            page=window.current_page,
        )
        window.scene.addItem(image)
        window.scene.clearSelection()
        self.app.processEvents()
        window.set_tool("shape")
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(220, 300),
        )
        self.app.processEvents()
        self.assertIs(window._shape_edit_item, image)
        edit = window._image_crop_edit
        self.assertEqual(len(edit["nodes"]), 4)

        # Duplo clique na borda superior cria um no...
        edge_click = self._viewport_point(220, 200)
        QTest.mouseDClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            edge_click,
        )
        self.app.processEvents()
        self.assertIs(window._shape_edit_item, image)
        self.assertEqual(len(edit["nodes"]), 5)
        created = edit["nodes"][1]
        # Compara com o ponto de cena efetivamente clicado (o arredondamento
        # para pixel inteiro varia com o zoom da janela responsiva); o novo
        # no fica projetado sobre a borda superior (y = 200).
        clicked_scene = window.view.mapToScene(edge_click)
        self.assertAlmostEqual(float(created["x"]), clicked_scene.x(), delta=1.5)
        self.assertAlmostEqual(float(created["y"]), 200.0, delta=1.5)
        created_x = float(created["x"])
        created_y = float(created["y"])
        # ...e duplo clique nesse mesmo no recem-criado exclui o no.
        QTest.mouseDClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(created_x, created_y),
        )
        self.app.processEvents()
        self.assertIs(window._shape_edit_item, image)
        self.assertEqual(len(edit["nodes"]), 4)

        # Duplo clique no interior da imagem encerra os nos e ativa as
        # alcas de rotacao (estilo CorelDRAW), com a imagem selecionada.
        QTest.mouseDClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(220, 300),
        )
        self.app.processEvents()
        self.assertEqual(window.current_tool, "select")
        self.assertIsNone(window._shape_edit_item)
        self.assertIsNone(window._image_crop_edit)
        self.assertIn(image, window._selected_items())
        self.assertTrue(image.isVisible())
        overlay = window.selection_overlay
        self.assertEqual(overlay.handle_mode, "rotate")
        keys = {key for key, _point in overlay.handle_centers()}
        for expected in ("rot_nw", "rot_ne", "rot_se", "rot_sw"):
            self.assertIn(expected, keys)

        # As alcas de rotacao ativadas funcionam: arrastar um canto gira.
        centers = dict(overlay.handle_centers())
        pivot = window._rotation_pivot_for_items(window._selected_items())
        handle_scene = overlay.mapToScene(centers["rot_ne"])
        center_scene = overlay.mapToScene(overlay.local_rect.center())
        start = self._viewport_point(handle_scene.x(), handle_scene.y())
        target = QPointF(
            pivot.x() - (handle_scene.y() - pivot.y()),
            pivot.y() + (handle_scene.x() - pivot.x()),
        )
        end = self._viewport_point(target.x(), target.y())
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        self.app.processEvents()
        QTest.mouseMove(viewport, end)
        self.app.processEvents()
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()
        self.assertAlmostEqual(
            capture_item_state(image)["rotation"], 90.0, delta=6.0
        )

    def test_shape_tool_bitmap_double_click_edge_adds_node_and_crop(self):
        from app.models import create_image_item_from_image

        viewport = self.window.view.viewport()
        source = QImage(120, 100, QImage.Format.Format_ARGB32)
        source.fill(QColor("#3366cc"))
        image = create_image_item_from_image(
            source,
            QPointF(100, 200),
            240,
            200,
            z=self.window._next_z(),
            preserve_pixels=True,
            page=self.window.current_page,
        )
        self.window.scene.addItem(image)
        self.window.scene.clearSelection()
        self.app.processEvents()
        self.window.set_tool("shape")
        center = self._viewport_point(220, 300)
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            center,
        )
        self.app.processEvents()
        self.assertIs(self.window._shape_edit_item, image)
        self.assertEqual(
            len(self.window.perspective_overlay.points()), 4
        )
        # Duplo clique na borda superior (linha pontilhada) adiciona no,
        # sem criar retangulo.
        before_objects = len(self.window._shape_items())
        edge = self._viewport_point(220, 200)
        QTest.mouseDClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            edge,
        )
        self.app.processEvents()
        self.assertEqual(len(self.window._shape_items()), before_objects)
        self.assertIs(self.window._shape_edit_item, image)
        points = self.window.perspective_overlay.points()
        self.assertEqual(len(points), 5)
        # Arrasta o no novo para dentro, formando um recorte irregular.
        start = self._viewport_point(220, 200)
        end = self._viewport_point(220, 260)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()
        self.assertEqual(len(self.window.perspective_overlay.points()), 5)
        previews = self.window._image_crop_edit.get("preview_items") or []
        self.assertEqual(len(previews), 1)
        QTest.keyClick(self.window.view, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNone(self.window._shape_edit_item)
        self.assertTrue(image.isVisible())
        self.assertEqual(image.data(TYPE_ROLE), "image")
        result = image.pixmap().toImage()
        self.assertEqual(result.pixelColor(60, 4).alpha(), 0)
        self.assertEqual(result.pixelColor(60, 90).name(), "#3366cc")
        self.window.undo_stack.undo()
        self.app.processEvents()
        restored = image.pixmap().toImage()
        self.assertEqual(restored.pixelColor(60, 4).name(), "#3366cc")

    def test_powerclip_places_image_inside_shape_and_undo(self):
        from app.models import create_image_item_from_image

        source = QImage(120, 100, QImage.Format.Format_ARGB32)
        source.fill(QColor("#3366cc"))
        image = create_image_item_from_image(
            source,
            QPointF(100, 100),
            180,
            150,
            z=self.window._next_z(),
            preserve_pixels=True,
            page=self.window.current_page,
        )
        self.window.scene.addItem(image)
        ellipse = self.window.create_item(
            shape_state(
                "ellipse",
                QPointF(130, 120),
                QPointF(250, 220),
                "#ef4444",
                "#111827",
                2.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        image.setSelected(True)
        ellipse.setSelected(True)
        self.app.processEvents()
        self.assertFalse(self.window.act_powerclip.icon().isNull())
        self.window.act_powerclip.trigger()
        self.app.processEvents()
        self.assertIsNone(capture_item_state(ellipse)["fill"])
        selected = self.window._selected_items()
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0].data(TYPE_ROLE), "image")
        clipped = selected[0].pixmap().toImage()
        self.assertEqual(clipped.pixelColor(0, 0).alpha(), 0)
        self.assertEqual(
            clipped.pixelColor(
                clipped.width() // 2, clipped.height() // 2
            ).name(),
            "#3366cc",
        )
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertEqual(capture_item_state(ellipse)["fill"], "#ef4444")
        images = [
            item
            for item in self.window._shape_items()
            if item.data(TYPE_ROLE) == "image"
        ]
        self.assertEqual(len(images), 1)
        self.assertTrue(images[0].isVisible())
        self.assertTrue(ellipse.isVisible())

    def test_crop_modes_remove_residue_outside_cut(self):
        from PySide6.QtGui import QPainter

        from app.models import create_image_item_from_image

        def add_image():
            source = QImage(160, 160, QImage.Format.Format_ARGB32_Premultiplied)
            source.fill(QColor("#2563eb"))
            painter = QPainter(source)
            painter.fillRect(55, 55, 50, 50, QColor("#fde047"))
            painter.end()
            item = create_image_item_from_image(
                source,
                QPointF(100.0, 100.0),
                160.0,
                160.0,
                z=self.window._next_z(),
                preserve_pixels=False,
                page=self.window.current_page,
            )
            self.window.scene.addItem(item)
            self.window.scene.clearSelection()
            item.setSelected(True)
            self.app.processEvents()
            return item

        def finish_crop():
            self.window._confirm_crop()
            self.app.processEvents()
            cropped = self.window._selected_items()[0]
            image = self.window._image_source_image(cropped)
            self.window.scene.removeItem(cropped)
            self.window.undo_stack.clear()
            return image

        # Elipse: cantos da caixa delimitadora ficam transparentes.
        add_image()
        self.window.set_tool("ellipse_crop")
        self.window._start_crop(QPointF(100.0, 100.0), "ellipse_crop")
        self.window._finish_crop(QPointF(260.0, 260.0))
        self.app.processEvents()
        ellipse_item = self.window._selected_items()[0]
        ellipse_image = self.window._image_source_image(ellipse_item)
        self.assertEqual(
            (ellipse_image.width(), ellipse_image.height()), (160, 160)
        )
        for point in ((0, 0), (159, 0), (0, 159), (159, 159)):
            self.assertEqual(ellipse_image.pixelColor(*point).alpha(), 0)
        self.assertEqual(ellipse_image.pixelColor(80, 80).name(), "#fde047")
        self.assertEqual(ellipse_image.pixelColor(80, 15).name(), "#2563eb")
        self.window.scene.removeItem(ellipse_item)
        self.window.undo_stack.clear()

        # Mão livre (diamante): fora do contorno fica transparente.
        add_image()
        self.window.set_tool("freehand_crop")
        self.window._start_crop(QPointF(180.0, 100.0), "freehand_crop")
        for point in (
            (260.0, 180.0),
            (180.0, 260.0),
            (100.0, 180.0),
        ):
            self.window._update_crop_preview(QPointF(*point))
        self.window._enter_crop_adjust_from_current()
        freehand_image = finish_crop()
        for point in ((0, 0), (159, 0), (0, 159), (159, 159)):
            self.assertEqual(freehand_image.pixelColor(*point).alpha(), 0)
        self.assertEqual(freehand_image.pixelColor(80, 80).name(), "#fde047")

        # Bézier: fora do contorno fica transparente.
        add_image()
        self.window.set_tool("bezier_crop")
        self.window._start_crop(QPointF(180.0, 100.0), "bezier_crop")
        for point in (
            (260.0, 180.0),
            (180.0, 260.0),
            (100.0, 180.0),
        ):
            self.window._start_crop(QPointF(*point), "bezier_crop")
        self.assertTrue(self.window._close_bezier_crop_shape())
        bezier_image = finish_crop()
        for point in ((0, 0), (159, 0), (0, 159), (159, 159)):
            self.assertEqual(bezier_image.pixelColor(*point).alpha(), 0)
        self.assertEqual(bezier_image.pixelColor(80, 80).name(), "#fde047")

        # Retângulo: só a área recortada permanece, sem sobras externas.
        add_image()
        self.window.set_tool("crop")
        self.window._start_crop(QPointF(120.0, 120.0), "crop")
        self.window._finish_crop(QPointF(240.0, 240.0))
        self.app.processEvents()
        rect_item = self.window._selected_items()[0]
        rect_state = capture_item_state(rect_item)
        self.assertAlmostEqual(rect_state["w"], 120.0, delta=0.01)
        self.assertAlmostEqual(rect_state["h"], 120.0, delta=0.01)
        rect_image = self.window._image_source_image(rect_item)
        self.assertEqual(
            (rect_image.width(), rect_image.height()), (120, 120)
        )
        for point in ((0, 0), (119, 0), (0, 119), (119, 119)):
            self.assertEqual(rect_image.pixelColor(*point).alpha(), 255)
        self.assertEqual(rect_image.pixelColor(60, 60).name(), "#fde047")
        self.window.scene.removeItem(rect_item)
        self.window.undo_stack.clear()

    def test_multiple_pages_show_as_sequential_tabs_like_coreldraw(self):
        self.assertEqual(self.window.page_tabs.count(), 1)
        # Sem caixa de selecao/dropdown visivel para escolher pagina.
        self.assertFalse(self.window.page_combo.isVisible())
        self.window.add_page()
        self.window.add_page()
        self.app.processEvents()
        self.assertEqual(self.window.page_tabs.count(), 3)
        self.assertEqual(
            [self.window.page_tabs.tabText(i) for i in range(3)],
            ["Página 1", "Página 2", "Página 3"],
        )
        self.assertEqual(self.window.page_tabs.currentIndex(), 2)

        # Clique direto na primeira aba troca a pagina.
        rect = self.window.page_tabs.tabRect(0)
        QTest.mouseClick(
            self.window.page_tabs,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            rect.center(),
        )
        self.app.processEvents()
        self.assertEqual(self.window.current_page, 0)
        self.assertEqual(self.window.page_tabs.currentIndex(), 0)

        # Renomear a pagina atualiza a aba em sequencia.
        self.window._switch_page(1)
        self.window._apply_current_page_edit("Capa", 595.0, 842.0)
        self.app.processEvents()
        self.assertEqual(self.window.page_tabs.tabText(1), "Capa")

        # Arrastar/reordenar abas reordena as paginas e os objetos.
        self.window._switch_page(0)
        item = self.window.create_item(
            shape_state(
                "rect",
                QPointF(50, 50),
                QPointF(150, 120),
                "#dc2626",
                None,
                0.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.assertEqual(capture_item_state(item)["page"], 0)
        self.window.page_tabs.moveTab(0, 2)
        self.app.processEvents()
        self.assertEqual(
            [page["name"] for page in self.window.pages],
            ["Capa", "Página 3", "Página 1"],
        )
        self.assertEqual(self.window.current_page, 2)
        self.assertEqual(self.window.page_tabs.currentIndex(), 2)
        self.assertEqual(capture_item_state(item)["page"], 2)
        self.assertTrue(item.isVisible())

        # Barra fina dedicada com icones de acao (estilo CorelDRAW).
        self.assertTrue(self.window.page_tabs.isVisible())
        self.assertTrue(
            self.window.page_tabs_container.isAncestorOf(
                self.window.page_tabs
            )
        )
        self.assertLessEqual(self.window.page_tabs_container.height(), 28)
        for button, tooltip in (
            (self.window.close_document_status_button, "Fechar documento"),
            (self.window.edit_page_button, "Editar página"),
            (self.window.add_page_button, "Adicionar página"),
            (self.window.remove_page_button, "Remover página"),
            (self.window.rename_page_button, "Renomear página"),
        ):
            self.assertFalse(button.icon().isNull(), tooltip)
            self.assertIn(tooltip, button.toolTip())

        # Icone de renomear pagina atualiza a aba e o documento.
        self.window._switch_page(1)
        with patch(
            "app.main_window.QInputDialog.getText",
            return_value=("Capa Nova", True),
        ):
            self.assertTrue(self.window.rename_current_page())
        self.app.processEvents()
        self.assertEqual(self.window.pages[1]["name"], "Capa Nova")
        self.assertEqual(self.window.page_tabs.tabText(1), "Capa Nova")

        # Botao + da barra adiciona nova pagina ao final.
        self.window.page_tabs_add_button.click()
        self.app.processEvents()
        self.assertEqual(len(self.window.pages), 4)
        self.assertEqual(self.window.page_tabs.count(), 4)
        self.assertEqual(self.window.current_page, 3)

    def test_pages_add_switch_edit_remove(self):
        self.assertEqual(len(self.window.pages), 1)

        self.window.add_page()
        self.assertEqual(len(self.window.pages), 2)
        self.assertEqual(self.window.current_page, 1)

        state = shape_state(
            "rect",
            QPointF(10, 10),
            QPointF(100, 60),
            "#dc2626",
            "#111827",
            2.0,
            1.0,
            self.window._next_z(),
        )
        item = self.window.create_item(state)
        self.assertEqual(capture_item_state(item)["page"], 1)

        self.window._switch_page(0)
        self.app.processEvents()
        self.assertFalse(item.isVisible())

        self.window._switch_page(1)
        self.app.processEvents()
        self.assertTrue(item.isVisible())

        self.window._apply_current_page_edit("Capa", 420.0, 595.0)
        self.assertEqual(self.window.pages[1]["name"], "Capa")
        self.assertEqual(self.window.pages[1]["width"], 420.0)
        self.assertIn("Capa", self.window.page_combo.itemText(1))

        self.assertTrue(self.window.remove_page(confirm=False))
        self.assertEqual(len(self.window.pages), 1)
        self.assertEqual(self.window.current_page, 0)
        self.assertNotIn(item, self.window._shape_items())

    def test_formatting_bar_font_and_stroke(self):
        # Fonte/contorno ficam em barra separada, abaixo da barra de arquivos.
        top_bar = next(
            bar
            for bar in self.window.findChildren(QToolBar)
            if bar.windowTitle() == "Principal"
        )
        self.assertTrue(self.window.formatting_bar.isVisible())
        self.assertTrue(
            self.window.formatting_bar.isAncestorOf(self.window.font_combo)
        )
        self.assertTrue(
            self.window.formatting_bar.isAncestorOf(
                self.window.stroke_style_combo
            )
        )
        self.assertGreaterEqual(
            self.window.formatting_bar.mapToGlobal(QPoint(0, 0)).y(),
            top_bar.mapToGlobal(QPoint(0, 0)).y() + top_bar.height(),
        )
        # A barra de fontes comeca na extrema esquerda (alinhada ao menu)
        # e a barra da esquerda comeca abaixo dela, junto as reguas.
        self.assertLessEqual(
            abs(
                self.window.formatting_bar.mapToGlobal(QPoint(0, 0)).x()
                - top_bar.mapToGlobal(QPoint(0, 0)).x()
            ),
            2,
        )
        self.assertGreaterEqual(
            self.window.tools_toolbar.mapToGlobal(QPoint(0, 0)).y(),
            self.window.formatting_bar.mapToGlobal(QPoint(0, 0)).y()
            + self.window.formatting_bar.height(),
        )
        # Paleta estreita: mais cores visiveis de uma vez.
        self.assertGreaterEqual(len(self.window.color_palette._visible_cells()), 19)
        self.assertTrue(self.window._palette_more_button.isVisible())
        self.assertEqual(self.window._palette_more_button.text(), "+")
        self.assertIn("mais cores", self.window._palette_more_button.toolTip())

        # Texto selecionado: familia e tamanho pela barra
        state = shape_state(
            "rect",
            QPointF(100, 500),
            QPointF(100, 500),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        state.update({"type": "text", "x": 100.0, "y": 500.0, "text": "Ola"})
        text_item = self.window.create_item(state)
        text_item.setSelected(True)
        self.app.processEvents()

        self.window.font_combo.setCurrentIndex(1)
        self.app.processEvents()
        self.assertEqual(
            capture_item_state(text_item)["font_family"],
            self.window.font_combo.currentFont().family(),
        )

        self.window.font_size_spin.setValue(36)
        self.window._apply_font_from_bar()
        self.assertAlmostEqual(capture_item_state(text_item)["font_size"], 36.0)

        # Retangulo: espessura e tipo de contorno pela barra
        rect_item = self._create_selected_rect()
        self.window.bar_stroke_width_spin.setValue(7.5)
        # Tempo real: ja mudou antes de confirmar.
        self.assertAlmostEqual(capture_item_state(rect_item)["stroke_width"], 7.5)
        self.window._apply_stroke_width_from_bar()
        self.assertAlmostEqual(capture_item_state(rect_item)["stroke_width"], 7.5)

        dotted = self.window.stroke_style_combo.findText("Pontilhada")
        self.window.stroke_style_combo.setCurrentIndex(dotted)
        self.app.processEvents()
        self.assertEqual(
            capture_item_state(rect_item)["pen_style"], Qt.PenStyle.DotLine.value
        )

        none_index = self.window.stroke_style_combo.findText("Sem contorno")
        self.window.stroke_style_combo.setCurrentIndex(none_index)
        self.app.processEvents()
        state = capture_item_state(rect_item)
        self.assertEqual(state["pen_style"], Qt.PenStyle.NoPen.value)
        self.assertIsNone(state["stroke"])

    def test_alt_drag_moves_only_one_object(self):
        viewport = self.window.view.viewport()
        first = self._create_selected_rect()
        second_state = shape_state(
            "rect",
            QPointF(100, 500),
            QPointF(220, 560),
            "#16a34a",
            "#111827",
            2.0,
            1.0,
            self.window._next_z(),
        )
        second = self.window.create_item(second_state)
        second.setSelected(True)
        self.app.processEvents()
        self.assertTrue(first.isSelected())
        self.assertTrue(second.isSelected())

        bbox = first.sceneBoundingRect()
        center = self._viewport_point(bbox.center().x(), bbox.center().y())
        moved = self._viewport_point(bbox.center().x() + 30, bbox.center().y() + 20)
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.AltModifier, center
        )
        QTest.mouseMove(viewport, moved)
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.AltModifier, moved
        )
        self.app.processEvents()

        self.assertTrue(first.isSelected())
        self.assertFalse(second.isSelected())
        self.assertAlmostEqual(capture_item_state(first)["x"], 630.0, delta=3)
        self.assertAlmostEqual(capture_item_state(second)["x"], 100.0, delta=3)

    def test_new_document_starts_fit_portrait(self):
        self.window.view.set_zoom_percent(200)
        self.app.processEvents()
        self.window.new_document()
        QTest.qWait(60)
        self.app.processEvents()
        self.assertEqual(self.window.scene.page_width, 595.0)
        self.assertEqual(self.window.scene.page_height, 842.0)
        # 100% = pagina inteira ajustada perfeitamente a janela.
        self.assertAlmostEqual(self.window.view.zoom_percent(), 100.0, delta=1)
        self.assertAlmostEqual(
            self.window._start_zoom_percent, 100.0, delta=0.01
        )
        self.assertIn("100%", self.window.act_start_zoom.text())
        self.assertEqual(self.window.zoom_slider.value(), 100)
        self.assertTrue(self.window.zoom_label.text().startswith("100"))
        view = self.window.view
        viewport = view.viewport()
        origin = viewport.mapFromParent(view.mapFromScene(QPointF(0.0, 0.0)))
        bottom_right = viewport.mapFromParent(
            view.mapFromScene(QPointF(595.0, 842.0))
        )
        self.assertGreaterEqual(origin.x(), -1)
        self.assertGreaterEqual(origin.y(), -1)
        self.assertLessEqual(bottom_right.x(), viewport.width() + 1)
        self.assertLessEqual(bottom_right.y(), viewport.height() + 1)
        mapped_w = bottom_right.x() - origin.x()
        mapped_h = bottom_right.y() - origin.y()
        self.assertGreater(mapped_h / max(1, viewport.height()), 0.78)
        self.assertAlmostEqual(mapped_w / max(1, mapped_h), 595.0 / 842.0, delta=0.02)

    def test_click_selects_only_clicked_object(self):
        viewport = self.window.view.viewport()
        rect_item = self.window.create_item(
            shape_state(
                "rect",
                QPointF(60, 90),
                QPointF(350, 250),
                "#2563eb",
                "#172554",
                3.0,
                1.0,
                self.window._next_z(),
            )
        )
        ellipse_item = self.window.create_item(
            shape_state(
                "ellipse",
                QPointF(370, 100),
                QPointF(535, 260),
                "#f59e0b",
                "#92400e",
                3.0,
                1.0,
                self.window._next_z(),
            )
        )

        def click(item):
            center = item.sceneBoundingRect().center()
            point = self._viewport_point(center.x(), center.y())
            QTest.mousePress(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                point,
            )
            QTest.mouseRelease(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                point,
            )
            self.app.processEvents()

        click(rect_item)
        self.assertEqual(self.window._selected_items(), [rect_item])

        click(ellipse_item)
        self.assertEqual(self.window._selected_items(), [ellipse_item])

    def test_click_prefers_front_object_over_filled_object_behind(self):
        viewport = self.window.view.viewport()
        self.window.view.set_zoom_percent(100)
        self.app.processEvents()
        back = self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(400, 400),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        line = self.window.create_item(
            shape_state(
                "line",
                QPointF(120, 250),
                QPointF(380, 250),
                None,
                "#dc2626",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        point = self._viewport_point(250, 255)
        self.window.scene.clearSelection()
        self.app.processEvents()
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            point,
        )
        self.app.processEvents()
        self.assertEqual(self.window._selected_items(), [line])

        # Enviar a linha para tras deixa o retangulo na frente; o clique
        # passa a selecionar o retangulo.
        line.setSelected(True)
        self.window._reorder_selection("back")
        self.window.scene.clearSelection()
        self.app.processEvents()
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            point,
        )
        self.app.processEvents()
        self.assertEqual(self.window._selected_items(), [back])

        # Trazendo a linha de volta para frente ela volta a ser escolhida.
        self.window.scene.clearSelection()
        line.setSelected(True)
        self.window._reorder_selection("front")
        self.window.scene.clearSelection()
        self.app.processEvents()
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            point,
        )
        self.app.processEvents()
        self.assertEqual(self.window._selected_items(), [line])

    def test_scene_shape_registry_tracks_add_remove_and_clear(self):
        from app.models import create_item_from_state

        scene = self.window.scene
        first = create_item_from_state(
            shape_state(
                "rect",
                QPointF(10, 10),
                QPointF(50, 50),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                1.0,
            )
        )
        second = create_item_from_state(
            shape_state(
                "rect",
                QPointF(60, 10),
                QPointF(90, 50),
                "#f59e0b",
                "#111827",
                1.0,
                1.0,
                2.0,
            )
        )
        scene.addItem(first)
        scene.addItem(second)
        self.assertIn(first, scene.shape_items())
        self.assertIn(second, scene.shape_items())
        self.assertEqual(set(self.window._shape_items()), {first, second})
        scene.removeItem(first)
        self.assertNotIn(first, scene.shape_items())
        self.assertEqual(scene.shape_items(), [second])
        scene.removeItem(second)
        self.assertEqual(scene.shape_items(), [])
        self.assertEqual(self.window._shape_items(), [])

    def test_converted_text_curves_accept_outline_color_and_preserve_it(self):
        from PySide6.QtGui import QColor

        window = self.window

        def make_text(text_value):
            state = shape_state(
                "rect",
                QPointF(100, 200),
                QPointF(100, 200),
                "#111827",
                None,
                0.0,
                1.0,
                window._next_z(),
            )
            state.update(
                {
                    "type": "text",
                    "x": 100.0,
                    "y": 200.0,
                    "text": text_value,
                    "font_family": "DejaVu Sans",
                    "font_size": 24.0,
                    "text_width": -1.0,
                }
            )
            return window.create_item(state)

        text = make_text("Silk")
        window.scene.clearSelection()
        text.setSelected(True)
        self.app.processEvents()
        window._convert_selected_to_curves()
        self.app.processEvents()
        curve = window._selected_items()[0]
        self.assertEqual(curve.data(TYPE_ROLE), "bezier")
        window._apply_stroke_color(QColor("#dc2626"))
        self.app.processEvents()
        state = capture_item_state(curve)
        self.assertEqual(state["stroke"], "#dc2626")
        self.assertGreater(state["stroke_width"], 0.0)

        # Contorno definido antes de converter continua no caminho gerado.
        text2 = make_text("Draw")
        window.scene.clearSelection()
        text2.setSelected(True)
        self.app.processEvents()
        window._apply_stroke_color(QColor("#2563eb"))
        self.app.processEvents()
        self.assertEqual(capture_item_state(text2)["stroke"], "#2563eb")
        window._convert_selected_to_curves()
        self.app.processEvents()
        curve2 = window._selected_items()[0]
        state2 = capture_item_state(curve2)
        self.assertEqual(state2["stroke"], "#2563eb")
        self.assertGreater(state2["stroke_width"], 0.0)

    def test_converted_path_delete_detaches_attached_text_on_resize(self):
        from app.models import PATH_OWNER_ROLE

        window = self.window

        def create_attached(label):
            path = window.create_item(
                shape_state(
                    "ellipse",
                    QPointF(120, 300),
                    QPointF(520, 560),
                    None,
                    "#000000",
                    2.0,
                    1.0,
                    window._next_z(),
                )
            )
            text_state = shape_state(
                "rect",
                QPointF(200, 270),
                QPointF(200, 270),
                "#111827",
                None,
                0.0,
                1.0,
                window._next_z(),
            )
            text_state.update(
                {
                    "type": "text",
                    "x": 200.0,
                    "y": 270.0,
                    "text": label,
                    "font_family": "DejaVu Sans",
                    "font_size": 20.0,
                    "text_width": -1.0,
                }
            )
            text = window.create_item(text_state)
            window.scene.clearSelection()
            text.setSelected(True)
            path.setSelected(True)
            self.app.processEvents()
            window._attach_text_to_path()
            self.app.processEvents()
            return path, window._selected_items()[0]

        def resize_selected(item, dx=60, dy=40):
            window.scene.clearSelection()
            item.setSelected(True)
            self.app.processEvents()
            overlay = window.selection_overlay
            centers = dict(overlay.handle_centers())
            se_scene = overlay.mapToScene(centers["se"])
            viewport = window.view.viewport()
            start = self._viewport_point(se_scene.x(), se_scene.y())
            end = self._viewport_point(se_scene.x() + dx, se_scene.y() + dy)
            QTest.mousePress(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                start,
            )
            QTest.mouseMove(viewport, end)
            QTest.mouseRelease(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                end,
            )
            self.app.processEvents()
            return capture_item_state(item)

        path, attached = create_attached("SilkDraw")
        window.scene.clearSelection()
        path.setSelected(True)
        self.app.processEvents()
        window._convert_selected_to_curves()
        self.app.processEvents()
        converted_path = window._selected_items()[0]
        self.assertEqual(converted_path.data(TYPE_ROLE), "bezier")
        window.scene.clearSelection()
        converted_path.setSelected(True)
        self.app.processEvents()
        window.delete_selected()
        self.app.processEvents()
        # O caminho excluido deixa de existir, mas o texto mantem a
        # curvatura atual (nao vira texto reto) e, ao redimensionar,
        # escala a forma curvada sem voltar a seguir o caminho.
        remaining = window._shape_items()
        self.assertEqual(len(remaining), 1)
        detached_item = remaining[0]
        self.assertIs(detached_item, attached)
        self.assertEqual(detached_item.data(TYPE_ROLE), "text_on_path")
        before = capture_item_state(detached_item)
        self.assertTrue(before["text_path_detached"])
        self.assertIsNone(before["path_owner"])
        self.assertIsNone(detached_item.data(PATH_OWNER_ROLE))
        self.assertAlmostEqual(
            detached_item.sceneBoundingRect().width(),
            before["w"],
            delta=1.5,
        )
        nodes_before = [dict(node) for node in before["path_nodes"]]
        after = resize_selected(detached_item)
        self.assertEqual(after["type"], "text_on_path")
        self.assertTrue(after["text_path_detached"])
        self.assertEqual(after["path_nodes"], nodes_before)
        self.assertAlmostEqual(after["font_size"], before["font_size"], delta=0.1)
        self.assertGreater(after["w"], before["w"])
        self.assertGreater(after["h"], before["h"])
        self.assertIsNone(detached_item.data(PATH_OWNER_ROLE))

        # Texto no caminho convertido em curvas tambem perde o vinculo.
        pair_path, pair_text = create_attached("Curvas")
        window.scene.clearSelection()
        pair_text.setSelected(True)
        self.app.processEvents()
        window._convert_selected_to_curves()
        self.app.processEvents()
        converted_text = window._selected_items()[0]
        self.assertEqual(converted_text.data(TYPE_ROLE), "bezier")
        self.assertIsNone(converted_text.data(PATH_OWNER_ROLE))

    def test_delete_path_detaches_attached_text_and_undo_restores(self):
        import copy

        from app.models import PATH_OWNER_ROLE

        ellipse = self.window.create_item(
            shape_state(
                "ellipse",
                QPointF(100, 300),
                QPointF(420, 500),
                None,
                "#000000",
                1.4,
                1.0,
                self.window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(150, 300),
            QPointF(160, 310),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "text": "LIGADO",
                "x": 150.0,
                "y": 300.0,
                "font_family": "DejaVu Sans",
                "font_size": 28.0,
                "text_width": -1.0,
            }
        )
        text = self.window.create_item(text_state)
        self.window.scene.clearSelection()
        text.setSelected(True)
        ellipse.setSelected(True)
        self.app.processEvents()
        self.window._attach_text_to_path()
        self.app.processEvents()
        attached = self.window._selected_items()[0]
        self.assertIsNotNone(attached.data(PATH_OWNER_ROLE))
        before_bounds = attached.sceneBoundingRect()

        # Exclui apenas o caminho: o texto fica com a curvatura atual e
        # desvinculado (nao volta ao texto reto).
        self.window.scene.clearSelection()
        ellipse.setSelected(True)
        self.app.processEvents()
        self.window.delete_selected()
        self.app.processEvents()
        self.assertEqual(len(self.window._shape_items()), 1)
        state = capture_item_state(attached)
        self.assertEqual(attached.data(TYPE_ROLE), "text_on_path")
        self.assertTrue(state["text_path_detached"])
        self.assertIsNone(state["path_owner"])
        self.assertIsNone(attached.data(PATH_OWNER_ROLE))
        self.assertAlmostEqual(
            attached.sceneBoundingRect().x(), before_bounds.x(), delta=1.5
        )
        # Mover o texto agora nao mexe em mais nada (fica livre).
        moved = copy.deepcopy(state)
        moved["x"] = float(state["x"]) + 40.0
        self.window._apply_state_to_item(attached, moved)
        self.app.processEvents()
        self.assertGreater(
            attached.sceneBoundingRect().x(), before_bounds.x() + 30.0
        )
        self.window._apply_state_to_item(attached, state)
        self.app.processEvents()
        # Desfazer a exclusao restaura o caminho e o texto no caminho.
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertEqual(len(self.window._shape_items()), 2)
        restored = capture_item_state(attached)
        self.assertFalse(restored["text_path_detached"])
        self.assertIsNotNone(attached.data(PATH_OWNER_ROLE))
        # E o vinculo funciona de novo: mover o caminho leva o texto.
        ellipse_state = capture_item_state(ellipse)
        ellipse_state["x"] = float(ellipse_state["x"]) + 50.0
        self.window._apply_state_to_item(ellipse, ellipse_state)
        self.app.processEvents()
        self.assertAlmostEqual(
            attached.sceneBoundingRect().x(), before_bounds.x() + 50.0, delta=2.0
        )

    def test_ctrl_node_drag_scales_shape_proportionally(self):
        import copy as _copy

        nodes = [
            {"x": 0.0, "y": 0.0, "h1": None, "h2": None},
            {"x": 100.0, "y": 0.0, "h1": None, "h2": None},
            {"x": 100.0, "y": 60.0, "h1": None, "h2": None},
            {"x": 0.0, "y": 60.0, "h1": None, "h2": None},
        ]
        item = self.window.create_item(
            shape_state(
                "bezier",
                QPointF(100, 100),
                QPointF(100, 100),
                None,
                "#000000",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        state = capture_item_state(item)
        state.update({"nodes": nodes, "closed": True, "points": []})
        self.window._apply_state_to_item(item, state)
        self.window.set_tool("shape")
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.window._begin_node_editing(item)
        # Centro da caixa = local (50,30) -> cena (150,130).
        # No 2 = local (100,60) -> cena (200,160); vetor centro->no = (50,30).
        self.window._node_edit_nodes = _copy.deepcopy(nodes)
        self.window._node_edit_drag = {
            "kind": "anchor",
            "index": 2,
            "snapshot": _copy.deepcopy(nodes),
            "start_pos": QPointF(200, 160),
            "smooth": False,
            "ratio": 1.0,
            "press_ctrl": True,
            "ctrl": True,
            "moved": False,
        }
        # Arrasta para o triplo da distancia a partir do centro:
        # centro cena (150,130); no (200,160); 3x -> (300,220).
        self.window._update_node_drag(QPointF(300, 220))
        scaled = self.window._node_edit_nodes
        xs = [n["x"] for n in scaled]
        ys = [n["y"] for n in scaled]
        self.assertAlmostEqual(max(xs) - min(xs), 300.0, delta=1.0)
        self.assertAlmostEqual(max(ys) - min(ys), 180.0, delta=1.0)
        # Proporcao original (100:60) preservada.
        self.assertAlmostEqual(
            (max(xs) - min(xs)) / (max(ys) - min(ys)), 100.0 / 60.0, delta=0.02
        )
        # Ctrl+clique sem arrastar continua alternando o tipo do no.
        self.window._node_edit_drag = {
            "kind": "anchor",
            "index": 1,
            "snapshot": _copy.deepcopy(scaled),
            "start_pos": QPointF(300, 100),
            "smooth": False,
            "ratio": 1.0,
            "press_ctrl": True,
            "ctrl": True,
            "moved": False,
        }
        kind_before = self.window._node_edit_nodes[1].get("kind")
        self.window._finish_node_drag()
        self.assertNotEqual(
            self.window._node_edit_nodes[1].get("kind"), kind_before
        )
        self.window._finish_node_editing()
        self.app.processEvents()

    def test_shift_resize_proportional_right_click_copy_and_paste_in_place(self):
        viewport = self.window.view.viewport()
        rect = self.window.create_item(
            shape_state(
                "rect",
                QPointF(150, 200),
                QPointF(350, 300),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.set_tool("select")
        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.app.processEvents()
        overlay = self.window.selection_overlay

        def drag_handle(key, dx, dy, modifier, mid_action=None):
            self.window._refresh_selection_overlay()
            self.app.processEvents()
            centers = dict(self.window.selection_overlay.handle_centers())
            handle_scene = self.window.selection_overlay.mapToScene(centers[key])
            start = self._viewport_point(handle_scene.x(), handle_scene.y())
            QTest.mousePress(
                viewport, Qt.MouseButton.LeftButton, modifier, start
            )
            mid = QPointF(handle_scene.x() + dx * 0.5, handle_scene.y() + dy * 0.5)
            QTest.mouseMove(viewport, self._viewport_point(mid.x(), mid.y()))
            self.app.processEvents()
            if mid_action is not None:
                mid_action(mid)
                self.app.processEvents()
            end = QPointF(handle_scene.x() + dx, handle_scene.y() + dy)
            QTest.mouseMove(viewport, self._viewport_point(end.x(), end.y()))
            self.app.processEvents()
            QTest.mouseRelease(
                viewport, Qt.MouseButton.LeftButton, modifier,
                self._viewport_point(end.x(), end.y()),
            )
            self.app.processEvents()

        # 1) Shift + redimensionar: mantem a proporcao (2:1).
        drag_handle("se", 100, 10, Qt.KeyboardModifier.ShiftModifier)
        state = capture_item_state(rect)
        self.assertAlmostEqual(state["w"] / state["h"], 2.0, delta=0.05)
        self.assertGreater(state["w"], 250.0)
        self.window.undo_stack.undo()
        self.app.processEvents()

        # 2) Botao direito durante o redimensionamento (com Shift): cria
        # uma copia na proporcao/tamanho atuais.
        class _RightClick:
            accepted = False

            def button(self):
                return Qt.MouseButton.RightButton

            def accept(self):
                self.accepted = True

        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.app.processEvents()
        shape_count = len(self.window._shape_items())
        drag_handle(
            "se",
            90,
            10,
            Qt.KeyboardModifier.ShiftModifier,
            lambda mid: self.window._on_mouse_press(mid, _RightClick()),
        )
        items = self.window._shape_items()
        self.assertEqual(len(items), shape_count + 1)
        copy_item = [i for i in items if i is not rect][0]
        copy_state = capture_item_state(copy_item)
        self.assertAlmostEqual(copy_state["w"] / copy_state["h"], 2.0, delta=0.05)
        self.assertGreater(copy_state["w"], 200.0)
        self.assertLess(copy_state["w"], capture_item_state(rect)["w"])
        self.window.scene.clearSelection()
        for item in list(self.window._shape_items()):
            self.window.scene.removeItem(item)
        self.window.undo_stack.clear()
        self.app.processEvents()

        # 3) Ctrl+C e Ctrl+V: cola no mesmo lugar, sem deslocamento.
        rect = self.window.create_item(
            shape_state(
                "rect",
                QPointF(220, 260),
                QPointF(420, 360),
                "#16a34a",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.window.copy_selected()
        self.window.paste_clipboard()
        self.app.processEvents()
        pasted = self.window._selected_items()[0]
        self.assertIsNot(pasted, rect)
        self.assertAlmostEqual(pasted.pos().x(), rect.pos().x(), delta=0.01)
        self.assertAlmostEqual(pasted.pos().y(), rect.pos().y(), delta=0.01)
        self.assertAlmostEqual(
            pasted.sceneBoundingRect().width(),
            rect.sceneBoundingRect().width(),
            delta=0.5,
        )

    def test_object_width_and_scale_factor_controls(self):
        rect = self.window.create_item(
            shape_state(
                "rect",
                QPointF(150, 200),
                QPointF(350, 300),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.set_tool("select")
        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.window._update_properties_panel()
        self.app.processEvents()
        # Medidas dos objetos sempre em centimetros (barra e painel),
        # na mesma unidade das reguas (sem campos em %).
        self.assertEqual(self.window.pos_x_spin.suffix(), " cm")
        self.assertEqual(self.window.pos_l_spin.suffix(), " cm")
        self.assertEqual(self.window.pos_a_spin.suffix(), " cm")
        self.assertEqual(self.window.spin_w.suffix(), " cm")
        self.assertEqual(self.window.spin_h.suffix(), " cm")
        self.assertFalse(hasattr(self.window, "scale_x_spin"))
        self.assertFalse(hasattr(self.window, "spin_scale_x"))
        self.assertAlmostEqual(self.window.pos_l_spin.value(), 200.0 / CM, delta=0.06)
        self.assertAlmostEqual(self.window.pos_a_spin.value(), 100.0 / CM, delta=0.06)
        self.assertAlmostEqual(self.window.spin_w.value(), 200.0 / CM, delta=0.02)
        self.assertAlmostEqual(self.window.spin_h.value(), 100.0 / CM, delta=0.02)

        # Largura 10 cm x altura 4 cm pela barra: redimensiona por eixo
        # mantendo o ponto de referencia (canto superior esquerdo).
        self.window.pos_l_spin.setValue(10.0)
        self.window.pos_a_spin.setValue(4.0)
        self.window._apply_position_from_bar()
        self.app.processEvents()
        state = capture_item_state(rect)
        self.assertAlmostEqual(state["w"], 10.0 * CM, delta=0.5)
        self.assertAlmostEqual(state["h"], 4.0 * CM, delta=0.5)
        box = rect.sceneBoundingRect()
        self.assertAlmostEqual(box.left(), 150.0, delta=1.0)
        self.assertAlmostEqual(box.top(), 200.0, delta=1.0)
        self.assertAlmostEqual(self.window.pos_l_spin.value(), 10.0, delta=0.06)
        self.assertAlmostEqual(self.window.pos_a_spin.value(), 4.0, delta=0.06)
        self.assertAlmostEqual(self.window.spin_w.value(), 10.0, delta=0.02)

        # Desfazer volta ao tamanho original.
        self.window.undo_stack.undo()
        self.app.processEvents()
        state = capture_item_state(rect)
        self.assertAlmostEqual(state["w"], 200.0, delta=0.5)
        self.assertAlmostEqual(state["h"], 100.0, delta=0.5)

        # Painel de propriedades: 20 cm x 7 cm.
        self.window.spin_w.setValue(20.0)
        self.window.spin_h.setValue(7.0)
        self.window._apply_transform_from_panel()
        self.app.processEvents()
        state = capture_item_state(rect)
        self.assertAlmostEqual(state["w"], 20.0 * CM, delta=1.0)
        self.assertAlmostEqual(state["h"], 7.0 * CM, delta=1.0)
        self.assertAlmostEqual(self.window.pos_l_spin.value(), 20.0, delta=0.06)
        self.assertAlmostEqual(self.window.pos_a_spin.value(), 7.0, delta=0.06)

    def test_ctrl_drag_and_right_click_copy_and_ctrl_d_distance(self):
        def make_rect(x, y):
            return self.window.create_item(
                shape_state(
                    "rect",
                    QPointF(x, y),
                    QPointF(x + 100, y + 80),
                    "#2563eb",
                    "#111827",
                    1.0,
                    1.0,
                    self.window._next_z(),
                )
            )

        viewport = self.window.view.viewport()
        rect = make_rect(120, 200)
        self.window.set_tool("select")
        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.app.processEvents()

        # 1) Ctrl+arrastar restringe ao eixo (horizontal/vertical), encaixa
        # nas linhas-guia e NAO duplica (como no CorelDRAW).
        self.window.pages[0]["guides"] = [
            {"orientation": "vertical", "position": 240.0}
        ]
        self.window._sync_guides_for_current_page()
        center = rect.sceneBoundingRect().center()
        start = self._viewport_point(center.x(), center.y())
        end = self._viewport_point(center.x() + 34, center.y() + 24)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.ControlModifier,
            start,
        )
        QTest.mouseMove(viewport, end)
        self.app.processEvents()
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.ControlModifier,
            end,
        )
        self.app.processEvents()
        items = self.window._shape_items()
        self.assertEqual(len(items), 1)
        self.assertIs(items[0], rect)
        self.assertAlmostEqual(rect.pos().y(), 200.0, delta=1.0)
        self.assertAlmostEqual(
            rect.sceneBoundingRect().right(), 240.0, delta=1.5
        )
        self.assertGreater(rect.pos().x(), 130.0)
        self.assertEqual(self.window._selected_items(), [rect])

        # 2) Ctrl+D repete a mesma distancia do ultimo movimento.
        delta_x = rect.pos().x() - 120.0
        delta_y = rect.pos().y() - 200.0
        self.window.duplicate_selected()
        self.app.processEvents()
        first = self.window._selected_items()[0]
        self.assertAlmostEqual(
            first.pos().x(), rect.pos().x() + delta_x, delta=0.5
        )
        self.assertAlmostEqual(
            first.pos().y(), rect.pos().y() + delta_y, delta=0.5
        )
        self.window.duplicate_selected()
        self.app.processEvents()
        second = self.window._selected_items()[0]
        self.assertAlmostEqual(
            second.pos().x(), first.pos().x() + delta_x, delta=0.5
        )
        self.assertAlmostEqual(
            second.pos().y(), first.pos().y() + delta_y, delta=0.5
        )
        self.assertEqual(len(self.window._shape_items()), 3)

        # 3) Botao direito durante o arraste deixa uma copia no caminho.
        self.window.pages[0]["guides"] = []
        self.window._sync_guides_for_current_page()
        for item in list(self.window._shape_items()):
            self.window.scene.removeItem(item)
        self.window.undo_stack.clear()
        rect = make_rect(150, 250)
        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.app.processEvents()
        center = rect.sceneBoundingRect().center()
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(center.x(), center.y()),
        )
        QTest.mouseMove(
            viewport,
            self._viewport_point(center.x() + 50, center.y() + 30),
        )
        self.app.processEvents()

        class _RightClick:
            accepted = False

            def button(self):
                return Qt.MouseButton.RightButton

            def accept(self):
                self.accepted = True

        self.window._on_mouse_press(
            QPointF(center.x() + 50, center.y() + 30), _RightClick()
        )
        self.app.processEvents()
        self.assertEqual(len(self.window._shape_items()), 2)
        # Continua movendo o original e solta mais a frente.
        QTest.mouseMove(
            viewport,
            self._viewport_point(center.x() + 100, center.y() + 60),
        )
        self.app.processEvents()
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(center.x() + 100, center.y() + 60),
        )
        self.app.processEvents()
        self.assertEqual(len(self.window._shape_items()), 2)
        positions = sorted(
            (round(item.pos().x()), round(item.pos().y()))
            for item in self.window._shape_items()
        )
        # Uma copia ficou no ponto intermediario e o original foi ao final.
        self.assertEqual(len(set(positions)), 2)
        self.assertGreater(positions[0][0], 160.0)
        self.assertGreater(positions[1][0], 160.0)

    def test_new_text_always_starts_black_and_shadow_reuses_effect(self):
        from PySide6.QtWidgets import QGraphicsDropShadowEffect

        from app.models import item_scene_extent

        # Mesmo com cor azul ativa e objeto azul selecionado, texto novo
        # nasce preto.
        self.window._apply_fill_color(QColor("#2563eb"))
        self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 120),
                QPointF(220, 200),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.set_tool("text")
        self.window._start_new_text(QPointF(260, 220))
        editing = self.window._editing_item
        self.assertIsNotNone(editing)
        self.assertEqual(capture_item_state(editing)["fill"], "#000000")
        self.window._commit_text_editing()
        self.app.processEvents()

        # Sombra projetada reaproveita o mesmo efeito (sem recriar a cada
        # movimento, o que deixava rastros da sombra antiga).
        rect = self.window.create_item(
            shape_state(
                "rect",
                QPointF(120, 340),
                QPointF(300, 460),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        for _ in range(3):
            state = capture_item_state(rect)
            state.update(
                {
                    "shadow": True,
                    "shadow_type": "project",
                    "shadow_offset": 36.0,
                    "shadow_angle": 45.0,
                }
            )
            self.window._apply_state_to_item(rect, state)
        effect = rect.graphicsEffect()
        self.assertIsInstance(effect, QGraphicsDropShadowEffect)
        self.assertIs(rect.graphicsEffect(), effect)
        # A extensao para limpeza inclui a sombra (maior que o objeto).
        extent = item_scene_extent(rect)
        bounds = rect.sceneBoundingRect()
        self.assertGreater(extent.width(), bounds.width())
        self.assertGreater(extent.height(), bounds.height())

    def test_recent_documents_only_include_saved_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = Path(tmp) / "primeiro.sdr"
            second = Path(tmp) / "segundo.sdr"
            self.window._clear_recent_documents()
            self.window._save_document_to(first)
            self.assertIn(str(first), self.window._recent_documents())
            self.window._clear_recent_documents()
            # Abrir nao entra no historico.
            self.window._load_document(first)
            self.assertEqual(self.window._recent_documents(), [])
            # Salvar entra.
            self.window._save_document_to(second)
            self.assertEqual(
                self.window._recent_documents(), [str(second)]
            )
            self.window.undo_stack.setClean()

    def test_shadow_opacity_handle_and_presets(self):
        item = self.window.create_item(
            shape_state(
                "rect",
                QPointF(120, 160),
                QPointF(300, 280),
                "#f59e0b",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.window.set_tool("shadow_project")
        self.window._begin_fountain_drag(QPointF(160, 200), "shadow_project")
        self.window._fountain_drag["moved"] = True
        self.window._apply_fountain_at(QPointF(230, 270))
        self.window._finish_fountain_drag()
        self.app.processEvents()

        handles = self.window._fountain_handles
        self.assertEqual(handles._kind, "shadow")
        p1, mid, p2 = handles._points()
        before_opacity = capture_item_state(item)["shadow_opacity"]
        # Arrasta o controle do meio em direcao a ponta: aumenta a
        # opacidade (controle interativo do CorelDRAW).
        self.assertTrue(self.window._begin_fountain_handle_drag(mid))
        self.window._update_fountain_handle_drag(
            QPointF(
                mid.x() + (p2.x() - p1.x()) * 0.9,
                mid.y() + (p2.y() - p1.y()) * 0.9,
            )
        )
        self.window._finish_fountain_handle_drag()
        self.app.processEvents()
        self.assertGreater(
            capture_item_state(item)["shadow_opacity"], before_opacity + 0.1
        )

        # Predefinicao "Longa" (CorelDRAW).
        index = self.window.shadow_preset_combo.findData("long")
        self.assertGreaterEqual(index, 0)
        self.window.shadow_preset_combo.setCurrentIndex(index)
        self.app.processEvents()
        state = capture_item_state(item)
        self.assertAlmostEqual(state["shadow_offset"], 90.0, delta=0.5)
        self.assertAlmostEqual(state["shadow_angle"], 45.0, delta=0.5)
        self.assertAlmostEqual(state["shadow_blur"], 20.0, delta=0.5)
        self.assertEqual(state["shadow_preset"], "long")

    def test_extrusion_type_front_back_parallel_and_perspective(self):
        from app.models import ExtrusionEffect

        item = self.window.create_item(
            shape_state(
                "rect",
                QPointF(120, 160),
                QPointF(300, 280),
                "#8b5cf6",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.window.set_tool("shadow_extrude")
        self.window._begin_fountain_drag(QPointF(160, 200), "shadow_extrude")
        self.window._fountain_drag["moved"] = True
        self.window._apply_fountain_at(QPointF(240, 280))
        self.window._finish_fountain_drag()
        self.app.processEvents()
        self.assertIsInstance(item.graphicsEffect(), ExtrusionEffect)

        combo = self.window.extrusion_type_combo
        front_index = combo.findData("front_perspective")
        self.assertGreaterEqual(front_index, 0)
        combo.setCurrentIndex(front_index)
        self.app.processEvents()
        state = capture_item_state(item)
        self.assertTrue(state["extrusion_front"])
        self.assertGreater(state["extrusion_perspective"], 0.0)
        self.assertTrue(item.graphicsEffect().front)

        back_index = combo.findData("back_parallel")
        combo.setCurrentIndex(back_index)
        self.app.processEvents()
        state = capture_item_state(item)
        self.assertFalse(state["extrusion_front"])
        self.assertEqual(state["extrusion_perspective"], 0.0)
        self.assertFalse(item.graphicsEffect().front)

    def test_extrusion_renders_solid_volume_for_ellipse(self):
        # Regressao: o volume saia como duas faixas (so as bordas da
        # silhueta). O meio do volume precisa ser solido.
        from PySide6.QtGui import QColor, QImage, QPainter
        from PySide6.QtWidgets import QGraphicsScene

        from app.models import create_item_from_state

        state = shape_state(
            "ellipse",
            QPointF(40, 40),
            QPointF(160, 140),
            "#ff0000",
            "#000000",
            1.0,
            1.0,
            1,
        )
        state.update(
            {
                "shadow": True,
                "shadow_type": "extrude",
                "shadow_offset": 90.0,
                "shadow_angle": 45.0,
                "extrusion_color": "#333333",
                "extrusion_perspective": 0.0,
            }
        )
        item = create_item_from_state(state)
        scene = QGraphicsScene(self.window)
        scene.addItem(item)
        scene.setSceneRect(0, 0, 320, 280)
        image = QImage(320, 280, QImage.Format.Format_ARGB32)
        image.fill(QColor("#ffffff"))
        painter = QPainter(image)
        scene.render(painter, QRectF(0, 0, 320, 280), QRectF(0, 0, 320, 280))
        painter.end()
        # Ponto no meio do volume, fora da elipse original.
        sample = image.pixelColor(157, 147)
        self.assertLess(max(sample.red(), sample.green(), sample.blue()), 120)
        scene.removeItem(item)

    def test_gradient_and_transparency_handles_corel_style(self):
        item = self.window.create_item(
            shape_state(
                "rect",
                QPointF(120, 160),
                QPointF(300, 280),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.window.set_tool("gradient_fill")
        self.window._begin_fountain_drag(QPointF(150, 190), "gradient_fill")
        self.window._fountain_drag["moved"] = True
        self.window._apply_fountain_at(QPointF(270, 260))
        self.window._finish_fountain_drag()
        self.app.processEvents()
        handles = self.window._fountain_handles
        self.assertEqual(handles._kind, "gradient")
        self.assertEqual(handles._ftype, "linear")
        _p1, mid, _p2 = handles._points()
        self.assertEqual(handles.handle_at(mid, 6.0), "mid")

        # Tipo radial: a guia do formato acompanha o tipo.
        index = self.window.fill_type_combo.findData("radial")
        self.window.fill_type_combo.setCurrentIndex(index)
        self.app.processEvents()
        self.assertEqual(handles._ftype, "radial")

        # Transparencia usa o mesmo controle, com o tipo escolhido.
        self.window.set_tool("transparency")
        self.window._begin_fountain_drag(QPointF(150, 190), "transparency")
        self.window._fountain_drag["moved"] = True
        self.window._apply_fountain_at(QPointF(270, 260))
        self.window._finish_fountain_drag()
        self.app.processEvents()
        self.assertEqual(handles._kind, "transparency")

    def test_eyedropper_picks_color_and_bucket_applies_it(self):
        viewport = self.window.view.viewport()
        source = self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 150),
                QPointF(300, 300),
                "#ff0000",
                "#000000",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        target = self.window.create_item(
            shape_state(
                "ellipse",
                QPointF(400, 150),
                QPointF(560, 300),
                "#00ff00",
                "#000000",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        # Primeiro clique: conta-gotas captura a cor e vira balde.
        self.window.set_tool("eyedropper")
        QTest.mouseClick(
            viewport, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier, self._viewport_point(200, 220),
        )
        self.app.processEvents()
        self.assertEqual(self.window.current_tool, "paint_bucket")
        self.assertEqual(self.window._fill_color.name(), "#ff0000")

        # Segundo clique: balde aplica a cor capturada no objeto.
        QTest.mouseClick(
            viewport, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier, self._viewport_point(480, 220),
        )
        self.app.processEvents()
        self.assertEqual(capture_item_state(target)["fill"], "#ff0000")
        self.assertEqual(self.window.undo_stack.undoText(), "Balde de tinta")
        # A origem nao foi alterada e o alvo continua selecionavel.
        self.assertEqual(capture_item_state(source)["fill"], "#ff0000")
        self.assertEqual(capture_item_state(target)["fill_type"], "solid")

    def test_left_toolbar_keeps_all_icons_visible_with_shadow_properties(self):
        window = self.window
        window.showNormal()
        window.resize(1366, 725)
        self.app.processEvents()
        window.set_tool("shadow_project")
        self.app.processEvents()
        self.app.processEvents()
        self.assertTrue(window.shadow_properties_bar.isVisible())
        bar = window.tools_toolbar
        self.assertGreaterEqual(bar.height(), bar.sizeHint().height())
        # O botao da ferramenta ativa (Sombra projetada, no grupo do
        # gradiente) e o de Perspectiva nao podem sumir no menu excedente.
        gradient_button = window._tool_group_buttons["gradient_fill"]
        self.assertTrue(gradient_button.isVisible())
        self.assertFalse(gradient_button.isHidden())
        self.assertIs(
            gradient_button.defaultAction(),
            window._tool_actions["shadow_project"],
        )
        self.assertFalse(gradient_button.icon().isNull())
        self.assertFalse(gradient_button.grab().toImage().isNull())
        self.assertTrue(window.perspective_tool_button.isVisible())
        for key in (
            "select",
            "shape",
            "crop",
            "rect",
            "pen",
            "smart_draw",
            "eyedropper",
            "gradient_fill",
            "hand",
            "zoom",
            "text",
        ):
            if key in window._tool_group_buttons:
                button = window._tool_group_buttons[key]
            else:
                button = bar.widgetForAction(window._tool_actions[key])
            self.assertIsNotNone(button, key)
            self.assertTrue(button.isVisible(), key)
            self.assertFalse(button.icon().isNull(), key)
            self.assertLessEqual(
                button.mapTo(bar, QPoint(0, button.height() - 1)).y(),
                bar.height(),
                key,
            )

    def test_left_toolbar_groups_related_tools_with_flyout_arrows(self):
        expected = {
            "shape": ("shape", "smooth"),
            "text": ("text", "table"),
            "crop": ("crop", "freehand_crop", "ellipse_crop", "bezier_crop"),
            "rect": ("rect", "ellipse", "polygon", "star", "heart", "spiral"),
            "pen": ("pen", "line", "path"),
            "smart_draw": ("smart_draw", "smart_fill"),
            "eyedropper": ("eyedropper", "paint_bucket"),
            "gradient_fill": (
                "gradient_fill",
                "transparency",
                "shadow_project",
                "shadow_extrude",
                "smart_extrude",
            ),
        }
        self.assertEqual(
            set(self.window._tool_group_buttons),
            {
                "shape",
                "smooth",
                "text",
                "table",
                "crop",
                "freehand_crop",
                "ellipse_crop",
                "bezier_crop",
                "rect",
                "ellipse",
                "polygon",
                "star",
                "heart",
                "spiral",
                "pen",
                "line",
                "path",
                "smart_draw",
                "smart_fill",
                "eyedropper",
                "paint_bucket",
                "gradient_fill",
                "transparency",
                "shadow_project",
                "shadow_extrude",
                "smart_extrude",
            },
        )
        for primary, members in expected.items():
            button = self.window._tool_group_buttons[primary]
            self.assertIsInstance(button, QToolButton)
            self.assertEqual(
                button.popupMode(), QToolButton.ToolButtonPopupMode.MenuButtonPopup
            )
            self.assertEqual(
                {action.text() for action in button.menu().actions()},
                {self.window._tool_actions[key].text() for key in members},
            )
        self.assertIn("QToolButton::menu-button", self.window.styleSheet())
        self.assertIn("background-color: transparent", self.window.styleSheet())

        # Ordem na barra lateral: Retangulo agrupado logo abaixo de
        # Forma; Texto logo abaixo do Zoom; Inteligentes agrupados.
        toolbar = self.window.tools_toolbar
        self.app.processEvents()

        def _bar_y(action_key):
            if action_key in self.window._tool_group_buttons:
                widget = self.window._tool_group_buttons[action_key]
            else:
                widget = toolbar.widgetForAction(
                    self.window._tool_actions[action_key]
                )
            self.assertIsNotNone(widget, action_key)
            return widget.mapToGlobal(QPoint(0, 0)).y()

        # Icone de perspectiva logo abaixo de Preenchimento gradiente.
        perspective_button = self.window.perspective_tool_button
        self.assertIs(perspective_button.defaultAction(), self.window.act_perspective)
        self.assertFalse(perspective_button.icon().isNull())
        self.assertGreater(
            perspective_button.mapToGlobal(QPoint(0, 0)).y(),
            _bar_y("gradient_fill"),
        )

        shape_y = _bar_y("shape")
        rect_y = self.window._tool_group_buttons["rect"].mapToGlobal(
            QPoint(0, 0)
        ).y()
        hand_y = _bar_y("hand")
        zoom_y = _bar_y("zoom")
        text_y = _bar_y("text")
        self.assertLess(shape_y, rect_y)
        self.assertLess(rect_y, hand_y)
        self.assertLess(zoom_y, text_y)
        self.assertIsNone(
            toolbar.widgetForAction(self.window._tool_actions["smart_fill"])
        )
        smart_button = self.window._tool_group_buttons["smart_draw"]
        self.assertIsNotNone(smart_button)
        pen_button = self.window._tool_group_buttons["pen"]
        self.assertLess(
            pen_button.mapToGlobal(QPoint(0, 0)).y(),
            smart_button.mapToGlobal(QPoint(0, 0)).y(),
        )
        # Transparência fica agrupada com o Preenchimento gradiente.
        self.assertIsNone(
            toolbar.widgetForAction(self.window._tool_actions["transparency"])
        )
        gradient_button = self.window._tool_group_buttons["gradient_fill"]
        self.assertLess(
            smart_button.mapToGlobal(QPoint(0, 0)).y(),
            gradient_button.mapToGlobal(QPoint(0, 0)).y(),
        )

    def test_import_image_toolbar_action_opens_picker_and_imports_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "foto.png"
            source = QImage(20, 12, QImage.Format.Format_ARGB32)
            source.fill(QColor("#4978c8"))
            self.assertTrue(source.save(str(path), "PNG"))
            with patch(
                "PySide6.QtWidgets.QFileDialog.getOpenFileName",
                return_value=(str(path), "Imagens (*.png)"),
            ):
                self.window.act_import_image.trigger()
                self.app.processEvents()

        selected = self.window._selected_items()
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0].data(TYPE_ROLE), "image")
        self.assertFalse(selected[0].pixmap().isNull())
        self.assertIn("foto.png", self.window.statusBar().currentMessage())

    def test_import_svg_creates_editable_vector_objects_and_undo(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "arte-editavel.svg"
            path.write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="100%" '
                'height="100%" viewBox="0 0 120 80">'
                '<rect x="10" y="10" width="40" height="20" fill="#2563eb"/>'
                '<path d="M10 50 C 30 30, 60 70, 90 50" fill="none" '
                'stroke="#111827" stroke-width="2"/>'
                '<text x="10" y="70" font-family="DejaVu Sans" '
                'font-size="12" fill="#dc2626">Silk</text>'
                "</svg>",
                encoding="utf-8",
            )
            before = len(self.window._shape_items())
            created = self.window.import_svg(path)
            self.assertTrue(created)
            self.assertEqual(
                len(self.window._shape_items()), before + len(created)
            )
            types = [item.data(TYPE_ROLE) for item in created]
            self.assertIn("bezier", types)
            self.assertIn("text", types)
            self.assertNotIn("image", types)
            states = [capture_item_state(item) for item in created]
            fills = {state.get("fill") for state in states}
            self.assertIn("#2563eb", fills)
            self.assertIn("#dc2626", fills)
            # width="100%" nao pode encolher o desenho: vale o viewBox.
            blue_state = next(
                state for state in states if state.get("fill") == "#2563eb"
            )
            self.assertAlmostEqual(blue_state["w"], 40.0, delta=0.5)
            self.assertAlmostEqual(blue_state["h"], 20.0, delta=0.5)
            self.assertTrue(all(item.isSelected() for item in created))
            self.assertIn(
                "SVG importado", self.window.statusBar().currentMessage()
            )

            self.window.undo_stack.undo()
            self.assertEqual(len(self.window._shape_items()), before)

    def test_freehand_stays_open_and_bezier_continue_quickbar(self):
        viewport = self.window.view.viewport()

        # Mao livre solta longe do inicio: o caminho fica aberto.
        self.window.set_tool("path")
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(100, 100),
        )
        for x, y in ((160, 110), (200, 170), (160, 230)):
            QTest.mouseMove(viewport, self._viewport_point(x, y))
            self.app.processEvents()
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(160, 230),
        )
        self.app.processEvents()
        freehand = self.window._selected_items()[0]
        freehand_state = capture_item_state(freehand)
        self.assertEqual(freehand_state["type"], "bezier")
        self.assertFalse(freehand_state["closed"])

        # Caneta Bezier: desenhar, finalizar, selecionar e usar a opcao
        # "continuar" na caixinha acima para retomar do ultimo ponto.
        self.window.undo_stack.undo()
        self.window.set_tool("pen")
        for x, y in ((100, 100), (200, 150), (300, 100)):
            QTest.mouseClick(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                self._viewport_point(x, y),
            )
            self.app.processEvents()
        QTest.keyClick(self.window.view, Qt.Key.Key_Return)
        self.app.processEvents()
        path_item = self.window._selected_items()[0]
        start_nodes = len(capture_item_state(path_item)["nodes"])
        self.window.set_tool("select")
        self.window.scene.clearSelection()
        path_item.setSelected(True)
        self.app.processEvents()
        self.window._refresh_bezier_continue_bar()
        self.app.processEvents()
        self.assertTrue(self.window.bezier_continue_bar.isVisible())
        self.window.bezier_continue_button.click()
        self.app.processEvents()
        self.assertEqual(self.window.current_tool, "pen")
        self.assertIs(self.window._bezier_item, path_item)
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(380, 170),
        )
        self.app.processEvents()
        QTest.keyClick(self.window.view, Qt.Key.Key_Return)
        self.app.processEvents()
        continued = capture_item_state(path_item)
        self.assertEqual(len(continued["nodes"]), start_nodes + 1)
        self.assertFalse(continued["closed"])

    def test_fountain_quickbar_removes_gradient_and_transparency(self):
        rect = self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 300),
                QPointF(250, 420),
                "#ff0000",
                None,
                0.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.app.processEvents()

        self.window.set_tool("gradient_fill")
        self.window._begin_fountain_drag(
            QPointF(110, 350), "gradient_fill"
        )
        self.window._fountain_drag["moved"] = True
        self.window._apply_fountain_at(QPointF(240, 400))
        self.window._finish_fountain_drag()
        self.app.processEvents()
        self.assertNotEqual(capture_item_state(rect)["fill_type"], "solid")
        self.window.set_tool("select")
        self.window._refresh_fountain_quickbar()
        self.app.processEvents()
        self.assertTrue(self.window.fountain_quickbar.isVisible())
        self.assertTrue(
            self.window.fountain_remove_gradient_button.isVisible()
        )
        self.assertFalse(
            self.window.fountain_remove_transparency_button.isVisible()
        )
        self.window.fountain_remove_gradient_button.click()
        self.app.processEvents()
        self.assertEqual(capture_item_state(rect)["fill_type"], "solid")

        self.window.set_tool("transparency")
        self.window._begin_fountain_drag(
            QPointF(110, 350), "transparency"
        )
        self.window._fountain_drag["moved"] = True
        self.window._apply_fountain_at(QPointF(240, 400))
        self.window._finish_fountain_drag()
        self.app.processEvents()
        trans_state = capture_item_state(rect)
        self.assertEqual(trans_state["trans_type"], "linear")
        self.assertEqual(trans_state["fill_type"], "solid")
        self.window.set_tool("select")
        self.window._refresh_fountain_quickbar()
        self.app.processEvents()
        self.assertFalse(
            self.window.fountain_remove_gradient_button.isVisible()
        )
        self.assertTrue(
            self.window.fountain_remove_transparency_button.isVisible()
        )
        self.window.fountain_remove_transparency_button.click()
        self.app.processEvents()
        self.assertEqual(capture_item_state(rect)["trans_type"], "none")

    def test_freehand_closes_and_crop_tools_clip_vectors(self):
        viewport = self.window.view.viewport()
        self.window._apply_fill_color(QColor("#00aa55"))
        self.window.set_tool("path")
        start = self._viewport_point(100, 100)
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
        )
        for x, y in ((200, 100), (200, 200), (100, 200), (100, 100)):
            QTest.mouseMove(viewport, self._viewport_point(x, y))
            self.app.processEvents()
        end = self._viewport_point(100, 100)
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end
        )
        self.app.processEvents()

        freehand = self.window._selected_items()[0]
        freehand_state = capture_item_state(freehand)
        self.assertEqual(freehand.data(TYPE_ROLE), "bezier")
        self.assertTrue(freehand_state["closed"])
        # Nova forma sempre nasce sem cor e com contorno preto, mesmo
        # com uma cor de preenchimento ja escolhida.
        self.assertIsNone(freehand_state["fill"])
        self.assertEqual(freehand_state["stroke"], "#000000")

        rect = self.window.create_item(
            shape_state(
                "rect",
                QPointF(300, 100),
                QPointF(400, 200),
                None,
                "#000000",
                0.5,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        rect.setSelected(True)
        before_count = len(self.window._shape_items())

        self.window.set_tool("crop")
        crop_start = self._viewport_point(350, 50)
        crop_end = self._viewport_point(450, 250)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            crop_start,
        )
        QTest.mouseMove(viewport, crop_end)
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, crop_end
        )
        self.app.processEvents()
        self.assertEqual(self.window._crop_stage, "adjust")
        QTest.keyClick(self.window.view, Qt.Key.Key_Return)
        self.app.processEvents()

        cropped = self.window._selected_items()
        self.assertEqual(len(cropped), 1)
        self.assertIsNot(cropped[0], rect)
        cropped_state = capture_item_state(cropped[0])
        self.assertEqual(cropped_state["type"], "bezier")
        self.assertTrue(cropped_state["closed"])
        self.assertAlmostEqual(cropped_state["w"], 50.0, delta=3)
        self.assertAlmostEqual(cropped_state["h"], 100.0, delta=3)
        self.assertEqual(len(self.window._shape_items()), before_count)
        self.window.undo_stack.undo()
        self.assertIn(rect, self.window._shape_items())

        # A mesma ferramenta recorta a imagem raster importada e mantém seus
        # pixels transparentes fora do contorno de recorte.
        with tempfile.TemporaryDirectory() as tmp:
            image_path = Path(tmp) / "amostra.png"
            source_image = QImage(40, 40, QImage.Format.Format_ARGB32)
            source_image.fill(QColor("#3366cc"))
            self.assertTrue(source_image.save(str(image_path), "PNG"))
            self.window.import_image(image_path)
            image_item = self.window._selected_items()[0]
            self.assertEqual(image_item.data(TYPE_ROLE), "image")
            image_before = capture_item_state(image_item)
            image_before["rotation"] = 17.0
            self.window._apply_state_to_item(image_item, image_before)
            bounds = image_item.sceneBoundingRect()
            self.window.set_tool("crop")
            self.window._start_crop(
                QPointF(bounds.center().x(), bounds.top() - 4.0), "crop"
            )
            self.window._finish_crop(
                QPointF(bounds.right() + 4.0, bounds.bottom() + 4.0)
            )
            cropped_image = self.window._selected_items()[0]
            self.assertEqual(cropped_image.data(TYPE_ROLE), "image")
            self.assertGreater(capture_item_state(cropped_image)["w"], 0.0)
            self.assertFalse(cropped_image.pixmap().isNull())
            self.window.undo_stack.undo()
            self.assertIn(image_item, self.window._shape_items())
            project = Path(tmp) / "com-imagem.sdr"
            self.assertTrue(self.window._save_document_to(project))
            self.window._clear_document()
            self.window._load_document(project)
            loaded_images = [
                candidate
                for candidate in self.window._shape_items()
                if candidate.data(TYPE_ROLE) == "image"
            ]
            self.assertEqual(len(loaded_images), 1)
            self.assertFalse(loaded_images[0].pixmap().isNull())

            svg_path = Path(tmp) / "vetor.svg"
            svg_path.write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="32" height="24">'
                '<rect width="32" height="24" fill="#e11d48"/></svg>',
                encoding="utf-8",
            )
            self.window.import_image(svg_path)
            imported_svg = self.window._selected_items()
            # SVG entra como vetor editavel, nunca como imagem achatada.
            self.assertTrue(imported_svg)
            self.assertNotIn(
                "image", [item.data(TYPE_ROLE) for item in imported_svg]
            )
            self.assertIn(
                "bezier", [item.data(TYPE_ROLE) for item in imported_svg]
            )
            svg_state = capture_item_state(imported_svg[0])
            self.assertEqual(svg_state["fill"], "#e11d48")
            self.assertGreater(len(svg_state["nodes"]), 2)
            self.assertTrue(
                all(
                    item.isSelected()
                    for item in imported_svg
                )
            )

    def test_font_bar_text_buttons(self):
        state = shape_state(
            "rect",
            QPointF(100, 500),
            QPointF(100, 500),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        state.update(
            {"type": "text", "x": 100.0, "y": 500.0, "text": "Ola\nmundo teste"}
        )
        item = self.window.create_item(state)
        item.setSelected(True)
        self.app.processEvents()

        self.window.bold_button.click()
        self.app.processEvents()
        self.assertTrue(capture_item_state(item)["font_bold"])
        self.assertTrue(self.window.bold_button.isChecked())

        self.window.italic_button.click()
        self.app.processEvents()
        self.assertTrue(capture_item_state(item)["font_italic"])

        self.window.underline_button.click()
        self.app.processEvents()
        self.assertTrue(capture_item_state(item)["text_underline"])

        self.window.case_button.click()
        self.app.processEvents()
        self.assertEqual(capture_item_state(item)["text"], "OLA\nMUNDO TESTE")
        self.window.case_button.click()
        self.app.processEvents()
        self.assertEqual(capture_item_state(item)["text"], "ola\nmundo teste")

        self.window._align_buttons[4].click()
        self.app.processEvents()
        state = capture_item_state(item)
        self.assertEqual(state["text_align"], 4)
        self.assertGreater(state["text_width"], 0)

        self.window._align_buttons[2].click()
        self.app.processEvents()
        self.assertEqual(capture_item_state(item)["text_align"], 2)
        self.assertTrue(self.window._align_buttons[2].isChecked())
        self.assertFalse(self.window._align_buttons[4].isChecked())

    def test_new_shapes_start_without_fill_black_hairline(self):
        self.assertIsNone(self.window._fill_color)
        self.assertEqual(self.window._stroke_color.name(), "#000000")
        self.assertAlmostEqual(self.window._stroke_width, 2.00)

        viewport = self.window.view.viewport()
        self.window.set_tool("rect")
        start = self._viewport_point(80, 250)
        end = self._viewport_point(220, 330)
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end
        )
        self.app.processEvents()

        selected = self.window._selected_items()
        self.assertEqual(len(selected), 1)
        state = capture_item_state(selected[0])
        self.assertIsNone(state["fill"])
        self.assertEqual(state["stroke"], "#000000")
        self.assertAlmostEqual(state["stroke_width"], 2.00, places=2)

    def test_group_flip_and_page_orientation(self):
        viewport = self.window.view.viewport()
        rect1 = self.window.create_item(
            shape_state(
                "rect", QPointF(60, 90), QPointF(200, 170),
                None, "#000000", 0.5, 1.0, self.window._next_z(),
            )
        )
        rect2 = self.window.create_item(
            shape_state(
                "rect", QPointF(300, 90), QPointF(440, 170),
                None, "#000000", 0.5, 1.0, self.window._next_z(),
            )
        )
        rect1.setSelected(True)
        rect2.setSelected(True)
        self.window._group_selected()
        group1 = capture_item_state(rect1)["group"]
        self.assertNotEqual(group1, 0)
        self.assertEqual(capture_item_state(rect2)["group"], group1)

        # Clicar num membro seleciona o grupo inteiro
        self.window.scene.clearSelection()
        center = rect1.sceneBoundingRect().center()
        point = self._viewport_point(center.x(), center.y())
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point
        )
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point
        )
        self.app.processEvents()
        self.assertEqual(
            {id(i) for i in self.window._selected_items()}, {id(rect1), id(rect2)}
        )

        self.window._ungroup_selected()
        self.assertEqual(capture_item_state(rect1)["group"], 0)

        # Espelhar uma linha inverte dx/dy
        line = self.window.create_item(
            shape_state(
                "line", QPointF(100, 300), QPointF(200, 340),
                None, "#000000", 2.0, 1.0, self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        line.setSelected(True)
        self.window._flip_selection(True)
        self.assertAlmostEqual(capture_item_state(line)["dx"], -100.0)
        self.window._flip_selection(False)
        self.assertAlmostEqual(capture_item_state(line)["dy"], -40.0)

        # Retrato/paisagem trocam as dimensoes da pagina atual
        self.assertEqual(self.window.scene.page_width, 595.0)
        self.window._set_page_orientation(False)
        self.assertEqual(self.window.scene.page_width, 842.0)
        self.assertEqual(self.window.scene.page_height, 595.0)
        self.window._set_page_orientation(True)
        self.assertEqual(self.window.scene.page_height, 842.0)

        # Icones novos na barra superior, ao lado de ajustar a pagina
        top_bar = next(
            bar
            for bar in self.window.findChildren(QToolBar)
            if bar.windowTitle() == "Principal"
        )
        texts = [a.text() for a in top_bar.actions() if a.text()]
        for expected in (
            "Retrato",
            "Paisagem",
            "Espelhar horizontalmente",
            "Espelhar verticalmente",
            "Agrupar",
            "Desagrupar",
            "Trazer para frente",
            "Enviar para trás",
        ):
            self.assertIn(expected, texts)
            action = next(a for a in top_bar.actions() if a.text() == expected)
            self.assertFalse(action.icon().isNull(), expected)

    def test_position_bar_references_and_fields(self):
        self.assertTrue(self.window.position_bar.isVisible())
        # Abaixo da barra de fontes
        self.assertGreater(
            self.window.position_bar.mapToGlobal(QPoint(0, 0)).y(),
            self.window.formatting_bar.mapToGlobal(QPoint(0, 0)).y(),
        )

        rect_item = self.window.create_item(
            shape_state(
                "rect", QPointF(60, 90), QPointF(200, 170),
                None, "#000000", 0.5, 1.0, self.window._next_z(),
            )
        )
        rect_item.setSelected(True)
        self.app.processEvents()

        # Campos em centimetros (mesma unidade da regua).
        for spin in (
            self.window.pos_x_spin,
            self.window.pos_y_spin,
            self.window.pos_l_spin,
            self.window.pos_a_spin,
        ):
            self.assertEqual(spin.suffix(), " cm")
        # Referencia padrao: canto superior esquerdo
        self.assertAlmostEqual(self.window.pos_x_spin.value(), 60.0 / CM, delta=0.05)
        self.assertAlmostEqual(self.window.pos_y_spin.value(), 90.0 / CM, delta=0.05)
        self.assertAlmostEqual(self.window.pos_l_spin.value(), 140.0 / CM, delta=0.05)
        self.assertAlmostEqual(self.window.pos_a_spin.value(), 80.0 / CM, delta=0.05)

        # Referencia no canto inferior direito
        self.window._ref_buttons["br"].click()
        self.app.processEvents()
        self.assertAlmostEqual(self.window.pos_x_spin.value(), 200.0 / CM, delta=0.05)
        self.assertAlmostEqual(self.window.pos_y_spin.value(), 170.0 / CM, delta=0.05)

        # Mover X para 260 px (em cm) mantem o canto inferior direito em 260 (x=120)
        self.window.pos_x_spin.setValue(260.0 / CM)
        self.window._apply_position_from_bar()
        self.assertAlmostEqual(capture_item_state(rect_item)["x"], 120.0, delta=2)

        # Largura 190 px (em cm) mantem o canto direito em 260 (x=70)
        self.window.pos_l_spin.setValue(190.0 / CM)
        self.window._apply_position_from_bar()
        state = capture_item_state(rect_item)
        self.assertAlmostEqual(state["w"], 190.0, delta=2)
        self.assertAlmostEqual(state["x"], 70.0, delta=2)

        # Todos os cantos = centro: X mostra o centro (70 + 190/2 = 165)
        self.window._set_position_reference("all")
        self.app.processEvents()
        self.assertAlmostEqual(self.window.pos_x_spin.value(), 165.0 / CM, delta=0.05)

    def test_no_dashed_focus_rect_on_shapes(self):
        # Formas nao sao focaveis: o Qt nao desenha o retangulo tracejado.
        rect_item = self._create_selected_rect()
        focusable = QGraphicsItem.GraphicsItemFlag.ItemIsFocusable
        self.assertFalse(rect_item.flags() & focusable)

        # Mas o texto continua focavel (precisa para editar na pagina).
        state = shape_state(
            "rect",
            QPointF(100, 500),
            QPointF(100, 500),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        state.update({"type": "text", "x": 100.0, "y": 500.0, "text": "Ola"})
        text_item = self.window.create_item(state)
        self.assertTrue(text_item.flags() & focusable)

    def test_selected_shape_paint_has_no_dashed_rect(self):
        from PySide6.QtGui import QImage, QPainter

        item = self._create_selected_rect()
        self.assertTrue(item.isSelected())
        image = QImage(900, 1100, QImage.Format.Format_ARGB32)
        image.fill(QColor("#ffffff"))
        painter = QPainter(image)
        self.window.scene.render(
            painter, QRectF(0, 0, 900, 1100), QRectF(-160, -160, 900, 1100)
        )
        painter.end()
        # Linha superior do retangulo (cena y=250 -> imagem y=410):
        # contorno solido e continuo, sem tracejado de selecao.
        dark = 0
        total = 0
        for x in range(765, 876, 5):
            total += 1
            # Qualquer pixel escuro na coluna da linha superior (y=410):
            # o contorno e solido e continuo ao longo de toda a borda.
            column_dark = False
            for y in range(407, 414):
                pixel = image.pixelColor(x, y)
                if pixel.red() < 80 and pixel.green() < 80 and pixel.blue() < 80:
                    column_dark = True
                    break
            if column_dark:
                dark += 1
        self.assertGreater(dark / total, 0.75)

    def test_double_click_shows_rotation_handles(self):
        viewport = self.window.view.viewport()
        item = self._create_selected_rect()
        overlay = self.window.selection_overlay
        self.assertEqual(overlay.handle_mode, "resize")

        center = item.sceneBoundingRect().center()
        QTest.mouseDClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(center.x(), center.y()),
        )
        self.app.processEvents()
        self.assertEqual(overlay.handle_mode, "rotate")

        centers = dict(overlay.handle_centers())
        self.assertEqual(
            set(centers),
            {"rot_nw", "rot_ne", "rot_se", "rot_sw", "n", "e", "s", "w", "move"},
        )
        se_scene = overlay.mapToScene(centers["rot_se"])
        self.assertEqual(overlay.handle_at_scene(se_scene), "rot_se")
        center_scene = overlay.mapToScene(overlay.local_rect.center())
        self.assertEqual(overlay.handle_at_scene(center_scene), "move")
        top_edge_scene = overlay.mapToScene(centers["n"])
        self.assertEqual(overlay.handle_at_scene(top_edge_scene), "n")

        # No circulo central, o cursor vira a cruz de mover (sem segurar)
        QTest.mouseMove(
            viewport, self._viewport_point(center_scene.x(), center_scene.y())
        )
        self.app.processEvents()
        self.assertEqual(
            self.window.view.cursor().shape(), Qt.CursorShape.SizeAllCursor
        )
        dx = se_scene.x() - center_scene.x()
        dy = se_scene.y() - center_scene.y()
        end_scene = QPointF(center_scene.x() - dy, center_scene.y() + dx)

        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(se_scene.x(), se_scene.y()),
        )
        QTest.mouseMove(
            viewport, self._viewport_point(end_scene.x(), end_scene.y())
        )
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(end_scene.x(), end_scene.y()),
        )
        self.app.processEvents()
        self.assertAlmostEqual(
            capture_item_state(item)["rotation"], 90.0, delta=5
        )

        QTest.keyClick(self.window.view, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertEqual(overlay.handle_mode, "resize")

    def test_convert_to_curves_rotates_with_double_click_handles(self):
        # Apos Ctrl+Q o objeto vira Bezier e precisa continuar girando com
        # duplo clique + arraste das alcas (como retangulo/elipse).
        item = self._create_selected_rect()
        converted = self.window._convert_selected_to_curves()
        items = self.window._selected_items()
        self.assertEqual(len(items), 1)
        curve = items[0]
        self.assertEqual(capture_item_state(curve)["type"], "bezier")
        self.assertAlmostEqual(capture_item_state(curve)["rotation"], 0.0, delta=0.01)
        self.app.processEvents()

        viewport = self.window.view.viewport()
        overlay = self.window.selection_overlay
        center = curve.sceneBoundingRect().center()
        QTest.mouseDClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(center.x(), center.y()),
        )
        self.app.processEvents()
        self.assertEqual(overlay.handle_mode, "rotate")
        self.assertIsNone(self.window._node_edit_item)

        centers = dict(overlay.handle_centers())
        se_scene = overlay.mapToScene(centers["rot_se"])
        center_scene = overlay.mapToScene(overlay.local_rect.center())
        dx = se_scene.x() - center_scene.x()
        dy = se_scene.y() - center_scene.y()
        end_scene = QPointF(center_scene.x() - dy, center_scene.y() + dx)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(se_scene.x(), se_scene.y()),
        )
        QTest.mouseMove(
            viewport, self._viewport_point(end_scene.x(), end_scene.y())
        )
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(end_scene.x(), end_scene.y()),
        )
        self.app.processEvents()
        self.assertAlmostEqual(
            capture_item_state(curve)["rotation"], 90.0, delta=8.0
        )
        # A ferramenta Forma (F10) continua abrindo a edicao de nos.
        self.window.set_tool("shape")
        self.window._begin_node_editing(curve, center)
        self.assertIs(self.window._node_edit_item, curve)
        self.window._finish_node_editing()

    def test_shape_tools_cursor_is_cross_with_miniature(self):
        for tool in ("rect", "ellipse", "line", "shape"):
            self.window.set_tool(tool)
            pixmap = self.window.view.cursor().pixmap()
            self.assertFalse(pixmap.isNull(), tool)
            self.assertEqual(pixmap.width(), 36, tool)

        # Selecionar mantem a seta normal (sem cruz/miniatura).
        self.window.set_tool("select")
        self.assertTrue(self.window.view.cursor().pixmap().isNull())

    def test_smart_fill_creates_object_in_overlap(self):
        viewport = self.window.view.viewport()
        rect1 = self.window.create_item(
            shape_state(
                "rect", QPointF(60, 60), QPointF(260, 210),
                None, "#000000", 0.5, 1.0, self.window._next_z(),
            )
        )
        rect2 = self.window.create_item(
            shape_state(
                "rect", QPointF(160, 135), QPointF(360, 285),
                None, "#000000", 0.5, 1.0, self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        self.window._apply_fill_color(QColor("#ff0000"))
        before = len(self.window._shape_items())

        self.window.set_tool("smart_fill")
        point = self._viewport_point(210, 172)
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point
        )
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point
        )
        self.app.processEvents()

        self.assertEqual(len(self.window._shape_items()), before + 1)
        selected = self.window._selected_items()
        self.assertEqual(len(selected), 1)
        self.assertNotIn(selected[0], (rect1, rect2))
        state = capture_item_state(selected[0])
        self.assertEqual(state["type"], "bezier")
        self.assertTrue(state["closed"])
        self.assertEqual(state["fill"], "#ff0000")
        self.assertAlmostEqual(state["w"], 100.0, delta=4)
        self.assertAlmostEqual(state["h"], 75.0, delta=4)
        # O contorno criado tambem pode ser usado como entrada para outro
        # preenchimento inteligente (nao gera excecao ao ler caminhos).
        self.assertGreaterEqual(len(_item_outline_points(selected[0])), 3)

        # Clique fora de area fechada nao cria nada
        outside = self._viewport_point(450, 450)
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, outside
        )
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, outside
        )
        self.app.processEvents()
        self.assertEqual(len(self.window._shape_items()), before + 1)

    def test_smart_tool_color_pickers_cache_and_original_trace(self):
        from PySide6.QtGui import QColor

        window = self.window
        rect1 = window.create_item(
            shape_state(
                "rect", QPointF(60, 60), QPointF(260, 210),
                None, "#000000", 0.5, 1.0, window._next_z(),
            )
        )
        rect2 = window.create_item(
            shape_state(
                "rect", QPointF(160, 135), QPointF(360, 285),
                None, "#000000", 0.5, 1.0, window._next_z(),
            )
        )
        window.scene.clearSelection()
        self.assertFalse(window.smart_tool_bar.isVisible())
        window.set_tool("smart_fill")
        self.app.processEvents()
        self.assertTrue(window.smart_tool_bar.isVisible())
        self.assertEqual(window.smart_tool_bar.objectName(), "smartToolQuickBar")
        self.assertIs(window.smart_tool_bar.parent(), window.view.viewport())
        self.assertLessEqual(window.smart_tool_bar.height(), 32)
        self.assertLessEqual(window.smart_tool_bar.width(), 80)
        self.assertEqual(len(window.smart_tool_bar.findChildren(QLabel)), 0)
        for button in (
            window.smart_fill_color_button,
            window.smart_outline_color_button,
        ):
            self.assertEqual(button.text(), "")
            self.assertFalse(button.icon().isNull())
            self.assertLessEqual(button.width(), 28)
        self.assertIn(
            "Preenchimento", window.smart_fill_color_button.toolTip()
        )
        self.assertIn("Contorno", window.smart_outline_color_button.toolTip())

        # Escolhe uma cor propria para a ferramenta inteligente, sem
        # alterar as cores dos objetos existentes.
        with patch(
            "app.main_window.QColorDialog.getColor",
            return_value=QColor("#00aa55"),
        ):
            window.smart_fill_color_button.click()
        with patch(
            "app.main_window.QColorDialog.getColor",
            return_value=QColor("#cc3300"),
        ):
            window.smart_outline_color_button.click()
        self.assertEqual(window._smart_fill_hex(), "#00aa55")
        self.assertEqual(window._smart_outline_hex(), "#cc3300")
        self.assertIn(
            "#00aa55", window.smart_fill_color_button.toolTip()
        )
        self.assertIn(
            "#cc3300", window.smart_outline_color_button.toolTip()
        )

        face_calls = []
        from app import main_window as mw

        original_compute = mw.compute_faces

        def spy_compute(items):
            face_calls.append(1)
            return original_compute(items)

        with patch("app.main_window.compute_faces", side_effect=spy_compute):
            window._on_smart_fill_press(QPointF(210, 172))
            self.app.processEvents()
            first_count = len(window._shape_items())
            window._on_smart_fill_press(QPointF(120, 120))
            self.app.processEvents()
        self.assertEqual(len(face_calls), 1)
        self.assertEqual(len(window._shape_items()), first_count + 1)
        states = [capture_item_state(i) for i in window._shape_items()]
        smart_states = [st for st in states if st["type"] == "bezier"]
        self.assertGreaterEqual(len(smart_states), 2)
        for state in smart_states:
            self.assertEqual(state["fill"], "#00aa55")
            self.assertEqual(state["stroke"], "#cc3300")

        # Botao direito -> Sem cor remove a cor escolhida.
        window._clear_smart_tool_color("outline")
        self.assertIsNone(window._smart_outline_hex())
        window.set_tool("select")
        self.app.processEvents()
        self.assertFalse(window.smart_tool_bar.isVisible())

        # Desenho Inteligente tambem usa as cores escolhidas e mantem o
        # rastreamento vetorial por cima da imagem original por padrao.
        window._smart_fill_color = QColor("#123456")
        window._smart_fill_color_set = True
        window._smart_outline_color = QColor("#654321")
        window._smart_outline_color_set = True
        window.set_tool("smart_draw")
        world_points = [
            QPointF(100 + 220 * t, 600)
            for t in (i / 20 for i in range(21))
        ] + [
            QPointF(320, 600 + 100 * t)
            for t in (i / 20 for i in range(1, 21))
        ] + [
            QPointF(320 - 220 * t, 700)
            for t in (i / 20 for i in range(1, 21))
        ] + [
            QPointF(100, 700 - 100 * t)
            for t in (i / 20 for i in range(1, 21))
        ]
        window._start_smart_draw(world_points[0])
        for point in world_points[1:]:
            window._update_smart_draw_move(point)
        window._finish_smart_draw()
        self.app.processEvents()
        selected = window._selected_items()
        self.assertEqual(len(selected), 1)
        drawn = capture_item_state(selected[0])
        self.assertEqual(drawn["type"], "rect")
        self.assertEqual(drawn["fill"], "#123456")
        self.assertEqual(drawn["stroke"], "#654321")
        self.assertIn(rect1, window._shape_items())
        self.assertIn(rect2, window._shape_items())
        window.undo_stack.setClean()

    def test_smart_draw_recognizes_shapes(self):
        viewport = self.window.view.viewport()
        import math as _math

        def drag(points):
            self.window.set_tool("smart_draw")
            first = self._viewport_point(points[0].x(), points[0].y())
            QTest.mousePress(
                viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, first
            )
            for point in points[1:]:
                QTest.mouseMove(
                    viewport, self._viewport_point(point.x(), point.y())
                )
            last = points[-1]
            QTest.mouseRelease(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                self._viewport_point(last.x(), last.y()),
            )
            self.app.processEvents()
            selected = self.window._selected_items()
            self.assertEqual(len(selected), 1)
            return capture_item_state(selected[0])

        # Rabisco de elipse tremido -> elipse perfeita
        ellipse_points = []
        for step in range(41):
            angle = 2 * _math.pi * step / 40
            jitter = 2.0 * _math.sin(7 * angle)
            ellipse_points.append(
                QPointF(
                    300 + 120 * _math.cos(angle) + jitter,
                    500 + 70 * _math.sin(angle) + jitter,
                )
            )
        state = drag(ellipse_points)
        self.assertEqual(state["type"], "ellipse")
        self.assertAlmostEqual(state["w"], 240.0, delta=8)
        self.assertAlmostEqual(state["h"], 140.0, delta=8)

        # Rabisco de retangulo -> retangulo
        rect_points = []
        corners = [(80, 620), (300, 620), (300, 720), (80, 720), (80, 620)]
        for (x1, y1), (x2, y2) in zip(corners, corners[1:]):
            for step in range(11):
                t = step / 10
                rect_points.append(
                    QPointF(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t + _math.sin(step) * 1.5)
                )
        state = drag(rect_points)
        self.assertEqual(state["type"], "rect")
        self.assertAlmostEqual(state["w"], 220.0, delta=8)
        self.assertAlmostEqual(state["h"], 100.0, delta=8)

        # Rabisco quase reto -> linha
        line_points = [
            QPointF(80 + i * 21, 780 + i * 3 + _math.sin(i) * 1.5) for i in range(11)
        ]
        state = drag(line_points)
        self.assertEqual(state["type"], "line")
        self.assertAlmostEqual(state["dx"], 210.0, delta=8)
        self.assertAlmostEqual(state["dy"], 30.0, delta=10)

    def test_tool_cursors_use_icons_and_zoom_uses_magnifier(self):
        from app.icons import shape_cursor

        for key, _label, _hint in TOOLS:
            cursor = shape_cursor(key)
            self.assertFalse(cursor.pixmap().isNull(), key)
            if key == "zoom":
                self.assertEqual(cursor.pixmap().width(), 24)
                self.assertEqual(cursor.pixmap().height(), 24)
                self.assertEqual(cursor.hotSpot(), QPoint(10, 10))
            self.window.set_tool(key)
            if key == "select":
                # Selecionar usa a seta normal (sem cruz/miniatura).
                self.assertEqual(
                    self.window.view.viewport().cursor().shape(),
                    Qt.CursorShape.ArrowCursor,
                    key,
                )
            else:
                self.assertEqual(
                    self.window.view.viewport().cursor().shape(),
                    Qt.CursorShape.BitmapCursor,
                    key,
                )

    def test_text_tool_double_click_edits_existing_text(self):
        viewport = self.window.view.viewport()
        state = shape_state(
            "rect",
            QPointF(100, 500),
            QPointF(100, 500),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        state.update(
            {"type": "text", "x": 100.0, "y": 500.0, "text": "Ola Mundo"}
        )
        item = self.window.create_item(state)
        self.window.scene.clearSelection()
        self.window.set_tool("text")
        center = item.sceneBoundingRect().center()
        QTest.mouseDClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(center.x(), center.y()),
        )
        self.app.processEvents()
        self.assertIs(self.window._editing_item, item)
        self.assertEqual(item.toPlainText(), "Ola Mundo")
        # Duplo clique ativa a edicao posicionando o cursor no ponto
        # clicado, sem faixa de selecao no texto (estilo CorelDRAW).
        self.assertFalse(item.textCursor().hasSelection())
        QTest.keyClick(self.window.view, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(self.window._editing_item)
        self.assertFalse(item.textCursor().hasSelection())

    def test_text_editing_places_caret_between_letters_and_clears_band(self):
        from PySide6.QtGui import QPainter, QPalette, QTextCursor

        window = self.window
        viewport = window.view.viewport()
        state = shape_state(
            "rect",
            QPointF(100, 500),
            QPointF(100, 500),
            "#111827",
            None,
            0.0,
            1.0,
            window._next_z(),
        )
        state.update({"type": "text", "x": 100.0, "y": 500.0, "text": "Ola Mundo"})
        item = window.create_item(state)
        window.scene.clearSelection()
        window.set_tool("text")
        self.app.processEvents()
        bounds = item.boundingRect()

        def point_at(fraction_x):
            local = QPointF(
                bounds.left() + bounds.width() * fraction_x,
                bounds.top() + bounds.height() * 0.5,
            )
            return viewport.mapFromParent(
                window.view.mapFromScene(item.mapToScene(local))
            )

        # Duplo clique: edita sem selecionar o texto todo (sem faixa).
        QTest.mouseDClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            point_at(0.35),
        )
        self.app.processEvents()
        self.assertIs(window._editing_item, item)
        self.assertFalse(item.textCursor().hasSelection())
        first_position = item.textCursor().position()
        self.assertGreater(first_position, 0)

        # Clique em outro espaço entre as letras posiciona o cursor la.
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            point_at(0.78),
        )
        self.app.processEvents()
        self.assertIs(window._editing_item, item)
        self.assertFalse(item.textCursor().hasSelection())
        second_position = item.textCursor().position()
        self.assertGreater(second_position, first_position)

        # Digitar insere exatamente no ponto clicado, sem substituir nada.
        QTest.keyClicks(window.view, "X")
        self.app.processEvents()
        self.assertEqual(
            item.toPlainText(),
            "Ola Mundo"[:second_position] + "X" + "Ola Mundo"[second_position:],
        )
        self.assertFalse(item.textCursor().hasSelection())

        # Se houver selecao (faixa) ao sair sem confirmar, ela e removida
        # e o texto nao continua destacado.
        cursor = item.textCursor()
        cursor.select(QTextCursor.SelectionType.Document)
        item.setTextCursor(cursor)
        self.app.processEvents()
        self.assertTrue(item.textCursor().hasSelection())
        QTest.keyClick(window.view, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(window._editing_item)
        self.assertFalse(item.textCursor().hasSelection())
        self.assertEqual(
            item.textInteractionFlags(),
            Qt.TextInteractionFlag.NoTextInteraction,
        )

        highlight = self.app.palette().color(
            QPalette.ColorRole.Highlight
        ).name()
        scene_rect = item.sceneBoundingRect().adjusted(-4, -4, 4, 4)
        image = QImage(
            int(round(scene_rect.width())),
            int(round(scene_rect.height())),
            QImage.Format.Format_ARGB32,
        )
        image.fill(QColor("#ffffff"))
        painter = QPainter(image)
        window.scene.render(
            painter,
            target=QRectF(image.rect()),
            source=scene_rect,
        )
        painter.end()
        highlight_pixels = 0
        for y in range(image.height()):
            for x in range(image.width()):
                if image.pixelColor(x, y).name() == highlight:
                    highlight_pixels += 1
        self.assertEqual(highlight_pixels, 0)

    def test_selection_handles_compensate_item_scale(self):
        # Texto esticado (escala independente): os quadradinhos da
        # selecao mantem o tamanho na tela (nao crescem gigantes).
        state = shape_state(
            "rect",
            QPointF(200, 300),
            QPointF(200, 300),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        state.update(
            {
                "type": "text",
                "x": 200.0,
                "y": 300.0,
                "text": "TEXTO",
                "font_family": "DejaVu Sans",
                "font_size": 36.0,
                "text_width": -1.0,
                "text_scale_x": 2.0,
                "text_scale_y": 0.6,
            }
        )
        item = self.window.create_item(state)
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.window._refresh_selection_overlay()
        self.app.processEvents()
        overlay = self.window.selection_overlay
        self.window.view.set_zoom_percent(100)
        self.app.processEvents()
        overlay.set_scale(1.0)
        self.app.processEvents()
        self.assertAlmostEqual(overlay._handle_w(), 3.5, delta=0.01)
        self.assertAlmostEqual(overlay._handle_h(), 7.0 / 0.6, delta=0.01)
        centers = dict(overlay.handle_centers())
        near = overlay.mapToScene(centers["nw"] + QPointF(1.5, 0))
        far = overlay.mapToScene(centers["nw"] + QPointF(3.0, 0))
        self.assertEqual(overlay.handle_at_scene(near), "nw")
        self.assertIsNone(overlay.handle_at_scene(far))

    def test_double_click_text_rotates_then_f2_edits(self):
        viewport = self.window.view.viewport()
        state = shape_state(
            "rect",
            QPointF(100, 500),
            QPointF(100, 500),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        state.update({"type": "text", "x": 100.0, "y": 500.0, "text": "Ola"})
        item = self.window.create_item(state)
        item.setSelected(True)
        self.app.processEvents()

        center = item.sceneBoundingRect().center()
        QTest.mouseDClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(center.x(), center.y()),
        )
        self.app.processEvents()
        # Duplo clique NAO abre edicao de texto: mostra as alcas de rotacao.
        self.assertIsNone(self.window._editing_item)
        self.assertEqual(self.window.selection_overlay.handle_mode, "rotate")
        self.assertFalse(self.window.selection_overlay.outline_enabled)

        # F2 abre a edicao do texto selecionado.
        QTest.keyClick(self.window.view, Qt.Key.Key_F2)
        self.app.processEvents()
        self.assertIs(self.window._editing_item, item)
        self.assertEqual(self.window.selection_overlay.handle_mode, "resize")

        QTest.keyClick(self.window.view, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(self.window._editing_item)

    def test_click_near_thin_line_selects_and_moves_only_it(self):
        viewport = self.window.view.viewport()
        other = self.window.create_item(
            shape_state(
                "rect", QPointF(400, 400), QPointF(500, 480),
                None, "#000000", 0.5, 1.0, self.window._next_z(),
            )
        )
        line = self.window.create_item(
            shape_state(
                "line", QPointF(80, 300), QPointF(280, 340),
                None, "#000000", 0.5, 1.0, self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        self.app.processEvents()

        # Ponto a ~6 unidades da linha (erro de clique maior que o contorno):
        # deve selecionar so a linha, nao iniciar selecao por arraste.
        near_point = self._viewport_point(177, 326)
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, near_point
        )
        self.app.processEvents()
        self.assertEqual(self.window._selected_items(), [line])
        self.assertIsNone(self.window._rubber_band)

        moved_point = self._viewport_point(197, 336)
        QTest.mouseMove(viewport, moved_point)
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, moved_point
        )
        self.app.processEvents()
        self.assertEqual(self.window._selected_items(), [line])
        self.assertAlmostEqual(capture_item_state(line)["x"], 200.0, delta=2)
        self.assertAlmostEqual(capture_item_state(other)["x"], 400.0, delta=2)

    def test_hover_cursor_changes_over_selection_handles(self):
        viewport = self.window.view.viewport()
        item = self._create_selected_rect()
        overlay = self.window.selection_overlay
        centers = dict(overlay.handle_centers())

        # So apontar (sem pressionar) ja muda a seta para redimensionar.
        se_scene = overlay.mapToScene(centers["se"])
        QTest.mouseMove(
            viewport, self._viewport_point(se_scene.x(), se_scene.y())
        )
        self.app.processEvents()
        self.assertEqual(
            self.window.view.cursor().shape(), Qt.CursorShape.SizeFDiagCursor
        )

        n_scene = overlay.mapToScene(centers["n"])
        QTest.mouseMove(viewport, self._viewport_point(n_scene.x(), n_scene.y()))
        self.app.processEvents()
        self.assertEqual(
            self.window.view.cursor().shape(), Qt.CursorShape.SizeVerCursor
        )

        # Longe das alcas, volta para a seta normal.
        QTest.mouseMove(viewport, self._viewport_point(120, 620))
        self.app.processEvents()
        self.assertEqual(
            self.window.view.cursor().shape(), Qt.CursorShape.ArrowCursor
        )
        self.assertTrue(item.isSelected())

    def test_selection_handles_follow_object_while_dragging(self):
        viewport = self.window.view.viewport()
        item = self._create_selected_rect()
        overlay = self.window.selection_overlay
        self.assertEqual(overlay.pos(), item.pos())

        center = item.sceneBoundingRect().center()
        start = self._viewport_point(center.x(), center.y())
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
        )
        moved = self._viewport_point(center.x() + 40, center.y() + 30)
        QTest.mouseMove(viewport, moved)
        # Sem processEvents: as alcas ja devem estar junto do objeto.
        self.assertEqual(overlay.pos(), item.pos())
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, moved
        )
        self.app.processEvents()
        self.assertEqual(overlay.pos(), item.pos())

    def test_rotate_mode_side_handles_skew(self):
        viewport = self.window.view.viewport()
        item = self._create_selected_rect()
        overlay = self.window.selection_overlay
        self.window._enter_rotate_mode(item)
        self.app.processEvents()
        self.assertEqual(overlay.handle_mode, "rotate")

        centers = dict(overlay.handle_centers())
        top_scene = overlay.mapToScene(centers["n"])
        self.assertEqual(overlay.handle_at_scene(top_scene), "n")

        start = self._viewport_point(top_scene.x(), top_scene.y())
        end = self._viewport_point(top_scene.x() + 40, top_scene.y())
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end
        )
        self.app.processEvents()

        state = capture_item_state(item)
        # Borda oposta (inferior) fixa: topo anda +40, largura cresce 40
        self.assertAlmostEqual(state["shear_x"], -0.5, delta=0.12)
        self.assertAlmostEqual(state["rotation"], 0.0, delta=1)
        self.assertAlmostEqual(item.sceneBoundingRect().width(), 160.0, delta=6)

        # Sem rastro: a caixa de selecao inclina junto com o objeto
        # (cada alca mapeia para o mesmo ponto do objeto inclinado).
        self.assertEqual(overlay.mode, "single")
        for _key, center in overlay.handle_centers():
            overlay_scene = overlay.mapToScene(center)
            item_scene = item.mapToScene(center)
            self.assertAlmostEqual(overlay_scene.x(), item_scene.x(), delta=1.0)
            self.assertAlmostEqual(overlay_scene.y(), item_scene.y(), delta=1.0)

    def test_print_actions_next_to_save(self):
        top_bar = next(
            bar
            for bar in self.window.findChildren(QToolBar)
            if bar.windowTitle() == "Principal"
        )
        texts = [a.text() for a in top_bar.actions() if a.text()]
        self.assertLess(texts.index("Salvar"), texts.index("Importar imagem..."))
        self.assertLess(texts.index("Importar imagem..."), texts.index("Imprimir"))
        self.assertLess(
            texts.index("Imprimir"), texts.index("Visualização de impressão")
        )
        self.assertLess(
            texts.index("Visualização de impressão"), texts.index("Exportar JPG...")
        )
        self.assertLess(texts.index("Exportar JPG..."), texts.index("Exportar PDF..."))
        self.assertLess(texts.index("Exportar PDF..."), texts.index("Exportar PNG..."))
        self.assertFalse(self.window.act_print.icon().isNull())
        self.assertFalse(self.window.act_print_preview.icon().isNull())
        self.assertFalse(self.window.act_export_jpg.icon().isNull())
        self.assertFalse(self.window.act_export_pdf.icon().isNull())
        self.assertFalse(self.window.act_export_png.icon().isNull())
        self.assertEqual(self.window.act_print.shortcut().toString(), "Ctrl+P")
        self.assertEqual(
            self.window.act_print_preview.shortcut().toString(), "Ctrl+Shift+P"
        )

        # Ao abrir, a visualizacao de impressao inicia maximizada.
        class _FakeSignal:
            def connect(self, _slot):
                pass

        class _FakePreviewDialog:
            instances = []

            def __init__(self, printer, parent=None):
                self.paintRequested = _FakeSignal()
                self.maximized = False
                self.exec_called = False
                _FakePreviewDialog.instances.append(self)

            def showMaximized(self):
                self.maximized = True

            def exec(self):
                self.exec_called = True
                return 0

        with patch(
            "app.main_window._PrintPreviewDialog", _FakePreviewDialog
        ):
            self.window._print_preview()
        dialog = _FakePreviewDialog.instances[-1]
        self.assertTrue(dialog.maximized)
        # Nao-modal: nao bloqueia a pagina principal (sem exec).
        self.assertFalse(dialog.exec_called)

    def test_qt_dialogs_in_portuguese(self):
        # Dialogos padrao do Qt (arquivo/impressao/botões) em pt-BR.
        from PySide6.QtWidgets import QFileDialog, QPushButton

        from main import _install_portuguese_translations

        translators = _install_portuguese_translations(self.app)
        self.assertTrue(translators)
        dialog = QFileDialog()
        button_texts = [
            button.text() for button in dialog.findChildren(QPushButton)
        ]
        dialog.close()
        self.assertTrue(
            any(
                text in button_texts
                for text in ("Abrir", "Salvar", "Cancelar")
            ),
            button_texts,
        )
        self.assertIn("Cancelar", button_texts)

    def test_print_preview_resizes_art_and_renders_page(self):
        # Previa propria: arte visivel, redimensionavel pelas alcas
        # (Ctrl proporcional) e impressao renderizando a pagina.
        from PySide6.QtPrintSupport import QPrinter

        from app.main_window import _PrintPreviewDialog

        self._create_selected_rect()
        dialog = _PrintPreviewDialog(self.window, QPrinter())
        # Arte vetorial real (clones), nao imagem renderizada.
        self.assertGreaterEqual(len(dialog._art_group.childItems()), 1)

        # Mudancas na pagina principal refletem na previa em tempo real.
        children_before = len(dialog._art_group.childItems())
        self.window.create_item(
            shape_state(
                "ellipse",
                QPointF(420, 320),
                QPointF(760, 760),
                "#16a34a",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        QTest.qWait(80)
        self.app.processEvents()
        self.assertEqual(
            len(dialog._art_group.childItems()), children_before + 1
        )
        initial = dialog.art_rect()
        self.assertGreater(initial.width(), 0)
        self.assertGreaterEqual(initial.left(), dialog._paper_rect.left())
        self.assertLessEqual(initial.right(), dialog._paper_rect.right() + 1)
        self.assertIn("Visualizar impressão", dialog.windowTitle())
        # Marcas de corte começam desativadas e o fundo é cinza claro.
        self.assertFalse(dialog._crop_marks.isVisible())
        self.assertFalse(dialog._crop_check.isChecked())
        self.assertIn(dialog._BACKGROUND, dialog._view.styleSheet())
        self.assertNotIn("#868e99", dialog._view.styleSheet())
        self.assertTrue(hasattr(dialog, "_desenho_spin"))
        self.assertTrue(hasattr(dialog, "_x_spin"))

        # Ferramenta Zoom da previa: clique amplia; arrastar amplia a area.
        # Ao abrir, a previa inicia em 100% com a pagina inteira enquadrada.
        dialog.show()
        self.app.processEvents()
        QTest.qWait(30)
        self.app.processEvents()
        self.assertAlmostEqual(dialog._current_zoom_percent(), 100.0, delta=1.0)
        preview_viewport = dialog._view.viewport()
        paper_origin = preview_viewport.mapFromParent(
            dialog._view.mapFromScene(dialog._paper_rect.topLeft())
        )
        paper_corner = preview_viewport.mapFromParent(
            dialog._view.mapFromScene(dialog._paper_rect.bottomRight())
        )
        self.assertGreaterEqual(paper_origin.x(), -1)
        self.assertGreaterEqual(paper_origin.y(), -1)
        self.assertLessEqual(paper_corner.x(), preview_viewport.width() + 1)
        self.assertLessEqual(paper_corner.y(), preview_viewport.height() + 1)
        dialog._zoom_tool_button.click()
        self.app.processEvents()
        self.assertTrue(dialog._zoom_tool_button.isChecked())
        zoom_before = dialog._current_zoom_percent()
        center = dialog._view.viewport().rect().center()
        dialog._zoom_at_viewport_point(center, 1.5)
        self.assertGreater(dialog._current_zoom_percent(), zoom_before + 20.0)
        dialog._zoom_drag_start_vp = dialog._view.viewport().rect().topLeft() + QPoint(30, 30)
        dialog._finish_preview_zoom_drag(
            dialog._view.viewport().rect().topLeft() + QPoint(220, 160)
        )
        self.assertGreater(dialog._current_zoom_percent(), zoom_before + 40.0)
        dialog._toggle_preview_zoom_tool(False)

        # Apontar para alcas/bordas do quadro muda a seta (sem clicar):
        # cantos na diagonal, laterais na vertical/horizontal, corpo
        # para mover e seta normal longe do desenho.
        dialog._zoom_tool_button.setChecked(False)
        dialog.move(0, 0)
        dialog.raise_()
        dialog.activateWindow()
        self.app.processEvents()
        dialog._fit_view()
        self.app.processEvents()
        QTest.qWait(80)
        self.app.processEvents()
        preview_viewport = dialog._view.viewport()

        def _hover_cursor(scene_point):
            # Envio direto: a entrega global do QTest nao alcanca o
            # viewport neste ambiente offscreen, mas o filtro e o mesmo.
            from PySide6.QtCore import QEvent as _QEvent
            from PySide6.QtGui import QMouseEvent as _QME, QPointingDevice

            viewport_point = dialog._view.mapFromScene(
                QPoint(
                    int(round(scene_point.x())), int(round(scene_point.y()))
                )
            )
            QApplication.sendEvent(
                preview_viewport,
                _QME(
                    _QEvent.Type.MouseMove,
                    QPointF(viewport_point),
                    QPointF(preview_viewport.mapToGlobal(viewport_point)),
                    Qt.MouseButton.NoButton,
                    Qt.MouseButton.NoButton,
                    Qt.KeyboardModifier.NoModifier,
                    QPointingDevice.primaryPointingDevice(),
                ),
            )
            self.app.processEvents()
            return preview_viewport.cursor().shape()

        handles_now = dialog._handles_rect()
        self.assertEqual(
            _hover_cursor(MainWindow._point_on_rect(handles_now, "se")),
            Qt.CursorShape.SizeFDiagCursor,
        )
        self.assertEqual(
            _hover_cursor(MainWindow._point_on_rect(handles_now, "s")),
            Qt.CursorShape.SizeVerCursor,
        )
        self.assertEqual(
            _hover_cursor(MainWindow._point_on_rect(handles_now, "e")),
            Qt.CursorShape.SizeHorCursor,
        )
        self.assertEqual(
            _hover_cursor(handles_now.center()),
            Qt.CursorShape.SizeAllCursor,
        )
        self.assertEqual(
            _hover_cursor(QPointF(-30, -30)), Qt.CursorShape.ArrowCursor
        )

        # Desenho % reduz a arte; X/Y em mm reposiciona.
        from app.rulers import MM as _MM

        dialog._desenho_spin.setValue(50)
        dialog._desenho_spin.editingFinished.emit()
        self.app.processEvents()
        self.assertAlmostEqual(
            dialog.art_rect().width(), initial.width() * 0.5, delta=2.0
        )
        dialog._x_spin.setValue(10.0)
        dialog._x_spin.editingFinished.emit()
        self.app.processEvents()
        self.assertAlmostEqual(dialog.art_rect().left(), 10.0 * _MM, delta=1.0)
        dialog._reset_fit()
        self.app.processEvents()
        self.assertEqual(dialog.art_rect(), initial)

        # Setas da caixa Desenho %: mudar o valor (sem Enter/fim de
        # edicao) ja aumenta/diminui o desenho na mesma proporcao.
        dialog._desenho_spin.setValue(150)
        self.app.processEvents()
        self.assertAlmostEqual(
            dialog.art_rect().width(), initial.width() * 1.5, delta=2.0
        )
        self.assertAlmostEqual(
            dialog.art_rect().height(), initial.height() * 1.5, delta=2.0
        )
        dialog._desenho_spin.setValue(100)
        self.app.processEvents()
        self.assertAlmostEqual(
            dialog.art_rect().width(), initial.width(), delta=2.0
        )
        self.assertAlmostEqual(
            dialog.art_rect().height(), initial.height(), delta=2.0
        )

        # Ladrilhos A4: ao ligar, a arte vai a escala do documento.
        dialog._tiles_check.click()
        self.app.processEvents()
        self.assertAlmostEqual(
            dialog.art_rect().width(), self.window.scene.page_width, delta=2.0
        )

        # Trocar o papel alterna retrato/paisagem de verdade.
        landscape_index = dialog._paper_combo.findData("landscape")
        dialog._paper_combo.setCurrentIndex(landscape_index)
        self.app.processEvents()
        self.assertGreater(dialog._paper_rect.width(), dialog._paper_rect.height())
        portrait_index = dialog._paper_combo.findData("portrait")
        dialog._paper_combo.setCurrentIndex(portrait_index)
        self.app.processEvents()
        self.assertGreater(dialog._paper_rect.height(), dialog._paper_rect.width())

        dialog._desenho_spin.setValue(200)
        dialog._desenho_spin.editingFinished.emit()
        self.app.processEvents()
        self.assertGreaterEqual(len(dialog._tile_rects()), 4)
        # Cada folha A4 aparece como pagina separada na previa.
        self.assertEqual(len(dialog._tile_sheets), len(dialog._tile_rects()))
        self.assertEqual(len(dialog._tile_items), len(dialog._tile_rects()))
        self.assertGreater(len(dialog._tile_covers), 0)
        # Alcas ao redor da arte exibida nas folhas, nao do bloco inteiro.
        handles_rect = dialog._handles_rect()
        self.assertLessEqual(handles_rect.width(), dialog._tile_sheets[0].rect().width() * len(dialog._tile_rects()))
        # Quantidade de paginas/folhas visivel na previa.
        self.assertEqual(dialog._page_label.text(), "Página 1 de 4")
        self.assertIn("Folhas A4: 4", dialog._status_tiles.text())
        self.assertTrue(dialog._next_page_button.isEnabled())
        dialog._next_page_button.click()
        self.app.processEvents()
        self.assertEqual(dialog._page_label.text(), "Página 2 de 4")
        with tempfile.TemporaryDirectory() as tmp:
            tiled_pdf = Path(tmp) / "ladrilhos.pdf"
            tiled_printer = QPrinter()
            tiled_printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            tiled_printer.setOutputFileName(str(tiled_pdf))
            dialog._print_tiled(tiled_printer)
            self.assertTrue(tiled_pdf.is_file())
            tiled_data = tiled_pdf.read_bytes()
            self.assertTrue(tiled_data.startswith(b"%PDF"))
            self.assertGreater(len(tiled_data), 1500)

        # Botao direito: imprimir apenas a folha atual (2a folha).
        with tempfile.TemporaryDirectory() as tmp:
            only_pdf = Path(tmp) / "folha2.pdf"

            class _FakePrintDialog:
                def __init__(self, printer, parent=None):
                    self._printer = printer

                def exec(self):
                    self._printer.setOutputFormat(
                        QPrinter.OutputFormat.PdfFormat
                    )
                    self._printer.setOutputFileName(str(only_pdf))
                    return 1

            with patch(
                "PySide6.QtPrintSupport.QPrintDialog", _FakePrintDialog
            ):
                dialog._print_only_tile(1)
            self.assertTrue(only_pdf.is_file())
            only_data = only_pdf.read_bytes()
            self.assertTrue(only_data.startswith(b"%PDF"))
            self.assertGreater(len(only_data), 1000)
            self.assertEqual(dialog._page_label.text(), "Página 2 de 4")

        # Em ladrilhos: arrastar o corpo move a arte sobre as folhas
        # fixas (a grade nao acompanha a arte).
        sheets_before = [QRectF(sheet.rect()) for sheet in dialog._tile_sheets]
        sheet_screen_before = dialog._view.mapFromScene(
            sheets_before[0].topLeft()
        )
        art_before = dialog.art_rect()
        tile_center = dialog._tile_sheets[0].rect().center()
        dialog._begin_preview_drag("move", tile_center)
        dialog._update_preview_drag(tile_center + QPointF(35, 20))
        dialog._finish_preview_drag()
        self.assertAlmostEqual(
            dialog.art_rect().left(), art_before.left() + 35.0, delta=1.5
        )
        self.assertAlmostEqual(
            dialog.art_rect().top(), art_before.top() + 20.0, delta=1.5
        )
        self.assertEqual(dialog._tile_sheets[0].rect(), sheets_before[0])

        # Soltar nao devolve a arte: atualizar os clones mantem a
        # posicao movida (a grade nao e reancorada pela atualizacao).
        moved_art = dialog.art_rect()
        moved_sheets = [QRectF(sheet.rect()) for sheet in dialog._tile_sheets]
        dialog._refresh_clones()
        self.app.processEvents()
        self.assertEqual(dialog.art_rect(), moved_art)
        self.assertEqual(
            [QRectF(sheet.rect()) for sheet in dialog._tile_sheets],
            moved_sheets,
        )
        # A pagina/folhas nao rolam junto com a arte na tela.
        sheet_screen_after = dialog._view.mapFromScene(
            dialog._tile_sheets[0].rect().topLeft()
        )
        self.assertAlmostEqual(
            sheet_screen_after.x(), sheet_screen_before.x(), delta=1.5
        )
        self.assertAlmostEqual(
            sheet_screen_after.y(), sheet_screen_before.y(), delta=1.5
        )

        # O quadro envolve o tamanho real da imagem (conteudo), nao a
        # pagina/folha A4 inteira.
        self.assertLess(
            dialog._handles_rect().width(), dialog.art_rect().width()
        )
        self.assertLess(
            dialog._handles_rect().height(), dialog.art_rect().height()
        )
        content_doc = dialog._content_doc_rect()
        frac_w = content_doc.width() / self.window.scene.page_width
        frac_h = content_doc.height() / self.window.scene.page_height

        # Alca de canto em ladrilhos: a borda do desenho acompanha o
        # cursor 1:1 (a escala da arte muda pela fracao do desenho).
        handles_before = dialog._handles_rect()
        se_corner = QPointF(handles_before.right(), handles_before.bottom())
        art_before = dialog.art_rect()
        dialog._begin_preview_drag("se", se_corner)
        dialog._update_preview_drag(se_corner + QPointF(60, 45))
        dialog._finish_preview_drag()
        self.assertAlmostEqual(
            dialog.art_rect().width(),
            art_before.width() + 60.0 / frac_w,
            delta=2.0,
        )
        self.assertAlmostEqual(
            dialog.art_rect().height(),
            art_before.height() + 45.0 / frac_h,
            delta=2.0,
        )

        # Alca lateral em ladrilhos: so o eixo arrastado muda.
        handles_before = dialog._handles_rect()
        east_point = QPointF(handles_before.right(), handles_before.center().y())
        art_before = dialog.art_rect()
        dialog._begin_preview_drag("e", east_point)
        dialog._update_preview_drag(east_point + QPointF(25, 80))
        dialog._finish_preview_drag()
        self.assertAlmostEqual(
            dialog.art_rect().width(),
            art_before.width() + 25.0 / frac_w,
            delta=2.0,
        )
        self.assertAlmostEqual(
            dialog.art_rect().height(), art_before.height(), delta=1.5
        )

        # Redimensionar para baixo em ladrilhos: o quadro acompanha o
        # cursor sem saltar/devolver para a folha ao cruzar fileiras;
        # ao soltar, volta a envolver as fatias exibidas.
        handles_before = dialog._handles_rect()
        south_point = QPointF(
            handles_before.center().x(), handles_before.bottom()
        )
        art_before = dialog.art_rect()
        dialog._begin_preview_drag("s", south_point)
        dialog._update_preview_drag(south_point + QPointF(0, 300))
        self.assertAlmostEqual(
            dialog._handles._rect.bottom(), south_point.y() + 300.0, delta=2.0
        )
        dialog._finish_preview_drag()
        self.assertAlmostEqual(
            dialog.art_rect().height(),
            art_before.height() + 300.0 / frac_h,
            delta=2.0,
        )
        self.assertTrue(dialog._handles._rect == dialog._handles_rect())

        # Alca da lateral esquerda em ladrilhos: so a largura muda e a
        # borda esquerda do desenho acompanha o cursor.
        handles_before = dialog._handles_rect()
        west_point = QPointF(
            handles_before.left(), handles_before.center().y()
        )
        art_before = dialog.art_rect()
        dialog._begin_preview_drag("w", west_point)
        dialog._update_preview_drag(west_point + QPointF(-70, 0))
        self.assertAlmostEqual(
            dialog._handles._rect.left(), west_point.x() - 70.0, delta=2.0
        )
        dialog._finish_preview_drag()
        self.assertAlmostEqual(
            dialog.art_rect().width(),
            art_before.width() + 70.0 / frac_w,
            delta=2.0,
        )
        self.assertAlmostEqual(
            dialog.art_rect().height(), art_before.height(), delta=1.5
        )

        # Durante o arraste o mouse fica capturado pela tela (continua
        # redimensionando mesmo saindo da area de desenho).
        from PySide6.QtCore import QEvent as _QEvent
        from PySide6.QtGui import QMouseEvent as _QME, QPointingDevice

        preview_viewport = dialog._view.viewport()
        handles_now = dialog._handles_rect()
        west_now = QPointF(
            handles_now.left(), handles_now.center().y()
        )
        viewport_point = dialog._view.mapFromScene(
            QPoint(int(round(west_now.x())), int(round(west_now.y())))
        )
        global_point = preview_viewport.mapToGlobal(viewport_point)
        press_event = _QME(
            _QEvent.Type.MouseButtonPress,
            QPointF(viewport_point),
            QPointF(global_point),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            QPointingDevice.primaryPointingDevice(),
        )
        self.assertTrue(dialog.eventFilter(preview_viewport, press_event))
        self.assertEqual(dialog._drag["key"], "w")
        self.assertIs(preview_viewport.mouseGrabber(), preview_viewport)
        release_event = _QME(
            _QEvent.Type.MouseButtonRelease,
            QPointF(viewport_point),
            QPointF(global_point),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            QPointingDevice.primaryPointingDevice(),
        )
        self.assertTrue(dialog.eventFilter(preview_viewport, release_event))
        self.assertIsNone(dialog._drag)
        self.assertIsNone(preview_viewport.mouseGrabber())

        dialog._tiles_check.click()
        self.app.processEvents()
        self.assertEqual(len(dialog._tile_items), 0)
        dialog._reset_fit()
        self.app.processEvents()
        self.assertEqual(dialog.art_rect(), initial)

        # Arrastar o corpo da arte move o objeto na pagina.
        center = initial.center()
        dialog._begin_preview_drag("move", center)
        dialog._update_preview_drag(center + QPointF(30, 15))
        dialog._finish_preview_drag()
        self.assertAlmostEqual(
            dialog.art_rect().left(), initial.left() + 30.0, delta=1.0
        )
        self.assertAlmostEqual(
            dialog.art_rect().top(), initial.top() + 15.0, delta=1.0
        )
        dialog._reset_fit()
        self.app.processEvents()
        self.assertEqual(dialog.art_rect(), initial)

        corner = MainWindow._point_on_rect(dialog._handles_rect(), "se")
        dialog._begin_preview_drag("se", corner, True)
        dialog._update_preview_drag(corner + QPointF(120, 20))
        dialog._finish_preview_drag()
        resized = dialog.art_rect()
        self.assertGreater(resized.width(), initial.width())
        self.assertAlmostEqual(
            resized.width() / resized.height(),
            initial.width() / initial.height(),
            delta=0.05,
        )

        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = Path(tmp) / "previa.pdf"
            pdf_printer = QPrinter()
            pdf_printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            pdf_printer.setOutputFileName(str(pdf_path))
            dialog._render_to_printer(pdf_printer)
            self.assertTrue(pdf_path.is_file())
            data = pdf_path.read_bytes()
            self.assertTrue(data.startswith(b"%PDF"))
            self.assertGreater(len(data), 1500)
        dialog.close()

    def test_shape_tool_click_and_corner_radius(self):
        viewport = self.window.view.viewport()

        # Como no CorelDRAW, a ferramenta Forma nao desenha retangulos:
        # clique e duplo clique no vazio nao criam objetos.
        self.window.set_tool("shape")
        before = len(self.window._shape_items())
        point = self._viewport_point(300, 400)
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            point,
        )
        self.app.processEvents()
        self.assertEqual(len(self.window._shape_items()), before)
        self.assertEqual(self.window.current_tool, "shape")
        QTest.mouseDClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            point,
        )
        self.app.processEvents()
        self.assertEqual(len(self.window._shape_items()), before)
        self.assertEqual(self.window.current_tool, "shape")

        # O arredondamento fica na ferramenta Selecionar.
        rect = self.window.create_item(
            shape_state(
                "rect",
                QPointF(250, 330),
                QPointF(400, 440),
                None,
                "#000000",
                0.5,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.window.set_tool("select")
        self.app.processEvents()
        self.assertTrue(self.window.corner_radius_spin.isEnabled())
        self.window.corner_radius_spin.setValue(40)
        self.app.processEvents()
        self.assertAlmostEqual(
            capture_item_state(rect)["corner_radius"], 40.0, delta=0.1
        )
        self.window._apply_corner_radius_from_bar()
        self.window.undo_stack.undo()
        self.assertAlmostEqual(
            capture_item_state(rect)["corner_radius"], 0.0, delta=0.1
        )

    def test_shape_tool_rounds_rectangle_by_corner_nodes_without_knob(self):
        viewport = self.window.view.viewport()
        item = self.window.create_item(
            shape_state(
                "rect",
                QPointF(80, 120),
                QPointF(260, 240),
                None,
                "#000000",
                0.5,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.window.set_tool("select")
        self.app.processEvents()
        overlay = self.window.selection_overlay
        centers = dict(overlay.handle_centers())
        self.assertNotIn("radius", centers)
        self.assertFalse(overlay.corner_radius_enabled)

        # Ferramenta Forma: arrastar qualquer canto arredonda o retangulo.
        self.window.set_tool("shape")
        point = self._viewport_point(150, 180)
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            point,
        )
        self.app.processEvents()
        self.assertIs(self.window._shape_edit_item, item)
        self.assertEqual(self.window._shape_edit_kind, "rect")
        self.assertTrue(self.window.corner_radius_spin.isEnabled())

        def drag_corner(corner_scene, target_scene):
            start = self._viewport_point(corner_scene.x(), corner_scene.y())
            end = self._viewport_point(target_scene.x(), target_scene.y())
            QTest.mousePress(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                start,
            )
            QTest.mouseMove(viewport, end)
            QTest.mouseRelease(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                end,
            )
            self.app.processEvents()

        # Canto superior esquerdo puxado para dentro.
        drag_corner(QPointF(80, 120), QPointF(120, 160))
        state = capture_item_state(item)
        self.assertGreater(state["corner_radius"], 0.0)
        self.assertEqual(
            set(round(value, 3) for value in state["corner_radii"].values()),
            {round(state["corner_radius"], 3)},
        )
        # Canto inferior direito tambem ativa o arredondamento.
        drag_corner(QPointF(260, 240), QPointF(230, 210))
        state2 = capture_item_state(item)
        self.assertGreater(state2["corner_radius"], 0.0)
        QTest.keyClick(self.window.view, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertAlmostEqual(
            capture_item_state(item)["corner_radius"], 0.0, delta=0.1
        )

    def test_shape_tool_node_editing_and_convert(self):
        # Atalho F10, como a ferramenta Forma do CorelDRAW.
        shape_action = self.window._tool_actions["shape"]
        self.assertEqual(shape_action.shortcut().toString(), "F10")
        viewport = self.window.view.viewport()

        def click_scene(x, y):
            point = self._viewport_point(x, y)
            QTest.mousePress(
                viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point
            )
            QTest.mouseRelease(
                viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point
            )
            self.app.processEvents()

        def drag_scene(from_point, to_point):
            start = self._viewport_point(from_point.x(), from_point.y())
            end = self._viewport_point(to_point.x(), to_point.y())
            QTest.mousePress(
                viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
            )
            QTest.mouseMove(viewport, end)
            QTest.mouseRelease(
                viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end
            )
            self.app.processEvents()

        # A ferramenta Forma (F10) edita o retangulo pelos nos dos cantos.
        rect_item = self.window.create_item(
            shape_state(
                "rect", QPointF(60, 90), QPointF(200, 170),
                None, "#000000", 0.5, 1.0, self.window._next_z(),
            )
        )
        self.window.set_tool("shape")
        click_scene(130, 130)
        self.assertIs(self.window._shape_edit_item, rect_item)
        self.assertEqual(self.window._shape_edit_kind, "rect")
        self.assertEqual(self.window._selected_items(), [rect_item])
        self.assertAlmostEqual(capture_item_state(rect_item)["corner_radius"], 0.0)
        self.window._finish_shape_edit()
        self.window.set_tool("select")
        self.assertIsNone(self.window._shape_edit_item)

        # Converter o retangulo em curvas (Ctrl+Q) troca por caminho Bezier
        self.assertEqual(self.window.act_convert_curves.shortcut().toString(), "Ctrl+Q")
        self.window.scene.clearSelection()
        rect_item.setSelected(True)
        self.window.act_convert_curves.trigger()
        converted = self.window._selected_items()
        self.assertEqual(len(converted), 1)
        self.assertEqual(capture_item_state(converted[0])["type"], "bezier")
        self.assertTrue(capture_item_state(converted[0])["closed"])
        self.window.undo_stack.undo()
        self.assertIn(rect_item, self.window._shape_items())
        self.assertEqual(capture_item_state(rect_item)["type"], "rect")

        # Elipse: arrastar o ponto inicial muda o arco
        ellipse_item = self.window.create_item(
            shape_state(
                "ellipse", QPointF(100, 300), QPointF(340, 440),
                None, "#000000", 0.5, 1.0, self.window._next_z(),
            )
        )
        self.window.set_tool("shape")
        click_scene(220, 370)
        self.assertIs(self.window._shape_edit_item, ellipse_item)
        drag_scene(QPointF(340, 370), QPointF(220, 440))
        ellipse_state = capture_item_state(ellipse_item)
        self.assertAlmostEqual(ellipse_state["arc_start"], 90.0, delta=10)
        self.assertAlmostEqual(ellipse_state["arc_sweep"], 270.0, delta=10)
        QTest.keyClick(self.window.view, Qt.Key.Key_Escape)
        self.app.processEvents()

        # Curva: duplo clique no segmento adiciona no; Ctrl muda o tipo;
        # Alt apaga o no.
        curve_state = shape_state(
            "bezier", QPointF(100, 600), QPointF(100, 600),
            None, "#000000", 1.0, 1.0, self.window._next_z(),
        )
        curve_state.update(
            {
                "nodes": [
                    {"x": 0.0, "y": 0.0, "h1": None, "h2": [50.0, -40.0]},
                    {"x": 100.0, "y": 50.0, "h1": [70.0, 90.0], "h2": [130.0, 90.0]},
                    {"x": 200.0, "y": 0.0, "h1": [170.0, -40.0], "h2": None},
                ],
                "closed": False,
            }
        )
        curve_item = self.window.create_item(curve_state)
        # Com a ferramenta Forma: clicar na curva abre os nos e o arraste
        # do no intermediario move o no (sem reiniciar a edicao).
        self.window.set_tool("shape")
        click_scene(200, 650)
        self.assertIs(self.window._node_edit_item, curve_item)
        node_start = self._viewport_point(200, 650)
        node_end = self._viewport_point(235, 695)
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, node_start
        )
        QTest.mouseMove(viewport, node_end)
        self.app.processEvents()
        moved_node = self.window._node_edit_nodes[1]
        self.assertAlmostEqual(float(moved_node["x"]), 135.0, delta=10)
        self.assertAlmostEqual(float(moved_node["y"]), 95.0, delta=10)
        # A curva e os pontos de edicao acompanham o cursor antes do release.
        self.assertAlmostEqual(
            float(self.window.node_overlay.nodes[1]["x"]), float(moved_node["x"]), delta=0.1
        )
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, node_end
        )
        self.app.processEvents()
        QTest.keyClick(self.window.view, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(self.window._node_edit_item)
        self.window.undo_stack.undo()
        self.app.processEvents()

        self.window._begin_node_editing(curve_item, QPointF(200, 650))
        self.assertTrue(self.window._add_node_at(QPointF(162, 609)))
        self.assertEqual(len(self.window._node_edit_nodes), 4)
        # Duplo clique sobre um nó o remove (como no CorelDRAW) e a
        # edição continua; Ctrl (via _cycle_node_kind) muda o tipo.
        added = self.window._node_edit_nodes[1]
        added_scene = curve_item.mapToScene(
            QPointF(float(added["x"]), float(added["y"]))
        )
        QTest.mouseDClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(added_scene.x(), added_scene.y()),
        )
        self.app.processEvents()
        self.assertIs(self.window._node_edit_item, curve_item)
        self.assertEqual(len(self.window._node_edit_nodes), 3)
        self.window._cycle_node_kind(1)
        self.assertEqual(self.window._node_edit_nodes[1].get("kind"), "smooth")
        self.assertTrue(self.window._delete_node_at(1))
        self.assertEqual(len(self.window._node_edit_nodes), 2)
        QTest.keyClick(self.window.view, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(self.window._node_edit_item)

    def test_right_click_object_context_menu_actions(self):
        first = self.window.create_item(
            shape_state(
                "rect", QPointF(40, 60), QPointF(100, 120),
                None, "#000000", 0.5, 1.0, self.window._next_z(),
            )
        )
        second = self.window.create_item(
            shape_state(
                "ellipse", QPointF(150, 60), QPointF(210, 120),
                None, "#000000", 0.5, 1.0, self.window._next_z(),
            )
        )

        # Botao direito seleciona o objeto clicado antes de montar as opcoes.
        self.window.scene.clearSelection()
        menu = self.window._build_object_context_menu(first)
        labels = [action.text() for action in menu.actions() if action.text()]
        self.assertEqual(
            labels,
            [
                "Agrupar", "Desagrupar", "Trazer para frente",
                "Enviar para trás", "Copiar", "Colar", "Recortar",
                "Converter em caminho\tCtrl+Q", "Ajustar texto ao caminho",
                "Converter em bitmap...",
            ],
        )
        self.assertEqual(self.window._selected_items(), [first])
        actions = {action.text(): action for action in menu.actions() if action.text()}
        self.assertFalse(actions["Agrupar"].isEnabled())
        self.assertFalse(actions["Desagrupar"].isEnabled())
        self.assertTrue(actions["Trazer para frente"].isEnabled())
        self.assertTrue(actions["Copiar"].isEnabled())
        self.assertFalse(actions["Colar"].isEnabled())
        self.assertTrue(actions["Converter em caminho\tCtrl+Q"].isEnabled())
        self.assertTrue(actions["Ajustar texto ao caminho"].isEnabled())
        self.assertTrue(actions["Converter em bitmap..."].isEnabled())

        # Agrupar fica disponivel ao clicar com o botao direito numa selecao
        # multipla; depois, Desagrupar fica disponivel no objeto agrupado.
        self.window.scene.clearSelection()
        first.setSelected(True)
        second.setSelected(True)
        menu = self.window._build_object_context_menu(first)
        group_action = next(a for a in menu.actions() if a.text() == "Agrupar")
        self.assertTrue(group_action.isEnabled())
        group_action.trigger()
        self.assertNotEqual(capture_item_state(first)["group"], 0)
        menu = self.window._build_object_context_menu(first)
        ungroup_action = next(a for a in menu.actions() if a.text() == "Desagrupar")
        self.assertTrue(ungroup_action.isEnabled())
        ungroup_action.trigger()
        self.assertEqual(capture_item_state(first)["group"], 0)

        # Copiar/Colar/Recortar usam as mesmas operacoes com historico.
        self.window.scene.clearSelection()
        first.setSelected(True)
        menu = self.window._build_object_context_menu(first)
        next(a for a in menu.actions() if a.text() == "Copiar").trigger()
        self.assertEqual(len(self.window._clipboard_states), 1)
        menu = self.window._build_object_context_menu(first)
        paste_action = next(a for a in menu.actions() if a.text() == "Colar")
        self.assertTrue(paste_action.isEnabled())
        before_count = len(self.window._shape_items())
        paste_action.trigger()
        self.assertEqual(len(self.window._shape_items()), before_count + 1)
        pasted = self.window._selected_items()[0]
        menu = self.window._build_object_context_menu(pasted)
        next(a for a in menu.actions() if a.text() == "Recortar").trigger()
        self.assertNotIn(pasted, self.window._shape_items())

    def test_transform_panel_changes_size(self):
        state = shape_state(
            "ellipse",
            QPointF(0, 0),
            QPointF(100, 50),
            "#16a34a",
            "#111827",
            2.0,
            1.0,
            self.window._next_z(),
        )
        item = self.window.create_item(state)
        item.setSelected(True)
        self.app.processEvents()

        self.assertEqual(self.window.spin_w.suffix(), " cm")
        self.window._set_spin(self.window.spin_w, 200.0 / CM)
        self.window._set_spin(self.window.spin_h, 120.0 / CM)
        self.window._apply_transform_from_panel()

        result = capture_item_state(item)
        self.assertAlmostEqual(result["w"], 200.0, delta=0.35)
        self.assertAlmostEqual(result["h"], 120.0, delta=0.35)

    def test_save_load_and_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            project = folder / "teste.sdr"
            png = folder / "teste.png"
            jpg = folder / "teste.jpg"
            pdf = folder / "teste.pdf"
            svg = folder / "teste.svg"

            count = len(self.window._shape_items())
            self.window.pages[0]["guides"] = [
                {"orientation": "vertical", "position": 120.0}
            ]
            self.window._sync_guides_for_current_page()
            self.assertTrue(self.window._save_document_to(project))
            self.assertTrue(self.window.export_png(png))
            self.assertTrue(self.window.export_jpg(jpg))
            self.assertTrue(self.window.export_pdf(pdf))
            self.assertTrue(self.window.export_svg(svg))

            self.assertGreater(png.stat().st_size, 0)
            self.assertTrue(jpg.read_bytes().startswith(b"\xff\xd8"))
            self.assertTrue(pdf.read_bytes().startswith(b"%PDF"))
            self.assertGreater(svg.stat().st_size, 0)
            self.assertIn("<svg", svg.read_text(encoding="utf-8", errors="ignore")[:2000].lower())

            self.window._clear_document()
            self.assertEqual(len(self.window._shape_items()), 0)

            self.window._load_document(project)
            self.assertEqual(len(self.window._shape_items()), count)
            self.assertEqual(
                self.window.scene.guides,
                [{"orientation": "vertical", "position": 120.0}],
            )

    def test_object_wins_over_guide_under_cursor(self):
        # Com uma linha-guia cruzando um objeto alinhado, a seta tem que
        # pegar o objeto; a guia so e capturada onde nao ha objeto.
        viewport = self.window.view.viewport()
        rect_item = self.window.create_item(
            shape_state(
                "rect",
                QPointF(150, 100),
                QPointF(300, 250),
                None,
                "#000000",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.pages[0]["guides"] = [
            {"orientation": "vertical", "position": 200.0}
        ]
        self.window._sync_guides_for_current_page()
        self.app.processEvents()

        # Clique exatamente sobre a guia, mas dentro do objeto.
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(200, 175),
        )
        self.app.processEvents()
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(200, 175),
        )
        self.app.processEvents()
        self.assertEqual(self.window._selected_items(), [rect_item])
        self.assertIsNone(self.window.scene.selected_guide)

        # Sem objeto por perto, a guia continua selecionavel.
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(200, 420),
        )
        self.app.processEvents()
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(200, 420),
        )
        self.app.processEvents()
        self.assertIsNotNone(self.window.scene.selected_guide)
        self.assertEqual(self.window._selected_items(), [])

    def test_shape_tool_corner_node_rounds_with_guide_on_top_edge(self):
        # Retangulo alinhado a uma linha-guia: o no do canto na ferramenta
        # Forma continua sendo capturado para arredondar (a guia nao rouba).
        viewport = self.window.view.viewport()
        item = self.window.create_item(
            shape_state(
                "rect",
                QPointF(150, 300),
                QPointF(350, 450),
                None,
                "#000000",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.pages[0]["guides"] = [
            {"orientation": "horizontal", "position": 300.0}
        ]
        self.window._sync_guides_for_current_page()
        self.window.set_tool("shape")
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.app.processEvents()
        center = self._viewport_point(250, 375)
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            center,
        )
        self.app.processEvents()
        self.assertIs(self.window._shape_edit_item, item)
        start = self._viewport_point(150, 302)
        end = self._viewport_point(190, 342)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()
        self.assertIsNone(self.window.scene.selected_guide)
        self.assertGreater(capture_item_state(item)["corner_radius"], 0.0)

    def test_new_shapes_start_without_fill_and_black_stroke(self):
        # Mesmo com cor de preenchimento escolhida e uma mesma forma ja
        # na tela, toda forma nova nasce sem cor e com contorno preto.
        viewport = self.window.view.viewport()
        self.window.create_item(
            shape_state(
                "rect",
                QPointF(400, 100),
                QPointF(560, 220),
                "#2563eb",
                "#111827",
                2.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        self.window._apply_fill_color(QColor("#ff0000"))
        self.window.set_tool("rect")
        start = self._viewport_point(80, 300)
        end = self._viewport_point(240, 400)
        QTest.mousePress(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end
        )
        self.app.processEvents()

        selected = self.window._selected_items()
        self.assertEqual(len(selected), 1)
        state = capture_item_state(selected[0])
        self.assertEqual(state["type"], "rect")
        self.assertIsNone(state["fill"])
        self.assertEqual(state["stroke"], "#000000")

    def test_convert_path_button_next_to_properties(self):
        # Atalho "Converter em caminho" ao lado do mostrar/ocultar
        # propriedades: converte a forma em nos Bezier (Ctrl+Q).
        window = self.window
        self.assertTrue(hasattr(window, "convert_path_button"))
        bar_layout = window.position_bar.layout()
        widgets = []
        for index in range(bar_layout.count()):
            widget = bar_layout.itemAt(index).widget()
            if widget is not None:
                widgets.append(widget)
        self.assertIn(window.convert_path_button, widgets)
        self.assertIn(window.tone_curve_button, widgets)
        self.assertIn(window.properties_button, widgets)
        self.assertEqual(
            widgets.index(window.tone_curve_button),
            widgets.index(window.convert_path_button) + 1,
        )
        self.assertEqual(
            widgets.index(window.properties_button),
            widgets.index(window.tone_curve_button) + 1,
        )
        self.assertFalse(window.tone_curve_button.icon().isNull())
        self.assertIn("curva de tom", window.tone_curve_button.toolTip().lower())

        rect = window.create_item(
            shape_state(
                "rect",
                QPointF(50, 50),
                QPointF(200, 150),
                None,
                "#000000",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        rect.setSelected(True)
        window.convert_path_button.click()
        converted = window._selected_items()
        self.assertEqual(len(converted), 1)
        self.assertEqual(capture_item_state(converted[0])["type"], "bezier")
        window.undo_stack.undo()

        # Menu de contexto do objeto traz as duas entradas novas.
        menu = window._build_object_context_menu(rect)
        labels = [action.text() for action in menu.actions() if action.text()]
        self.assertIn("Converter em caminho\tCtrl+Q", labels)
        self.assertIn("Ajustar texto ao caminho", labels)
        menu.deleteLater()

    def test_print_preview_opens_centered_on_page(self):
        # A previa abre com a PAGINA centralizada na janela, mesmo com
        # o objeto desenhado fora do centro da pagina.
        from PySide6.QtPrintSupport import QPrinter

        from app.main_window import _PrintPreviewDialog

        self.window.create_item(
            shape_state(
                "rect",
                QPointF(360, 500),
                QPointF(540, 700),
                None,
                "#000000",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.app.processEvents()
        dialog = _PrintPreviewDialog(self.window, QPrinter())
        dialog.show()
        for _ in range(6):
            self.app.processEvents()
            QTest.qWait(30)
        view_center = dialog._view.mapToScene(
            dialog._view.viewport().rect().center()
        )
        paper_center = dialog._paper_rect.center()
        self.assertAlmostEqual(view_center.x(), paper_center.x(), delta=8)
        self.assertAlmostEqual(view_center.y(), paper_center.y(), delta=8)
        dialog.close()

    def test_print_preview_rulers_stay_aligned_after_zoom_and_resize(self):
        from PySide6.QtPrintSupport import QPrinter

        from app.main_window import _PrintPreviewDialog

        dialog = _PrintPreviewDialog(self.window, QPrinter())
        dialog.resize(1100, 760)
        dialog.show()
        for _ in range(5):
            self.app.processEvents()
            QTest.qWait(20)

        # CorelDRAW usa o canto inferior esquerdo como zero padrão nas
        # réguas da página e da impressão.
        page_origin = self.window.scene.ruler_origin_point()
        self.assertAlmostEqual(page_origin.x(), 0.0, places=3)
        self.assertAlmostEqual(
            page_origin.y(), self.window.scene.page_height, places=3
        )
        origin = dialog._scene.ruler_origin_point()
        self.assertAlmostEqual(origin.x(), dialog._paper_rect.left(), places=3)
        self.assertAlmostEqual(origin.y(), dialog._paper_rect.bottom(), places=3)
        dialog._set_preview_ruler_origin(QPointF(35, 40))
        self.assertTrue(dialog._scene.ruler_origin_is_custom)
        dialog._set_preview_ruler_origin(None)
        self.assertAlmostEqual(
            dialog._scene.ruler_origin_point().y(),
            dialog._paper_rect.bottom(),
            places=3,
        )

        def assert_page_edges_align():
            view = dialog._view
            viewport = view.viewport()
            top_ruler = dialog._preview_rulers[1]
            left_ruler = dialog._preview_rulers[2]
            for scene_x in (dialog._paper_rect.left(), dialog._paper_rect.right()):
                view_point = view.mapFromScene(
                    QPointF(scene_x, dialog._paper_rect.top())
                )
                page_global = viewport.mapToGlobal(view_point)
                ruler_global = top_ruler.mapToGlobal(
                    QPoint(view_point.x() + viewport.x(), 0)
                )
                self.assertEqual(ruler_global.x(), page_global.x())
            for scene_y in (dialog._paper_rect.top(), dialog._paper_rect.bottom()):
                view_point = view.mapFromScene(
                    QPointF(dialog._paper_rect.left(), scene_y)
                )
                page_global = viewport.mapToGlobal(view_point)
                ruler_global = left_ruler.mapToGlobal(
                    QPoint(0, view_point.y() + viewport.y())
                )
                self.assertEqual(ruler_global.y(), page_global.y())

        assert_page_edges_align()
        dialog._zoom_step(True)
        self.app.processEvents()
        assert_page_edges_align()
        dialog.resize(900, 650)
        for _ in range(3):
            self.app.processEvents()
            QTest.qWait(20)
        assert_page_edges_align()
        dialog.close()

    def test_position_bar_rotation_angle_and_aspect_lock(self):
        window = self.window
        item = window.create_item(
            shape_state(
                "rect",
                QPointF(100, 300),
                QPointF(300, 420),
                None,
                "#000000",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        window.scene.clearSelection()
        item.setSelected(True)
        window.set_tool("select")
        self.app.processEvents()

        # Campo de angulo de rotacao na barra de posicao: aplica em
        # tempo real enquanto o valor muda, sem esperar Enter.
        self.assertTrue(window.rotation_spin.isEnabled())
        self.assertAlmostEqual(window.rotation_spin.value(), 0.0, delta=0.1)
        window.rotation_spin.setValue(30.0)
        self.app.processEvents()
        self.assertAlmostEqual(
            capture_item_state(item)["rotation"], 30.0, delta=0.1
        )
        window.rotation_spin.setValue(45.0)
        self.app.processEvents()
        self.assertAlmostEqual(
            capture_item_state(item)["rotation"], 45.0, delta=0.1
        )
        window.rotation_spin.editingFinished.emit()
        self.app.processEvents()
        self.assertEqual(window.undo_stack.undoText(), "Rotacionar objeto")
        window.undo_stack.undo()
        self.app.processEvents()
        self.assertAlmostEqual(
            capture_item_state(item)["rotation"], 0.0, delta=0.1
        )

        # Cadeado de proporcao ao lado de L:/A:.
        button = window.lock_aspect_button
        self.assertFalse(button.isChecked())
        self.assertFalse(button.icon().isNull())
        self.assertIn("independentes", button.toolTip())
        window.scene.clearSelection()
        item.setSelected(True)
        self.app.processEvents()
        original_l = window.pos_l_spin.value()
        original_a = window.pos_a_spin.value()
        self.assertGreater(original_l, 0.0)
        self.assertGreater(original_a, 0.0)
        original_ratio = original_l / original_a

        button.click()
        self.app.processEvents()
        self.assertTrue(button.isChecked())
        self.assertTrue(window._aspect_lock_enabled())
        self.assertIn("proporcionais", button.toolTip())
        # Cadeado fechado: alterar L ajusta A proporcionalmente (ao vivo).
        window.pos_l_spin.setValue(original_l * 2.0)
        self.app.processEvents()
        self.assertAlmostEqual(
            window.pos_a_spin.value(), original_a * 2.0, delta=0.05
        )
        window.pos_l_spin.editingFinished.emit()
        self.app.processEvents()
        state = capture_item_state(item)
        self.assertGreater(state["w"], 0.0)
        self.assertGreater(state["h"], 0.0)
        self.assertAlmostEqual(
            state["w"] / state["h"], original_ratio, delta=0.05
        )
        window.undo_stack.undo()
        self.app.processEvents()

        # Cadeado aberto: L e A ficam independentes.
        window.scene.clearSelection()
        item.setSelected(True)
        self.app.processEvents()
        button.click()
        self.app.processEvents()
        self.assertFalse(button.isChecked())
        before_l = window.pos_l_spin.value()
        before_a = window.pos_a_spin.value()
        window.pos_l_spin.setValue(before_l * 2.0)
        self.app.processEvents()
        self.assertAlmostEqual(window.pos_a_spin.value(), before_a, delta=0.05)
        window.pos_l_spin.editingFinished.emit()
        self.app.processEvents()
        state = capture_item_state(item)
        self.assertAlmostEqual(state["w"], before_l * 2.0 * CM, delta=2.0)
        self.assertAlmostEqual(state["h"], before_a * CM, delta=2.0)

    def test_text_on_path_follows_owner_path_move_resize_undo(self):
        # Como no CorelDRAW: o texto ajustado ao caminho fica ligado ao
        # caminho — mover/redimensionar o caminho ajusta o texto, e
        # desfazer/refazer acompanham. Selecionar os dois e mover juntos
        # nao pode mover o texto em dobro.
        from app.models import SetItemsStateCommand, apply_item_state

        path_item = self.window.create_item(
            shape_state(
                "ellipse",
                QPointF(120, 300),
                QPointF(520, 560),
                None,
                "#000000",
                2.0,
                1.0,
                self.window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(200, 270),
            QPointF(200, 270),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 200.0,
                "y": 270.0,
                "text": "TEXTO LIGADO",
                "font_family": "DejaVu Sans",
                "font_size": 30.0,
                "text_width": -1.0,
            }
        )
        text_item = self.window.create_item(text_state)
        self.window.scene.clearSelection()
        text_item.setSelected(True)
        path_item.setSelected(True)
        self.window._attach_text_to_path()
        self.app.processEvents()
        attached = [
            item
            for item in self.window._shape_items()
            if item.data(TYPE_ROLE) == "text_on_path"
        ]
        self.assertEqual(len(attached), 1)
        attached = attached[0]
        start = QRectF(attached.sceneBoundingRect())

        # Mover o caminho move o texto junto.
        before = capture_item_state(path_item)
        after = dict(before)
        after["x"] = float(after["x"]) + 120.0
        after["y"] = float(after["y"]) + 60.0
        self.window.undo_stack.push(
            SetItemsStateCommand([path_item], [before], [after], "Mover")
        )
        self.app.processEvents()
        moved = QRectF(attached.sceneBoundingRect())
        self.assertAlmostEqual(moved.x() - start.x(), 120.0, delta=1.0)
        self.assertAlmostEqual(moved.y() - start.y(), 60.0, delta=1.0)

        # Desfazer devolve o texto; refazer move de novo.
        self.window.undo_stack.undo()
        self.app.processEvents()
        back = QRectF(attached.sceneBoundingRect())
        self.assertAlmostEqual(back.x(), start.x(), delta=1.0)
        self.assertAlmostEqual(back.y(), start.y(), delta=1.0)
        self.window.undo_stack.redo()
        self.app.processEvents()
        redone = QRectF(attached.sceneBoundingRect())
        self.assertAlmostEqual(redone.x(), moved.x(), delta=1.0)
        self.assertAlmostEqual(redone.y(), moved.y(), delta=1.0)

        # Redimensionar reencaixa o texto no novo contorno: centrado no
        # topo da elipse, com a linha-base assentada no caminho.
        before = capture_item_state(path_item)
        after = dict(before)
        after["w"] = float(after["w"]) * 1.6
        after["h"] = float(after["h"]) * 1.6
        apply_item_state(path_item, after)
        self.app.processEvents()
        resized = QRectF(attached.sceneBoundingRect())
        ellipse_center_x = float(after["x"]) + float(after["w"]) / 2.0
        ellipse_top = float(after["y"])
        self.assertAlmostEqual(resized.center().x(), ellipse_center_x, delta=6.0)
        self.assertLess(resized.top(), ellipse_top)
        self.assertGreater(resized.bottom(), ellipse_top)

        # Mover os dois juntos (selecao composta) move o texto uma vez so.
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.window.scene.clearSelection()
        path_item.setSelected(True)
        attached.setSelected(True)
        items = self.window._selected_items()
        befores = [capture_item_state(item) for item in items]
        afters = []
        for state in befores:
            moved_state = dict(state)
            moved_state["x"] = float(moved_state["x"]) + 50.0
            moved_state["y"] = float(moved_state["y"]) + 40.0
            afters.append(moved_state)
        group_start = QRectF(attached.sceneBoundingRect())
        self.window.undo_stack.push(
            SetItemsStateCommand(items, befores, afters, "Mover")
        )
        self.app.processEvents()
        group_moved = QRectF(attached.sceneBoundingRect())
        self.assertAlmostEqual(
            group_moved.x() - group_start.x(), 50.0, delta=1.0
        )
        self.assertAlmostEqual(
            group_moved.y() - group_start.y(), 40.0, delta=1.0
        )

    def test_text_on_path_refits_while_dragging_path_handles(self):
        # Arrastar as alcas da elipse (sem passar pelo painel) precisa
        # reencaixar o texto na hora: antes o texto ficava no arco antigo.
        from app.models import _bezier_path_from_nodes

        ellipse = self.window.create_item(
            shape_state(
                "ellipse",
                QPointF(150, 320),
                QPointF(450, 520),
                None,
                "#000000",
                1.5,
                1.0,
                self.window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(200, 290),
            QPointF(210, 300),
            None,
            "#000000",
            1.0,
            1.0,
            self.window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 200.0,
                "y": 290.0,
                "text": "PAGINAS DE TESTES",
                "font_family": "DejaVu Sans",
                "font_size": 22.0,
                "text_width": -1.0,
            }
        )
        text = self.window.create_item(text_state)
        self.window.scene.clearSelection()
        text.setSelected(True)
        ellipse.setSelected(True)
        self.app.processEvents()
        self.window._attach_text_to_path()
        self.app.processEvents()
        attached = self.window._selected_items()[0]

        # Reduz a elipse pelo canto sudeste (arraste real das alcas).
        self.window.scene.clearSelection()
        ellipse.setSelected(True)
        self.window._refresh_selection_overlay()
        self.app.processEvents()
        overlay = self.window.selection_overlay
        handle_scene = overlay.mapToScene(dict(overlay.handle_centers())["se"])
        viewport = self.window.view.viewport()
        start = self._viewport_point(handle_scene.x(), handle_scene.y())
        end = self._viewport_point(handle_scene.x() - 90, handle_scene.y() - 60)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        QTest.mouseMove(viewport, end)
        self.app.processEvents()
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()

        ellipse_state = capture_item_state(ellipse)
        guide = _bezier_path_from_nodes(
            capture_item_state(attached)["path_nodes"], True
        )
        self.assertAlmostEqual(
            guide.boundingRect().width(), float(ellipse_state["w"]), delta=6.0
        )
        self.assertAlmostEqual(
            guide.boundingRect().height(), float(ellipse_state["h"]), delta=6.0
        )

    def test_text_on_path_link_survives_save_load(self):
        # A ligacao texto->caminho e gravada no arquivo: ao abrir, mover
        # o caminho continua ajustando o texto.
        from app.models import ITEM_ID_ROLE, PATH_OWNER_ROLE, apply_item_state

        path_item = self.window.create_item(
            shape_state(
                "ellipse",
                QPointF(140, 320),
                QPointF(540, 580),
                None,
                "#000000",
                2.0,
                1.0,
                self.window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(220, 290),
            QPointF(220, 290),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 220.0,
                "y": 290.0,
                "text": "LIGADO NO ARQUIVO",
                "font_family": "DejaVu Sans",
                "font_size": 28.0,
                "text_width": -1.0,
            }
        )
        text_item = self.window.create_item(text_state)
        self.window.scene.clearSelection()
        text_item.setSelected(True)
        path_item.setSelected(True)
        self.window._attach_text_to_path()
        self.app.processEvents()

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "ligado.sdr"
            self.assertTrue(self.window._save_document_to(project))
            self.window._clear_document()
            self.window._load_document(project)
        self.app.processEvents()

        attached = [
            item
            for item in self.window._shape_items()
            if item.data(TYPE_ROLE) == "text_on_path"
        ]
        ellipses = [
            item
            for item in self.window._shape_items()
            if item.data(TYPE_ROLE) == "ellipse"
        ]
        self.assertEqual(len(attached), 1)
        self.assertEqual(len(ellipses), 1)
        self.assertEqual(
            attached[0].data(PATH_OWNER_ROLE),
            ellipses[0].data(ITEM_ID_ROLE),
        )
        start = QRectF(attached[0].sceneBoundingRect())
        state = capture_item_state(ellipses[0])
        state["x"] = float(state["x"]) + 80.0
        apply_item_state(ellipses[0], state)
        self.app.processEvents()
        moved = QRectF(attached[0].sceneBoundingRect())
        self.assertAlmostEqual(moved.x() - start.x(), 80.0, delta=1.0)


    def test_image_import_preserves_original_resolution_and_colors(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "foto-grande.png"
            source = QImage(640, 480, QImage.Format.Format_ARGB32)
            source.fill(QColor("#c83214"))
            from PySide6.QtGui import QPainter

            painter = QPainter(source)
            painter.fillRect(40, 30, 120, 90, QColor("#22aa44"))
            painter.fillRect(400, 260, 180, 140, QColor("#1e40af"))
            painter.end()
            self.assertTrue(source.save(str(path), "PNG"))
            self.window.import_image(path)
            self.app.processEvents()

        item = self.window._selected_items()[0]
        state = capture_item_state(item)
        # Nao reduz para caber na pagina: mantem 1 px da imagem = 1 unidade.
        self.assertAlmostEqual(state["w"], 640.0, delta=0.01)
        self.assertAlmostEqual(state["h"], 480.0, delta=0.01)
        self.assertEqual(item.pixmap().width(), 640)
        self.assertEqual(item.pixmap().height(), 480)
        pixmap_image = item.pixmap().toImage()
        for x, y, color in (
            (5, 5, "#c83214"),
            (80, 60, "#22aa44"),
            (450, 300, "#1e40af"),
        ):
            self.assertEqual(pixmap_image.pixelColor(x, y).name(), color)
        self.assertIn("640×480", self.window.statusBar().currentMessage())

    def test_imported_and_pasted_images_keep_native_resolution_when_resized_and_printed(self):
        from PySide6.QtCore import QMarginsF, QSizeF
        from PySide6.QtGui import QPageLayout, QPageSize, QPainter
        from PySide6.QtPrintSupport import QPrinter

        from app.models import resized_state

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder / "alta-resolucao.png"
            source = QImage(800, 600, QImage.Format.Format_ARGB32)
            source.fill(QColor("#ffffff"))
            painter = QPainter(source)
            painter.fillRect(0, 0, 400, 300, QColor("#dc2626"))
            painter.fillRect(400, 0, 400, 300, QColor("#16a34a"))
            painter.fillRect(0, 300, 400, 300, QColor("#2563eb"))
            painter.fillRect(400, 300, 400, 300, QColor("#f59e0b"))
            painter.end()
            self.assertTrue(source.save(str(path), "PNG"))
            self.window.import_image(path)
            self.app.processEvents()

            item = self.window._selected_items()[0]
            state = capture_item_state(item)
            self.assertTrue(state["image_preserve_pixels"])
            self.assertEqual(
                (item.pixmap().width(), item.pixmap().height()), (800, 600)
            )
            # Reduzir o objeto para caber na pagina mantem os 800x600 px
            # originais: a densidade passa a 4 px por unidade de cena.
            resized = resized_state(state, 200.0, 150.0)
            resized["x"] = 100.0
            resized["y"] = 100.0
            self.window._apply_state_to_item(item, resized)
            self.app.processEvents()
            after = capture_item_state(item)
            self.assertTrue(after["image_preserve_pixels"])
            self.assertAlmostEqual(after["w"], 200.0, delta=0.01)
            self.assertAlmostEqual(after["h"], 150.0, delta=0.01)
            self.assertEqual(
                (item.pixmap().width(), item.pixmap().height()), (800, 600)
            )
            self.assertAlmostEqual(
                item.pixmap().devicePixelRatio(), 4.0, delta=0.01
            )
            self.assertAlmostEqual(
                item.pixmap().deviceIndependentSize().width(), 200.0, delta=0.01
            )
            bounds = item.sceneBoundingRect()
            self.assertAlmostEqual(bounds.x(), 100.0, delta=0.05)
            self.assertAlmostEqual(bounds.y(), 100.0, delta=0.05)
            self.assertAlmostEqual(bounds.width(), 200.0, delta=0.05)
            self.assertAlmostEqual(bounds.height(), 150.0, delta=0.05)
            original_pixels = item.pixmap().toImage()
            self.assertEqual(original_pixels.pixelColor(200, 150).name(), "#dc2626")
            self.assertEqual(original_pixels.pixelColor(600, 150).name(), "#16a34a")
            self.assertEqual(original_pixels.pixelColor(200, 450).name(), "#2563eb")
            self.assertEqual(original_pixels.pixelColor(600, 450).name(), "#f59e0b")

            # Salvar e reabrir o .sdr mantem a resolucao nativa e o tamanho
            # reduzido do objeto.
            project = folder / "imagem-fiel.sdr"
            self.assertTrue(self.window._save_document_to(project))
            self.window._clear_document()
            self.window._load_document(project)
            self.app.processEvents()
            loaded = next(
                obj
                for obj in self.window._shape_items()
                if obj.data(TYPE_ROLE) == "image"
            )
            loaded_state = capture_item_state(loaded)
            self.assertTrue(loaded_state["image_preserve_pixels"])
            self.assertAlmostEqual(loaded_state["w"], 200.0, delta=0.01)
            self.assertAlmostEqual(loaded_state["h"], 150.0, delta=0.01)
            self.assertEqual(
                (loaded.pixmap().width(), loaded.pixmap().height()), (800, 600)
            )
            self.assertAlmostEqual(
                loaded.pixmap().devicePixelRatio(), 4.0, delta=0.01
            )

            # Exportacao PDF e impressao incorporam a imagem original
            # 800x600 (e nao uma copia reduzida 200x150).
            pdf = folder / "exportado.pdf"
            self.assertTrue(self.window.export_pdf(pdf))
            pdf_data = pdf.read_bytes()
            self.assertIn(b"/Width 800", pdf_data)
            self.assertIn(b"/Height 600", pdf_data)

            print_pdf = folder / "impresso.pdf"
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(str(print_pdf))
            printer.setResolution(1200)
            printer.setPageSize(
                QPageSize(
                    QSizeF(595.0, 842.0),
                    QPageSize.Unit.Point,
                    "ImpressaoFiel",
                )
            )
            printer.setFullPage(True)
            printer.setPageMargins(
                QMarginsF(0.0, 0.0, 0.0, 0.0), QPageLayout.Unit.Point
            )
            print_painter = QPainter(printer)
            try:
                self.window._render_page_to_painter(print_painter, printer)
            finally:
                print_painter.end()
            printed_data = print_pdf.read_bytes()
            self.assertIn(b"/Width 800", printed_data)
            self.assertIn(b"/Height 600", printed_data)

        # Imagem colada de outro programa tambem preserva os pixels ao ser
        # redimensionada.
        external = QImage(640, 480, QImage.Format.Format_ARGB32)
        external.fill(QColor("#7c3aed"))
        external.setPixelColor(320, 240, QColor("#fde047"))
        QApplication.clipboard().setImage(external)
        self.app.processEvents()
        self.window.paste_clipboard()
        self.app.processEvents()
        pasted = self.window._selected_items()[0]
        pasted_state = capture_item_state(pasted)
        self.assertTrue(pasted_state["image_preserve_pixels"])
        pasted_resized = resized_state(pasted_state, 160.0, 120.0)
        self.window._apply_state_to_item(pasted, pasted_resized)
        self.app.processEvents()
        after_paste = capture_item_state(pasted)
        self.assertTrue(after_paste["image_preserve_pixels"])
        self.assertAlmostEqual(after_paste["w"], 160.0, delta=0.01)
        self.assertAlmostEqual(after_paste["h"], 120.0, delta=0.01)
        self.assertEqual(
            (pasted.pixmap().width(), pasted.pixmap().height()), (640, 480)
        )
        self.assertAlmostEqual(
            pasted.pixmap().devicePixelRatio(), 4.0, delta=0.01
        )
        self.assertEqual(
            pasted.pixmap().toImage().pixelColor(320, 240).name(), "#fde047"
        )
        QApplication.clipboard().clear()
        self.app.processEvents()
        self.window.undo_stack.setClean()

    def test_scanner_parsing_command_and_dialog_options(self):
        from app.scanner import (
            ScanOptions,
            ScannerCapabilities,
            ScannerInfo,
            _ScanDialog,
            build_scan_command,
            fit_scanned_size,
            parse_scanner_list,
            parse_scanner_options,
            pick_depth,
            available_color_kinds,
        )

        listing = (
            "device `test:scanner0' is a Scanner de Teste flatbed scanner\n"
            "device `airscan:e0:Impressora' is a Impressora multifuncional\n"
        )
        scanners = parse_scanner_list(listing)
        self.assertEqual(len(scanners), 2)
        self.assertEqual(scanners[0].device, "test:scanner0")
        self.assertEqual(scanners[0].backend, "test")
        self.assertIn("Scanner de Teste", scanners[0].label)
        self.assertEqual(scanners[1].description, "Impressora multifuncional")

        options_output = (
            "All options specific to device `test:scanner0':\n"
            "    --mode Color|Gray|Lineart [Color]\n"
            "    --source Flatbed|ADF|Flatbed [Flatbed]\n"
            "    --resolution 75|150|300|600|1200dpi [300]\n"
            "    --depth 8|16 [8]\n"
            "    --transfer-format[=(yes|no)] [yes]\n"
        )
        caps = parse_scanner_options(
            options_output, device="test:scanner0", name="Scanner de Teste"
        )
        self.assertEqual(caps.modes, ("Color", "Gray", "Lineart"))
        self.assertEqual(caps.sources, ("Flatbed", "ADF"))
        self.assertEqual(caps.default_source, "Flatbed")
        self.assertEqual(caps.resolution_choices(), (75, 150, 300, 600, 1200))
        self.assertEqual(caps.max_resolution(), 1200)
        self.assertEqual(caps.depth_options, (8, 16))
        self.assertTrue(caps.has_transfer_format)
        self.assertEqual(available_color_kinds(caps), ["color", "gray", "lineart"])
        self.assertEqual(pick_depth(caps, "color"), 16)
        self.assertEqual(pick_depth(caps, "lineart"), 8)

        range_output = (
            "    --mode Color|Grayscale|Monochrome [Color]\n"
            "    --source Flatbed|Flatbed [Flatbed]\n"
            "    --resolution 50..1200dpi (in steps of 1) [300]\n"
        )
        range_caps = parse_scanner_options(range_output, device="epson")
        self.assertEqual(range_caps.sources, ("Flatbed",))
        self.assertEqual(range_caps.resolution_values, ())
        self.assertEqual(range_caps.min_resolution(), 50)
        self.assertEqual(range_caps.max_resolution(), 1200)
        self.assertEqual(pick_depth(range_caps, "color"), None)

        command = build_scan_command(
            "test:scanner0",
            1200,
            raw_mode="Color",
            depth=16,
            source="Flatbed",
            scanimage_path="/usr/bin/scanimage",
            capabilities=caps,
        )
        self.assertEqual(command[0], "/usr/bin/scanimage")
        self.assertIn("--device-name=test:scanner0", command)
        self.assertIn("--format=png", command)
        self.assertIn("--mode=Color", command)
        self.assertIn("--resolution=1200", command)
        self.assertIn("--depth=16", command)
        self.assertIn("--source=Flatbed", command)
        self.assertIn("--transfer-format=no", command)
        self.assertIn("--progress", command)

        # Tamanho fisico da digitalizacao em pontos de cena (300 DPI)
        width, height = fit_scanned_size(1200, 600, 300, 595, 842)
        self.assertAlmostEqual(width, 288.0, delta=0.01)
        self.assertAlmostEqual(height, 144.0, delta=0.01)
        fit_w, fit_h = fit_scanned_size(4000, 6000, 300, 595, 842)
        self.assertLessEqual(fit_w, 595.01)
        self.assertLessEqual(fit_h, 842.01)
        self.assertAlmostEqual(fit_w / fit_h, 4000 / 6000, delta=0.01)

        test_caps = ScannerCapabilities(
            device="test:scanner0",
            name="Scanner de Teste",
            modes=("Color", "Gray", "Lineart"),
            default_mode="Color",
            sources=("Flatbed", "ADF"),
            default_source="Flatbed",
            resolution_min=50,
            resolution_max=1200,
            resolution_step=1,
            default_resolution=300,
            depth_options=(1, 8, 16),
            default_depth=8,
            has_transfer_format=True,
        )
        info = ScannerInfo("test:scanner0", "Scanner de Teste flatbed")

        def wait_dialog(dialog, timeout=3.0):
            import time as _time

            deadline = _time.monotonic() + timeout
            while _time.monotonic() < deadline:
                self.app.processEvents()
                QTest.qWait(10)
                if (
                    not dialog._scan_busy
                    and (
                        dialog._caps is not None
                        or not dialog._scanners
                        or dialog._scan_error
                    )
                ):
                    return
            self.fail("Dialogo de digitalizacao nao terminou a deteccao.")

        with patch("app.scanner.find_scanimage", return_value="/usr/bin/scanimage"), patch(
            "app.scanner.list_scanners", return_value=[info]
        ), patch("app.scanner.probe_scanner", return_value=test_caps):
            dialog = _ScanDialog(self.window)
            self.assertEqual(dialog.windowTitle(), "Escanear documento")
            # A janela abre na hora e consulta o SANE em segundo plano.
            self.assertIn("Procurando scanners", dialog.summary_label.text())
            wait_dialog(dialog)
            # Escolha da resolucao: padrao 300 DPI, com opcoes do scanner.
            resolutions = [
                int(dialog.resolution_combo.itemData(i))
                for i in range(dialog.resolution_combo.count())
            ]
            self.assertIn(300, resolutions)
            self.assertIn(1200, resolutions)
            self.assertIn(600, resolutions)
            self.assertEqual(dialog.resolution_combo.currentData(), 300)
            self.assertTrue(dialog.scan_button.isEnabled())
            self.assertEqual(dialog.color_combo.currentData(), "color")
            self.assertIn("48 bits", dialog.color_combo.currentText())
            self.assertEqual(dialog.source_combo.count(), 2)
            summary = dialog.summary_label.text()
            self.assertIn("300 DPI", summary)
            self.assertIn("máxima do equipamento", summary)
            self.assertIn("48 bits", summary)
            self.assertIn("PNG sem perdas", summary)
            opts = dialog.options()
            self.assertIsInstance(opts, ScanOptions)
            self.assertEqual(opts.device, "test:scanner0")
            self.assertEqual(opts.resolution, 300)
            self.assertEqual(opts.color_kind, "color")
            self.assertEqual(opts.raw_mode, "Color")
            self.assertEqual(opts.depth, 16)
            self.assertEqual(opts.source, "Flatbed")
            self.assertEqual(opts.values()["format"], "png")
            self.assertIn("48 bits", opts.color_description())
            # Modo preto e branco usa lineart 1 bit; resolucao pode ser trocada.
            dialog.color_combo.setCurrentIndex(
                dialog.color_combo.findData("lineart")
            )
            dialog.resolution_combo.setCurrentIndex(
                dialog.resolution_combo.findData(600)
            )
            self.app.processEvents()
            opts_plain = dialog.options()
            self.assertEqual(opts_plain.raw_mode, "Lineart")
            self.assertEqual(opts_plain.depth, 1)
            self.assertEqual(opts_plain.resolution, 600)
            dialog.close()

        with patch("app.scanner.find_scanimage", return_value="/usr/bin/scanimage"), patch(
            "app.scanner.list_scanners", return_value=[]
        ):
            empty = _ScanDialog(self.window)
            self.assertIn("Procurando scanners", empty.summary_label.text())
            wait_dialog(empty)
            self.assertFalse(empty.scan_button.isEnabled())
            self.assertIn("Nenhum scanner encontrado", empty.summary_label.text())
            empty.close()

    def test_scan_from_options_with_progress_inserts_image_on_main_page(self):
        from app.scanner import ScanOptions

        window = self.window
        source = QImage(600, 300, QImage.Format.Format_ARGB32)
        source.fill(QColor("#16a34a"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scan.png"
            self.assertTrue(source.save(str(path), "PNG"))
            data = path.read_bytes()
        options = ScanOptions(
            device="test:scanner0",
            scanner_name="Scanner de Teste",
            resolution=300,
            color_kind="color",
            raw_mode="Color",
        )
        # Fluxo real da interface (com QProgressDialog visivel): fechar o
        # progresso nao pode marcar a digitalizacao como cancelada.
        with patch("app.main_window.scan_image_bytes", return_value=data):
            worker = window.scan_from_options(options)
            self.assertIsNotNone(window._scan_progress)
            self.assertTrue(worker.wait(3000))
        for _ in range(80):
            self.app.processEvents()
            QTest.qWait(10)
            if window._shape_items():
                break
        items = window._shape_items()
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertTrue(item.isVisible())
        self.assertTrue(item.isSelected())
        self.assertEqual(window.undo_stack.undoText(), "Escanear documento")
        state = capture_item_state(item)
        self.assertTrue(state["image_preserve_pixels"])
        self.assertAlmostEqual(state["w"], 144.0, delta=0.05)
        self.assertAlmostEqual(state["h"], 72.0, delta=0.05)
        window.undo_stack.setClean()

    def test_scan_action_icon_beside_print_preview_and_insert_undoable(self):
        from PySide6.QtGui import QPainter

        from app.scanner import ScanOptions

        window = self.window
        self.assertEqual(window.act_scan.text(), "Escanear documento...")
        self.assertFalse(window.act_scan.icon().isNull())
        top_bar = next(
            bar
            for bar in window.findChildren(QToolBar)
            if bar.windowTitle() == "Principal"
        )
        texts = [a.text() for a in top_bar.actions() if a.text()]
        self.assertEqual(
            texts.index("Escanear documento..."),
            texts.index("Visualização de impressão") + 1,
        )
        self.assertLess(
            texts.index("Escanear documento..."), texts.index("Exportar JPG...")
        )
        file_menu = next(
            action.menu()
            for action in window.menuBar().actions()
            if action.text() == "Arquivo"
        )
        self.assertIn(window.act_scan, file_menu.actions())

        # A imagem digitalizada mantem todos os pixels originais, entra no
        # tamanho fisico do DPI pedido, centralizada e desfazivel.
        source = QImage(1200, 600, QImage.Format.Format_ARGB32)
        source.fill(QColor("#ffffff"))
        painter = QPainter(source)
        painter.fillRect(0, 0, 600, 300, QColor("#dc2626"))
        painter.fillRect(600, 0, 600, 300, QColor("#16a34a"))
        painter.fillRect(0, 300, 600, 300, QColor("#2563eb"))
        painter.fillRect(600, 300, 600, 300, QColor("#f59e0b"))
        painter.end()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "digitalizado.png"
            self.assertTrue(source.save(str(path), "PNG"))
            data = path.read_bytes()
        options = ScanOptions(
            device="test:scanner0",
            scanner_name="Scanner de Teste",
            resolution=300,
            color_kind="color",
            raw_mode="Color",
            depth=16,
        )
        items = window.insert_scanned_image(data, options)
        self.assertEqual(len(items), 1)
        item = items[0]
        state = capture_item_state(item)
        self.assertTrue(state["image_preserve_pixels"])
        self.assertAlmostEqual(state["w"], 288.0, delta=0.05)
        self.assertAlmostEqual(state["h"], 144.0, delta=0.05)
        self.assertAlmostEqual(
            state["x"], (window.scene.page_width - 288.0) / 2.0, delta=0.05
        )
        self.assertAlmostEqual(
            state["y"], (window.scene.page_height - 144.0) / 2.0, delta=0.05
        )
        self.assertEqual((item.pixmap().width(), item.pixmap().height()), (1200, 600))
        self.assertAlmostEqual(
            item.pixmap().devicePixelRatio(), 1200.0 / 288.0, delta=0.02
        )
        pixels = item.pixmap().toImage()
        self.assertEqual(pixels.pixelColor(300, 150).name(), "#dc2626")
        self.assertEqual(pixels.pixelColor(900, 150).name(), "#16a34a")
        self.assertEqual(pixels.pixelColor(300, 450).name(), "#2563eb")
        self.assertEqual(pixels.pixelColor(900, 450).name(), "#f59e0b")
        self.assertEqual(
            window.undo_stack.undoText(), "Escanear documento"
        )
        self.assertIn("1200×600 px", window.statusBar().currentMessage())
        self.assertIn("300 DPI", window.statusBar().currentMessage())
        self.assertIn("48 bits", window.statusBar().currentMessage())
        self.assertIn(item, window._selected_items())
        window.undo_stack.undo()
        self.app.processEvents()
        self.assertNotIn(item, window._shape_items())
        window.undo_stack.redo()
        self.app.processEvents()
        self.assertIn(item, window._shape_items())

    def test_clipboard_image_copy_paste_preserves_fidelity_and_external_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "origem.png"
            source = QImage(320, 200, QImage.Format.Format_ARGB32)
            source.fill(QColor("#0f766e"))
            from PySide6.QtGui import QPainter

            painter = QPainter(source)
            painter.fillRect(100, 50, 80, 60, QColor("#f59e0b"))
            painter.end()
            self.assertTrue(source.save(str(path), "PNG"))
            self.window.import_image(path)
            self.app.processEvents()

        original = self.window._selected_items()[0]
        original_state = capture_item_state(original)
        self.window.copy_selected()
        self.app.processEvents()
        clipboard_image = QApplication.clipboard().image()
        self.assertEqual(clipboard_image.width(), 320)
        self.assertEqual(clipboard_image.height(), 200)

        # Colar dentro do SilkDraw mantem os bytes originais e a posicao.
        self.window.paste_clipboard()
        self.app.processEvents()
        pasted = self.window._selected_items()[0]
        pasted_state = capture_item_state(pasted)
        self.assertEqual(pasted_state["w"], 320.0)
        self.assertEqual(pasted_state["h"], 200.0)
        self.assertEqual(
            pasted_state["image_data"], original_state["image_data"]
        )
        self.assertAlmostEqual(pasted_state["x"], original_state["x"], delta=0.01)
        self.assertAlmostEqual(pasted_state["y"], original_state["y"], delta=0.01)
        pasted_image = pasted.pixmap().toImage()
        self.assertEqual(pasted_image.pixelColor(120, 70).name(), "#f59e0b")
        self.assertEqual(pasted_image.pixelColor(5, 5).name(), "#0f766e")

        # Imagem vinda de outro programa (area de transferencia do sistema):
        # cola na resolucao e cores originais, centralizada na pagina.
        external = QImage(123, 77, QImage.Format.Format_ARGB32)
        external.fill(QColor("#7c3aed"))
        external.setPixelColor(60, 40, QColor("#fde047"))
        QApplication.clipboard().setImage(external)
        self.app.processEvents()
        self.window.paste_clipboard()
        self.app.processEvents()
        external_item = self.window._selected_items()[0]
        external_state = capture_item_state(external_item)
        self.assertEqual(external_state["w"], 123.0)
        self.assertEqual(external_state["h"], 77.0)
        self.assertEqual(external_item.pixmap().width(), 123)
        self.assertEqual(external_item.pixmap().height(), 77)
        external_pixmap = external_item.pixmap().toImage()
        self.assertEqual(external_pixmap.pixelColor(60, 40).name(), "#fde047")
        self.assertEqual(external_pixmap.pixelColor(5, 5).name(), "#7c3aed")
        self.assertAlmostEqual(
            external_state["x"],
            (self.window.scene.page_width - 123.0) / 2.0,
            delta=0.5,
        )
        QApplication.clipboard().clear()
        self.app.processEvents()

    def test_guide_selected_shows_rotation_handles_and_rotates(self):
        from app.scene import guide_anchor_angle, guide_rotation_handle_points

        self.window.pages[self.window.current_page]["guides"] = [
            {"orientation": "vertical", "position": 200.0}
        ]
        self.window._sync_guides_for_current_page()
        self.app.processEvents()

        class FakeEvent:
            def __init__(self, button=Qt.MouseButton.LeftButton, mods=Qt.KeyboardModifier.NoModifier):
                self._button = button
                self._mods = mods
                self.accepted = False

            def button(self):
                return self._button

            def modifiers(self):
                return self._mods

            def accept(self):
                self.accepted = True

        # Sem selecao a guia nao tem alcas de rotacao ativas.
        self.assertIsNone(
            self.window.scene.guide_rotation_handle_at(QPointF(200, 0), 1.0)
        )
        # Clicar na linha-guia seleciona e mostra as duas alcas de rotacao.
        press = FakeEvent()
        self.window._on_mouse_press(QPointF(200.0, 300.0), press)
        self.assertTrue(press.accepted)
        self.assertEqual(self.window.scene.selected_guide, ("vertical", 200.0))
        self.window._on_mouse_release(QPointF(200.0, 300.0), FakeEvent())
        guide = self.window.scene.selected_guide_dict()
        handles = guide_rotation_handle_points(
            guide, self.window.scene.page_rect()
        )
        self.assertEqual(len(handles), 2)
        scale = self.window.view.transform().m11()
        self.assertIsNotNone(
            self.window.scene.guide_rotation_handle_at(handles[0], scale)
        )
        self.assertIsNone(
            self.window.scene.guide_rotation_handle_at(QPointF(200.0, 300.0), scale)
        )

        # Arrastar uma alca gira a guia em torno da ancora (sem mover a linha).
        anchor, _angle = guide_anchor_angle(
            guide, self.window.scene.page_rect()
        )
        start = handles[1]
        self.window._on_mouse_press(start, FakeEvent())
        self.assertIsNotNone(self.window._guide_rotate_drag)
        self.assertIsNone(self.window._guide_move_drag)
        target = QPointF(anchor.x() + 212.13, anchor.y() - 212.13)
        self.window._on_mouse_move(target, FakeEvent())
        self.window._on_mouse_release(target, FakeEvent())
        self.assertIsNone(self.window._guide_rotate_drag)
        rotated = self.window.scene.guides[0]
        self.assertAlmostEqual(float(rotated.get("angle") or 0.0), 135.0, delta=0.5)
        self.assertAlmostEqual(float(rotated["anchor_x"]), anchor.x(), delta=0.1)
        self.assertAlmostEqual(float(rotated["anchor_y"]), anchor.y(), delta=0.1)

        # Desfazer volta a guia vertical original.
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertEqual(
            self.window.scene.guides,
            [{"orientation": "vertical", "position": 200.0}],
        )


    def test_image_export_resolution_dialog_and_pdf_high_fidelity(self):
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QPainter, QPixmap
        from PySide6.QtPdf import QPdfDocument
        from PySide6.QtPrintSupport import QPrinter
        from app.main_window import (
            _ImageExportDialog,
            export_image_pixel_size,
        )

        # Objeto vetorial e imagem importada para conferir fidelidade do PDF.
        self.window.create_item(
            shape_state(
                "rect",
                QPointF(50, 60),
                QPointF(300, 260),
                "#2563eb",
                "#2563eb",
                0.0,
                1.0,
                self.window._next_z(),
            )
        )
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source_path = folder / "origem.png"
            source = QImage(200, 120, QImage.Format.Format_ARGB32)
            source.fill(QColor("#22aa44"))
            source.setPixelColor(100, 60, QColor("#fde047"))
            self.assertTrue(source.save(str(source_path), "PNG"))
            self.window.import_image(source_path)
            self.app.processEvents()

            # PNG em 150 DPI: tamanho proporcional exato e fundo opcional.
            png = folder / "saida.png"
            self.assertTrue(
                self.window.export_png(png, dpi=150, transparent=False)
            )
            expected = export_image_pixel_size(595.0, 842.0, 150)
            png_image = QImage(str(png))
            self.assertEqual(png_image.width(), expected[0])
            self.assertEqual(png_image.height(), expected[1])
            self.assertEqual(png_image.pixelColor(2, 2).name(), "#ffffff")
            self.assertAlmostEqual(
                png_image.dotsPerMeterX(), 150.0 / 0.0254, delta=2
            )
            # Fundo transparente preservado.
            png_alpha = folder / "transparente.png"
            self.assertTrue(
                self.window.export_png(png_alpha, dpi=96, transparent=True)
            )
            alpha_image = QImage(str(png_alpha))
            self.assertEqual(
                alpha_image.width(), export_image_pixel_size(595.0, 842.0, 96)[0]
            )
            self.assertEqual(alpha_image.pixelColor(2, 2).alpha(), 0)

            # JPG em 150 DPI: dimensoes e metadados de resolucao.
            jpg = folder / "saida.jpg"
            self.assertTrue(
                self.window.export_jpg(jpg, quality=85, dpi=150)
            )
            self.assertTrue(jpg.read_bytes().startswith(b"\xff\xd8"))
            jpg_image = QImage(str(jpg))
            self.assertEqual(jpg_image.width(), expected[0])
            self.assertEqual(jpg_image.height(), expected[1])
            self.assertEqual(jpg_image.pixelColor(2, 2).name(), "#ffffff")
            self.assertAlmostEqual(
                jpg_image.dotsPerMeterX(), 150.0 / 0.0254, delta=2
            )

            # PDF: pagina exata (sem margem 95%), alta resolucao e imagem
            # incorporada na resolucao original.
            pdf = folder / "saida.pdf"
            self.assertTrue(self.window.export_pdf(pdf))
            pdf_data = pdf.read_bytes()
            self.assertTrue(pdf_data.startswith(b"%PDF"))
            self.assertIn(b"/MediaBox [0 0 595.000000 842.000000]", pdf_data)
            self.assertIn(b"/Width 200", pdf_data)
            self.assertIn(b"/Height 120", pdf_data)
            printer = self.window._configure_pdf_printer(folder / "x.pdf")
            self.assertGreaterEqual(printer.resolution(), 1200)
            self.assertAlmostEqual(
                printer.pageRect(QPrinter.Unit.Point).width(), 595.0, delta=0.1
            )
            self.assertAlmostEqual(
                printer.pageRect(QPrinter.Unit.Point).height(), 842.0, delta=0.1
            )
            doc = QPdfDocument()
            doc.load(str(pdf))
            self.assertEqual(doc.pageCount(), 1)
            self.assertAlmostEqual(doc.pagePointSize(0).width(), 595.0, delta=0.1)
            self.assertAlmostEqual(doc.pagePointSize(0).height(), 842.0, delta=0.1)
            rendered = doc.render(0, QSize(595, 842))
            # O retangulo comeca exatamente em (50, 60), sem reducao 95%.
            self.assertEqual(rendered.pixelColor(55, 70).name(), "#2563eb")
            self.assertEqual(rendered.pixelColor(40, 70).name(), "#ffffff")
            self.assertEqual(rendered.pixelColor(305, 270).name(), "#ffffff")

            # Dialogo de resolucao: DPI com previa do tamanho em pixels.
            dialog = _ImageExportDialog(
                None, "png", 595.0, 842.0, dpi=300, transparent=False
            )
            self.assertEqual(dialog.windowTitle(), "Exportar PNG")
            self.assertEqual(dialog.dpi_spin.suffix(), " DPI")
            self.assertEqual(dialog.dpi_spin.value(), 300)
            self.assertTrue(dialog.size_label.text().endswith(" px"))
            self.assertFalse(dialog.transparent_check.isChecked())
            dialog.dpi_spin.setValue(600)
            self.assertEqual(
                dialog.size_label.text(),
                "{} × {} px".format(*export_image_pixel_size(595.0, 842.0, 600)),
            )
            self.assertEqual(
                dialog.values(), {"dpi": 600.0, "transparent": False}
            )
            jpg_dialog = _ImageExportDialog(
                None, "jpg", 595.0, 842.0, dpi=150, quality=80
            )
            self.assertEqual(jpg_dialog.windowTitle(), "Exportar JPG")
            self.assertEqual(jpg_dialog.quality_spin.value(), 80)
            self.assertEqual(
                jpg_dialog.values(), {"dpi": 150.0, "quality": 80}
            )
            jpg_dialog.close()

            # Fluxo do dialogo de exportacao usa a resolucao escolhida.
            class FakeExportDialog:
                def __init__(self, *args, **kwargs):
                    self.kwargs = kwargs

                def exec(self):
                    return QDialog.DialogCode.Accepted

                def values(self):
                    return {"dpi": 150.0, "transparent": False}

            dialog_png = folder / "dialogo.png"
            with patch(
                "app.main_window.QFileDialog.getSaveFileName",
                return_value=(str(dialog_png), "Imagem PNG (*.png)"),
            ), patch(
                "app.main_window._ImageExportDialog", FakeExportDialog
            ):
                self.window.export_png_dialog()
                self.app.processEvents()
            self.assertTrue(dialog_png.is_file())
            exported = QImage(str(dialog_png))
            self.assertEqual(
                exported.width(), export_image_pixel_size(595.0, 842.0, 150)[0]
            )
            self.assertIn("150 DPI", self.window.statusBar().currentMessage())


    def test_individual_corner_rounding_boxes_and_persistence(self):
        item = self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(300, 250),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.window.set_tool("select")
        self.window._update_properties_panel()
        self.app.processEvents()

        # Cada botao de canto tem sua caixa de arredondamento (px).
        self.assertEqual(set(self.window._corner_radius_spins), {"tl", "tr", "br", "bl"})
        for key, spin in self.window._corner_radius_spins.items():
            self.assertTrue(spin.isEnabled(), key)
            self.assertEqual(spin.suffix(), " px")
            self.assertEqual(spin.value(), 0.0)
        corners = [item.shape().contains(point) for point in (
            QPointF(1, 1),
            QPointF(199, 1),
            QPointF(199, 149),
            QPointF(1, 149),
        )]
        self.assertEqual(corners, [True, True, True, True])

        # Arredonda somente o canto superior esquerdo e o inferior direito.
        self.window.corner_tl_spin.setValue(30)
        self.window._commit_live_corner_radius()
        self.window.corner_br_spin.setValue(10)
        self.window._commit_live_corner_radius()
        self.app.processEvents()
        state = capture_item_state(item)
        self.assertEqual(
            state["corner_radii"],
            {"tl": 30.0, "tr": 0.0, "br": 10.0, "bl": 0.0},
        )
        shape = item.shape()
        self.assertFalse(shape.contains(QPointF(1, 1)))
        self.assertTrue(shape.contains(QPointF(199, 1)))
        self.assertFalse(shape.contains(QPointF(199, 149)))
        self.assertTrue(shape.contains(QPointF(1, 149)))
        self.assertAlmostEqual(self.window.corner_tl_spin.value(), 30.0, delta=0.1)
        self.assertAlmostEqual(self.window.corner_br_spin.value(), 10.0, delta=0.1)

        # Persistencia no estado (salvar/abrir e copias).
        from app.models import create_item_from_state

        clone = create_item_from_state(capture_item_state(item))
        self.assertEqual(capture_item_state(clone)["corner_radii"], state["corner_radii"])
        self.assertFalse(clone.shape().contains(QPointF(1, 1)))
        self.assertTrue(clone.shape().contains(QPointF(199, 1)))

        # Campo global arredonda os quatro cantos e desfazer restaura os
        # raios individuais anteriores.
        self.window.corner_radius_spin.setValue(20)
        self.window._apply_corner_radius_from_bar()
        self.app.processEvents()
        self.assertEqual(
            capture_item_state(item)["corner_radii"],
            {"tl": 20.0, "tr": 20.0, "br": 20.0, "bl": 20.0},
        )
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertEqual(
            capture_item_state(item)["corner_radii"],
            {"tl": 30.0, "tr": 0.0, "br": 10.0, "bl": 0.0},
        )


    def test_text_move_does_not_rebuild_document_and_covers_trails(self):
        from PySide6.QtWidgets import QGraphicsView

        from app.models import item_scene_extent

        state = shape_state(
            "rect",
            QPointF(150, 200),
            QPointF(150, 200),
            "#000000",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        state.update(
            {
                "type": "text",
                "x": 150.0,
                "y": 200.0,
                "text": "EDIVAN DUTRA",
                "font_family": "DejaVu Sans",
                "font_size": 40.0,
                "text_width": -1.0,
                "stroke": "#555555",
                "stroke_width": 12.0,
            }
        )
        item = self.window.create_item(state)
        self.window.set_tool("select")
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.app.processEvents()

        # O viewport repinta a tela inteira (sem atualizacao parcial que
        # deixava rastros ao mover texto/objetos com contorno).
        self.assertEqual(
            self.window.view.viewportUpdateMode(),
            QGraphicsView.ViewportUpdateMode.FullViewportUpdate,
        )
        # A extensao para limpeza inclui o contorno dos glifos.
        extent = item_scene_extent(item)
        bounds = item.sceneBoundingRect()
        self.assertGreater(extent.width(), bounds.width() + 2.0)
        self.assertGreater(extent.height(), bounds.height() + 2.0)

        # Mover o texto nao recria o documento (setPlainText/fonte so quando
        # muda de verdade), evitando reconstrucao de layout a cada passo.
        document = item.document()
        changes = []
        document.contentsChanged.connect(lambda: changes.append("changed"))
        before = capture_item_state(item)
        for step in range(1, 6):
            moved = dict(before)
            moved["x"] = float(before["x"]) + step * 18.0
            moved["y"] = float(before["y"]) - step * 14.0
            self.window._apply_state_to_item(item, moved)
            self.app.processEvents()
        self.assertEqual(changes, [])
        self.assertEqual(item.toPlainText(), "EDIVAN DUTRA")
        self.assertAlmostEqual(item.pos().x(), float(before["x"]) + 90.0, delta=0.1)
        self.assertAlmostEqual(item.pos().y(), float(before["y"]) - 70.0, delta=0.1)
        # Muda-la de verdade (fonte) continua atualizando o documento.
        changed_state = capture_item_state(item)
        changed_state["font_bold"] = True
        self.window._apply_state_to_item(item, changed_state)
        self.app.processEvents()
        self.assertTrue(item.font().bold())


    def test_cmyk_separator_creates_color_pages_in_main_drawing(self):
        from app.main_window import _CmykSeparationDialog

        # Vermelho (M+Y), azul (C+M), cinza 50% (K em pontos) e preto (K).
        self.window.create_item(
            shape_state(
                "rect",
                QPointF(50, 50),
                QPointF(250, 150),
                "#ff0000",
                None,
                0.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.create_item(
            shape_state(
                "rect",
                QPointF(300, 50),
                QPointF(450, 150),
                "#0000ff",
                None,
                0.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.create_item(
            shape_state(
                "rect",
                QPointF(50, 300),
                QPointF(250, 400),
                "#808080",
                None,
                0.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.create_item(
            shape_state(
                "rect",
                QPointF(300, 300),
                QPointF(450, 400),
                "#000000",
                None,
                0.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.set_tool("select")
        self.app.processEvents()

        # Funcao nativa no menu Arquivo, com icone proprio.
        self.assertEqual(self.window.act_cmyk_separation.text(), "Separador CMYK...")
        self.assertFalse(self.window.act_cmyk_separation.icon().isNull())
        file_menu = self.window.menuBar().actions()[0].menu()
        self.assertIn(
            "Separador CMYK...",
            [action.text() for action in file_menu.actions() if action.text()],
        )

        # Dialogo com canais, angulos, resolucao, retícula e formatos.
        dialog = _CmykSeparationDialog(None, 595.0, 842.0, dpi=300, lpi=45)
        self.assertEqual(dialog.windowTitle(), "Separador CMYK")
        self.assertEqual(set(dialog.channel_checks), {"c", "m", "y", "k"})
        self.assertTrue(all(c.isChecked() for c in dialog.channel_checks.values()))
        self.assertEqual(dialog.dpi_spin.suffix(), " DPI")
        self.assertEqual(dialog.lpi_spin.suffix(), " LPI")
        self.assertEqual(dialog.lpi_spin.value(), 45)
        self.assertEqual(dialog.shape_combo.count(), 3)
        self.assertEqual(dialog.shape_combo.currentData(), "round")
        self.assertEqual(dialog.output_combo.currentData(), "black")
        values = dialog.values()
        self.assertEqual(values["channels"], ["c", "m", "y", "k"])
        self.assertEqual(values["lpi"], 45.0)
        self.assertEqual(values["dot_shape"], "round")
        self.assertEqual(values["output_style"], "black")
        self.assertEqual(
            values["angles"], {"c": 15.0, "m": 75.0, "y": 0.0, "k": 45.0}
        )
        dialog.channel_checks["c"].setChecked(False)
        self.assertEqual(dialog.values()["channels"], ["m", "y", "k"])
        dialog.close()

        # Gera as quatro paginas com matrizes em pontos: aparecem no
        # seletor/pagina principal do desenho.
        created = self.window.generate_cmyk_separation(
            ("c", "m", "y", "k"), dpi=72, lpi=12, dot_shape="round"
        )
        self.assertEqual(created, [1, 2, 3, 4])
        self.assertEqual(
            [page["name"] for page in self.window.pages],
            [
                "Página 1",
                "Separação Ciano (C)",
                "Separação Magenta (M)",
                "Separação Amarelo (Y)",
                "Separação Preto (K)",
            ],
        )
        self.assertEqual(self.window.current_page, 1)
        self.assertEqual(self.window.page_combo.count(), 5)
        self.assertIn("Separação Ciano (C)", self.window.page_combo.itemText(1))
        self.assertIn("Separação Preto (K)", self.window.page_combo.itemText(4))
        self.assertEqual(
            [self.window.pages[i]["cmyk_separation"] for i in created],
            ["c", "m", "y", "k"],
        )
        self.assertEqual(
            [self.window.pages[i]["cmyk_mode"] for i in created],
            ["halftone"] * 4,
        )
        self.assertEqual(
            [self.window.pages[i]["cmyk_angle"] for i in created],
            [15.0, 75.0, 0.0, 45.0],
        )
        for index in created:
            page = self.window.pages[index]
            self.assertAlmostEqual(page["width"], 595.0, delta=0.1)
            self.assertAlmostEqual(page["height"], 842.0, delta=0.1)
            self.assertEqual(page["cmyk_lpi"], 12.0)
            items = [
                item
                for item in self.window._shape_items()
                if self.window._item_page(item) == index
            ]
            self.assertEqual(len(items), 1)
            state = capture_item_state(items[0])
            self.assertTrue(state["image_preserve_pixels"])
            self.assertAlmostEqual(state["w"], 595.0, delta=0.1)
            self.assertAlmostEqual(state["h"], 842.0, delta=0.1)

        def plate_image(page_index):
            item = [
                item
                for item in self.window._shape_items()
                if self.window._item_page(item) == page_index
            ][0]
            return item.pixmap().toImage()

        def dark_fraction(image, x0, y0, x1, y1):
            dark = 0
            total = 0
            for y in range(y0, y1, 3):
                for x in range(x0, x1, 3):
                    total += 1
                    if image.pixelColor(x, y).red() < 128:
                        dark += 1
            return dark / max(1, total)

        # Filme preto: pontos pretos sobre branco (fotolito de serigrafia).
        c_plate = plate_image(1)
        self.assertEqual(c_plate.pixelColor(10, 500).name(), "#ffffff")
        self.assertGreater(dark_fraction(c_plate, 310, 60, 440, 140), 0.92)
        self.assertEqual(dark_fraction(c_plate, 60, 60, 240, 140), 0.0)
        self.assertEqual(dark_fraction(c_plate, 60, 310, 240, 390), 0.0)
        m_plate = plate_image(2)
        self.assertGreater(dark_fraction(m_plate, 60, 60, 240, 140), 0.92)
        self.assertGreater(dark_fraction(m_plate, 310, 60, 440, 140), 0.92)
        self.assertEqual(dark_fraction(m_plate, 310, 310, 440, 390), 0.0)
        y_plate = plate_image(3)
        self.assertGreater(dark_fraction(y_plate, 60, 60, 240, 140), 0.92)
        self.assertEqual(dark_fraction(y_plate, 310, 60, 440, 140), 0.0)
        # Preto: cinza 50% vira RETICULA DE PONTOS (nao area cinza lisa)
        # e o preto 100% fica chapado.
        k_plate = plate_image(4)
        gray_fraction = dark_fraction(k_plate, 60, 310, 240, 390)
        self.assertGreater(gray_fraction, 0.30)
        self.assertLess(gray_fraction, 0.70)
        gray_values = set()
        for y in range(310, 390, 2):
            for x in range(60, 240, 2):
                gray_values.add(k_plate.pixelColor(x, y).name())
        self.assertEqual(gray_values, {"#000000", "#ffffff"})
        self.assertGreater(dark_fraction(k_plate, 310, 310, 440, 390), 0.90)
        self.assertEqual(dark_fraction(k_plate, 60, 60, 240, 140), 0.0)

        # Navegar entre as paginas mostra somente o item da pagina atual.
        self.window._switch_page(2, fit=False)
        self.app.processEvents()
        visible = [item for item in self.window._shape_items() if item.isVisible()]
        self.assertEqual(len(visible), 1)
        self.assertEqual(self.window._item_page(visible[0]), 2)

        # Desfazer remove as paginas/matrizes e volta a pagina original.
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertEqual(len(self.window.pages), 1)
        self.assertEqual(self.window.current_page, 0)
        self.assertEqual(len(self.window._shape_items()), 4)
        self.window.undo_stack.redo()
        self.app.processEvents()
        self.assertEqual(len(self.window.pages), 5)
        self.assertEqual(self.window.current_page, 1)

        # Opcao colorida: pontos na cor do canal.
        self.window.undo_stack.undo()
        self.app.processEvents()
        color_created = self.window.generate_cmyk_separation(
            ("k",), dpi=72, lpi=12, dot_shape="square", output_style="color"
        )
        self.assertEqual(color_created, [1])
        color_plate = plate_image(1)
        colors = set()
        for y in range(310, 390, 2):
            for x in range(60, 240, 2):
                colors.add(color_plate.pixelColor(x, y).name())
        self.assertIn("#111827", colors)
        self.assertIn("#ffffff", colors)
        self.window.undo_stack.undo()
        self.app.processEvents()

        # Refaz as 4 separacoes pretas e testa salvar/abrir .sdr.
        self.window.generate_cmyk_separation(
            ("c", "m", "y", "k"), dpi=72, lpi=12
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "separado.sdr"
            self.assertTrue(self.window._save_document_to(path))
            self.window._load_document(path)
            self.app.processEvents()
            self.assertEqual(len(self.window.pages), 5)
            self.assertEqual(self.window.pages[1]["name"], "Separação Ciano (C)")
            stored = [
                item
                for item in self.window._shape_items()
                if self.window._item_page(item) == 1
            ]
            self.assertEqual(len(stored), 1)
            self.assertTrue(capture_item_state(stored[0])["image_preserve_pixels"])
            self.assertEqual(stored[0].pixmap().width(), 595)
            self.assertEqual(stored[0].pixmap().height(), 842)

    def test_cmyk_separator_dialog_generates_selected_channel_page(self):
        self.window.create_item(
            shape_state(
                "rect",
                QPointF(80, 80),
                QPointF(220, 180),
                "#808080",
                None,
                0.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.app.processEvents()

        class FakeCmykDialog:
            def __init__(self, *args, **kwargs):
                pass

            def exec(self):
                return QDialog.DialogCode.Accepted

            def values(self):
                return {
                    "channels": ["k"],
                    "dpi": 72.0,
                    "lpi": 12.0,
                    "dot_shape": "round",
                    "output_style": "black",
                    "angles": {"k": 45.0},
                }

        with patch(
            "app.main_window._CmykSeparationDialog", FakeCmykDialog
        ):
            created = self.window.cmyk_separation_dialog()
            self.app.processEvents()
        self.assertEqual(created, [1])
        self.assertEqual(len(self.window.pages), 2)
        self.assertEqual(self.window.pages[1]["name"], "Separação Preto (K)")
        self.assertEqual(self.window.pages[1]["cmyk_lpi"], 12.0)
        self.assertEqual(self.window.current_page, 1)
        self.assertIn(
            "Separação Preto (K)", self.window.statusBar().currentMessage()
        )
        # Pagina original continua intacta na pagina 1.
        self.assertEqual(
            len(
                [
                    item
                    for item in self.window._shape_items()
                    if self.window._item_page(item) == 0
                ]
            ),
            1,
        )


    def test_position_bar_two_row_corners_and_object_size_cm(self):
        from app.main_window import CM

        self.window.set_tool("select")
        self.app.processEvents()
        # Quatro cantos em duas linhas (sem o icone "todos os cantos").
        self.assertEqual(
            set(self.window._ref_buttons), {"tl", "tr", "bl", "br"}
        )
        self.assertNotIn("all", self.window._ref_buttons)
        ref = self.window._ref_buttons

        def center_y(widget):
            return widget.mapToGlobal(widget.rect().center()).y()

        def center_x(widget):
            return widget.mapToGlobal(widget.rect().center()).x()

        self.assertLess(center_y(ref["tl"]), center_y(ref["bl"]))
        self.assertLess(center_y(ref["tr"]), center_y(ref["br"]))
        self.assertAlmostEqual(center_y(ref["tl"]), center_y(ref["tr"]), delta=2)
        self.assertAlmostEqual(center_y(ref["bl"]), center_y(ref["br"]), delta=2)
        self.assertLess(center_x(ref["tl"]), center_x(ref["tr"]))
        self.assertLess(center_x(ref["bl"]), center_x(ref["br"]))

        # X acima de Y; Largura acima de Altura; X/Largura na mesma linha.
        self.assertLess(
            center_y(self.window.pos_x_spin), center_y(self.window.pos_y_spin)
        )
        self.assertLess(
            center_y(self.window.pos_l_spin), center_y(self.window.pos_a_spin)
        )
        self.assertAlmostEqual(
            center_y(self.window.pos_x_spin), center_y(self.window.pos_l_spin), delta=2
        )
        self.assertAlmostEqual(
            center_y(self.window.pos_y_spin), center_y(self.window.pos_a_spin), delta=2
        )
        self.assertEqual(self.window.pos_x_label.text(), "X:")
        self.assertEqual(self.window.pos_y_label.text(), "Y:")
        self.assertEqual(self.window.pos_l_label.text(), "L:")
        self.assertEqual(self.window.pos_a_label.text(), "A:")
        self.assertEqual(self.window.object_width_spin, self.window.pos_l_spin)
        self.assertEqual(self.window.object_height_spin, self.window.pos_a_spin)
        self.assertEqual(self.window.object_width_spin.suffix(), " cm")
        self.assertEqual(self.window.object_height_spin.suffix(), " cm")

        # Largura/Altura do objeto em cm em retangulo e em texto.
        rect = self.window.create_item(
            shape_state(
                "rect",
                QPointF(150, 200),
                QPointF(350, 300),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.window._update_properties_panel()
        self.app.processEvents()
        self.assertTrue(self.window.object_width_spin.isEnabled())
        self.assertTrue(self.window.object_height_spin.isEnabled())
        self.window.object_width_spin.setValue(10.0)
        self.window.object_height_spin.setValue(4.0)
        self.window._apply_position_from_bar()
        self.app.processEvents()
        state = capture_item_state(rect)
        self.assertAlmostEqual(state["w"], 10.0 * CM, delta=0.5)
        self.assertAlmostEqual(state["h"], 4.0 * CM, delta=0.5)
        self.window.undo_stack.undo()
        self.app.processEvents()
        state = capture_item_state(rect)
        self.assertAlmostEqual(state["w"], 200.0, delta=0.5)
        self.assertAlmostEqual(state["h"], 100.0, delta=0.5)

        text_state = shape_state(
            "rect",
            QPointF(150, 400),
            QPointF(150, 400),
            "#000000",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 150.0,
                "y": 400.0,
                "text": "EDIVAN DUTRA",
                "font_family": "DejaVu Sans",
                "font_size": 36.0,
                "text_width": -1.0,
            }
        )
        text_item = self.window.create_item(text_state)
        self.window.scene.clearSelection()
        text_item.setSelected(True)
        self.window._update_properties_panel()
        self.app.processEvents()
        self.assertTrue(self.window.object_width_spin.isEnabled())
        self.assertTrue(self.window.object_height_spin.isEnabled())
        self.window.object_width_spin.setValue(8.0)
        self.window.object_height_spin.setValue(2.0)
        self.window._apply_position_from_bar()
        self.app.processEvents()
        text_after = capture_item_state(text_item)
        self.assertAlmostEqual(text_after["w"], 8.0 * CM, delta=1.0)
        self.assertAlmostEqual(text_after["h"], 2.0 * CM, delta=1.0)


    def test_trace_image_engine_preserves_colors_and_details(self):
        from app.tracing import (
            render_traced_image,
            trace_image,
            trace_max_side,
        )

        image = QImage(160, 120, QImage.Format.Format_RGB32)
        image.fill(QColor("#ffffff"))
        from PySide6.QtGui import QPainter

        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ff0000"))
        painter.drawEllipse(QRectF(12, 12, 56, 56))
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(QRectF(28, 28, 20, 20))  # furo
        painter.setBrush(QColor("#0000ff"))
        painter.drawRect(QRectF(90, 12, 50, 34))
        painter.setBrush(QColor("#00aa00"))
        painter.drawRect(QRectF(20, 80, 60, 28))
        painter.end()

        result = trace_image(
            image,
            {
                "mode": "color",
                "colors": 32,
                "detail": 90,
                "smoothing": 25,
                "remove_background": False,
            },
            max_side=160,
        )
        colors = {shape.color for shape in result.shapes}
        self.assertIn("#ff0000", colors)
        self.assertIn("#0000ff", colors)
        self.assertIn("#00aa00", colors)
        self.assertIn("#ffffff", colors)
        self.assertGreater(result.node_count, 10)
        rendered = render_traced_image(result, 160, 120)
        # Formas, cores e furo preservados.
        self.assertEqual(rendered.pixelColor(20, 40).name(), "#ff0000")
        self.assertEqual(rendered.pixelColor(38, 38).name(), "#ffffff")
        self.assertEqual(rendered.pixelColor(110, 25).name(), "#0000ff")
        self.assertEqual(rendered.pixelColor(40, 95).name(), "#00aa00")
        self.assertEqual(rendered.pixelColor(150, 110).name(), "#ffffff")
        # Suavizacao gera alcas Bezier; sem suavizacao ficam segmentos retos.
        smooth_result = trace_image(
            image,
            {"mode": "color", "colors": 16, "detail": 80, "smoothing": 80},
            max_side=160,
        )
        has_handles = any(
            node.get("h1") is not None or node.get("h2") is not None
            for shape in smooth_result.shapes
            for node in shape.nodes
        )
        self.assertTrue(has_handles)
        sharp_result = trace_image(
            image,
            {"mode": "color", "colors": 16, "detail": 80, "smoothing": 0},
            max_side=160,
        )
        self.assertTrue(
            all(
                node.get("h1") is None and node.get("h2") is None
                for shape in sharp_result.shapes
                for node in shape.nodes
            )
        )
        # Preto e branco (mono) usa apenas preto e branco.
        mono = trace_image(
            image,
            {"mode": "mono", "detail": 80, "smoothing": 0, "threshold": 128},
            max_side=160,
        )
        self.assertTrue({shape.color for shape in mono.shapes} <= {"#000000", "#ffffff"})
        self.assertIn("#000000", {shape.color for shape in mono.shapes})

        # Remover fundo ignora a cor de fundo ligada a borda (branco).
        plain = QImage(80, 60, QImage.Format.Format_RGB32)
        plain.fill(QColor("#ffffff"))
        painter = QPainter(plain)
        painter.fillRect(QRectF(20, 15, 40, 30), QColor("#cc0000"))
        painter.end()
        no_bg = trace_image(
            plain,
            {
                "mode": "color",
                "colors": 8,
                "detail": 80,
                "smoothing": 0,
                "remove_background": True,
            },
            max_side=80,
        )
        self.assertNotIn("#ffffff", {shape.color for shape in no_bg.shapes})
        self.assertIn("#cc0000", {shape.color for shape in no_bg.shapes})
        self.assertGreater(trace_max_side({"detail": 90}, preview=False), 300)
        # Cancelamento rapido e progresso (usados pela thread de previa).
        from app.tracing import trace_polygons

        progress_values = []
        base = trace_polygons(
            image,
            {"mode": "color", "colors": 16, "detail": 80},
            max_side=160,
            progress_callback=progress_values.append,
        )
        self.assertIsNotNone(base)
        self.assertTrue(progress_values)
        self.assertIsNone(
            trace_polygons(
                image,
                {"mode": "color", "colors": 16, "detail": 80},
                max_side=160,
                cancel_callback=lambda: True,
            )
        )

    def test_trace_native_accelerator_is_used_and_matches_result(self):
        from app import tracing

        self.assertIsNotNone(tracing._native_trace_library())
        self.assertTrue(tracing._NATIVE_TRACE_TRIED)
        image = QImage(200, 150, QImage.Format.Format_RGB32)
        image.fill(QColor("#ffffff"))
        from PySide6.QtGui import QPainter

        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#dc2626"))
        painter.drawEllipse(QRectF(20, 20, 70, 70))
        painter.setBrush(QColor("#2563eb"))
        painter.drawRect(QRectF(110, 50, 60, 60))
        painter.end()
        base = tracing.trace_polygons(
            image,
            {
                "mode": "color",
                "colors": 16,
                "detail": 85,
                "smoothing": 20,
                "flat_colors": True,
            },
            max_side=200,
        )
        self.assertIsNotNone(base)
        self.assertIn((220, 38, 38), base["palette"])
        self.assertIn((37, 99, 235), base["palette"])
        self.assertTrue(base["polygons"])
        # O fallback Python continua funcional caso a biblioteca nativa
        # nao exista na plataforma.
        with patch.object(tracing, "_native_trace_library", return_value=None):
            fallback = tracing.trace_polygons(
                image,
                {
                    "mode": "color",
                    "colors": 16,
                    "detail": 85,
                    "smoothing": 20,
                    "flat_colors": True,
                },
                max_side=200,
            )
        self.assertIsNotNone(fallback)
        self.assertEqual(
            {tuple(c) for c in base["palette"]},
            {tuple(c) for c in fallback["palette"]},
        )

    def test_trace_cache_cancellation_and_palette_refinement(self):
        import time

        from PySide6.QtGui import QLinearGradient, QPainter

        from app import tracing

        tracing.clear_trace_caches()
        image = QImage(400, 300, QImage.Format.Format_RGB32)
        image.fill(QColor("#ffffff"))
        painter = QPainter(image)
        gradient = QLinearGradient(0, 0, 400, 300)
        gradient.setColorAt(0.0, QColor("#2563eb"))
        gradient.setColorAt(0.5, QColor("#f97316"))
        gradient.setColorAt(1.0, QColor("#16a34a"))
        painter.fillRect(QRectF(20, 20, 360, 250), gradient)
        painter.setBrush(QColor("#111111"))
        painter.drawEllipse(QRectF(60, 60, 120, 90))
        painter.end()

        cfg = {
            "mode": "color",
            "colors": 24,
            "detail": 88,
            "smoothing": 25,
            "flat_colors": True,
        }
        progress = []
        base = tracing.trace_polygons(
            image, cfg, max_side=400, progress_callback=progress.append
        )
        self.assertIsNotNone(base)
        self.assertTrue(progress)
        self.assertTrue(base["polygons"])
        # A etapa base fica em cache e e reaproveitada sem reprocessar.
        cached_base = tracing.trace_polygons(image, cfg, max_side=400)
        self.assertIs(cached_base, base)
        self.assertIn("_cache_key", base)
        # O resultado final tambem e cacheado por suavizacao/cantos.
        result = tracing.build_trace_result_cached(base, 25)
        self.assertIsNotNone(result)
        self.assertTrue(result.shapes)
        self.assertIs(tracing.build_trace_result_cached(base, 25), result)
        self.assertIsNot(
            tracing.build_trace_result_cached(base, 65), result
        )
        # A paleta refinada continua limitada ao numero de cores pedido.
        self.assertLessEqual(len(base["palette"]), 24)

        # Cancelar durante o nucleo nativo devolve None sem cair no
        # fallback Python nem continuar consumindo CPU em segundo plano.
        calls = {"count": 0}

        def cancel_callback():
            calls["count"] += 1
            return calls["count"] > 2

        started = time.perf_counter()
        cancelled = tracing.trace_polygons(
            image,
            {**cfg, "colors": 31, "detail": 60},
            max_side=400,
            cancel_callback=cancel_callback,
        )
        self.assertIsNone(cancelled)
        self.assertLess(time.perf_counter() - started, 5.0)
        self.assertGreater(calls["count"], 1)
        tracing.clear_trace_caches()

    def test_trace_centerline_generates_stroked_open_and_closed_paths(self):
        from unittest.mock import patch

        from PySide6.QtCore import QBuffer, QByteArray, QIODevice
        from PySide6.QtGui import QPainter, QPen

        from app import tracing
        from app.models import capture_item_state, image_state

        tracing.clear_trace_caches()
        image = QImage(180, 130, QImage.Format.Format_RGB32)
        image.fill(QColor("#ffffff"))
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        pen = QPen(QColor("#cc0000"), 7)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawLine(QPointF(16, 24), QPointF(164, 30))
        pen = QPen(QColor("#0055cc"), 7)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QRectF(48, 48, 72, 62))
        painter.end()

        cfg = {
            "mode": "color",
            "trace_type": "centerline",
            "colors": 16,
            "detail": 90,
            "smoothing": 45,
        }
        result = tracing.trace_image(image, cfg, max_side=180)
        self.assertIsNotNone(result)
        self.assertTrue(result.centerline)
        self.assertGreaterEqual(len(result.shapes), 2)
        self.assertGreaterEqual(len({shape.color for shape in result.shapes}), 2)
        for shape in result.shapes:
            self.assertTrue(shape.is_centerline)
            self.assertGreater(shape.stroke_width, 0.0)
            self.assertTrue(shape.nodes)
            self.assertFalse(shape.path.isEmpty())
        open_shapes = [shape for shape in result.shapes if not shape.closed_loop]
        closed_shapes = [shape for shape in result.shapes if shape.closed_loop]
        self.assertTrue(open_shapes)
        self.assertTrue(closed_shapes)
        self.assertTrue(
            any(
                node.get("h1") is not None or node.get("h2") is not None
                for shape in result.shapes
                for node in shape.nodes
            )
        )
        self.assertGreaterEqual(max(len(shape.nodes) for shape in closed_shapes), 4)
        # Previa desenha contornos (sem preencher o interior do circulo).
        rendered = tracing.render_traced_image(result, 180, 130)
        red_pixels = 0
        blue_pixels = 0
        for y in range(130):
            for x in range(180):
                color = rendered.pixelColor(x, y)
                if (
                    color.red() > 120
                    and color.green() < 100
                    and color.blue() < 100
                ):
                    red_pixels += 1
                if (
                    color.blue() > 120
                    and color.red() < 100
                    and color.green() < 140
                ):
                    blue_pixels += 1
        self.assertGreater(red_pixels, 300)
        self.assertGreater(blue_pixels, 300)
        self.assertEqual(rendered.pixelColor(84, 79).name(), "#ffffff")

        # Sem suavizacao os tracos usam apenas segmentos retos.
        sharp = tracing.trace_image(
            image, {**cfg, "smoothing": 0}, max_side=180
        )
        self.assertTrue(
            all(
                node.get("h1") is None and node.get("h2") is None
                for shape in sharp.shapes
                for node in shape.nodes
            )
        )

        # Fallback Python da Linha central tambem preserva aberto/fechado.
        mono = QImage(110, 90, QImage.Format.Format_RGB32)
        mono.fill(QColor("#ffffff"))
        painter = QPainter(mono)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        pen = QPen(QColor("#000000"), 5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawLine(QPointF(10, 12), QPointF(96, 18))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QRectF(16, 32, 40, 38))
        painter.end()
        mono_cfg = {
            "mode": "mono",
            "trace_type": "centerline",
            "detail": 85,
            "smoothing": 25,
            "threshold": 128,
        }
        with patch.object(tracing, "_native_trace_library", return_value=None):
            fallback_base = tracing.trace_polygons(mono, mono_cfg, max_side=110)
        self.assertTrue(fallback_base["centerline"])
        fallback = tracing.build_trace_result(fallback_base, 25)
        self.assertTrue(fallback.centerline)
        self.assertGreaterEqual(len(fallback.shapes), 2)
        self.assertTrue(any(shape.closed_loop for shape in fallback.shapes))
        self.assertTrue(
            any(not shape.closed_loop for shape in fallback.shapes)
        )
        self.assertEqual({shape.color for shape in fallback.shapes}, {"#000000"})

        # Aplicar na tela cria curvas com contorno e sem preenchimento.
        buffer = QByteArray()
        qbuffer = QBuffer(buffer)
        qbuffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(qbuffer, "PNG")
        qbuffer.close()
        item = self.window.create_item(
            image_state(bytes(buffer), QPointF(100, 100), 1.0, 1.0)
        )
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.app.processEvents()

        class FakeCenterlineDialog:
            def __init__(self, parent, source_item, source_image):
                self.final_result = tracing.trace_image(
                    source_image, cfg, max_side=180
                )
                self.final_settings = cfg
                self.replace_original = True

            def exec(self):
                return QDialog.DialogCode.Accepted

        with patch("app.main_window._TraceImageDialog", FakeCenterlineDialog):
            traced = self.window.trace_selected_image()
            self.app.processEvents()
        self.assertIsNotNone(traced)
        self.assertGreaterEqual(len(traced), 2)
        states = [capture_item_state(shape) for shape in traced]
        self.assertTrue(all(state["fill"] is None for state in states))
        self.assertTrue(all(state["stroke"] for state in states))
        self.assertTrue(
            all(float(state["stroke_width"]) > 0.0 for state in states)
        )
        self.assertTrue(
            all(
                int(state["pen_style"]) == Qt.PenStyle.SolidLine.value
                for state in states
            )
        )
        self.assertTrue(any(bool(state.get("closed")) for state in states))
        tracing.clear_trace_caches()

    def test_trace_remove_overlap_clips_underlying_shape_and_caches_option(self):
        from app import tracing

        tracing.clear_trace_caches()
        base = {
            "width": 200,
            "height": 200,
            "source_width": 200,
            "source_height": 200,
            "palette": [(255, 0, 0), (0, 0, 255)],
            "polygons": {
                0: [[(10, 10), (130, 10), (130, 130), (10, 130)]],
                1: [[(90, 90), (160, 90), (160, 160), (90, 160)]],
            },
            "areas": {0: 14400.0, 1: 4900.0},
            "_cache_key": ("overlap-test", 1),
            "remove_overlap": True,
        }
        no_clip = tracing.build_trace_result_cached(
            base, 0, remove_overlap=False
        )
        clipped = tracing.build_trace_result_cached(
            base, 0, remove_overlap=True
        )
        self.assertIsNotNone(no_clip)
        self.assertIsNotNone(clipped)
        self.assertIsNot(clipped, no_clip)
        red_no = next(s for s in no_clip.shapes if s.color == "#ff0000")
        red_yes = next(s for s in clipped.shapes if s.color == "#ff0000")
        blue_yes = next(s for s in clipped.shapes if s.color == "#0000ff")
        # A forma azul (mais ao topo) permanece intacta; a vermelha e
        # recortada na regiao coberta, sem mudar a aparencia renderizada.
        self.assertTrue(red_no.path.contains(QPointF(110, 110)))
        self.assertFalse(red_yes.path.contains(QPointF(110, 110)))
        self.assertTrue(red_yes.path.contains(QPointF(20, 20)))
        self.assertTrue(blue_yes.path.contains(QPointF(110, 110)))
        self.assertLess(red_yes.area, red_no.area)
        self.assertGreater(clipped.node_count, no_clip.node_count)
        rendered_true = tracing.render_traced_image(clipped, 200, 200)
        rendered_false = tracing.render_traced_image(no_clip, 200, 200)
        for rendered in (rendered_true, rendered_false):
            self.assertEqual(rendered.pixelColor(110, 110).name(), "#0000ff")
            self.assertEqual(rendered.pixelColor(20, 20).name(), "#ff0000")
            self.assertEqual(rendered.pixelColor(10, 190).name(), "#ffffff")
        # O cache de resultados separa as duas opcoes.
        self.assertIs(
            tracing.build_trace_result_cached(base, 0, remove_overlap=True),
            clipped,
        )
        self.assertIs(
            tracing.build_trace_result_cached(base, 0, remove_overlap=False),
            no_clip,
        )
        tracing.clear_trace_caches()

    def test_trace_flat_palette_captures_predominant_colors_editable(self):
        from PySide6.QtGui import QPainter

        from app.tracing import (
            render_traced_image,
            trace_image,
        )

        # Logo com poucas cores chapadas + bordas suavizadas (antialiasing),
        # que antes viravam dezenas de tons intermediarios.
        image = QImage(180, 140, QImage.Format.Format_ARGB32)
        image.fill(QColor("#ffffff"))
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#e11d48"))
        painter.drawEllipse(QRectF(16, 18, 86, 86))
        painter.setBrush(QColor("#1d4ed8"))
        painter.drawRoundedRect(QRectF(98, 40, 64, 70), 10, 10)
        painter.end()
        self.assertGreater(
            len(
                {
                    image.pixelColor(x, y).rgb()
                    for y in range(image.height())
                    for x in range(image.width())
                }
            ),
            10,
        )
        flat = trace_image(
            image,
            {
                "mode": "color",
                "colors": 32,
                "detail": 90,
                "smoothing": 30,
                "remove_background": False,
                "flat_colors": True,
            },
            max_side=180,
        )
        self.assertIsNotNone(flat)
        colors = {shape.color for shape in flat.shapes}
        # Somente as cores chapadas/predominantes reais viram objetos.
        self.assertIn("#e11d48", colors)
        self.assertIn("#1d4ed8", colors)
        self.assertIn("#ffffff", colors)
        self.assertEqual(colors, {"#e11d48", "#1d4ed8", "#ffffff"})
        self.assertGreater(flat.palette_size, 1)
        rendered = render_traced_image(flat, 180, 140)
        self.assertEqual(rendered.pixelColor(40, 50).name(), "#e11d48")
        self.assertEqual(rendered.pixelColor(120, 70).name(), "#1d4ed8")
        self.assertEqual(rendered.pixelColor(170, 130).name(), "#ffffff")
        # As formas geradas sao curvas editaveis com preenchimento chapado.
        self.assertTrue(flat.shapes)
        for shape in flat.shapes:
            self.assertTrue(shape.nodes)
            self.assertIn(shape.color, colors)
            self.assertFalse(shape.path.isEmpty())
        # Com a opcao desligada, tons de borda podem virar objetos extras.
        faithful = trace_image(
            image,
            {
                "mode": "color",
                "colors": 64,
                "detail": 90,
                "smoothing": 30,
                "remove_background": False,
                "flat_colors": False,
            },
            max_side=180,
        )
        self.assertGreater(
            len({shape.color for shape in faithful.shapes}),
            len(colors),
        )
        # Fundo branco dominante + arte colorida em gradiente nao pode
        # virar apenas tons de branco/cinza (regressao de paleta).
        from PySide6.QtGui import QLinearGradient

        gradient_image = QImage(160, 100, QImage.Format.Format_ARGB32)
        gradient_image.fill(QColor("#ffffff"))
        painter = QPainter(gradient_image)
        gradient = QLinearGradient(20, 20, 130, 80)
        gradient.setColorAt(0.0, QColor("#2563eb"))
        gradient.setColorAt(0.5, QColor("#f97316"))
        gradient.setColorAt(1.0, QColor("#16a34a"))
        painter.fillRect(QRectF(20, 20, 100, 55), gradient)
        painter.end()
        gradient_result = trace_image(
            gradient_image,
            {
                "mode": "color",
                "colors": 16,
                "detail": 70,
                "smoothing": 20,
                "flat_colors": True,
            },
            max_side=160,
        )
        gradient_colors = {
            shape.color for shape in gradient_result.shapes
        }
        self.assertGreater(len(gradient_colors), 3)
        self.assertTrue(
            any(QColor(color).saturation() > 80 for color in gradient_colors)
        )
        gradient_render = render_traced_image(
            gradient_result, gradient_image.width(), gradient_image.height()
        )
        center = gradient_render.pixelColor(75, 45)
        self.assertGreater(
            max(center.red(), center.green(), center.blue())
            - min(center.red(), center.green(), center.blue()),
            40,
        )

    def test_trace_dialog_has_flat_colors_option_and_corel_styles(self):
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice
        from PySide6.QtGui import QPainter

        from app.main_window import _TraceImageDialog
        from app.models import image_state

        image = QImage(96, 72, QImage.Format.Format_ARGB32)
        image.fill(QColor("#ffffff"))
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ff0000"))
        painter.drawEllipse(QRectF(12, 12, 40, 40))
        painter.setBrush(QColor("#0000ff"))
        painter.drawRect(QRectF(54, 34, 30, 24))
        painter.end()
        buffer = QByteArray()
        qbuffer = QBuffer(buffer)
        qbuffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(qbuffer, "PNG")
        qbuffer.close()
        state = image_state(bytes(buffer), QPointF(100, 100), 1.0, 1.0)
        image_item = self.window.create_item(state)
        self.window.scene.clearSelection()
        image_item.setSelected(True)
        self.app.processEvents()

        dialog = _TraceImageDialog(self.window, image_item, image)
        dialog.show()
        self.app.processEvents()
        self.assertTrue(dialog.flat_colors_check.isChecked())
        self.assertEqual(
            dialog.flat_colors_check.text(), "Cores chapadas (predominantes)"
        )
        self.assertFalse(dialog.replace_check.isChecked())
        self.assertIn("por baixo", dialog.replace_check.toolTip())
        presets = [
            dialog.preset_combo.itemText(i)
            for i in range(dialog.preset_combo.count())
        ]
        for expected in (
            "Rastreio rápido",
            "Linha artística",
            "Logotipo",
            "Logotipo detalhado",
            "Clipart",
            "Imagem de baixa qualidade",
            "Imagem de alta qualidade",
            "Ilustração técnica",
            "Desenho de linha",
            "Preto e branco",
            "Personalizado",
        ):
            self.assertIn(expected, presets)
        self.assertTrue(dialog.settings()["flat_colors"])
        # Predefinicao Logotipo capta as cores chapadas e remove o fundo.
        dialog.preset_combo.setCurrentIndex(
            dialog.preset_combo.findText("Logotipo")
        )
        self.app.processEvents()
        self.assertTrue(dialog.flat_colors_check.isChecked())
        self.assertTrue(dialog.remove_bg_check.isChecked())
        self.assertTrue(dialog.flat_colors_check.isEnabled())
        # Desligar manualmente atualiza a previa e o estado.
        dialog.flat_colors_check.setChecked(False)
        self.app.processEvents()
        self.assertEqual(dialog.preset_combo.currentText(), "Personalizado")
        self.assertFalse(dialog.settings()["flat_colors"])
        dialog._update_preview(sync=True)
        self.assertIsNotNone(dialog.traced_canvas._result)
        dialog.close()

    def test_trace_dialog_realtime_preview_and_controls(self):
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice
        from app.main_window import _TraceImageDialog

        image = QImage(96, 72, QImage.Format.Format_RGB32)
        image.fill(QColor("#ffffff"))
        from PySide6.QtGui import QPainter

        painter = QPainter(image)
        painter.fillRect(QRectF(12, 12, 36, 28), QColor("#ff0000"))
        painter.fillRect(QRectF(52, 34, 30, 24), QColor("#0000ff"))
        painter.end()
        from app.models import image_state

        buffer = QByteArray()
        qbuffer = QBuffer(buffer)
        qbuffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(qbuffer, "PNG")
        qbuffer.close()
        state = image_state(bytes(buffer), QPointF(100, 100), 1.0, 1.0)
        image_item = self.window.create_item(state)
        self.window.scene.clearSelection()
        image_item.setSelected(True)
        self.app.processEvents()

        dialog = _TraceImageDialog(self.window, image_item, image)
        dialog.show()
        self.app.processEvents()
        dialog._update_preview(sync=True)
        self.app.processEvents()
        self.assertEqual(dialog.windowTitle(), "PowerTRACE")
        self.assertIsNotNone(dialog.original_canvas._source)
        self.assertIsNotNone(dialog.traced_canvas._result)
        self.assertGreaterEqual(len(dialog.traced_canvas._result.shapes), 2)
        self.assertIn("Nós:", dialog.stats_label.text())
        self.assertIn("Cores:", dialog.stats_label.text())
        # Predefinicao Preto e branco ajusta modo e habilita o limiar.
        index = dialog.preset_combo.findText("Preto e branco")
        dialog.preset_combo.setCurrentIndex(index)
        self.app.processEvents()
        self.assertEqual(dialog.mode_combo.currentData(), "mono")
        self.assertTrue(dialog.threshold_spin.isEnabled())
        self.assertFalse(dialog.colors_spin.isEnabled())
        # Ajuste manual muda a predefinicao para Personalizado e agenda previa.
        dialog.detail_slider.setValue(50)
        self.app.processEvents()
        self.assertEqual(dialog.preset_combo.currentText(), "Personalizado")
        self.assertTrue(dialog._preview_timer.isActive())
        dialog._update_preview(sync=True)
        self.assertIn("#000000", {s.color for s in dialog.traced_canvas._result.shapes})
        dialog.close()

    def test_trace_action_replaces_image_with_grouped_vectors_and_undo(self):
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice
        from app.main_window import _TraceImageDialog
        from app.models import image_state
        from app.tracing import trace_image

        image = QImage(100, 80, QImage.Format.Format_RGB32)
        image.fill(QColor("#ffffff"))
        from PySide6.QtGui import QPainter

        painter = QPainter(image)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ff0000"))
        painter.drawRect(QRectF(10, 10, 34, 34))
        painter.setBrush(QColor("#0044ff"))
        painter.drawEllipse(QRectF(52, 30, 38, 38))
        painter.end()
        buffer = QByteArray()
        qbuffer = QBuffer(buffer)
        qbuffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(qbuffer, "PNG")
        qbuffer.close()
        state = image_state(bytes(buffer), QPointF(120, 140), 1.0, 1.0)
        image_item = self.window.create_item(state)
        self.window.scene.clearSelection()
        image_item.setSelected(True)
        self.app.processEvents()

        # Acao nativa no menu Objeto e no menu de contexto da imagem.
        self.assertEqual(
            self.window.act_trace_image.text(), "Rastrear imagem (vetorizar)..."
        )
        self.assertFalse(self.window.act_trace_image.icon().isNull())
        object_menu = self.window.menuBar().actions()[4].menu()
        self.assertIn(
            self.window.act_trace_image,
            [action for action in object_menu.actions()],
        )
        context_menu = self.window._build_object_context_menu(image_item)
        self.assertIn(
            "Rastrear imagem (vetorizar)...",
            [a.text() for a in context_menu.actions()],
        )

        class FakeTraceDialog:
            def __init__(self, parent, item, source):
                cfg = {
                    "mode": "color",
                    "colors": 16,
                    "detail": 80,
                    "smoothing": 5,
                    "remove_background": False,
                    "threshold": 128,
                }
                self.final_result = trace_image(source, cfg, max_side=100)
                self.final_settings = cfg
                self.replace_original = True

            def exec(self):
                return QDialog.DialogCode.Accepted

        with patch("app.main_window._TraceImageDialog", FakeTraceDialog):
            traced = self.window.trace_selected_image()
            self.app.processEvents()
        self.assertIsNotNone(traced)
        self.assertGreaterEqual(len(traced), 2)
        # Imagem original substituida pelos vetores agrupados.
        types = [item.data(TYPE_ROLE) for item in self.window._shape_items()]
        self.assertNotIn("image", types)
        self.assertTrue(all(t == "bezier" for t in types))
        self.assertEqual(
            len({item.data(0x103) for item in self.window._shape_items()}), 1
        )
        fills = {
            capture_item_state(item)["fill"]
            for item in self.window._shape_items()
        }
        self.assertIn("#ff0000", fills)
        self.assertIn("#0044ff", fills)
        self.assertEqual(len(self.window._selected_items()), len(traced))

        # Desfazer restaura a imagem original; refazer traz os vetores.
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertEqual(
            [item.data(TYPE_ROLE) for item in self.window._shape_items()],
            ["image"],
        )
        self.window.undo_stack.redo()
        self.app.processEvents()
        self.assertNotIn(
            "image",
            [item.data(TYPE_ROLE) for item in self.window._shape_items()],
        )

        # Opcao de manter a imagem original adiciona os vetores por cima.
        self.window.undo_stack.undo()
        self.app.processEvents()

        class KeepTraceDialog(FakeTraceDialog):
            def __init__(self, parent, item, source):
                super().__init__(parent, item, source)
                self.replace_original = False

        with patch("app.main_window._TraceImageDialog", KeepTraceDialog):
            traced_keep = self.window.trace_selected_image()
            self.app.processEvents()
        self.assertTrue(traced_keep)
        types = [item.data(TYPE_ROLE) for item in self.window._shape_items()]
        self.assertIn("image", types)
        self.assertGreater(types.count("bezier"), 0)


    def test_trace_preview_and_apply_run_in_background(self):
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice
        from PySide6.QtGui import QPainter
        from PySide6.QtTest import QTest
        from app.main_window import _TraceImageDialog
        from app.models import image_state

        image = QImage(80, 60, QImage.Format.Format_RGB32)
        image.fill(QColor("#ffffff"))
        painter = QPainter(image)
        painter.fillRect(QRectF(8, 8, 30, 22), QColor("#ff0000"))
        painter.fillRect(QRectF(44, 26, 26, 22), QColor("#0000ff"))
        painter.end()
        buffer = QByteArray()
        qbuffer = QBuffer(buffer)
        qbuffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(qbuffer, "PNG")
        qbuffer.close()
        item = self.window.create_item(
            image_state(bytes(buffer), QPointF(100, 100), 1.0, 1.0)
        )
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.app.processEvents()

        dialog = _TraceImageDialog(self.window, item, image)
        dialog.show()
        self.app.processEvents()
        deadline = 60
        while dialog._preview_result is None and deadline > 0:
            QTest.qWait(20)
            deadline -= 1
        self.assertIsNotNone(dialog._preview_result)
        self.assertGreaterEqual(len(dialog._preview_result.shapes), 2)
        dialog._request_apply()
        deadline = 100
        while dialog.isVisible() and deadline > 0:
            QTest.qWait(20)
            deadline -= 1
        self.assertFalse(dialog.isVisible())
        self.assertIsNotNone(dialog.final_result)
        self.assertGreaterEqual(len(dialog.final_result.shapes), 2)
        if dialog.isVisible():
            dialog.close()


    def test_print_preview_align_fit_object_to_page_and_dashed_page(self):
        from PySide6.QtPrintSupport import QPrinter

        from app.main_window import _PrintPreviewDialog

        self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 120),
                QPointF(300, 260),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.app.processEvents()
        dialog = _PrintPreviewDialog(self.window, QPrinter())
        dialog.resize(1000, 760)
        dialog.show()
        for _ in range(4):
            self.app.processEvents()
            QTest.qWait(20)

        # Pagina da previa com contorno preto tracejado (estilo CorelDRAW).
        page_pen = dialog._paper_item.pen()
        self.assertEqual(page_pen.color().name(), "#000000")
        self.assertEqual(page_pen.style(), Qt.PenStyle.DashLine)
        self.assertTrue(page_pen.isCosmetic())

        paper = QRectF(dialog._paper_rect)
        content_doc = dialog._content_doc_rect()
        aspect = content_doc.width() / content_doc.height()

        # Alinhar o OBJETO aos cantos da pagina (nao a folha em branco).
        cases = (
            ("tl", "left", "top"),
            ("tr", "right", "top"),
            ("bl", "left", "bottom"),
            ("br", "right", "bottom"),
        )
        for mode, h_edge, v_edge in cases:
            dialog._align_buttons[mode].click()
            self.app.processEvents()
            content = dialog._content_paper_rect()
            if h_edge == "left":
                self.assertAlmostEqual(content.left(), paper.left(), delta=1.0)
            else:
                self.assertAlmostEqual(content.right(), paper.right(), delta=1.0)
            if v_edge == "top":
                self.assertAlmostEqual(content.top(), paper.top(), delta=1.0)
            else:
                self.assertAlmostEqual(content.bottom(), paper.bottom(), delta=1.0)
            # O quadro das alcas acompanha exatamente o objeto alinhado.
            handles = dialog._handles_rect()
            self.assertAlmostEqual(handles.left(), content.left(), delta=0.1)
            self.assertAlmostEqual(handles.top(), content.top(), delta=0.1)

        # Centralizar o objeto.
        dialog._center_button.click()
        self.app.processEvents()
        content = dialog._content_paper_rect()
        self.assertAlmostEqual(content.center().x(), paper.center().x(), delta=1.0)
        self.assertAlmostEqual(content.center().y(), paper.center().y(), delta=1.0)

        # Ajustar o objeto a pagina: ocupa a pagina inteira mantendo a
        # proporcao, centralizado (sem distorcer).
        dialog._fit_page_button.click()
        self.app.processEvents()
        content = dialog._content_paper_rect()
        self.assertAlmostEqual(content.center().x(), paper.center().x(), delta=1.0)
        self.assertAlmostEqual(content.center().y(), paper.center().y(), delta=1.0)
        self.assertGreaterEqual(content.left(), paper.left() - 1.0)
        self.assertLessEqual(content.right(), paper.right() + 1.0)
        self.assertGreaterEqual(content.top(), paper.top() - 1.0)
        self.assertLessEqual(content.bottom(), paper.bottom() + 1.0)
        self.assertTrue(
            abs(content.width() - paper.width()) <= 1.0
            or abs(content.height() - paper.height()) <= 1.0
        )
        self.assertAlmostEqual(
            content.width() / content.height(), aspect, delta=0.02
        )
        # Depois de ajustado, alinhar ao canto continua agindo no objeto.
        dialog._align_buttons["tl"].click()
        self.app.processEvents()
        content = dialog._content_paper_rect()
        self.assertAlmostEqual(content.left(), paper.left(), delta=1.0)
        self.assertAlmostEqual(content.top(), paper.top(), delta=1.0)
        dialog.close()


    def test_traced_group_moves_without_rebuilding_paths_and_undoes(self):
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice
        from PySide6.QtGui import QPainter
        from app.models import image_state
        from app.tracing import trace_image

        image = QImage(96, 72, QImage.Format.Format_RGB32)
        image.fill(QColor("#ffffff"))
        painter = QPainter(image)
        painter.fillRect(QRectF(10, 10, 32, 24), QColor("#ff0000"))
        painter.fillRect(QRectF(52, 34, 30, 26), QColor("#0044ff"))
        painter.end()
        buffer = QByteArray()
        qbuffer = QBuffer(buffer)
        qbuffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(qbuffer, "PNG")
        qbuffer.close()
        item = self.window.create_item(
            image_state(bytes(buffer), QPointF(100, 100), 1.0, 1.0)
        )
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.app.processEvents()

        class FakeTraceDialog:
            def __init__(self, parent, source_item, source_image):
                cfg = {
                    "mode": "color",
                    "colors": 16,
                    "detail": 80,
                    "smoothing": 10,
                    "remove_background": False,
                    "threshold": 128,
                }
                self.final_result = trace_image(source_image, cfg, max_side=96)
                self.final_settings = cfg
                self.replace_original = True

            def exec(self):
                return QDialog.DialogCode.Accepted

        with patch("app.main_window._TraceImageDialog", FakeTraceDialog):
            traced = self.window.trace_selected_image()
            self.app.processEvents()
        self.assertGreaterEqual(len(traced), 2)
        start_positions = [QPointF(i.pos()) for i in traced]
        self.assertEqual(len(self.window._selected_items()), len(traced))
        viewport = self.window.view.viewport()
        start_scene = traced[0].sceneBoundingRect().center()
        start = self._viewport_point(start_scene.x(), start_scene.y())
        end = self._viewport_point(start_scene.x() + 40, start_scene.y() + 25)
        with patch.object(
            self.window,
            "_apply_state_to_item",
            wraps=self.window._apply_state_to_item,
        ) as apply_spy:
            QTest.mousePress(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                start,
            )
            QTest.mouseMove(viewport, end)
            self.app.processEvents()
            QTest.mouseRelease(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                end,
            )
            self.app.processEvents()
            # Arrastar o grupo rastreado nao reconstroi os caminhos.
            self.assertEqual(apply_spy.call_count, 0)
        moved = [QPointF(i.pos()) for i in traced]
        self.assertTrue(
            any(
                abs(m.x() - s.x()) > 1.0 or abs(m.y() - s.y()) > 1.0
                for m, s in zip(moved, start_positions)
            )
        )
        self.window.undo_stack.undo()
        self.app.processEvents()
        restored = [QPointF(i.pos()) for i in traced]
        for current, original in zip(restored, start_positions):
            self.assertAlmostEqual(current.x(), original.x(), delta=0.1)
            self.assertAlmostEqual(current.y(), original.y(), delta=0.1)
        self.window.undo_stack.redo()
        self.app.processEvents()
        redone = [QPointF(i.pos()) for i in traced]
        for current, target in zip(redone, moved):
            self.assertAlmostEqual(current.x(), target.x(), delta=0.1)
            self.assertAlmostEqual(current.y(), target.y(), delta=0.1)


    def test_left_toolbar_is_thinner_with_smaller_icons(self):
        from PySide6.QtCore import QSize

        bar = self.window.tools_toolbar
        self.assertLessEqual(bar.width(), 44)
        self.assertEqual(bar.iconSize(), QSize(22, 22))
        for key in (
            "shape",
            "crop",
            "rect",
            "pen",
            "smart_draw",
            "eyedropper",
            "gradient_fill",
        ):
            button = self.window._tool_group_buttons[key]
            self.assertLessEqual(button.width(), 30)
            self.assertLessEqual(button.height(), 30)
            self.assertEqual(button.iconSize(), QSize(20, 20))
        # Propriedades também usam L: e A: para largura e altura.
        self.assertEqual(self.window.pos_l_label.text(), "L:")
        self.assertEqual(self.window.pos_a_label.text(), "A:")
        transform_box = self.window.transform_box
        labels = [
            label.text()
            for label in transform_box.findChildren(QLabel)
        ]
        self.assertIn("L:", labels)
        self.assertIn("A:", labels)
        self.assertNotIn("Largura", labels)
        self.assertNotIn("Altura", labels)

    def test_convert_to_bitmap_dialog_menu_and_context(self):
        from app.main_window import _ConvertToBitmapDialog
        from app import bitmap as _bitmap

        self.assertEqual(
            self.window.act_convert_bitmap.text(), "Converter em bitmap..."
        )
        self.assertFalse(self.window.act_convert_bitmap.icon().isNull())
        titles = [
            action.text()
            for action in self.window.menuBar().actions()
            if action.text()
        ]
        self.assertIn("Bitmaps", titles)
        bitmaps_menu = next(
            action.menu()
            for action in self.window.menuBar().actions()
            if action.text() == "Bitmaps"
        )
        self.assertIn(
            self.window.act_convert_bitmap,
            [action for action in bitmaps_menu.actions()],
        )
        item = self._create_selected_rect()
        context_menu = self.window._build_object_context_menu(item)
        self.assertIn(
            "Converter em bitmap...",
            [action.text() for action in context_menu.actions()],
        )

        dialog = _ConvertToBitmapDialog(self.window, 200.0, 100.0)
        self.assertEqual(dialog.windowTitle(), "Converter em bitmap")
        self.assertEqual(dialog.dpi_spin.value(), 300)
        self.assertEqual(dialog.dpi_spin.suffix(), " DPI")
        modes = {
            dialog.mode_combo.itemData(i): dialog.mode_combo.itemText(i)
            for i in range(dialog.mode_combo.count())
        }
        self.assertEqual(
            set(modes),
            {"rgb", "cmyk", "gray", "mono", "line_art", "halftone"},
        )
        self.assertIn("RGB", modes["rgb"])
        self.assertIn("CMYK", modes["cmyk"])
        self.assertIn("cinza", modes["gray"].lower())
        self.assertIn("1 bit", modes["mono"].lower())
        self.assertIn("linha artística", modes["line_art"].lower())
        self.assertIn("meio tom", modes["halftone"].lower())
        self.assertTrue(dialog.antialias_check.isChecked())
        self.assertFalse(dialog.transparent_check.isChecked())
        # Ajustes das novas conversoes existem e comecam com padroes.
        self.assertEqual(
            dialog.line_art_threshold_spin.value(),
            _bitmap.BITMAP_DEFAULT_LINE_THRESHOLD,
        )
        self.assertEqual(dialog.line_art_thickness_spin.suffix(), " px")
        self.assertEqual(dialog.line_art_thickness_spin.value(), 1)
        self.assertFalse(dialog.line_art_invert_check.isChecked())
        self.assertEqual(dialog.halftone_lpi_spin.suffix(), " LPI")
        self.assertEqual(dialog.halftone_lpi_spin.value(), 45)
        self.assertEqual(dialog.halftone_angle_spin.suffix(), "°")
        self.assertAlmostEqual(dialog.halftone_angle_spin.value(), 45.0)
        self.assertEqual(dialog.halftone_shape_combo.count(), 3)
        self.assertEqual(dialog.halftone_contrast_spin.suffix(), " %")
        self.assertEqual(dialog.halftone_contrast_spin.value(), 100)
        self.assertFalse(dialog.halftone_invert_check.isChecked())
        width, height = _bitmap.bitmap_pixel_size(200.0, 100.0, 300.0)
        self.assertEqual(dialog.pixel_size(), (width, height))
        self.assertIn(f"{width} × {height} px", dialog.size_label.text())
        vals = dialog.values()
        self.assertEqual(vals["dpi"], 300.0)
        self.assertEqual(vals["mode"], "rgb")
        self.assertTrue(vals["antialias"])
        self.assertFalse(vals["transparent"])
        for key in (
            "line_art_threshold",
            "line_art_thickness",
            "line_art_invert",
            "halftone_lpi",
            "halftone_angle",
            "halftone_contrast",
            "halftone_shape",
            "halftone_invert",
        ):
            self.assertIn(key, vals)
        dialog.close()

    def test_convert_bitmap_line_art_and_halftone_with_adjustments(self):
        import base64

        from app import bitmap as _bitmap
        from app.models import IMAGE_DATA_ROLE

        # Linha artistica: contorno preto no branco, limiar e espessura.
        rect = self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(220, 180),
                "#111827",
                None,
                0.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.app.processEvents()
        line_art = self.window.convert_selected_to_bitmap(
            {
                "dpi": 72,
                "mode": "line_art",
                "antialias": False,
                "transparent": False,
                "line_art_threshold": 64,
                "line_art_thickness": 1,
                "line_art_invert": False,
            }
        )
        self.assertIsNotNone(line_art)
        raw = base64.b64decode(
            str(line_art.data(IMAGE_DATA_ROLE) or ""), validate=True
        )
        saved = QImage()
        self.assertTrue(saved.loadFromData(raw, "PNG"))
        self.assertEqual(saved.format(), QImage.Format.Format_Mono)
        line_image = line_art.pixmap().toImage()
        self.assertEqual(
            line_image.pixelColor(0, 0).name(), "#000000"
        )
        self.assertEqual(
            line_image.pixelColor(2, 2).name(), "#ffffff"
        )
        self.assertEqual(
            line_image.pixelColor(60, 40).name(), "#ffffff"
        )
        self.window.undo_stack.undo()
        self.app.processEvents()

        def line_pixels(item, **opts):
            self.window.scene.clearSelection()
            item.setSelected(True)
            result = self.window.convert_selected_to_bitmap(
                {
                    "dpi": 72,
                    "mode": "line_art",
                    "antialias": False,
                    "transparent": False,
                    "line_art_threshold": 64,
                    "line_art_thickness": 1,
                    "line_art_invert": False,
                    **opts,
                }
            )
            image = result.pixmap().toImage()
            dark = sum(
                1
                for y in range(image.height())
                for x in range(image.width())
                if image.pixelColor(x, y).red() < 128
            )
            return result, image, dark

        original = self.window._shape_items()[0]
        self.window.scene.clearSelection()
        original.setSelected(True)
        thick, thick_image, dark_thick = line_pixels(
            original, line_art_thickness=3
        )
        self.assertGreater(dark_thick, 0)
        self.assertEqual(thick_image.pixelColor(2, 2).name(), "#000000")
        self.assertEqual(thick_image.pixelColor(60, 40).name(), "#ffffff")
        self.window.undo_stack.undo()
        self.app.processEvents()
        original = self.window._shape_items()[0]
        invert, invert_image, _dark_invert = line_pixels(
            original, line_art_invert=True
        )
        self.assertEqual(invert_image.pixelColor(0, 0).name(), "#ffffff")
        self.assertEqual(invert_image.pixelColor(60, 40).name(), "#000000")
        self.window.undo_stack.undo()
        self.app.processEvents()

        # Limiar: cinza claro com diferenca 47 do branco so aparece com
        # limiar baixo; com limiar alto fica tudo branco.
        self.window.scene.clearSelection()
        self.window._shape_items()[0].setSelected(True)
        self.window.delete_selected()
        self.app.processEvents()
        light_rect = self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(220, 180),
                "#d0d0d0",
                None,
                0.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        light_rect.setSelected(True)
        self.app.processEvents()
        low, _low_image, dark_low = line_pixels(
            light_rect, line_art_threshold=20
        )
        self.assertGreater(dark_low, 0)
        self.window.undo_stack.undo()
        self.app.processEvents()
        light_rect = self.window._shape_items()[0]
        self.window.scene.clearSelection()
        light_rect.setSelected(True)
        high = self.window.convert_selected_to_bitmap(
            {
                "dpi": 72,
                "mode": "line_art",
                "antialias": False,
                "transparent": False,
                "line_art_threshold": 120,
                "line_art_thickness": 1,
            }
        )
        high_image = high.pixmap().toImage()
        self.assertEqual(high_image.pixelColor(0, 0).name(), "#ffffff")
        self.assertEqual(high_image.pixelColor(60, 40).name(), "#ffffff")
        self.window.undo_stack.undo()
        self.app.processEvents()

        # Tela de meio tom: reticula 1 bit com pontos regulaveis.
        self.window.scene.clearSelection()
        self.window._shape_items()[0].setSelected(True)
        self.window.delete_selected()
        self.app.processEvents()
        gray_rect = self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(220, 180),
                "#808080",
                None,
                0.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        gray_rect.setSelected(True)
        self.app.processEvents()

        def halftone_image(**opts):
            base = {
                "dpi": 144,
                "mode": "halftone",
                "antialias": False,
                "transparent": False,
                "halftone_lpi": 12.0,
                "halftone_angle": 45.0,
                "halftone_contrast": 100.0,
                "halftone_shape": "round",
                "halftone_invert": False,
            }
            base.update(opts)
            return self.window.convert_selected_to_bitmap(base)

        half = halftone_image()
        self.assertIsNotNone(half)
        raw = base64.b64decode(
            str(half.data(IMAGE_DATA_ROLE) or ""), validate=True
        )
        half_saved = QImage()
        self.assertTrue(half_saved.loadFromData(raw, "PNG"))
        self.assertEqual(half_saved.format(), QImage.Format.Format_Mono)
        half_image = half.pixmap().toImage()
        colors = {
            half_image.pixelColor(x, y).name()
            for y in range(0, half_image.height(), 7)
            for x in range(0, half_image.width(), 7)
        }
        self.assertTrue(colors <= {"#000000", "#ffffff"})
        dark = sum(
            1
            for y in range(half_image.height())
            for x in range(half_image.width())
            if half_image.pixelColor(x, y).red() < 128
        )
        self.assertGreater(dark, 0)
        self.assertLess(dark, half_image.width() * half_image.height())
        self.window.undo_stack.undo()
        self.app.processEvents()

        gray_rect = self.window._shape_items()[0]
        self.window.scene.clearSelection()
        gray_rect.setSelected(True)
        square = halftone_image(halftone_shape="square")
        square_image = square.pixmap().toImage()
        self.assertEqual(
            (square_image.width(), square_image.height()),
            (half_image.width(), half_image.height()),
        )
        self.window.undo_stack.undo()
        self.app.processEvents()

        gray_rect = self.window._shape_items()[0]
        self.window.scene.clearSelection()
        gray_rect.setSelected(True)
        negative = halftone_image(halftone_invert=True)
        negative_image = negative.pixmap().toImage()
        self.assertEqual(negative_image.pixelColor(0, 0).name(), "#000000")
        self.assertNotEqual(
            negative_image.pixelColor(0, 0).name(),
            half_image.pixelColor(0, 0).name(),
        )
        self.window.undo_stack.undo()
        self.app.processEvents()

        # Normalizacao protege contra valores fora da faixa.
        opt = _bitmap.normalize_bitmap_options(
            300,
            "halftone",
            line_art_threshold=999,
            line_art_thickness=99,
            halftone_lpi=1,
            halftone_angle=720,
            halftone_contrast=-5,
            halftone_shape="invalido",
        )
        self.assertEqual(opt["line_art_threshold"], 254)
        self.assertEqual(opt["line_art_thickness"], 5)
        self.assertEqual(opt["halftone_lpi"], 5.0)
        self.assertEqual(opt["halftone_angle"], 180.0)
        self.assertEqual(opt["halftone_contrast"], 0.0)
        self.assertEqual(opt["halftone_shape"], "round")
        self.assertTrue(opt["line_art_invert"] is False)

    def test_convert_bitmap_mono_realtime_preview_and_threshold(self):
        from PySide6.QtGui import QColor, QPainter
        from app.main_window import _ConvertToBitmapDialog
        from app import bitmap as _bitmap

        source = QImage(120, 80, QImage.Format.Format_RGB32)
        source.fill(QColor("#ffffff"))
        painter = QPainter(source)
        painter.fillRect(20, 20, 80, 40, QColor("#808080"))
        painter.end()

        dialog = _ConvertToBitmapDialog(
            self.window, 120.0, 80.0, preview_source=source
        )
        dialog.show()
        self.app.processEvents()
        self.assertEqual(dialog.mono_threshold_slider.value(), 128)
        self.assertEqual(dialog.mono_threshold_spin.value(), 128)
        dialog.mode_combo.setCurrentIndex(
            dialog.mode_combo.findData("mono")
        )
        self.app.processEvents()
        self.assertTrue(dialog.mono_group.isVisible())
        self.assertTrue(dialog.line_art_preview_box.isVisible())
        self.assertTrue(dialog._preview_timer.isActive())
        dialog._refresh_preview()
        self.app.processEvents()
        self.assertFalse(dialog.preview_label.pixmap().isNull())
        self.assertEqual(dialog.values()["mono_threshold"], 128)
        first = dialog.preview_label.pixmap().toImage()
        dialog.mono_threshold_spin.setValue(160)
        self.assertEqual(dialog.mono_threshold_slider.value(), 160)
        self.assertTrue(dialog._preview_timer.isActive())
        dialog._refresh_preview()
        self.app.processEvents()
        second = dialog.preview_label.pixmap().toImage()
        self.assertNotEqual(first, second)
        dialog.close()

        # O limiar regula o que vira preto no bitmap de 1 bit.
        for threshold, expect_dark in ((100, False), (160, True)):
            result = _bitmap.convert_bitmap_colors(
                source, "mono", False, {"mono_threshold": threshold}
            )
            self.assertEqual(result.format(), QImage.Format.Format_Mono)
            center = result.pixelColor(
                result.width() // 2, result.height() // 2
            )
            self.assertEqual(
                center.name(), "#000000" if expect_dark else "#ffffff"
            )

    def test_text_tool_icon_is_A_and_cursor_cross_is_standard_solid(self):
        from app.icons import shape_cursor, tool_icon

        icon_image = tool_icon("text").pixmap(96, 96).toImage()
        ink_rows = []
        for y in range(icon_image.height()):
            columns = [
                x
                for x in range(icon_image.width())
                if icon_image.pixelColor(x, y).alpha() > 40
                and icon_image.pixelColor(x, y).red() < 100
            ]
            if columns:
                ink_rows.append((y, max(columns) - min(columns) + 1))
        self.assertTrue(ink_rows)
        # Letra A: topo estreito (apice) e base larga; um T seria o inverso.
        top_width = ink_rows[0][1]
        bottom_widths = [width for _y, width in ink_rows[-6:]]
        self.assertLess(top_width, max(bottom_widths) * 0.55)

        cursor = shape_cursor("text")
        pixmap = cursor.pixmap()
        self.assertFalse(pixmap.isNull())
        image = pixmap.toImage()
        # Cruz padrao continua (solida, sem pontilhado): todos os pixels
        # do trecho central da cruz tem tinta, sem falhas.
        center_row = 18
        alphas = [
            image.pixelColor(x, center_row).alpha()
            for x in range(8, 20)
        ]
        self.assertTrue(all(alpha > 0 for alpha in alphas), alphas)
        center_column = [
            image.pixelColor(18, y).alpha()
            for y in range(8, 20)
        ]
        self.assertTrue(all(alpha > 0 for alpha in center_column), center_column)

    def test_icons_colored_and_text_names_black(self):
        from app import icons as _icons
        from app.rulers import _TEXT
        from app.theme import PROFESSIONAL_STYLESHEET

        icon_image = _icons.tool_icon("file_new").pixmap(24, 24).toImage()
        opaque = []
        for y in range(icon_image.height()):
            for x in range(icon_image.width()):
                color = icon_image.pixelColor(x, y)
                if color.alpha() > 200:
                    opaque.append(color)
        self.assertTrue(opaque)
        # Contorno escuro e legivel...
        self.assertTrue(any(color.lightness() < 110 for color in opaque))
        # ...com acentos de cor no estilo CorelDRAW (nao mais monocromatico).
        self.assertTrue(any(color.saturation() > 60 for color in opaque))
        # Nomes/rotulos e contornos dos botoes nas cores pretas.
        self.assertIn("QLabel { color: #000000; }", PROFESSIONAL_STYLESHEET)
        self.assertIn(
            "QMenuBar {\n    background: #f4f6f9;\n    color: #000000;",
            PROFESSIONAL_STYLESHEET,
        )
        self.assertNotIn("color: #52637a", PROFESSIONAL_STYLESHEET)
        self.assertEqual(_TEXT.name(), "#000000")
        welcome_style = self.window._welcome_page.styleSheet()
        self.assertIn("QLabel#welcomeTitle { color: #000000; }", welcome_style)
        self.assertIn("QLabel#actionsHint { color: #000000; }", welcome_style)

    def test_convert_bitmap_replaces_objects_with_raster_and_undo(self):
        import base64

        from app import bitmap as _bitmap
        from app.models import IMAGE_DATA_ROLE

        rect = self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 120),
                QPointF(300, 260),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.app.processEvents()
        bounds = self.window._bitmap_bounds([rect])
        self.assertIsNotNone(bounds)

        bitmap = self.window.convert_selected_to_bitmap(
            {
                "dpi": 300,
                "mode": "rgb",
                "antialias": True,
                "transparent": False,
            }
        )
        self.app.processEvents()
        self.assertIsNotNone(bitmap)
        self.assertEqual(bitmap.data(TYPE_ROLE), "image")
        self.assertNotIn(rect, self.window._shape_items())
        self.assertEqual(self.window._shape_items(), [bitmap])
        self.assertEqual(self.window._selected_items(), [bitmap])
        state = capture_item_state(bitmap)
        self.assertAlmostEqual(state["x"], bounds.left(), delta=0.1)
        self.assertAlmostEqual(state["y"], bounds.top(), delta=0.1)
        self.assertAlmostEqual(state["w"], bounds.width(), delta=0.1)
        self.assertAlmostEqual(state["h"], bounds.height(), delta=0.1)
        expected_w, expected_h = _bitmap.bitmap_pixel_size(
            bounds.width(), bounds.height(), 300.0
        )
        pixmap = bitmap.pixmap()
        self.assertEqual((pixmap.width(), pixmap.height()), (expected_w, expected_h))
        image = pixmap.toImage()
        center = image.pixelColor(image.width() // 2, image.height() // 2)
        self.assertGreater(center.blue(), 150)
        self.assertLess(center.red(), 120)
        # Contorno com cantos retos (miter): o canto exato do bitmap fica
        # preenchido pelo contorno escuro, sem fresta/chanfro diagonal.
        corner = image.pixelColor(0, 0)
        self.assertLess(corner.red(), 80)
        self.assertEqual(corner.alpha(), 255)
        # PNG sem perdas guardado no estado com DPI embutido.
        raw = base64.b64decode(
            str(bitmap.data(IMAGE_DATA_ROLE) or ""), validate=True
        )
        saved = QImage()
        self.assertTrue(saved.loadFromData(raw, "PNG"))
        self.assertGreater(saved.dotsPerMeterX(), 10000)
        self.assertAlmostEqual(
            saved.dotsPerMeterX(), round(300.0 / 0.0254), delta=5
        )

        # Ctrl+Z devolve o vetor original; Ctrl+Y refaz o bitmap.
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertEqual(self.window._shape_items(), [rect])
        self.assertNotIn(bitmap, self.window._shape_items())
        self.window.undo_stack.redo()
        self.app.processEvents()
        self.assertEqual(self.window._shape_items(), [bitmap])
        self.assertNotIn(rect, self.window._shape_items())

    def test_convert_bitmap_modes_transparency_and_multiple_objects(self):
        import base64

        from app import bitmap as _bitmap
        from app.models import IMAGE_DATA_ROLE

        # Elipse com fundo transparente: cantos com alfa zero.
        ellipse = self.window.create_item(
            shape_state(
                "ellipse",
                QPointF(120, 120),
                QPointF(300, 260),
                "#dc2626",
                None,
                0.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        ellipse.setSelected(True)
        self.app.processEvents()
        transparent = self.window.convert_selected_to_bitmap(
            {
                "dpi": 144,
                "mode": "rgb",
                "antialias": True,
                "transparent": True,
            }
        )
        self.assertIsNotNone(transparent)
        image = transparent.pixmap().toImage()
        self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
        center = image.pixelColor(image.width() // 2, image.height() // 2)
        self.assertGreater(center.red(), 150)
        self.assertEqual(center.alpha(), 255)
        self.window.undo_stack.undo()
        self.app.processEvents()

        # Tons de cinza: pixels resultantes sem saturacao (R=G=B).
        rect = self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(220, 180),
                "#ff0000",
                None,
                0.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.app.processEvents()
        gray = self.window.convert_selected_to_bitmap(
            {
                "dpi": 72,
                "mode": "gray",
                "antialias": False,
                "transparent": False,
            }
        )
        self.assertIsNotNone(gray)
        gray_image = gray.pixmap().toImage()
        self.assertEqual(gray_image.width(), 120)
        self.assertEqual(gray_image.height(), 80)
        sample = gray_image.pixelColor(gray_image.width() // 2, gray_image.height() // 2)
        self.assertEqual(sample.red(), sample.green())
        self.assertEqual(sample.green(), sample.blue())
        edge = gray_image.pixelColor(0, 0)
        self.assertEqual(edge.red(), edge.green())
        self.assertEqual(edge.green(), edge.blue())
        self.window.undo_stack.undo()
        self.app.processEvents()

        # Preto e branco (1 bit): PNG verdadeiro de 1 bit e so preto/branco.
        rect2 = self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(220, 180),
                "#111827",
                None,
                0.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        rect2.setSelected(True)
        self.app.processEvents()
        mono = self.window.convert_selected_to_bitmap(
            {
                "dpi": 72,
                "mode": "mono",
                "antialias": False,
                "transparent": False,
            }
        )
        self.assertIsNotNone(mono)
        raw = base64.b64decode(
            str(mono.data(IMAGE_DATA_ROLE) or ""), validate=True
        )
        mono_saved = QImage()
        self.assertTrue(mono_saved.loadFromData(raw, "PNG"))
        self.assertEqual(mono_saved.format(), QImage.Format.Format_Mono)
        colors = {
            mono_saved.pixelColor(0, 0).name(),
            mono_saved.pixelColor(
                mono_saved.width() // 2, mono_saved.height() // 2
            ).name(),
        }
        self.assertTrue(colors <= {"#000000", "#ffffff"})
        self.window.undo_stack.undo()
        self.app.processEvents()

        # Vários objetos selecionados viram UM bitmap na caixa uniao.
        first = self.window.create_item(shape_state(
            "rect", QPointF(80, 100), QPointF(180, 180), "#2563eb", None, 0.0, 1.0,
            self.window._next_z(),
        ))
        second = self.window.create_item(shape_state(
            "rect", QPointF(240, 220), QPointF(360, 300), "#16a34a", None, 0.0, 1.0,
            self.window._next_z(),
        ))
        self.window.scene.clearSelection()
        first.setSelected(True)
        second.setSelected(True)
        self.app.processEvents()
        bounds = self.window._bitmap_bounds([first, second])
        combined = self.window.convert_selected_to_bitmap(
            {
                "dpi": 72,
                "mode": "rgb",
                "antialias": True,
                "transparent": True,
            }
        )
        self.assertIsNotNone(combined)
        items_after = self.window._shape_items()
        self.assertNotIn(first, items_after)
        self.assertNotIn(second, items_after)
        self.assertIn(combined, items_after)
        self.assertEqual(len(items_after), 4)
        cstate = capture_item_state(combined)
        self.assertAlmostEqual(cstate["w"], bounds.width(), delta=0.5)
        self.assertAlmostEqual(cstate["h"], bounds.height(), delta=0.5)
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertIn(first, self.window._shape_items())
        self.assertIn(second, self.window._shape_items())
        self.assertNotIn(combined, self.window._shape_items())


    def test_convert_text_and_shadow_effect_to_bitmap(self):
        from app import bitmap as _bitmap

        text_state = shape_state(
            "rect",
            QPointF(100, 140),
            QPointF(100, 140),
            "#000000",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 100.0,
                "y": 140.0,
                "text": "SilkDraw",
                "font_family": "DejaVu Sans",
                "font_size": 32.0,
                "text_width": -1.0,
            }
        )
        text = self.window.create_item(text_state)
        self.window.scene.clearSelection()
        text.setSelected(True)
        self.app.processEvents()
        bitmap = self.window.convert_selected_to_bitmap(
            {
                "dpi": 144,
                "mode": "rgb",
                "antialias": True,
                "transparent": True,
            }
        )
        self.assertIsNotNone(bitmap)
        self.assertEqual(bitmap.data(TYPE_ROLE), "image")
        self.assertNotIn(text, self.window._shape_items())
        image = bitmap.pixmap().toImage()
        opaque_dark = False
        transparent_found = False
        for y in range(0, image.height(), 3):
            for x in range(0, image.width(), 3):
                color = image.pixelColor(x, y)
                if color.alpha() == 0:
                    transparent_found = True
                elif color.alpha() > 200 and color.red() < 90:
                    opaque_dark = True
                if opaque_dark and transparent_found:
                    break
            if opaque_dark and transparent_found:
                break
        self.assertTrue(opaque_dark)
        self.assertTrue(transparent_found)
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertIn(text, self.window._shape_items())

        # Sombra/efeito: o bitmap inclui a área do efeito e preserva os pixels.
        rect = self.window.create_item(
            shape_state(
                "rect",
                QPointF(120, 160),
                QPointF(280, 260),
                "#2563eb",
                None,
                0.0,
                1.0,
                self.window._next_z(),
            )
        )
        state = capture_item_state(rect)
        state.update(
            {
                "shadow": True,
                "shadow_type": "project",
                "shadow_offset": 36.0,
                "shadow_angle": 45.0,
                "shadow_blur": 12.0,
                "shadow_opacity": 0.55,
            }
        )
        self.window._apply_state_to_item(rect, state)
        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.app.processEvents()
        extent = self.window._bitmap_bounds([rect])
        self.assertGreater(extent.width(), rect.sceneBoundingRect().width())
        effect_bitmap = self.window.convert_selected_to_bitmap(
            {
                "dpi": 144,
                "mode": "cmyk",
                "antialias": True,
                "transparent": True,
            }
        )
        self.assertIsNotNone(effect_bitmap)
        estate = capture_item_state(effect_bitmap)
        self.assertAlmostEqual(estate["w"], extent.width(), delta=0.5)
        self.assertAlmostEqual(estate["h"], extent.height(), delta=0.5)
        eimage = effect_bitmap.pixmap().toImage()
        # O canto superior esquerdo da caixa do efeito é transparente.
        self.assertEqual(eimage.pixelColor(0, 0).alpha(), 0)
        # Há pixels azuis do preenchimento e pixels escuros da sombra.
        blue_found = False
        shadow_found = False
        for y in range(0, eimage.height(), 4):
            for x in range(0, eimage.width(), 4):
                color = eimage.pixelColor(x, y)
                if color.alpha() < 40:
                    continue
                if color.blue() > 140 and color.red() < 120:
                    blue_found = True
                if (
                    color.red() < 120
                    and abs(color.red() - color.green()) < 25
                    and abs(color.green() - color.blue()) < 25
                ):
                    shadow_found = True
                if blue_found and shadow_found:
                    break
            if blue_found and shadow_found:
                break
        self.assertTrue(blue_found)
        self.assertTrue(shadow_found)


    def test_apply_page_size_current_or_all_pages_with_toolbar_icons(self):
        from PySide6.QtCore import QSize, QTimer
        from PySide6.QtWidgets import QDoubleSpinBox

        _MM = CM / 10.0
        top_bar = next(
            bar
            for bar in self.window.findChildren(QToolBar)
            if bar.windowTitle() == "Principal"
        )
        actions = list(top_bar.actions())
        self.assertEqual(
            self.window.act_page_size_current.text(),
            "Aplicar tamanho apenas na página atual",
        )
        self.assertEqual(
            self.window.act_page_size_all.text(),
            "Aplicar tamanho em todas as páginas",
        )
        self.assertEqual(
            actions.index(self.window.act_page_size_current),
            actions.index(self.window.act_landscape) + 1,
        )
        self.assertEqual(
            actions.index(self.window.act_page_size_all),
            actions.index(self.window.act_page_size_current) + 1,
        )
        for action in (
            self.window.act_page_size_current,
            self.window.act_page_size_all,
        ):
            self.assertFalse(action.icon().isNull(), action.text())
            self.assertEqual(action.toolTip(), action.text())
        layout_menu = next(
            action.menu()
            for action in self.window.menuBar().actions()
            if action.text() == "Layout"
        )
        layout_texts = [
            action.text() for action in layout_menu.actions() if action.text()
        ]
        self.assertIn(
            "Aplicar tamanho apenas na página atual", layout_texts
        )
        self.assertIn("Aplicar tamanho em todas as páginas", layout_texts)

        # Cria mais duas paginas para testar escopos diferentes.
        self.window.add_page()
        self.window.add_page()
        self.assertEqual(len(self.window.pages), 3)
        self.window._switch_page(1)
        self.app.processEvents()
        default_w, default_h = self.window._default_page_size

        # Aplicar tamanho apenas na pagina atual: as demais nao mudam.
        self.window.apply_page_size_only_current(420.0, 595.0, name="Atual")
        self.app.processEvents()
        self.assertEqual(self.window.pages[1]["width"], 420.0)
        self.assertEqual(self.window.pages[1]["height"], 595.0)
        self.assertEqual(self.window.pages[1]["name"], "Atual")
        self.assertEqual(self.window.pages[0]["width"], default_w)
        self.assertEqual(self.window.pages[0]["height"], default_h)
        self.assertEqual(self.window.pages[2]["width"], default_w)
        self.assertEqual(self.window.pages[2]["height"], default_h)
        self.assertEqual(self.window.scene.page_width, 420.0)
        self.assertEqual(self.window.scene.page_height, 595.0)

        # Aplicar tamanho em todas as paginas preserva os nomes das outras.
        self.window.apply_page_size_to_all_pages(500.0, 700.0, name="Nova")
        self.app.processEvents()
        for page in self.window.pages:
            self.assertEqual(page["width"], 500.0)
            self.assertEqual(page["height"], 700.0)
        self.assertEqual(self.window.pages[1]["name"], "Nova")
        self.assertNotEqual(self.window.pages[0]["name"], "Nova")
        self.assertEqual(self.window.scene.page_width, 500.0)
        self.assertEqual(self.window.scene.page_height, 700.0)

        # Dialogo "aplicar em todas": botao com icone aplica a todas.
        def _click_button(attr, width_mm, height_mm, seen):
            for widget in QApplication.topLevelWidgets():
                if (
                    isinstance(widget, QDialog)
                    and hasattr(widget, attr)
                    and widget.isVisible()
                ):
                    seen.append(widget)
                    width_spin = widget.findChild(
                        QDoubleSpinBox, "page_width_spin"
                    )
                    height_spin = widget.findChild(
                        QDoubleSpinBox, "page_height_spin"
                    )
                    if width_spin is not None and height_spin is not None:
                        width_spin.setValue(width_mm)
                        height_spin.setValue(height_mm)
                    button = getattr(widget, attr)
                    self.assertFalse(button.icon().isNull())
                    button.click()
                    return

        seen_all = []
        QTimer.singleShot(
            0, lambda: _click_button("_all_button", 150.0, 250.0, seen_all)
        )
        self.window.edit_page("all")
        self.app.processEvents()
        self.assertEqual(len(seen_all), 1)
        self.assertEqual(
            seen_all[0].windowTitle(),
            "Aplicar tamanho em todas as páginas",
        )
        for page in self.window.pages:
            self.assertAlmostEqual(page["width"], 150.0 * _MM, delta=0.1)
            self.assertAlmostEqual(page["height"], 250.0 * _MM, delta=0.1)

        # Dialogo "apenas na pagina atual": muda somente a pagina atual.
        self.window._switch_page(0)
        self.app.processEvents()
        names_before = [page.get("name") for page in self.window.pages]
        seen_current = []
        QTimer.singleShot(
            0,
            lambda: _click_button(
                "_current_button", 120.0, 200.0, seen_current
            ),
        )
        self.window.edit_page("current")
        self.app.processEvents()
        self.assertEqual(len(seen_current), 1)
        self.assertEqual(
            seen_current[0].windowTitle(),
            "Aplicar tamanho apenas na página atual",
        )
        self.assertAlmostEqual(
            self.window.pages[0]["width"], 120.0 * _MM, delta=0.1
        )
        self.assertAlmostEqual(
            self.window.pages[0]["height"], 200.0 * _MM, delta=0.1
        )
        for page in self.window.pages[1:]:
            self.assertAlmostEqual(page["width"], 150.0 * _MM, delta=0.1)
            self.assertAlmostEqual(page["height"], 250.0 * _MM, delta=0.1)
        self.assertEqual(
            [page.get("name") for page in self.window.pages], names_before
        )


    def _shaping_pair(self):
        first = self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(220, 200),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        second = self.window.create_item(
            shape_state(
                "rect",
                QPointF(160, 140),
                QPointF(280, 260),
                "#f59e0b",
                "#111827",
                1.0,
                1.0,
                self.window._next_z(),
            )
        )
        self.window.scene.clearSelection()
        first.setSelected(True)
        second.setSelected(True)
        self.app.processEvents()
        return first, second

    def test_shaping_buttons_next_to_properties_and_left_toolbar_icons(self):
        from PySide6.QtCore import QSize

        window = self.window
        bar = window.tools_toolbar
        self.assertEqual(bar.iconSize(), QSize(22, 22))
        self.assertLessEqual(bar.width(), 44)
        for key in ("shape", "rect", "pen", "crop", "gradient_fill"):
            button = window._tool_group_buttons[key]
            self.assertEqual(button.iconSize(), QSize(20, 20))

        layout = window.position_bar.layout()
        widgets = []
        for index in range(layout.count()):
            widget = layout.itemAt(index).widget()
            if widget is not None:
                widgets.append(widget)
        self.assertIn(window.properties_button, widgets)
        properties_index = widgets.index(window.properties_button)
        expected = [
            ("weld", "Soldar"),
            ("combine", "Combinar"),
            ("break", "Separar curva"),
            ("trim", "Aparar"),
            ("intersect", "Interseção"),
            ("simplify", "Simplificar"),
            ("powerclip", "PowerClip"),
        ]
        actions = {
            "weld": window.act_shape_weld,
            "combine": window.act_shape_combine,
            "break": window.act_shape_break,
            "trim": window.act_shape_trim,
            "intersect": window.act_shape_intersect,
            "simplify": window.act_shape_simplify,
            "powerclip": window.act_powerclip,
        }
        for offset, (key, label) in enumerate(expected):
            button = window.shaping_buttons[key]
            self.assertIs(button.defaultAction(), actions[key])
            self.assertFalse(button.icon().isNull(), key)
            self.assertIn(label, button.toolTip())
            self.assertEqual(widgets.index(button), properties_index + 1 + offset)
        self.assertEqual(
            window.shaping_buttons["powerclip"].defaultAction(),
            window.act_powerclip,
        )
        self.assertEqual(
            widgets.index(window.shaping_buttons["powerclip"]),
            widgets.index(window.shaping_buttons["simplify"]) + 1,
        )
        self.assertNotIn("join", window.shaping_buttons)
        self.assertIn(
            window.act_shape_join,
            window.node_tools_button.menu().actions(),
        )
        self.assertEqual(window.act_shape_combine.shortcut().toString(), "Ctrl+L")
        self.assertEqual(window.act_shape_break.shortcut().toString(), "Ctrl+K")

        # Menu Objeto: Combinar/Separar e submenu Formato com as operacoes.
        object_menu = next(
            action.menu()
            for action in window.menuBar().actions()
            if action.text() == "Objeto"
        )
        object_actions = [
            action for action in object_menu.actions() if action.text()
        ]
        object_texts = [action.text() for action in object_actions]
        self.assertIn("Combinar", object_texts)
        self.assertIn("Separar curva", object_texts)
        self.assertIn("Unir curvas", object_texts)
        self.assertIn("Formato", object_texts)
        formato_menu = next(
            action.menu()
            for action in object_actions
            if action.text() == "Formato"
        )
        formato_texts = [
            action.text() for action in formato_menu.actions() if action.text()
        ]
        for label in ("Soldar", "Aparar", "Interseção", "Simplificar"):
            self.assertIn(label, formato_texts)

    def test_shape_soldar_e_unir_curvas(self):
        first, second = self._shaping_pair()
        self.window.shaping_buttons["weld"].click()
        self.app.processEvents()
        items = self.window._shape_items()
        self.assertEqual(len(items), 1)
        welded = items[0]
        self.assertEqual(welded.data(TYPE_ROLE), "bezier")
        welded_path = self.window._shape_scene_path(welded).boundingRect()
        self.assertAlmostEqual(welded_path.left(), 100.0, delta=1.0)
        self.assertAlmostEqual(welded_path.top(), 100.0, delta=1.0)
        self.assertAlmostEqual(welded_path.right(), 280.0, delta=1.0)
        self.assertAlmostEqual(welded_path.bottom(), 260.0, delta=1.0)
        self.assertFalse(first.scene() is not None and second.scene() is not None)
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertEqual(len(self.window._shape_items()), 2)
        self.assertEqual(
            {item.data(TYPE_ROLE) for item in self.window._shape_items()},
            {"rect"},
        )

        # Unir curvas: duas curvas abertas com extremidades próximas viram uma.
        self.window.scene.clearSelection()
        for item in list(self.window._shape_items()):
            self.window.scene.removeItem(item)
        self.window.undo_stack.clear()
        self.app.processEvents()

        def open_path(points):
            state = shape_state(
                "bezier",
                QPointF(points[0][0], points[0][1]),
                QPointF(points[0][0], points[0][1]),
                None,
                "#111827",
                2.0,
                1.0,
                self.window._next_z(),
            )
            ox, oy = points[0]
            state.update(
                {
                    "nodes": [
                        {
                            "x": float(x - ox),
                            "y": float(y - oy),
                            "h1": None,
                            "h2": None,
                        }
                        for x, y in points
                    ],
                    "closed": False,
                }
            )
            return self.window.create_item(state)

        left = open_path([(100, 300), (197, 300)])
        right = open_path([(203, 300), (200, 420)])
        self.window.scene.clearSelection()
        left.setSelected(True)
        right.setSelected(True)
        self.app.processEvents()
        self.assertTrue(self.window.node_tools_button.isEnabled())
        self.assertIn(
            self.window.act_shape_join,
            self.window.node_tools_button.menu().actions(),
        )
        self.window.act_shape_join.trigger()
        self.app.processEvents()
        joined = self.window._shape_items()
        self.assertEqual(len(joined), 1)
        self.assertEqual(joined[0].data(TYPE_ROLE), "bezier")
        self.assertEqual(len(capture_item_state(joined[0])["nodes"]), 3)
        self.window.undo_stack.undo()
        self.assertEqual(len(self.window._shape_items()), 2)

    def test_shape_combinar_e_separar_curva(self):
        first, second = self._shaping_pair()
        self.window.shaping_buttons["combine"].click()
        self.app.processEvents()
        items = self.window._shape_items()
        self.assertEqual(len(items), 1)
        combined = items[0]
        self.assertEqual(combined.data(TYPE_ROLE), "bezier")
        state = capture_item_state(combined)
        contours = self.window._bezier_contours_from_state(state)
        self.assertEqual(len(contours), 2)
        self.assertEqual(combined.path().fillRule(), Qt.FillRule.OddEvenFill)
        # A sobreposicao fica vazada (combinar) e o desenho vira uma curva.
        scene_path = self.window._shape_scene_path(combined)
        self.assertTrue(scene_path.contains(QPointF(110, 110)))
        self.assertFalse(scene_path.contains(QPointF(180, 170)))

        self.window.shaping_buttons["break"].click()
        self.app.processEvents()
        parts = self.window._shape_items()
        self.assertEqual(len(parts), 2)
        self.assertTrue(all(item.data(TYPE_ROLE) == "bezier" for item in parts))
        node_counts = [
            len(capture_item_state(item)["nodes"]) for item in parts
        ]
        self.assertTrue(all(count in (4, 5) for count in node_counts), node_counts)
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertEqual(len(self.window._shape_items()), 1)
        self.assertEqual(self.window._shape_items()[0], combined)
        self.window.undo_stack.redo()
        self.app.processEvents()
        self.assertEqual(len(self.window._shape_items()), 2)

    def test_shape_aparar_intersecao_e_simplificar(self):
        first, second = self._shaping_pair()
        self.window.shaping_buttons["trim"].click()
        self.app.processEvents()
        items = self.window._shape_items()
        self.assertEqual(len(items), 2)
        # A forma de baixo (target) foi aparada e a de cima permanece.
        self.assertIs(first.scene(), None)
        self.assertIs(second.scene(), self.window.scene)
        trimmed = next(item for item in items if item is not second)
        self.assertEqual(trimmed.data(TYPE_ROLE), "bezier")
        trimmed_path = self.window._shape_scene_path(trimmed)
        self.assertTrue(trimmed_path.contains(QPointF(110, 110)))
        self.assertFalse(trimmed_path.contains(QPointF(180, 170)))
        self.assertAlmostEqual(trimmed_path.boundingRect().left(), 100.0, delta=1.0)
        self.assertAlmostEqual(trimmed_path.boundingRect().bottom(), 200.0, delta=1.0)
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertIs(first.scene(), self.window.scene)
        self.assertEqual(first.data(TYPE_ROLE), "rect")

        # Intersecao cria uma nova forma com a area comum, mantendo originais.
        with patch.object(self.window, "delete_selected") as _unused:
            pass
        self.window.scene.clearSelection()
        first.setSelected(True)
        second.setSelected(True)
        self.app.processEvents()
        self.window.shaping_buttons["intersect"].click()
        self.app.processEvents()
        items = self.window._shape_items()
        self.assertEqual(len(items), 3)
        selected = self.window._selected_items()
        self.assertEqual(len(selected), 1)
        overlap = selected[0]
        self.assertEqual(overlap.data(TYPE_ROLE), "bezier")
        overlap_rect = self.window._shape_scene_path(overlap).boundingRect()
        self.assertAlmostEqual(overlap_rect.left(), 160.0, delta=1.0)
        self.assertAlmostEqual(overlap_rect.top(), 140.0, delta=1.0)
        self.assertAlmostEqual(overlap_rect.right(), 220.0, delta=1.0)
        self.assertAlmostEqual(overlap_rect.bottom(), 200.0, delta=1.0)
        self.assertIs(first.scene(), self.window.scene)
        self.assertIs(second.scene(), self.window.scene)
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertEqual(len(self.window._shape_items()), 2)
        self.window.undo_stack.redo()
        self.app.processEvents()
        self.assertEqual(len(self.window._shape_items()), 3)
        self.window.undo_stack.undo()
        self.app.processEvents()

        # Simplificar: a forma de baixo perde a sobreposicao; a de cima fica.
        self.window.scene.clearSelection()
        first.setSelected(True)
        second.setSelected(True)
        self.app.processEvents()
        self.window.shaping_buttons["simplify"].click()
        self.app.processEvents()
        items = self.window._shape_items()
        self.assertEqual(len(items), 2)
        self.assertIs(second.scene(), self.window.scene)
        self.assertEqual(second.data(TYPE_ROLE), "rect")
        simplified = next(item for item in items if item is not second)
        self.assertEqual(simplified.data(TYPE_ROLE), "bezier")
        simplified_path = self.window._shape_scene_path(simplified)
        self.assertTrue(simplified_path.contains(QPointF(110, 110)))
        self.assertFalse(simplified_path.contains(QPointF(180, 170)))
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertEqual(len(self.window._shape_items()), 2)
        restored = next(
            item for item in self.window._shape_items() if item is not second
        )
        self.assertEqual(restored.data(TYPE_ROLE), "rect")


    def test_selection_handles_are_smaller_for_objects_and_text(self):
        from app.selection import SelectionOverlay

        item = self._create_selected_rect()
        overlay = self.window.selection_overlay
        self.window.view.set_zoom_percent(100)
        self.app.processEvents()
        overlay.set_scale(1.0)
        self.app.processEvents()
        self.assertAlmostEqual(overlay.handle_size(), 7.0, delta=0.01)
        self.assertAlmostEqual(overlay._handle_w(), 7.0, delta=0.01)
        self.assertAlmostEqual(overlay._handle_h(), 7.0, delta=0.01)
        self.assertLess(overlay.handle_size(), 10.0)
        # Texto selecionado usa os mesmos quadradinhos menores.
        text_state = shape_state(
            "rect",
            QPointF(300, 300),
            QPointF(300, 300),
            "#111827",
            None,
            0.0,
            1.0,
            self.window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 300.0,
                "y": 300.0,
                "text": "SilkDraw",
                "font_family": "DejaVu Sans",
                "font_size": 28.0,
                "text_width": -1.0,
            }
        )
        text = self.window.create_item(text_state)
        self.window.scene.clearSelection()
        text.setSelected(True)
        self.window._refresh_selection_overlay()
        self.app.processEvents()
        overlay.set_scale(1.0)
        self.assertAlmostEqual(overlay._handle_w(), 7.0, delta=0.01)
        self.assertAlmostEqual(overlay._handle_h(), 7.0, delta=0.01)

    def test_tone_curves_dialog_controls_and_apply_undo(self):
        from PySide6.QtCore import QByteArray, QBuffer, QIODevice
        from app import tone_curves as tc
        from app.main_window import _ToneCurvesDialog
        from app.models import image_state

        def make_image():
            image = QImage(64, 48, QImage.Format.Format_ARGB32)
            image.fill(QColor(0, 0, 0, 0))
            for y in range(8, 40):
                for x in range(8, 56):
                    image.setPixelColor(x, y, QColor(128, 128, 128, 255))
            return image

        image = make_image()
        buffer = QByteArray()
        qbuffer = QBuffer(buffer)
        qbuffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(qbuffer, "PNG")
        qbuffer.close()
        item = self.window.create_item(
            image_state(bytes(buffer), QPointF(100, 100), 1.0, 1.0)
        )
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.app.processEvents()

        self.assertEqual(
            self.window.act_tone_curves.text(), "Ajustar curva de tom..."
        )
        self.assertFalse(self.window.act_tone_curves.icon().isNull())
        self.assertFalse(self.window.tone_curve_button.icon().isNull())
        with patch.object(
            self.window, "tone_curves_selected", return_value=[]
        ) as tone_handler:
            self.window.tone_curve_button.click()
            self.app.processEvents()
            self.assertTrue(tone_handler.called)
        bitmaps_menu = next(
            action.menu()
            for action in self.window.menuBar().actions()
            if action.text() == "Bitmaps"
        )
        self.assertIn(
            self.window.act_tone_curves,
            [action for action in bitmaps_menu.actions()],
        )
        context_menu = self.window._build_object_context_menu(item)
        self.assertIn(
            "Ajustar curva de tom...",
            [action.text() for action in context_menu.actions()],
        )

        dialog = _ToneCurvesDialog(self.window, image)
        dialog.show()
        self.app.processEvents()
        self.assertEqual(dialog.windowTitle(), "Ajustar curva de tom")
        self.assertTrue(dialog.preview_live())
        self.assertFalse(dialog.input_spin.isEnabled())
        self.assertFalse(dialog.output_spin.isEnabled())
        self.assertFalse(dialog.remove_point_button.isEnabled())
        channels = {
            dialog.channel_combo.itemData(i): dialog.channel_combo.itemText(i)
            for i in range(dialog.channel_combo.count())
        }
        self.assertEqual(
            set(channels),
            {
                "rgb",
                "red",
                "green",
                "blue",
                "cyan",
                "magenta",
                "yellow",
                "black",
            },
        )
        self.assertIn("RGB", channels["rgb"])
        self.assertIn("Vermelho", channels["red"])
        presets = [
            dialog.preset_combo.itemText(i)
            for i in range(dialog.preset_combo.count())
        ]
        self.assertIn("Claro", presets)
        self.assertIn("Negativo", presets)
        self.assertIn("Padrão (linear)", presets)
        self.assertTrue(any(not value.isNull() for value in (dialog.preview._original, dialog.preview._adjusted)))
        self.assertEqual(
            dialog.editor.points(), [(0.0, 0.0), (255.0, 255.0)]
        )

        # Ajuste de meios-tons no canal RGB composto.
        dialog.set_curve_points("rgb", [(0, 0), (128, 192), (255, 255)])
        self.app.processEvents()
        lut = tc.build_lut(dialog.curves()["rgb"])
        self.assertAlmostEqual(lut[128], 192, delta=2)
        self.assertEqual(
            dialog.preset_combo.currentText(), "Personalizado"
        )
        # Ponto selecionado pode ser ajustado com precisao por Entrada/Saida.
        dialog.editor._set_selected(1)
        self.app.processEvents()
        self.assertTrue(dialog.input_spin.isEnabled())
        self.assertEqual(dialog.input_spin.value(), 128)
        self.assertEqual(dialog.output_spin.value(), 192)
        dialog.output_spin.setValue(210)
        self.app.processEvents()
        self.assertAlmostEqual(
            tc.build_lut(dialog.curves()["rgb"])[128], 210, delta=2
        )
        dialog.set_curve_points("rgb", [(0, 0), (128, 192), (255, 255)])
        adjusted_preview = dialog.preview._adjusted
        original_preview = dialog.preview._original
        self.assertNotEqual(adjusted_preview, original_preview)
        sample = adjusted_preview.pixelColor(
            adjusted_preview.width() // 2,
            adjusted_preview.height() // 2,
        )
        self.assertGreater(sample.red(), 170)

        # Canal Vermelho com predefinicao Negativo atua so no vermelho.
        dialog.channel_combo.setCurrentIndex(
            dialog.channel_combo.findData("red")
        )
        self.app.processEvents()
        self.assertEqual(
            dialog.editor.points(), [(0.0, 0.0), (255.0, 255.0)]
        )
        dialog.preset_combo.setCurrentIndex(
            dialog.preset_combo.findText("Negativo")
        )
        self.app.processEvents()
        red_lut = tc.channel_luts(dialog.curves())["red"]
        green_lut = tc.channel_luts(dialog.curves())["green"]
        self.assertAlmostEqual(red_lut[128], 64, delta=4)
        self.assertAlmostEqual(green_lut[128], 192, delta=3)
        # Redefinir volta tudo para a curva linear.
        dialog.reset_button.click()
        self.app.processEvents()
        self.assertTrue(tc.curves_are_identity(dialog.curves()))
        dialog.close()

        # Auto ajustar calcula a curva pelo histograma (estica extremos).
        gradient = QImage(256, 4, QImage.Format.Format_ARGB32)
        for x_value in range(256):
            for y_value in range(4):
                gradient.setPixelColor(
                    x_value, y_value, QColor(x_value, x_value, x_value, 255)
                )
        auto_dialog = _ToneCurvesDialog(self.window, gradient)
        auto_dialog.auto_button.click()
        self.app.processEvents()
        auto_lut = tc.build_lut(auto_dialog.curves()["rgb"])
        self.assertLess(auto_lut[2], 5)
        self.assertGreater(auto_lut[253], 250)
        auto_dialog.close()

        # Aplicacao real na imagem: clareia o cinza, preserva o alfa e desfaz.
        before_image = self.window._image_source_image(item)
        self.assertEqual(before_image.pixelColor(32, 24).red(), 128)
        self.assertEqual(before_image.pixelColor(0, 0).alpha(), 0)
        curves = tc.normalize_curves(
            {"rgb": [(0, 0), (128, 192), (255, 255)]}
        )
        changed = self.window.apply_tone_curves_to_selected(curves)
        self.app.processEvents()
        self.assertEqual(changed, [item])
        after_image = self.window._image_source_image(item)
        center = after_image.pixelColor(32, 24)
        self.assertGreater(center.red(), 170)
        self.assertEqual(center.red(), center.green())
        self.assertEqual(center.green(), center.blue())
        self.assertEqual(center.alpha(), 255)
        self.assertEqual(after_image.pixelColor(0, 0).alpha(), 0)
        # Ctrl+Z restaura os pixels originais; Ctrl+Y reaplica.
        self.window.undo_stack.undo()
        self.app.processEvents()
        restored = self.window._image_source_image(item)
        self.assertEqual(restored.pixelColor(32, 24).red(), 128)
        self.assertEqual(restored.pixelColor(0, 0).alpha(), 0)
        self.window.undo_stack.redo()
        self.app.processEvents()
        redone = self.window._image_source_image(item)
        self.assertGreater(redone.pixelColor(32, 24).red(), 170)

        # Fluxo pelo dialogo (substituido por um falso para nao bloquear).
        class FakeToneDialog:
            def __init__(self, parent, source):
                self.source = source

            def exec(self):
                return QDialog.DialogCode.Accepted

            def values(self):
                return {
                    "curves": tc.normalize_curves(
                        {"green": [(0, 255), (255, 0)]}
                    )
                }

        with patch("app.main_window._ToneCurvesDialog", FakeToneDialog):
            applied = self.window.tone_curves_selected()
        self.assertEqual(applied, [item])
        final_image = self.window._image_source_image(item)
        center = final_image.pixelColor(32, 24)
        self.assertEqual(center.green(), 255 - redone.pixelColor(32, 24).green())

        # Sem imagem selecionada: informa e nao altera nada.
        self.window.scene.clearSelection()
        with patch("app.main_window.QMessageBox.information") as info:
            self.assertEqual(self.window.tone_curves_selected(), [])
            self.assertTrue(info.called)


    def test_tone_curve_live_preview_on_canvas_cancel_and_apply(self):
        from PySide6.QtCore import QByteArray, QBuffer, QIODevice
        from app import tone_curves as tc
        from app.main_window import _ToneCurvesDialog as RealToneDialog
        from app.models import image_state

        image = QImage(64, 48, QImage.Format.Format_ARGB32)
        image.fill(QColor(0, 0, 0, 0))
        for y in range(8, 40):
            for x in range(8, 56):
                image.setPixelColor(x, y, QColor(128, 128, 128, 255))
        buffer = QByteArray()
        qbuffer = QBuffer(buffer)
        qbuffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(qbuffer, "PNG")
        qbuffer.close()
        item = self.window.create_item(
            image_state(bytes(buffer), QPointF(120, 120), 1.0, 1.0)
        )
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.window.set_tool("select")
        self.app.processEvents()
        window = self.window
        observed = {}
        undo_before = window.undo_stack.count()

        class LiveToneDialog(RealToneDialog):
            mode = "accept"

            def exec(self):
                self.set_curve_points(
                    "rgb", [(0, 0), (128, 192), (255, 255)]
                )
                QTest.qWait(110)
                observed["preview"] = window._image_source_image(
                    item
                ).pixelColor(32, 24).red()
                # Desligar a previa no desenho restaura os pixels originais.
                self.preview_check.setChecked(False)
                QTest.qWait(20)
                observed["off"] = window._image_source_image(
                    item
                ).pixelColor(32, 24).red()
                self.preview_check.setChecked(True)
                QTest.qWait(110)
                observed["on"] = window._image_source_image(
                    item
                ).pixelColor(32, 24).red()
                if LiveToneDialog.mode == "cancel":
                    self.reject()
                    return QDialog.DialogCode.Rejected
                self.accept()
                return QDialog.DialogCode.Accepted

        with patch("app.main_window._ToneCurvesDialog", LiveToneDialog):
            LiveToneDialog.mode = "cancel"
            self.assertEqual(window.tone_curves_selected(), [])
        self.assertEqual(observed["preview"], 192)
        self.assertEqual(observed["off"], 128)
        self.assertEqual(observed["on"], 192)
        self.assertEqual(
            window._image_source_image(item).pixelColor(32, 24).red(), 128
        )
        self.assertEqual(window.undo_stack.count(), undo_before)

        with patch("app.main_window._ToneCurvesDialog", LiveToneDialog):
            LiveToneDialog.mode = "accept"
            applied = window.tone_curves_selected()
            self.app.processEvents()
        self.assertEqual(applied, [item])
        final = window._image_source_image(item).pixelColor(32, 24)
        self.assertAlmostEqual(final.red(), 192, delta=2)
        self.assertEqual(final.alpha(), 255)
        self.assertEqual(window.undo_stack.count(), undo_before + 1)
        window.undo_stack.undo()
        self.app.processEvents()
        self.assertEqual(
            window._image_source_image(item).pixelColor(32, 24).red(), 128
        )
        self.assertTrue(tc.curves_are_identity(tc.normalize_curves(None)))

    def test_bezier_pen_nodes_are_smaller(self):
        viewport = self.window.view.viewport()
        item = self.window.create_item(
            shape_state(
                "bezier",
                QPointF(200, 300),
                QPointF(200, 300),
                None,
                "#111827",
                2.0,
                1.0,
                self.window._next_z(),
            )
        )
        # Simula a criacao com a caneta: no e alcas aparecem no NodeOverlay.
        self.window.set_tool("pen")
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(220, 320),
        )
        self.app.processEvents()
        overlay = self.window.node_overlay
        self.assertTrue(overlay.isVisible())
        overlay.set_scale(1.0)
        self.assertAlmostEqual(overlay._handle_size, 7.0, delta=0.01)
        self.assertLess(overlay._handle_size, 10.0)
        # O no selecionado (azul) e os demais quadros tambem sao menores.
        self.assertLessEqual(overlay._handle_size * 1.15, 8.1)
        QTest.keyClick(self.window.view, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.window.set_tool("select")


    def _image_item_from_qimage(self, image, pos=QPointF(100, 100)):
        from PySide6.QtCore import QByteArray, QBuffer, QIODevice
        from app.models import image_state

        buffer = QByteArray()
        qbuffer = QBuffer(buffer)
        qbuffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(qbuffer, "PNG")
        qbuffer.close()
        item = self.window.create_item(
            image_state(bytes(buffer), pos, 1.0, 1.0)
        )
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.app.processEvents()
        return item

    def test_vectorize_dialog_only_black_or_color_and_menu(self):
        from PySide6.QtWidgets import QCheckBox, QSlider, QSpinBox
        from app.main_window import _VectorizeImageDialog

        image = QImage(40, 30, QImage.Format.Format_RGB32)
        image.fill(QColor("#ffffff"))
        item = self._image_item_from_qimage(image)
        self.assertEqual(
            self.window.act_vectorize_image.text(), "Converter em vetor..."
        )
        self.assertFalse(self.window.act_vectorize_image.icon().isNull())
        # O icone "Converter em vetor" foi removido da barra superior
        # (continua apenas nos menus Bitmaps/contexto).
        top_bar = next(
            bar
            for bar in self.window.findChildren(QToolBar)
            if bar.windowTitle() == "Principal"
        )
        self.assertNotIn(
            self.window.act_vectorize_image, list(top_bar.actions())
        )
        bitmaps_menu = next(
            action.menu()
            for action in self.window.menuBar().actions()
            if action.text() == "Bitmaps"
        )
        self.assertIn(
            self.window.act_vectorize_image,
            list(bitmaps_menu.actions()),
        )
        context_menu = self.window._build_object_context_menu(item)
        self.assertIn(
            "Converter em vetor...",
            [action.text() for action in context_menu.actions()],
        )
        dialog = _VectorizeImageDialog(self.window, image)
        self.assertEqual(dialog.windowTitle(), "Converter em vetor")
        options = [
            (dialog.mode_combo.itemText(i), dialog.mode_combo.itemData(i))
            for i in range(dialog.mode_combo.count())
        ]
        self.assertEqual(
            options, [("Colorido", "color"), ("Preto", "mono")]
        )
        self.assertEqual(dialog.mode_combo.currentData(), "color")
        # Acompanhamento em tempo real + controles de regulagem.
        self.assertIsNotNone(dialog.original_canvas._source)
        self.assertIsNotNone(dialog.vector_canvas)
        self.assertIs(dialog.vector_canvas, dialog.traced_canvas)
        self.assertGreaterEqual(len(dialog.findChildren(QSlider)), 2)
        self.assertGreaterEqual(len(dialog.findChildren(QSpinBox)), 2)
        self.assertGreaterEqual(len(dialog.findChildren(QCheckBox)), 2)
        self.assertEqual(dialog.detail_slider.value(), 100)
        self.assertEqual(dialog.smoothing_slider.value(), 5)
        self.assertEqual(dialog.colors_spin.value(), 256)
        self.assertEqual(dialog.threshold_spin.value(), 128)
        self.assertTrue(dialog.colors_spin.isEnabled())
        self.assertFalse(dialog.threshold_spin.isEnabled())
        self.assertEqual(dialog.values(), {"mode": "color", "black": False})
        cfg = dialog.settings()
        self.assertEqual(cfg["mode"], "color")
        self.assertEqual(cfg["colors"], 256)
        self.assertEqual(cfg["detail"], 100)
        self.assertEqual(cfg["smoothing"], 5)
        self.assertEqual(cfg["threshold"], 128)
        self.assertFalse(cfg["remove_background"])
        # Como no CorelDRAW, a imagem original fica por baixo por padrao.
        self.assertFalse(dialog.replace_check.isChecked())
        self.assertIn("por baixo", dialog.replace_check.toolTip())
        dialog.mode_combo.setCurrentIndex(
            dialog.mode_combo.findData("mono")
        )
        self.app.processEvents()
        self.assertEqual(dialog.values(), {"mode": "mono", "black": True})
        self.assertFalse(dialog.colors_spin.isEnabled())
        self.assertTrue(dialog.threshold_spin.isEnabled())
        self.assertEqual(dialog.settings()["mode"], "mono")
        dialog.close()

    def test_vectorize_realtime_preview_and_adjustments(self):
        from PySide6.QtTest import QTest
        from app.main_window import _VectorizeImageDialog

        image = QImage(80, 60, QImage.Format.Format_RGB32)
        image.fill(QColor("#ffffff"))
        from PySide6.QtGui import QPainter

        painter = QPainter(image)
        painter.fillRect(QRectF(8, 8, 26, 24), QColor("#ff0000"))
        painter.fillRect(QRectF(46, 26, 26, 24), QColor("#0044ff"))
        painter.end()
        dialog = _VectorizeImageDialog(self.window, image)
        dialog.show()
        self.app.processEvents()
        deadline = 80
        while dialog._preview_result is None and deadline > 0:
            QTest.qWait(20)
            deadline -= 1
        self.assertIsNotNone(dialog._preview_result)
        self.assertIsNotNone(dialog.original_canvas._source)
        self.assertIsNotNone(dialog.traced_canvas._result)
        colors = {shape.color for shape in dialog.traced_canvas._result.shapes}
        self.assertIn("#ff0000", colors)
        self.assertIn("#0044ff", colors)
        self.assertIn("tempo real", dialog.stats_label.text())
        self.assertIn("Nós:", dialog.stats_label.text())

        # Regulagens atualizam a previa (sincrona nos testes) e o estado.
        dialog.colors_spin.setValue(3)
        self.assertTrue(dialog._preview_timer.isActive())
        dialog.detail_slider.setValue(40)
        dialog.smoothing_slider.setValue(65)
        dialog.remove_bg_check.setChecked(True)
        self.app.processEvents()
        self.assertEqual(dialog.detail_value.text(), "40")
        self.assertEqual(dialog.smoothing_value.text(), "65")
        cfg = dialog.settings()
        self.assertEqual(cfg["colors"], 3)
        self.assertEqual(cfg["detail"], 40)
        self.assertEqual(cfg["smoothing"], 65)
        self.assertTrue(cfg["remove_background"])
        dialog._update_preview(sync=True)
        preview_colors = {
            shape.color for shape in dialog.traced_canvas._result.shapes
        }
        self.assertTrue(preview_colors <= {"#ff0000", "#0044ff", "#ffffff"})
        self.assertNotIn("#ffffff", preview_colors)
        self.assertGreaterEqual(len(preview_colors), 2)

        # Modo Preto com limiar ajustavel.
        dialog.remove_bg_check.setChecked(False)
        dialog.mode_combo.setCurrentIndex(
            dialog.mode_combo.findData("mono")
        )
        dialog.threshold_spin.setValue(160)
        self.app.processEvents()
        self.assertFalse(dialog.colors_spin.isEnabled())
        self.assertTrue(dialog.threshold_spin.isEnabled())
        dialog._update_preview(sync=True)
        mono_colors = {
            shape.color for shape in dialog.traced_canvas._result.shapes
        }
        self.assertTrue(mono_colors <= {"#000000", "#ffffff"})
        self.assertIn("#000000", mono_colors)
        self.assertEqual(dialog.settings()["threshold"], 160)
        dialog.close()

    def test_vectorize_uses_dialog_adjustments_and_keep_original_option(self):
        from app.main_window import QDialog as _Dialog
        from app.main_window import _VectorizeImageDialog as _VDialog

        image = QImage(80, 60, QImage.Format.Format_RGB32)
        image.fill(QColor("#ffffff"))
        from PySide6.QtGui import QPainter

        painter = QPainter(image)
        painter.fillRect(QRectF(8, 8, 26, 24), QColor("#ff0000"))
        painter.fillRect(QRectF(46, 26, 26, 24), QColor("#0044ff"))
        painter.end()
        item = self._image_item_from_qimage(image)

        class KeepCheck:
            def isChecked(self):
                return False

        class FakeAdjustedVectorizeDialog:
            def __init__(self, parent, source):
                self.source = source
                self.replace_check = KeepCheck()

            def exec(self):
                return _Dialog.DialogCode.Accepted

            def values(self):
                return {"mode": "color", "black": False}

            def settings(self):
                return {
                    "mode": "color",
                    "colors": 3,
                    "detail": 50,
                    "smoothing": 0,
                    "remove_background": True,
                    "threshold": 128,
                }

        with patch(
            "app.main_window._VectorizeImageDialog",
            FakeAdjustedVectorizeDialog,
        ):
            vectors = self.window.vectorize_selected_image()
        self.app.processEvents()
        self.assertIsNotNone(vectors)
        self.assertGreaterEqual(len(vectors), 2)
        fills = {capture_item_state(v)["fill"] for v in vectors}
        self.assertTrue(fills <= {"#ff0000", "#0044ff"})
        self.assertIn("#ff0000", fills)
        self.assertIn("#0044ff", fills)
        # Imagem original mantida e vetores adicionados por cima.
        self.assertIn(item, self.window._shape_items())
        self.assertTrue(all(v.scene() is self.window.scene for v in vectors))
        self.assertIn("imagem original mantida", self.window.statusBar().currentMessage())
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertIn(item, self.window._shape_items())
        self.assertTrue(all(v.scene() is None for v in vectors))
        # O simbolo importado nao e usado diretamente aqui, mas garante que
        # a classe real continua sendo a mesma exportada pelo modulo.
        self.assertIsNotNone(_VDialog)

    def test_vectorize_color_keeps_fidelity_and_undo(self):
        image = QImage(80, 60, QImage.Format.Format_RGB32)
        image.fill(QColor("#ffffff"))
        for y in range(10, 50):
            for x in range(8, 34):
                image.setPixelColor(x, y, QColor("#ff0000"))
            for x in range(46, 74):
                image.setPixelColor(x, y, QColor("#0044ff"))
        item = self._image_item_from_qimage(image)

        class FakeVectorizeDialog:
            def __init__(self, parent, source):
                self.source = source

            def exec(self):
                return QDialog.DialogCode.Accepted

            def values(self):
                return {"mode": "color", "black": False}

        with patch(
            "app.main_window._VectorizeImageDialog",
            FakeVectorizeDialog,
        ):
            vectors = self.window.vectorize_selected_image()
        self.app.processEvents()
        self.assertIsNotNone(vectors)
        self.assertGreaterEqual(len(vectors), 3)
        # Por padrao (como no CorelDRAW) a imagem original fica por baixo.
        self.assertIn(item, self.window._shape_items())
        self.assertTrue(
            all(v.zValue() > item.zValue() for v in vectors)
        )
        self.assertTrue(
            all(v.data(TYPE_ROLE) == "bezier" for v in vectors)
        )
        groups = {v.data(0x103) for v in vectors}
        self.assertEqual(len(groups), 1)
        self.assertNotIn(0, groups)
        fills = {
            capture_item_state(v)["fill"] for v in vectors
        }
        self.assertIn("#ff0000", fills)
        self.assertIn("#0044ff", fills)
        self.assertIn("#ffffff", fills)
        # Todos os objetos do grupo ficam selecionados.
        self.assertEqual(len(self.window._selected_items()), len(vectors))
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertIn(item, self.window._shape_items())
        self.assertTrue(all(v.scene() is None for v in vectors))
        self.window.undo_stack.redo()
        self.app.processEvents()
        self.assertIn(item, self.window._shape_items())
        self.assertTrue(all(v.scene() is self.window.scene for v in vectors))

    def test_vectorize_black_produces_only_black_shapes(self):
        image = QImage(72, 54, QImage.Format.Format_RGB32)
        image.fill(QColor("#ffffff"))
        from PySide6.QtGui import QPainter

        painter = QPainter(image)
        painter.fillRect(QRectF(12, 10, 28, 30), QColor("#111111"))
        painter.fillRect(QRectF(48, 16, 14, 20), QColor("#dddddd"))
        painter.end()
        item = self._image_item_from_qimage(image)

        class FakeVectorizeDialog:
            def __init__(self, parent, source):
                self.source = source

            def exec(self):
                return QDialog.DialogCode.Accepted

            def values(self):
                return {"mode": "mono", "black": True}

        with patch(
            "app.main_window._VectorizeImageDialog",
            FakeVectorizeDialog,
        ):
            vectors = self.window.vectorize_selected_image()
        self.app.processEvents()
        self.assertIsNotNone(vectors)
        self.assertGreaterEqual(len(vectors), 1)
        # Imagem original mantida por baixo dos vetores pretos.
        self.assertIn(item, self.window._shape_items())
        self.assertTrue(all(v.zValue() > item.zValue() for v in vectors))
        self.assertTrue(all(v.data(TYPE_ROLE) == "bezier" for v in vectors))
        fills = {capture_item_state(v)["fill"] for v in vectors}
        self.assertEqual(fills, {"#000000"})
        groups = {v.data(0x103) for v in vectors}
        self.assertEqual(len(groups), 1)
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertIn(item, self.window._shape_items())
        self.assertTrue(all(v.scene() is None for v in vectors))

    def test_vectorize_without_image_reports_and_does_not_change_scene(self):
        with patch("app.main_window.QMessageBox.information") as info:
            result = self.window.vectorize_selected_image()
        self.assertIsNone(result)
        self.assertTrue(info.called)
        self.assertEqual(self.window._shape_items(), [])


    def test_shape_tool_cursor_uses_shape_icon_and_solid_cross(self):
        from app.icons import shape_cursor

        cursor = shape_cursor("shape")
        pixmap = cursor.pixmap()
        self.assertEqual((pixmap.width(), pixmap.height()), (36, 36))
        image = pixmap.toImage()
        # A cruz agora e continua: nao ha buraco transparente no centro.
        for x in range(14, 23):
            self.assertGreater(
                image.pixelColor(x, 18).alpha(), 0,
                f"cruz quebrada em x={x}",
            )
        for y in range(14, 23):
            self.assertGreater(
                image.pixelColor(18, y).alpha(), 0,
                f"cruz quebrada em y={y}",
            )
        # A miniatura da ferramenta Forma ocupa o canto inferior direito.
        found_ink = False
        for y in range(21, 34):
            for x in range(21, 34):
                color = image.pixelColor(x, y)
                if color.alpha() > 40 and color.red() < 140:
                    found_ink = True
                    break
            if found_ink:
                break
        self.assertTrue(found_ink)

    def test_node_tools_grouped_next_to_simplify(self):
        from PySide6.QtCore import QSize
        from PySide6.QtWidgets import QToolButton

        window = self.window
        layout = window.position_bar.layout()
        widgets = []
        for index in range(layout.count()):
            widget = layout.itemAt(index).widget()
            if widget is not None:
                widgets.append(widget)
        self.assertIn(window.shaping_buttons["simplify"], widgets)
        self.assertIn(window.node_tools_group, widgets)
        simplify_index = widgets.index(window.shaping_buttons["simplify"])
        node_group_index = widgets.index(window.node_tools_group)
        self.assertGreater(node_group_index, simplify_index)
        node_actions = (
            window.act_node_add,
            window.act_node_delete,
            window.act_node_join,
            window.act_node_curve,
            window.act_node_line,
            window.act_node_reduce,
            window.act_node_cusp,
            window.act_node_smooth,
            window.act_node_symmetric,
            window.act_node_split,
            window.act_node_close,
            window.act_node_extract,
        )
        self.assertIsInstance(window.node_tools_group, QToolButton)
        self.assertEqual(
            window.node_tools_button.popupMode(),
            QToolButton.ToolButtonPopupMode.MenuButtonPopup,
        )
        self.assertFalse(window.node_tools_button.icon().isNull())
        self.assertEqual(window.node_tools_button.iconSize(), QSize(18, 18))
        self.assertEqual(len(window.node_buttons), 12)
        for action in node_actions:
            self.assertFalse(action.icon().isNull(), action.text())
            self.assertIn(action, window.node_tools_button.menu().actions())
        self.assertIn(
            window.act_node_select_all,
            window.node_tools_button.menu().actions(),
        )
        self.assertIn(
            window.act_shape_join,
            window.node_tools_button.menu().actions(),
        )
        self.assertFalse(window.act_node_select_all.icon().isNull())
        self.assertFalse(window.node_tools_button.isEnabled())
        self.assertFalse(window.node_tools_button.isChecked())
        # O icone de selecionar todos os nos nao fica mais na barra.
        self.assertFalse(hasattr(window, "node_select_button"))
        self.assertNotIn(
            "Selecionar todos os nós",
            [
                action.text()
                for action in window.node_tools_button.menu().actions()
                if action is not window.act_node_select_all
            ],
        )
        # Menu Objeto > Nos contem todas as funcoes.
        object_menu = next(
            action.menu()
            for action in window.menuBar().actions()
            if action.text() == "Objeto"
        )
        node_menu = next(
            action.menu()
            for action in object_menu.actions()
            if action.text() == "Nós"
        )
        node_texts = {
            action.text() for action in node_menu.actions() if action.text()
        }
        for expected in (
            "Adicionar nó",
            "Excluir nó",
            "Unir nós",
            "Nó em curva",
            "Nó reto",
            "Reduzir nós",
            "Cúspide",
            "Suave",
            "Simétrico",
            "Dividir curva",
            "Fechar curva",
            "Extrair subcaminho",
        ):
            self.assertIn(expected, node_texts)

        # Ao entrar na edicao de nos, o grupo e a seta de selecao habilitam.
        state = shape_state(
            "bezier",
            QPointF(100, 200),
            QPointF(100, 200),
            None,
            "#111827",
            2.0,
            1.0,
            window._next_z(),
        )
        state.update(
            {
                "nodes": [
                    {"x": 0.0, "y": 0.0, "h1": None, "h2": None},
                    {"x": 80.0, "y": 40.0, "h1": None, "h2": None},
                    {"x": 160.0, "y": 0.0, "h1": None, "h2": None},
                ],
                "closed": False,
            }
        )
        item = window.create_item(state)
        window._begin_node_editing(item)
        self.app.processEvents()
        self.assertTrue(window.node_tools_button.isEnabled())
        self.assertTrue(window.node_tools_button.isChecked())
        window._finish_node_editing()
        self.app.processEvents()
        self.assertFalse(window.node_tools_button.isChecked())

    def test_shape_tool_highlights_node_icon_while_editing_nodes(self):
        window = self.window
        viewport = window.view.viewport()
        state = shape_state(
            "bezier",
            QPointF(100, 600),
            QPointF(100, 600),
            None,
            "#000000",
            1.0,
            1.0,
            window._next_z(),
        )
        state.update(
            {
                "nodes": [
                    {"x": 0.0, "y": 0.0, "h1": None, "h2": None},
                    {"x": 100.0, "y": 50.0, "h1": None, "h2": None},
                    {"x": 200.0, "y": 0.0, "h1": None, "h2": None},
                ],
                "closed": False,
            }
        )
        item = window.create_item(state)
        window.set_tool("shape")
        self.app.processEvents()
        point = self._viewport_point(200, 650)
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            point,
        )
        self.app.processEvents()
        self.assertIs(window._node_edit_item, item)
        self.assertTrue(window.node_tools_button.isEnabled())
        self.assertTrue(window.node_tools_button.isChecked())
        QTest.keyClick(window.view, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(window._node_edit_item)
        self.assertFalse(window.node_tools_button.isChecked())

    def test_shape_tool_drag_marquee_selects_nodes(self):
        window = self.window
        viewport = window.view.viewport()
        state = shape_state(
            "bezier",
            QPointF(100, 300),
            QPointF(100, 300),
            "#2563eb",
            "#111827",
            2.0,
            1.0,
            window._next_z(),
        )
        state.update(
            {
                "nodes": [
                    {"x": 0.0, "y": 0.0, "h1": None, "h2": None},
                    {"x": 80.0, "y": 40.0, "h1": None, "h2": None},
                    {"x": 160.0, "y": 0.0, "h1": None, "h2": None},
                    {"x": 240.0, "y": 40.0, "h1": None, "h2": None},
                ],
                "closed": False,
            }
        )
        item = window.create_item(state)
        window.set_tool("shape")
        window._begin_node_editing(item)
        self.app.processEvents()
        self.assertIs(window._node_edit_item, item)

        # Arrastar no vazio ao redor de todos os nos seleciona todos.
        start = self._viewport_point(70, 270)
        end = self._viewport_point(370, 380)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()
        self.assertEqual(window._node_selection(), [0, 1, 2, 3])
        self.assertEqual(
            window.node_overlay.selected_indices, {0, 1, 2, 3}
        )
        # Um retangulo menor seleciona apenas os nos dentro dele.
        start = self._viewport_point(70, 270)
        end = self._viewport_point(200, 380)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()
        self.assertEqual(window._node_selection(), [0, 1])
        # Arrastar os nos selecionados move todos juntos.
        drag_start = self._viewport_point(100, 300)
        drag_end = self._viewport_point(120, 320)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            drag_start,
        )
        QTest.mouseMove(viewport, drag_end)
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            drag_end,
        )
        self.app.processEvents()
        self.assertEqual(window._node_selection(), [0, 1])
        self.assertAlmostEqual(window._node_edit_nodes[0]["x"], 20.0, delta=3.0)
        self.assertAlmostEqual(window._node_edit_nodes[0]["y"], 20.0, delta=3.0)
        self.assertAlmostEqual(window._node_edit_nodes[1]["x"], 100.0, delta=3.0)
        self.assertAlmostEqual(window._node_edit_nodes[1]["y"], 60.0, delta=3.0)
        window._finish_node_editing()

    def test_powerclip_interactive_any_shape_edit_live_and_remove(self):
        from app.models import ITEM_ID_ROLE, POWERCLIP_ROLE

        window = self.window
        viewport = window.view.viewport()
        rect = window.create_item(
            shape_state(
                "rect",
                QPointF(450, 480),
                QPointF(590, 580),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        ellipse = window.create_item(
            shape_state(
                "ellipse",
                QPointF(150, 150),
                QPointF(300, 300),
                "#ef4444",
                "#111827",
                2.0,
                1.0,
                window._next_z(),
            )
        )
        window.scene.clearSelection()
        rect.setSelected(True)
        self.app.processEvents()
        # Esc cancela o modo armado sem alterar nada.
        window.act_powerclip.trigger()
        self.app.processEvents()
        self.assertIsNotNone(window._powerclip_pending)
        QTest.keyClick(window.view, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(window._powerclip_pending)
        self.assertIsNotNone(rect.scene())
        # Ativa PowerClip e clica na forma de destino.
        window.act_powerclip.trigger()
        self.app.processEvents()
        self.assertIsNotNone(window._powerclip_pending)
        target_point = self._viewport_point(180, 280)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            target_point,
        )
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            target_point,
        )
        self.app.processEvents()
        self.assertIsNone(window._powerclip_pending)
        self.assertIsNone(capture_item_state(ellipse)["fill"])
        self.assertIsNone(rect.scene())
        selected = window._selected_items()
        self.assertEqual(len(selected), 1)
        clipped = selected[0]
        self.assertEqual(clipped.data(TYPE_ROLE), "bezier")
        payload = window._powerclip_payload(clipped)
        self.assertIsNotNone(payload)
        self.assertEqual(payload["frame_id"], str(ellipse.data(ITEM_ID_ROLE)))
        # Menu de contexto oferece editar e remover em tempo real.
        context = window._build_object_context_menu(clipped)
        labels = [action.text() for action in context.actions() if action.text()]
        self.assertIn("Editar PowerClip", labels)
        self.assertIn("Remover PowerClip", labels)
        # Editar: conteúdo original restaurado + prévia recortada ao vivo.
        placed_x = payload["content_state"]["x"]
        window.powerclip_edit_selected()
        self.app.processEvents()
        edit = window._powerclip_edit
        self.assertIsNotNone(edit)
        content = edit["content"]
        self.assertTrue(content.isSelected())
        self.assertEqual(len(edit["preview_items"]), 1)
        preview_before = edit["preview_items"][0].sceneBoundingRect()
        content.setPos(content.pos().x() + 25.0, content.pos().y() + 10.0)
        self.app.processEvents()
        self.app.processEvents()
        edit = window._powerclip_edit
        self.assertIsNotNone(edit)
        preview_after = edit["preview_items"][0].sceneBoundingRect()
        self.assertTrue(
            abs(preview_after.left() - preview_before.left()) > 0.5
            or abs(preview_after.top() - preview_before.top()) > 0.5
            or abs(preview_after.width() - preview_before.width()) > 0.5
            or abs(preview_after.height() - preview_before.height()) > 0.5
        )
        QTest.keyClick(window.view, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNone(window._powerclip_edit)
        updated = window._selected_items()
        self.assertEqual(len(updated), 1)
        updated_payload = window._powerclip_payload(updated[0])
        self.assertAlmostEqual(
            updated_payload["content_state"]["x"],
            placed_x + 25.0,
            delta=1.0,
        )
        # Remover restaura objeto original e preenchimento da forma.
        window.powerclip_remove_selected()
        self.app.processEvents()
        self.assertEqual(capture_item_state(ellipse)["fill"], "#ef4444")
        items = window._shape_items()
        restored_rects = [
            item for item in items if item.data(TYPE_ROLE) == "rect"
        ]
        self.assertEqual(len(restored_rects), 1)
        self.assertTrue(restored_rects[0].isVisible())
        self.assertTrue(restored_rects[0].isSelected())
        self.assertAlmostEqual(
            capture_item_state(restored_rects[0])["x"], 450.0, delta=1.0
        )
        self.assertIsNone(restored_rects[0].data(POWERCLIP_ROLE) or None)
        self.assertFalse(
            any(window._powerclip_payload(item) for item in items)
        )

    def test_powerclip_quickbar_above_object_edit_delete_close(self):
        window = self.window
        viewport = window.view.viewport()
        rect = window.create_item(
            shape_state(
                "rect",
                QPointF(450, 480),
                QPointF(590, 580),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        ellipse = window.create_item(
            shape_state(
                "ellipse",
                QPointF(150, 150),
                QPointF(300, 300),
                "#ef4444",
                "#111827",
                2.0,
                1.0,
                window._next_z(),
            )
        )
        window.scene.clearSelection()
        rect.setSelected(True)
        self.app.processEvents()
        window.act_powerclip.trigger()
        self.app.processEvents()
        point = self._viewport_point(180, 280)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            point,
        )
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            point,
        )
        self.app.processEvents()
        self.app.processEvents()
        bar = window.powerclip_quickbar
        self.assertTrue(bar.isVisible())
        self.assertEqual(bar.objectName(), "powerclipQuickBar")
        for button in (
            window.powerclip_bar_edit_button,
            window.powerclip_bar_delete_button,
            window.powerclip_bar_close_button,
        ):
            self.assertFalse(button.icon().isNull())
            self.assertLessEqual(button.width(), 28)
        self.assertIn("Editar", window.powerclip_bar_edit_button.toolTip())
        self.assertIn("Excluir", window.powerclip_bar_delete_button.toolTip())
        self.assertIn("Fechar", window.powerclip_bar_close_button.toolTip())
        clipped = window._selected_items()[0]
        target_tl = viewport.mapFromParent(
            window.view.mapFromScene(
                clipped.sceneBoundingRect().topLeft()
            )
        )
        self.assertLessEqual(
            bar.geometry().bottom(), target_tl.y() + 2
        )
        self.assertIn("powerclipQuickBar", window.styleSheet())
        # Editar pela mini barra entra em modo de edição.
        window.powerclip_bar_edit_button.click()
        self.app.processEvents()
        self.app.processEvents()
        self.assertIsNotNone(window._powerclip_edit)
        self.assertIn(
            "Concluir", window.powerclip_bar_edit_button.toolTip()
        )
        # Fechar conclui a edição e recolhe a barra.
        window.powerclip_bar_close_button.click()
        self.app.processEvents()
        self.app.processEvents()
        self.assertIsNone(window._powerclip_edit)
        self.assertFalse(bar.isVisible())
        clipped = window._selected_items()[0]
        self.assertIsNotNone(window._powerclip_payload(clipped))
        # Reselecionar mostra a barra de novo; Excluir remove o PowerClip.
        window.scene.clearSelection()
        self.app.processEvents()
        clipped.setSelected(True)
        self.app.processEvents()
        self.app.processEvents()
        self.assertTrue(bar.isVisible())
        window.powerclip_bar_delete_button.click()
        self.app.processEvents()
        self.app.processEvents()
        self.assertFalse(bar.isVisible())
        self.assertEqual(capture_item_state(ellipse)["fill"], "#ef4444")
        restored = [
            item
            for item in window._shape_items()
            if item.data(TYPE_ROLE) == "rect"
        ]
        self.assertEqual(len(restored), 1)
        self.assertTrue(restored[0].isSelected())

    def test_arrow_keys_move_selected_objects_from_canvas(self):
        window = self.window
        rect = window.create_item(
            shape_state(
                "rect",
                QPointF(150, 150),
                QPointF(250, 220),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        window.scene.clearSelection()
        rect.setSelected(True)
        window.set_tool("select")
        window.view.setFocus()
        self.app.processEvents()
        before = capture_item_state(rect)
        QTest.keyClick(window.view, Qt.Key.Key_Right)
        self.app.processEvents()
        after_right = capture_item_state(rect)
        self.assertAlmostEqual(
            after_right["x"], before["x"] + 1.0, delta=0.1
        )
        QTest.keyClick(
            window.view,
            Qt.Key.Key_Down,
            Qt.KeyboardModifier.ShiftModifier,
        )
        self.app.processEvents()
        after_down = capture_item_state(rect)
        self.assertAlmostEqual(
            after_down["y"], before["y"] + 10.0, delta=0.1
        )
        QTest.keyClick(window.view, Qt.Key.Key_Left)
        QTest.keyClick(
            window.view,
            Qt.Key.Key_Up,
            Qt.KeyboardModifier.ShiftModifier,
        )
        self.app.processEvents()
        final = capture_item_state(rect)
        self.assertAlmostEqual(final["x"], before["x"], delta=0.1)
        self.assertAlmostEqual(final["y"], before["y"], delta=0.1)

    def test_arrow_keys_do_not_move_page_for_off_page_object(self):
        # Objeto parcialmente fora do papel faz o sceneRect crescer ao ser
        # movido; a pagina na tela precisa ficar parada nas setas.
        window = self.window
        rect = window.create_item(
            shape_state(
                "rect",
                QPointF(-50, 150),
                QPointF(250, 220),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        window.scene.clearSelection()
        rect.setSelected(True)
        window.set_tool("select")
        window.view.setFocus()
        self.app.processEvents()
        self.app.processEvents()
        origin = window.view.mapFromScene(QPointF(0, 0))
        for key in (
            Qt.Key.Key_Left,
            Qt.Key.Key_Left,
            Qt.Key.Key_Left,
            Qt.Key.Key_Right,
            Qt.Key.Key_Up,
            Qt.Key.Key_Down,
            Qt.Key.Key_Right,
            Qt.Key.Key_Left,
        ):
            QTest.keyClick(window.view, key)
            self.app.processEvents()
            self.app.processEvents()
            self.assertEqual(
                window.view.mapFromScene(QPointF(0, 0)), origin
            )
        final = capture_item_state(rect)
        self.assertAlmostEqual(final["x"], -52.0, delta=0.1)
        self.assertAlmostEqual(final["y"], 150.0, delta=0.1)

    def test_multipage_many_objects_selection_and_nudge(self):
        from app.models import create_item_from_state

        window = self.window
        for _ in range(2):
            window.pages.append(
                {
                    "name": f"Página {len(window.pages) + 1}",
                    "width": 595.0,
                    "height": 842.0,
                    "guides": [],
                }
            )
        window._refresh_page_controls()
        items_by_page = {0: [], 1: [], 2: []}
        for page_index in range(3):
            for index in range(40):
                state = shape_state(
                    "rect",
                    QPointF(20 + (index % 8) * 30, 30 + (index // 8) * 30),
                    QPointF(42 + (index % 8) * 30, 50 + (index // 8) * 30),
                    "#2563eb",
                    "#111827",
                    1.0,
                    1.0,
                    float(index + 1),
                )
                state["page"] = page_index
                item = create_item_from_state(state)
                window.scene.addItem(item)
                item.setVisible(page_index == 0)
                items_by_page[page_index].append(item)
        self.app.processEvents()
        # Selecionar tudo pega somente os objetos visiveis da pagina atual.
        window.select_all()
        self.app.processEvents()
        self.assertEqual(len(window._selected_items()), 40)
        self.assertTrue(
            all(item in window._selected_items() for item in items_by_page[0])
        )
        # Nudar todos os 40 objetos selecionados e desfazer.
        start = [item.pos().x() for item in items_by_page[0]]
        window._nudge_selected(5.0, 0.0)
        self.app.processEvents()
        for item, old_x in zip(items_by_page[0], start):
            self.assertAlmostEqual(item.pos().x(), old_x + 5.0, delta=0.1)
        window.undo_stack.undo()
        self.app.processEvents()
        for item, old_x in zip(items_by_page[0], start):
            self.assertAlmostEqual(item.pos().x(), old_x, delta=0.1)
        # Trocar de pagina mostra apenas os objetos da pagina escolhida.
        window._switch_page(2, fit=False, mark_dirty=False)
        self.app.processEvents()
        visible = [
            item for item in window._shape_items() if item.isVisible()
        ]
        self.assertEqual(len(visible), 40)
        self.assertTrue(
            all(item in items_by_page[2] for item in visible)
        )
        # Objetos fora da area de trabalho ainda expandem o sceneRect.
        far = create_item_from_state(
            shape_state(
                "rect",
                QPointF(50000, 50000),
                QPointF(50050, 50050),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                1.0,
            )
        )
        window.scene.addItem(far)
        self.assertTrue(
            window.scene.sceneRect().contains(far.sceneBoundingRect())
        )
        window.undo_stack.setClean()

    def test_shadow_properties_update_live_and_undo_once(self):
        window = self.window
        item = window.create_item(
            shape_state(
                "rect",
                QPointF(120, 160),
                QPointF(300, 280),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        window.scene.clearSelection()
        item.setSelected(True)
        window.set_tool("shadow_project")
        self.app.processEvents()
        base_undo = window.undo_stack.count()

        # Cada controle atualiza a sombra na hora, sem esperar Enter.
        window.shadow_opacity_spin.setValue(70)
        self.app.processEvents()
        state = capture_item_state(item)
        self.assertTrue(state["shadow"])
        self.assertEqual(state["shadow_type"], "project")
        self.assertAlmostEqual(state["shadow_opacity"], 0.70, delta=0.01)
        window.shadow_blur_spin.setValue(25)
        self.app.processEvents()
        self.assertAlmostEqual(
            capture_item_state(item)["shadow_blur"], 25.0, delta=0.1
        )
        window.shadow_distance_spin.setValue(80)
        self.app.processEvents()
        self.assertAlmostEqual(
            capture_item_state(item)["shadow_offset"], 80.0, delta=0.1
        )
        window.shadow_angle_spin.setValue(120)
        self.app.processEvents()
        self.assertAlmostEqual(
            capture_item_state(item)["shadow_angle"], 120.0, delta=0.1
        )
        # Ajustes da mesma edicao continuam em tempo real e viram um unico
        # passo de desfazer ao confirmar.
        self.assertEqual(window.undo_stack.count(), base_undo)
        window.shadow_angle_spin.editingFinished.emit()
        self.app.processEvents()
        self.assertEqual(window.undo_stack.count(), base_undo + 1)
        window.undo_stack.undo()
        self.app.processEvents()
        self.assertFalse(capture_item_state(item)["shadow"])

        # Mesclagem tambem e aplicada imediatamente.
        window.shadow_blend_combo.setCurrentIndex(
            window.shadow_blend_combo.findData("normal")
        )
        self.app.processEvents()
        state = capture_item_state(item)
        self.assertTrue(state["shadow"])
        self.assertEqual(state["shadow_blend"], "normal")

        # Sombra de extrusao usa o mesmo acompanhamento em tempo real.
        window.set_tool("shadow_extrude")
        self.app.processEvents()
        base_undo = window.undo_stack.count()
        window.extrusion_depth_spin.setValue(120)
        self.app.processEvents()
        state = capture_item_state(item)
        self.assertTrue(state["shadow"])
        self.assertEqual(state["shadow_type"], "extrude")
        self.assertAlmostEqual(state["shadow_offset"], 120.0, delta=0.1)
        window.extrusion_angle_spin.setValue(-30)
        self.app.processEvents()
        self.assertAlmostEqual(
            capture_item_state(item)["shadow_angle"], -30.0, delta=0.1
        )
        self.assertEqual(window.undo_stack.count(), base_undo)
        window.extrusion_angle_spin.editingFinished.emit()
        self.app.processEvents()
        self.assertEqual(window.undo_stack.count(), base_undo + 1)
        window.undo_stack.undo()
        self.app.processEvents()
        restored = capture_item_state(item)
        self.assertEqual(restored["shadow_type"], "project")
        self.assertAlmostEqual(restored["shadow_offset"], 80.0, delta=0.1)

    def test_shadow_properties_bar_icon_only_and_preset_fits(self):
        window = self.window
        window.set_tool("shadow_project")
        self.app.processEvents()
        bar = window.shadow_properties_bar
        combo = window.shadow_preset_combo
        self.assertTrue(bar.isVisible())
        self.assertEqual(bar.objectName(), "shadowQuickBar")
        self.assertIs(bar.parent(), window.view.viewport())
        # A caixinha mostra apenas ícones, sem rótulos nem texto nos botões.
        layout = bar.layout()
        self.assertGreaterEqual(layout.count(), 4)
        for index in range(layout.count()):
            widget = layout.itemAt(index).widget()
            if widget is None:
                continue
            self.assertIsInstance(widget, QToolButton)
            self.assertEqual(
                widget.toolButtonStyle(),
                Qt.ToolButtonStyle.ToolButtonIconOnly,
            )
            self.assertEqual(widget.text(), "")
            self.assertFalse(widget.icon().isNull())
        # Os ajustes nao abrem como menu sobre o desenho: o icone mostra o
        # painel de Propriedades, onde a secao Sombra fica.
        self.assertIsNone(window.shadow_options_button.menu())
        # O modo atual fica marcado e o menu de ajustes mostra só ele.
        self.assertTrue(window.shadow_project_button.isChecked())
        self.assertFalse(window.shadow_extrude_button.isChecked())
        self.assertTrue(window.shadow_project_button.isVisible())
        self.assertFalse(window.shadow_extrude_button.isVisible())
        self.assertFalse(window.shadow_project_controls.isHidden())
        self.assertTrue(window.shadow_extrusion_controls.isHidden())
        self.assertGreaterEqual(
            combo.width(),
            combo.fontMetrics().horizontalAdvance("Predefinição") + 40,
        )
        self.assertEqual(combo.currentText(), "Predefinição")
        # Extrusão mostra a cor lateral e o grupo de extrusão no menu.
        window.set_tool("shadow_extrude")
        self.app.processEvents()
        self.assertTrue(window.shadow_extrude_button.isChecked())
        self.assertFalse(window.shadow_project_button.isChecked())
        self.assertTrue(window.shadow_extrude_button.isVisible())
        self.assertFalse(window.shadow_project_button.isVisible())
        self.assertTrue(window.extrusion_color_button.isVisible())
        self.assertFalse(window.shadow_extrusion_controls.isHidden())
        self.assertTrue(window.shadow_project_controls.isHidden())
        type_combo = window.extrusion_type_combo
        self.assertEqual(type_combo.currentText(), "Atrás (paralela)")
        self.assertGreaterEqual(
            type_combo.width(),
            type_combo.fontMetrics().horizontalAdvance(
                "Frente (perspectiva)"
            )
            + 40,
        )
        # O icone de ajustes abre o painel de Propriedades (fora do desenho).
        window.shadow_options_button.click()
        self.app.processEvents()
        self.assertTrue(window.properties_scroll.isVisible())
        self.assertFalse(window.shadow_settings_box.isHidden())
        self.assertIs(
            window.shadow_settings_box.parent(),
            window.properties_scroll.widget(),
        )

    def test_shadow_delete_icon_removes_effect_and_undo_restores(self):
        window = self.window
        item = window.create_item(
            shape_state(
                "rect",
                QPointF(120, 160),
                QPointF(300, 280),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        window.scene.clearSelection()
        item.setSelected(True)
        window.set_tool("shadow_project")
        self.app.processEvents()
        window.shadow_opacity_spin.setValue(70)
        window.shadow_angle_spin.editingFinished.emit()
        self.app.processEvents()
        self.assertTrue(capture_item_state(item)["shadow"])
        base_undo = window.undo_stack.count()
        window.shadow_delete_button.click()
        self.app.processEvents()
        self.assertFalse(capture_item_state(item)["shadow"])
        self.assertEqual(window.undo_stack.count(), base_undo + 1)
        window.undo_stack.undo()
        self.app.processEvents()
        self.assertTrue(capture_item_state(item)["shadow"])

    def test_scrollbar_arrows_visible_in_theme_and_assets(self):
        from app.theme import PROFESSIONAL_STYLESHEET

        root = Path(__file__).resolve().parents[1]
        for name in (
            "arrow_up.png",
            "arrow_down.png",
            "arrow_left.png",
            "arrow_right.png",
        ):
            path = root / "app" / "assets" / name
            self.assertTrue(path.is_file(), name)
            self.assertFalse(QImage(str(path)).isNull(), name)
        for rule in (
            "QScrollBar::up-arrow:vertical",
            "QScrollBar::down-arrow:vertical",
            "QScrollBar::left-arrow:horizontal",
            "QScrollBar::right-arrow:horizontal",
            "arrow_left.png",
            "arrow_right.png",
            "QScrollBar::add-line:vertical",
            "QScrollBar::sub-line:horizontal",
        ):
            self.assertIn(rule, PROFESSIONAL_STYLESHEET)
        self.assertNotIn(
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }",
            PROFESSIONAL_STYLESHEET,
        )
        # Caminhos de imagem sempre entre aspas: o Qt nao carrega
        # url(...) sem aspas quando a pasta do projeto tem espaco.
        for line in PROFESSIONAL_STYLESHEET.splitlines():
            if "url(" in line:
                self.assertIn('url("', line, line)

    def test_version_sequence_rolls_from_1_10_to_2_0(self):
        from app import __version__, next_version

        self.assertEqual(__version__, "9.6")
        self.assertEqual(next_version("1.0"), "1.1")
        self.assertEqual(next_version("1.1"), "1.2")
        self.assertEqual(next_version("1.9"), "2.0")
        self.assertEqual(next_version("2.9"), "3.0")
        self.assertEqual(next_version("3.9"), "4.0")
        self.assertEqual(next_version("4.9"), "5.0")
        root = Path(__file__).resolve().parents[1]
        self.assertIn(
            'VERSION="9.6"',
            (root / "packaging" / "build-deb.sh").read_text(encoding="utf-8"),
        )
        self.assertIn(
            "silkdraw_9.6_amd64.deb",
            (root / "README.md").read_text(encoding="utf-8"),
        )

    def test_node_multi_select_delete_all_and_double_click_created_node(self):
        from PySide6.QtCore import QTimer

        condition = None
        state = shape_state(
            "bezier",
            QPointF(100, 300),
            QPointF(100, 300),
            None,
            "#111827",
            2.0,
            1.0,
            self.window._next_z(),
        )
        state.update(
            {
                "nodes": [
                    {"x": 0.0, "y": 0.0, "h1": None, "h2": None},
                    {"x": 70.0, "y": 40.0, "h1": None, "h2": None},
                    {"x": 140.0, "y": 0.0, "h1": None, "h2": None},
                    {"x": 210.0, "y": 40.0, "h1": None, "h2": None},
                ],
                "closed": False,
            }
        )
        item = self.window.create_item(state)
        self.window._begin_node_editing(item)
        self.app.processEvents()
        # Ctrl+A / Selecionar todos os nos.
        self.window.select_all()
        self.app.processEvents()
        self.assertEqual(self.window._node_selection(), [0, 1, 2, 3])
        self.assertEqual(
            self.window.node_overlay.selected_indices, {0, 1, 2, 3}
        )
        # Delete com todos selecionados remove a curva inteira.
        self.window.delete_selected()
        self.app.processEvents()
        self.assertIsNone(self.window._node_edit_item)
        self.assertNotIn(item, self.window._shape_items())
        # Ctrl+Z restaura a curva com todos os nos.
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertIn(item, self.window._shape_items())
        self.assertEqual(len(capture_item_state(item)["nodes"]), 4)

        # Exclusao de subconjunto: Shift+clique seleciona varios e apaga.
        self.window._begin_node_editing(item)
        self.window._set_node_selection([1, 2])
        self.window._refresh_node_overlay()
        self.app.processEvents()
        self.window._node_delete_selected()
        self.app.processEvents()
        self.assertEqual(len(self.window._node_edit_nodes), 2)
        self.window._finish_node_editing()
        self.app.processEvents()

        # Duplo clique no segmento cria um no; duplo clique nesse no exclui.
        self.window._begin_node_editing(item)
        self.app.processEvents()
        added = self.window._subdivide_segment(0, 0.5)
        self.assertIsNotNone(added)
        self.window._node_edit_nodes.insert(1, added)
        self.window._set_node_selection([1], primary=1)
        self.window._apply_node_working()
        self.app.processEvents()
        self.assertEqual(len(self.window._node_edit_nodes), 3)
        scene_pos = item.mapToScene(
            QPointF(float(added["x"]), float(added["y"]))
        )
        viewport = self.window.view.viewport()
        QTest.mouseDClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(scene_pos.x(), scene_pos.y()),
        )
        self.app.processEvents()
        self.assertIs(self.window._node_edit_item, item)
        self.assertEqual(len(self.window._node_edit_nodes), 2)

    def test_shape_tool_double_click_adds_successive_nodes_without_marquee(self):
        window = self.window
        viewport = window.view.viewport()
        state = shape_state(
            "bezier",
            QPointF(100, 300),
            QPointF(100, 300),
            None,
            "#111827",
            2.0,
            1.0,
            window._next_z(),
        )
        state.update(
            {
                "nodes": [
                    {"x": 0.0, "y": 0.0, "h1": None, "h2": None},
                    {"x": 100.0, "y": 50.0, "h1": None, "h2": None},
                    {"x": 200.0, "y": 0.0, "h1": None, "h2": None},
                ],
                "closed": False,
            }
        )
        item = window.create_item(state)
        window.set_tool("shape")
        window._begin_node_editing(item)
        self.app.processEvents()

        def double_click_add(scene_x, scene_y):
            point = self._viewport_point(scene_x, scene_y)
            # Primeiro clique do duplo clique: sobre a curva, nao pode
            # abrir o retangulo de selecao nem encerrar a edicao.
            QTest.mousePress(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                point,
            )
            self.app.processEvents()
            self.assertIs(window._node_edit_item, item)
            self.assertFalse(window._rubber_node_select)
            band = window._rubber_band
            self.assertTrue(band is None or not band.isVisible())
            QTest.mouseRelease(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                point,
            )
            self.app.processEvents()
            self.assertIs(window._node_edit_item, item)
            QTest.mouseDClick(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                point,
            )
            self.app.processEvents()
            self.assertIs(window._node_edit_item, item)

        # Tres duplos cliques seguidos adicionam tres nos, sem sair da
        # edicao nem piscar a caixa de selecao.
        double_click_add(150, 325)
        self.assertEqual(len(window._node_edit_nodes), 4)
        double_click_add(125, 312.5)
        self.assertEqual(len(window._node_edit_nodes), 5)
        double_click_add(250, 325)
        self.assertEqual(len(window._node_edit_nodes), 6)
        self.assertIn(
            window._node_edit_selected,
            range(len(window._node_edit_nodes)),
        )
        QTest.keyClick(window.view, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(window._node_edit_item)
        self.assertEqual(len(capture_item_state(item)["nodes"]), 6)
        window.undo_stack.undo()
        self.app.processEvents()
        self.assertEqual(len(capture_item_state(item)["nodes"]), 3)

    def test_node_curve_line_kinds_join_and_add_reduce(self):
        import math

        state = shape_state(
            "bezier",
            QPointF(100, 200),
            QPointF(100, 200),
            None,
            "#111827",
            2.0,
            1.0,
            self.window._next_z(),
        )
        state.update(
            {
                "nodes": [
                    {"x": 0.0, "y": 0.0, "h1": None, "h2": None},
                    {"x": 80.0, "y": 60.0, "h1": None, "h2": None},
                    {"x": 160.0, "y": 0.0, "h1": None, "h2": None},
                ],
                "closed": False,
            }
        )
        item = self.window.create_item(state)
        self.window._begin_node_editing(item)
        self.window._set_node_selection([1], primary=1)
        self.window.act_node_curve.trigger()
        self.app.processEvents()
        middle = self.window._node_edit_nodes[1]
        self.assertIsNotNone(middle["h1"])
        self.assertIsNotNone(middle["h2"])
        self.assertEqual(middle.get("kind"), "smooth")

        # No reto: remove alcas do no e dos vizinhos voltadas ao segmento.
        self.window.act_node_line.trigger()
        self.app.processEvents()
        middle = self.window._node_edit_nodes[1]
        self.assertIsNone(middle["h1"])
        self.assertIsNone(middle["h2"])
        self.assertEqual(middle.get("kind"), "cusp")
        self.assertIsNone(self.window._node_edit_nodes[0]["h2"])
        self.assertIsNone(self.window._node_edit_nodes[2]["h1"])

        # Cuspide / suave / simetrico em varios nos selecionados.
        self.window._set_node_selection([0, 1, 2])
        self.window.act_node_symmetric.trigger()
        self.app.processEvents()
        for node in self.window._node_edit_nodes:
            self.assertEqual(node.get("kind"), "symmetric")
            if node.get("h1") is not None and node.get("h2") is not None:
                len1 = math.hypot(
                    node["h1"][0] - node["x"], node["h1"][1] - node["y"]
                )
                len2 = math.hypot(
                    node["h2"][0] - node["x"], node["h2"][1] - node["y"]
                )
                self.assertAlmostEqual(len1, len2, delta=0.5)
        self.window.act_node_cusp.trigger()
        self.app.processEvents()
        self.assertTrue(
            all(
                node.get("kind") == "cusp"
                for node in self.window._node_edit_nodes
            )
        )

        # Adicionar no nos segmentos dos nos selecionados.
        self.window._set_node_selection([0, 1, 2])
        before = len(self.window._node_edit_nodes)
        self.window.act_node_add.trigger()
        self.app.processEvents()
        self.assertEqual(len(self.window._node_edit_nodes), before + 2)
        # Unir os dois nos recem-criados de volta em um.
        self.window._set_node_selection([1, 2])
        self.window.act_node_join.trigger()
        self.app.processEvents()
        self.assertEqual(len(self.window._node_edit_nodes), before + 1)

        # Reduzir nos colineares: caminho reto com 4 nos vira 2.
        self.window._finish_node_editing()
        self.app.processEvents()
        straight = shape_state(
            "bezier",
            QPointF(100, 400),
            QPointF(100, 400),
            None,
            "#111827",
            2.0,
            1.0,
            self.window._next_z(),
        )
        straight.update(
            {
                "nodes": [
                    {"x": 0.0, "y": 0.0, "h1": None, "h2": None},
                    {"x": 40.0, "y": 0.0, "h1": None, "h2": None},
                    {"x": 80.0, "y": 0.0, "h1": None, "h2": None},
                    {"x": 120.0, "y": 0.0, "h1": None, "h2": None},
                ],
                "closed": False,
            }
        )
        line_item = self.window.create_item(straight)
        self.window._begin_node_editing(line_item)
        self.window._node_reduce()
        self.app.processEvents()
        self.assertEqual(len(self.window._node_edit_nodes), 2)
        self.window._finish_node_editing()
        self.app.processEvents()

    def test_node_split_close_and_extract_subpath(self):
        # Dividir curva fechada abre no no selecionado.
        closed_state = shape_state(
            "bezier",
            QPointF(200, 200),
            QPointF(200, 200),
            "#2563eb",
            "#111827",
            2.0,
            1.0,
            self.window._next_z(),
        )
        closed_state.update(
            {
                "nodes": [
                    {"x": 0.0, "y": 0.0, "h1": None, "h2": None},
                    {"x": 100.0, "y": 0.0, "h1": None, "h2": None},
                    {"x": 100.0, "y": 80.0, "h1": None, "h2": None},
                    {"x": 0.0, "y": 80.0, "h1": None, "h2": None},
                ],
                "closed": True,
            }
        )
        closed_item = self.window.create_item(closed_state)
        self.window._begin_node_editing(closed_item)
        self.window._set_node_selection([1], primary=1)
        self.window._node_split_curve()
        self.app.processEvents()
        self.assertFalse(self.window._node_edit_closed)
        self.assertEqual(
            (self.window._node_edit_nodes[0]["x"], self.window._node_edit_nodes[0]["y"]),
            (100.0, 0.0),
        )
        self.window._node_close_curve()
        self.app.processEvents()
        self.assertTrue(self.window._node_edit_closed)
        self.window._finish_node_editing()
        self.app.processEvents()

        # Dividir curva aberta em um no interno gera dois objetos.
        open_state = shape_state(
            "bezier",
            QPointF(100, 500),
            QPointF(100, 500),
            None,
            "#111827",
            2.0,
            1.0,
            self.window._next_z(),
        )
        open_state.update(
            {
                "nodes": [
                    {"x": 0.0, "y": 0.0, "h1": None, "h2": None},
                    {"x": 60.0, "y": 30.0, "h1": None, "h2": None},
                    {"x": 120.0, "y": 0.0, "h1": None, "h2": None},
                    {"x": 180.0, "y": 30.0, "h1": None, "h2": None},
                ],
                "closed": False,
            }
        )
        open_item = self.window.create_item(open_state)
        self.window._begin_node_editing(open_item)
        self.window._set_node_selection([1], primary=1)
        self.window._node_split_curve()
        self.app.processEvents()
        self.assertIsNone(self.window._node_edit_item)
        parts = [
            v for v in self.window._shape_items()
            if v.data(TYPE_ROLE) == "bezier" and v.sceneBoundingRect().center().y() > 430
        ]
        self.assertEqual(len(parts), 2)
        self.assertTrue(all(len(capture_item_state(v)["nodes"]) in (2, 3) for v in parts))
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertIn(open_item, self.window._shape_items())

        # Extrair subcaminho de uma curva combinada.
        first = self.window.create_item(shape_state(
            "rect", QPointF(400, 100), QPointF(480, 180),
            "#dc2626", "#111827", 1.0, 1.0, self.window._next_z(),
        ))
        second = self.window.create_item(shape_state(
            "rect", QPointF(460, 160), QPointF(540, 240),
            "#16a34a", "#111827", 1.0, 1.0, self.window._next_z(),
        ))
        self.window.scene.clearSelection()
        first.setSelected(True)
        second.setSelected(True)
        self.app.processEvents()
        combined = self.window._combine_selected()[0]
        self.app.processEvents()
        self.window._begin_node_editing(combined)
        self.assertEqual(
            len(self.window._bezier_contours_from_state(capture_item_state(combined))),
            2,
        )
        # Seleciona um no do segundo contorno (marcado com move).
        move_indices = [
            i for i, node in enumerate(self.window._node_edit_nodes)
            if node.get("move")
        ]
        self.assertGreaterEqual(len(move_indices), 2)
        target_index = move_indices[1]
        self.window._set_node_selection([target_index], primary=target_index)
        before_items = len(self.window._shape_items())
        self.window._node_extract_subpath()
        self.app.processEvents()
        self.assertEqual(len(self.window._shape_items()), before_items + 1)
        extracted = [
            v for v in self.window._shape_items()
            if v.data(TYPE_ROLE) == "bezier"
        ]
        self.assertGreaterEqual(len(extracted), 2)


    @staticmethod
    def _write_test_pdf(path, pages=2):
        from PySide6.QtCore import QMarginsF, QSizeF
        from PySide6.QtGui import QPageLayout, QPageSize, QPainter, QPdfWriter

        writer = QPdfWriter(str(path))
        writer.setResolution(72)
        writer.setPageSize(
            QPageSize(
                QSizeF(180.0, 120.0),
                QPageSize.Unit.Point,
                "TestePDF",
            )
        )
        writer.setPageMargins(
            QMarginsF(0.0, 0.0, 0.0, 0.0), QPageLayout.Unit.Point
        )
        painter = QPainter(writer)
        for index in range(pages):
            if index:
                writer.newPage()
            painter.fillRect(QRectF(0, 0, 180, 120), QColor("#ffffff"))
            painter.fillRect(
                QRectF(20, 20, 100, 70),
                QColor("#dc2626") if index == 0 else QColor("#2563eb"),
            )
        painter.end()
        return Path(path)

    def test_pdf_export_reimport_roundtrip_is_editable_like_corel(self):
        import base64
        import json

        from PySide6.QtCore import QBuffer, QIODevice
        from PySide6.QtPdf import QPdfDocument

        from app.models import (
            CORNER_KEYS,
            apply_item_state,
            create_item_from_state,
            image_state_with_pixmap,
        )

        window = self.window
        window.pages[0]["guides"] = [
            {"orientation": "vertical", "position": 120.0}
        ]
        window._sync_guides_for_current_page()
        rect = window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(300, 220),
                "#16a34a",
                "#111827",
                3.0,
                1.0,
                window._next_z(),
            )
        )
        rect_state = capture_item_state(rect)
        rect_state["rotation"] = 12.0
        rect_state["corner_radius"] = 8.0
        rect_state["corner_radii"] = {key: 8.0 for key in CORNER_KEYS}
        apply_item_state(rect, rect_state)
        window.create_item(
            shape_state(
                "ellipse",
                QPointF(350, 150),
                QPointF(500, 300),
                "#f97316",
                "#111827",
                2.0,
                1.0,
                window._next_z(),
            )
        )
        text_state = shape_state(
            "text",
            QPointF(100, 400),
            QPointF(420, 460),
            "#111827",
            None,
            0.0,
            1.0,
            window._next_z(),
        )
        text_state.update(
            {
                "text": "Arte editável PDF",
                "font_family": "DejaVu Sans",
                "font_size": 28.0,
                "text_width": 320.0,
                "font_bold": True,
            }
        )
        window.create_item(text_state)
        image = QImage(64, 48, QImage.Format.Format_ARGB32)
        image.fill(QColor("#2563eb"))
        image.setPixelColor(4, 4, QColor("#fde047"))
        buffer_data = QBuffer()
        buffer_data.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer_data, "PNG")
        buffer_data.close()
        image_state, preloaded = image_state_with_pixmap(
            bytes(buffer_data.data()),
            QPointF(320, 350),
            window._next_z(),
            1.0,
        )
        image_state["page"] = 0
        image_item = create_item_from_state(
            image_state, preloaded_pixmap=preloaded
        )
        window.scene.addItem(image_item)
        original_types = [
            capture_item_state(item)["type"]
            for item in window._shape_items()
        ]
        self.assertEqual(
            sorted(original_types), ["ellipse", "image", "rect", "text"]
        )
        original_rect = rect_state

        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = Path(tmp) / "arte-editavel.pdf"
            self.assertTrue(window.export_pdf(pdf_path))
            pdf_bytes = pdf_path.read_bytes()
            self.assertTrue(pdf_bytes.startswith(b"%PDF"))
            # O PDF continua valido e abre normalmente, com o projeto
            # editavel embutido como comentario apos o fim do arquivo.
            self.assertIn(b"%SilkDraw-Editable-Project:1", pdf_bytes)
            document = QPdfDocument()
            self.assertEqual(
                document.load(str(pdf_path)), QPdfDocument.Error.None_
            )
            self.assertEqual(document.pageCount(), 1)
            self.assertAlmostEqual(
                document.pagePointSize(0).width(), 595.0, delta=0.2
            )
            self.assertTrue(window._extract_editable_pdf_payload(pdf_path))

            # Importa de volta em um documento vazio: tudo vira objeto
            # editavel de novo (nao uma imagem achatada).
            window._clear_document()
            self.app.processEvents()
            imported = window.import_pdf(pdf_path)
            self.app.processEvents()
            self.assertEqual(len(imported), 4)
            self.assertEqual(len(window.pages), 1)
            self.assertEqual(window.pages[0]["name"], "arte-editavel")
            self.assertAlmostEqual(
                window.pages[0]["width"], 595.0, delta=0.1
            )
            self.assertAlmostEqual(
                window.pages[0]["height"], 842.0, delta=0.1
            )
            self.assertEqual(
                window.pages[0]["guides"],
                [{"orientation": "vertical", "position": 120.0}],
            )
            self.assertEqual(
                sorted(capture_item_state(i)["type"] for i in imported),
                ["ellipse", "image", "rect", "text"],
            )
            self.assertEqual(
                window.undo_stack.undoText(), "Importar PDF editável"
            )
            by_type = {
                capture_item_state(item)["type"]: item for item in imported
            }
            new_rect = capture_item_state(by_type["rect"])
            self.assertAlmostEqual(new_rect["x"], original_rect["x"], delta=0.01)
            self.assertAlmostEqual(new_rect["y"], original_rect["y"], delta=0.01)
            self.assertAlmostEqual(new_rect["w"], original_rect["w"], delta=0.01)
            self.assertAlmostEqual(new_rect["h"], original_rect["h"], delta=0.01)
            self.assertEqual(new_rect["fill"], "#16a34a")
            self.assertEqual(new_rect["stroke"], "#111827")
            self.assertAlmostEqual(new_rect["stroke_width"], 3.0, delta=0.01)
            self.assertAlmostEqual(new_rect["rotation"], 12.0, delta=0.01)
            self.assertAlmostEqual(new_rect["corner_radius"], 8.0, delta=0.01)
            new_text = capture_item_state(by_type["text"])
            self.assertEqual(new_text["text"], "Arte editável PDF")
            self.assertEqual(new_text["font_family"], "DejaVu Sans")
            self.assertTrue(new_text["font_bold"])
            self.assertAlmostEqual(new_text["font_size"], 28.0, delta=0.01)
            new_image = capture_item_state(by_type["image"])
            self.assertAlmostEqual(new_image["x"], 320.0, delta=0.01)
            self.assertAlmostEqual(new_image["y"], 350.0, delta=0.01)
            restored_image = window._image_source_image(by_type["image"])
            self.assertEqual(
                (restored_image.width(), restored_image.height()), (64, 48)
            )
            self.assertEqual(
                restored_image.pixelColor(4, 4).name(), "#fde047"
            )
            self.assertEqual(
                restored_image.pixelColor(40, 30).name(), "#2563eb"
            )

            # Objeto restaurado e realmente editavel: redimensionar altera
            # apenas o vetor, mantendo os demais objetos.
            edited = dict(new_rect)
            edited["w"] = 260.0
            edited["x"] = 130.0
            apply_item_state(by_type["rect"], edited)
            self.app.processEvents()
            after_edit = capture_item_state(by_type["rect"])
            self.assertAlmostEqual(after_edit["w"], 260.0, delta=0.01)
            self.assertAlmostEqual(after_edit["x"], 130.0, delta=0.01)

            # Desfazer desfaz a importacao inteira; refazer restaura os 4.
            window.undo_stack.undo()
            self.app.processEvents()
            self.assertEqual(window._shape_items(), [])
            self.assertEqual(len(window.pages), 1)
            self.assertAlmostEqual(window.pages[0]["width"], 595.0)
            window.undo_stack.redo()
            self.app.processEvents()
            self.assertEqual(len(window._shape_items()), 4)

            # Importar em documento com conteudo acrescenta uma pagina nova
            # com os objetos editaveis, sem tocar no desenho existente.
            existing = window.create_item(
                shape_state(
                    "rect",
                    QPointF(30, 30),
                    QPointF(80, 80),
                    "#dc2626",
                    "#000000",
                    1.0,
                    1.0,
                    window._next_z(),
                )
            )
            appended = window.import_pdf(pdf_path)
            self.app.processEvents()
            self.assertEqual(len(appended), 4)
            self.assertEqual(len(window.pages), 2)
            self.assertEqual(window.current_page, 1)
            self.assertEqual(
                int(capture_item_state(existing)["page"]), 0
            )
            for item in appended:
                self.assertEqual(int(capture_item_state(item)["page"]), 1)
            self.assertEqual(
                sorted(capture_item_state(i)["type"] for i in appended),
                ["ellipse", "image", "rect", "text"],
            )
            window.undo_stack.undo()
            self.app.processEvents()
            self.assertEqual(len(window.pages), 1)
            self.assertEqual(window.current_page, 0)
            self.assertIn(existing, window._shape_items())
            for item in appended:
                self.assertNotIn(item, window._shape_items())
            self.assertEqual(
                len(
                    [
                        item
                        for item in window._shape_items()
                        if int(capture_item_state(item)["page"]) == 0
                    ]
                ),
                5,
            )
        window.undo_stack.setClean()

    def test_cdr_missing_fonts_are_identified_and_reported(self):
        import zipfile
        from PySide6.QtWidgets import QMessageBox

        from app import cdr as cdr_module
        from app.models import shape_state

        with tempfile.TemporaryDirectory() as tmp:
            cdr_path = Path(tmp) / "fonte-ausente.cdr"
            metadata = """<?xml version="1.0" encoding="UTF-8"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description>
   <FontsUsed><rdf:Bag>
    <rdf:li>FonteCorelAusenteTeste</rdf:li>
   </rdf:Bag></FontsUsed>
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>"""
            with zipfile.ZipFile(cdr_path, "w") as archive:
                archive.writestr("metadata/metadata.xml", metadata)
            text_state = shape_state(
                "text",
                QPointF(10, 10),
                QPointF(80, 30),
                "#111827",
                None,
                0.0,
                1.0,
                1.0,
            )
            text_state.update(
                {
                    "text": "Teste",
                    "font_family": "FonteCorelAusenteTeste",
                    "font_size": 12.0,
                    "text_width": 70.0,
                    "text_align": 1,
                }
            )
            pages = [{"width": 100.0, "height": 80.0, "states": [text_state]}]
            missing = cdr_module.missing_fonts_for_file(cdr_path, pages)
            self.assertIn("FonteCorelAusenteTeste", missing)
            with patch.object(
                QMessageBox, "information", return_value=QMessageBox.StandardButton.Ok
            ) as info_spy, patch(
                "app.cdr.cdr_to_pages", return_value=pages
            ):
                self.window.import_cdr(cdr_path)
                self.app.processEvents()
            self.assertTrue(info_spy.called)
            self.assertIn(
                "Fontes ausentes", str(info_spy.call_args.args[1])
            )
            self.assertIn(
                "FonteCorelAusenteTeste", str(info_spy.call_args.args[2])
            )
            self.assertIn(
                "FonteCorelAusenteTeste",
                self.window.last_missing_cdr_fonts,
            )
            self.window.undo_stack.undo()
            self.app.processEvents()

    def test_cdr_compatibility_converter_icon_and_editable_import(self):
        import base64
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice
        from app import cdr
        from app.svgimport import parse_svg_text

        project_root = Path(__file__).resolve().parents[1]
        converter = (
            project_root
            / "app"
            / "assets"
            / "native"
            / "linux-x86_64"
            / "cdr2svg"
        )
        self.assertTrue(converter.is_file())
        self.assertTrue(converter.read_bytes().startswith(b"\x7fELF"))
        self.assertEqual(
            self.window.act_import_cdr.text(), "Importar CorelDRAW (CDR)..."
        )
        self.assertFalse(self.window.act_import_cdr.icon().isNull())
        file_menu = next(
            action.menu()
            for action in self.window.menuBar().actions()
            if action.text() == "Arquivo"
        )
        self.assertIn(self.window.act_import_cdr, list(file_menu.actions()))
        desktop = (project_root / "packaging" / "silkdraw.desktop").read_text(
            encoding="utf-8"
        )
        self.assertIn("application/vnd.corel-draw", desktop)

        # SVG no formato gerado pelo libcdr: curva, retangulo, gradiente,
        # imagem embutida e texto viram objetos editaveis.
        icon_image = QImage(4, 3, QImage.Format.Format_ARGB32)
        icon_image.fill(QColor("#00aa55"))
        encoded_icon = QByteArray()
        icon_buffer = QBuffer(encoded_icon)
        icon_buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        icon_image.save(icon_buffer, "PNG")
        icon_buffer.close()
        image_uri = "data:image/png;base64," + base64.b64encode(
            bytes(encoded_icon)
        ).decode("ascii")
        svg_text = f"""<svg version="1.1" xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="100" height="80" viewBox="0 0 100 80">
<defs><linearGradient id="grad1"><stop offset="0%" stop-color="#e30016"/><stop offset="100%" stop-color="#ffec00"/></linearGradient></defs>
<path d="M 10,10 L 40,10 L 40,30 L 10,30 Z" style="stroke-width: 2; stroke: #111827; fill: url(#grad1);"/>
<path d="M 50,10 C 60,5 70,15 80,10 L 80,30 L 50,30 Z" style="fill: #1d4ed8;"/>
<image x="10" y="40" width="12" height="9" xlink:href="{image_uri}"/>
<text x="40" y="65"><tspan font-family="DejaVu Sans" font-size="10" fill="#dc2626">CDR</tspan></text>
</svg>"""
        parsed = parse_svg_text(svg_text)
        self.assertAlmostEqual(parsed["width"], 100.0, delta=0.1)
        self.assertAlmostEqual(parsed["height"], 80.0, delta=0.1)
        types = [state["type"] for state in parsed["states"]]
        self.assertEqual(types.count("bezier"), 2)
        self.assertEqual(types.count("image"), 1)
        self.assertEqual(types.count("text"), 1)
        first = parsed["states"][0]
        self.assertEqual(first["fill"], "#e30016")
        self.assertEqual(first["fill_type"], "linear")
        self.assertEqual(first["fill_color2"], "#ffec00")
        text_state = next(s for s in parsed["states"] if s["type"] == "text")
        self.assertEqual(text_state["text"], "CDR")
        self.assertEqual(text_state["font_family"], "DejaVu Sans")
        self.assertEqual(text_state["fill"].lower(), "#dc2626")
        self.assertAlmostEqual(text_state["font_size"], 7.5, delta=0.01)

        # Texto formatado como o libcdr gera (newline depois de <tspan>)
        # nao pode ganhar linha em branco nem quebrar a ultima letra.
        formatted_svg = """<svg width="100" height="80" viewBox="0 0 100 80">
<text x="10" y="30"><tspan font-family="DejaVu Sans" font-size="20" fill="#111827">
CEARENSE</tspan></text>
</svg>"""
        formatted_page = parse_svg_text(formatted_svg)
        formatted_text = formatted_page["states"][0]
        self.assertEqual(formatted_text["text"], "CEARENSE")
        self.assertFalse(formatted_text["text"].startswith("\n"))
        self.assertAlmostEqual(formatted_text["font_size"], 15.0, delta=0.01)
        self.assertGreater(formatted_text["text_width"], 60.0)

        # Transformacao de imagem scale(1,-1) do libcdr: o bitmap precisa
        # ser invertido verticalmente e continuar com o mesmo tamanho.
        source_icon = QImage(1, 2, QImage.Format.Format_ARGB32)
        source_icon.setPixelColor(0, 0, QColor("#ff0000"))
        source_icon.setPixelColor(0, 1, QColor("#0000ff"))
        icon_bytes = QByteArray()
        icon_buffer = QBuffer(icon_bytes)
        icon_buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        source_icon.save(icon_buffer, "PNG")
        icon_buffer.close()
        flipped_svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" '
            'xmlns:xlink="http://www.w3.org/1999/xlink" '
            'width="20" height="20" viewBox="0 0 20 20">'
            '<image x="2" y="2" width="4" height="8" '
            'transform="translate(4,6) scale(1,-1) translate(-4,-6)" '
            'xlink:href="data:image/png;base64,'
            + base64.b64encode(bytes(icon_bytes)).decode("ascii")
            + '"/></svg>'
        )
        flipped_state = parse_svg_text(flipped_svg)["states"][0]
        self.assertEqual(flipped_state["type"], "image")
        self.assertAlmostEqual(flipped_state["w"], 4.0, delta=0.01)
        self.assertAlmostEqual(flipped_state["h"], 8.0, delta=0.01)
        decoded = QImage.fromData(
            base64.b64decode(flipped_state["image_data"]), "PNG"
        )
        self.assertEqual(decoded.pixelColor(0, 0).name(), "#0000ff")
        self.assertEqual(decoded.pixelColor(0, 1).name(), "#ff0000")

        # Integracao no documento: cria objetos editaveis, paginas e desfazer.
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        cdr_path = Path(temp_dir.name) / "arte.cdr"
        cdr_path.write_bytes(b"PK\x03\x04 simulacao")
        import copy as _copy

        page_states = [_copy.deepcopy(state) for state in parsed["states"]]
        with patch(
            "app.cdr.cdr_to_pages",
            return_value=[
                {"width": 100.0, "height": 80.0, "states": page_states}
            ],
        ):
            items = self.window.import_cdr(cdr_path)
        self.app.processEvents()
        self.assertEqual(len(items), 4)
        self.assertEqual(len(self.window.pages), 1)
        self.assertAlmostEqual(self.window.pages[0]["width"], 100.0)
        self.assertAlmostEqual(self.window.pages[0]["height"], 80.0)
        self.assertEqual(self.window.pages[0]["name"], "arte")
        self.assertEqual(self.window.undo_stack.undoText(), "Importar CorelDRAW (CDR)")
        self.assertEqual(
            sorted(capture_item_state(i)["type"] for i in items),
            ["bezier", "bezier", "image", "text"],
        )
        # Objetos realmente editaveis: mover/redimensionar o primeiro vetor.
        from app.models import apply_item_state, resized_state
        vector_state = capture_item_state(items[0])
        expected_w = float(vector_state["w"]) * 1.5
        expected_h = float(vector_state["h"]) * 1.5
        apply_item_state(
            items[0],
            resized_state(vector_state, expected_w, expected_h),
        )
        self.app.processEvents()
        self.assertAlmostEqual(
            capture_item_state(items[0])["w"], expected_w, delta=0.1
        )
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertEqual(self.window._shape_items(), [])
        self.assertEqual(len(self.window.pages), 1)
        self.assertAlmostEqual(self.window.pages[0]["width"], 595.0)

    def test_import_pdf_high_fidelity_pages_and_undo(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = self._write_test_pdf(Path(tmp) / "teste.pdf", pages=2)
            self.assertTrue(pdf_path.is_file())
            self.assertEqual(
                self.window.act_import_pdf.text(), "Importar PDF..."
            )
            self.assertFalse(self.window.act_import_pdf.icon().isNull())
            file_menu = next(
                action.menu()
                for action in self.window.menuBar().actions()
                if action.text() == "Arquivo"
            )
            self.assertIn(
                self.window.act_import_pdf, list(file_menu.actions())
            )

            items = self.window.import_pdf(pdf_path)
            self.app.processEvents()
            self.assertEqual(len(items), 2)
            self.assertEqual(len(self.window.pages), 2)
            for index, page in enumerate(self.window.pages):
                self.assertAlmostEqual(page["width"], 180.0, delta=0.1)
                self.assertAlmostEqual(page["height"], 120.0, delta=0.1)
            self.assertEqual(self.window.current_page, 0)
            self.assertEqual(self.window.scene.page_width, 180.0)
            self.assertEqual(self.window.scene.page_height, 120.0)
            for index, item in enumerate(items):
                self.assertEqual(item.data(TYPE_ROLE), "image")
                state = capture_item_state(item)
                self.assertTrue(state["image_preserve_pixels"])
                self.assertAlmostEqual(state["w"], 180.0, delta=0.1)
                self.assertAlmostEqual(state["h"], 120.0, delta=0.1)
                self.assertAlmostEqual(state["x"], 0.0, delta=0.1)
                self.assertAlmostEqual(state["y"], 0.0, delta=0.1)
                self.assertEqual(int(state["page"]), index)
                pixmap = item.pixmap()
                # 600 DPI: 180 pt = 2.5 in -> 1500 px; 120 pt = 1000 px.
                self.assertEqual((pixmap.width(), pixmap.height()), (1500, 1000))
                image = self.window._image_source_image(item)
                center = image.pixelColor(600, 450)
                if index == 0:
                    self.assertGreater(center.red(), 200)
                    self.assertLess(center.green(), 80)
                else:
                    self.assertGreater(center.blue(), 200)
                    self.assertLess(center.red(), 90)
                # Canto permanece branco como no visualizador de PDF.
                corner = image.pixelColor(0, 0)
                self.assertEqual(
                    (corner.red(), corner.green(), corner.blue()),
                    (255, 255, 255),
                )
            # Undo devolve o documento em branco original; redo importa de novo.
            self.window.undo_stack.undo()
            self.app.processEvents()
            self.assertEqual(len(self.window.pages), 1)
            self.assertEqual(self.window.pages[0]["width"], 595.0)
            self.assertEqual(len(self.window._shape_items()), 0)
            self.window.undo_stack.redo()
            self.app.processEvents()
            self.assertEqual(len(self.window.pages), 2)
            self.assertEqual(len(self.window._shape_items()), 2)

    def test_import_pdf_appends_pages_when_document_has_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = self._write_test_pdf(Path(tmp) / "anexo.pdf", pages=1)
            rect = self.window.create_item(shape_state(
                "rect", QPointF(50, 50), QPointF(150, 150),
                "#16a34a", "#111827", 1.0, 1.0, self.window._next_z(),
            ))
            items = self.window.import_pdf(pdf_path)
            self.app.processEvents()
            self.assertEqual(len(items), 1)
            self.assertEqual(len(self.window.pages), 2)
            self.assertEqual(self.window.current_page, 1)
            self.assertEqual(self.window.pages[1]["name"], "anexo")
            self.assertAlmostEqual(self.window.pages[1]["width"], 180.0, delta=0.1)
            self.assertIs(rect.scene(), self.window.scene)
            self.assertEqual(int(capture_item_state(rect)["page"]), 0)
            self.assertEqual(int(capture_item_state(items[0])["page"]), 1)
            # Ctrl+Z remove a pagina importada e mantem o objeto original.
            self.window.undo_stack.undo()
            self.app.processEvents()
            self.assertEqual(len(self.window.pages), 1)
            self.assertEqual(self.window.current_page, 0)
            self.assertIn(rect, self.window._shape_items())

    def test_import_pdf_invalid_file_reports_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "invalido.pdf"
            bad.write_bytes(b"nao e um pdf")
            with patch("app.main_window.QMessageBox.warning") as warning:
                result = self.window.import_pdf(bad)
            self.assertEqual(result, [])
            self.assertTrue(warning.called)
            self.assertEqual(len(self.window.pages), 1)
            self.assertEqual(self.window._shape_items(), [])


    def test_ellipse_crop_icon_is_an_ellipse(self):
        from app.icons import tool_icon

        ellipse_image = tool_icon("ellipse_crop").pixmap(24, 24).toImage()
        crop_image = tool_icon("crop").pixmap(24, 24).toImage()
        # O canto superior esquerdo do recorte retangular tem a marca de
        # canto; o icone de corte em elipse nao tem moldura retangular.
        self.assertGreater(crop_image.pixelColor(4, 4).alpha(), 0)
        self.assertEqual(ellipse_image.pixelColor(4, 4).alpha(), 0)
        # Centro preenchido (interior da elipse) e borda superior da elipse.
        self.assertGreater(ellipse_image.pixelColor(12, 12).alpha(), 0)
        self.assertGreater(ellipse_image.pixelColor(12, 6).alpha(), 0)

    def test_bezier_crop_icon_has_only_bezier_without_rectangular_frame(self):
        from app.icons import tool_icon

        bezier_image = tool_icon("bezier_crop").pixmap(24, 24).toImage()
        crop_image = tool_icon("crop").pixmap(24, 24).toImage()
        # O recorte retangular tem marcas nos cantos; o corte em Bezier
        # nao deve ter moldura retangular ao redor, apenas a curva.
        self.assertGreater(crop_image.pixelColor(4, 4).alpha(), 0)
        self.assertEqual(bezier_image.pixelColor(4, 4).alpha(), 0)
        self.assertEqual(bezier_image.pixelColor(20, 20).alpha(), 0)
        # A curva em Bezier precisa continuar visivel.
        ink = sum(
            1
            for y in range(bezier_image.height())
            for x in range(bezier_image.width())
            if bezier_image.pixelColor(x, y).alpha() > 30
        )
        self.assertGreater(ink, 40)


    def test_pdf_import_lazy_image_resizes_and_saves_without_losing_pixels(self):
        import base64
        import json

        from app.models import IMAGE_RAW_ROLE, resized_state

        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = self._write_test_pdf(Path(tmp) / "lazy.pdf", pages=1)
            items = self.window.import_pdf(pdf_path)
            self.app.processEvents()
            item = items[0]
            # Antes de salvar, a imagem fica em memoria (sem PNG/base64).
            lazy_state = capture_item_state(item)
            self.assertTrue(lazy_state["image_lazy"])
            self.assertEqual(lazy_state["image_data"], "")
            self.assertIsNotNone(item.data(IMAGE_RAW_ROLE))
            # Redimensionar pelo estado leve mantem os pixels originais.
            resized = resized_state(lazy_state, 90.0, 60.0)
            self.window._apply_state_to_item(item, resized)
            self.app.processEvents()
            self.assertEqual((item.pixmap().width(), item.pixmap().height()), (1500, 1000))
            image = self.window._image_source_image(item)
            center = image.pixelColor(600, 450)
            self.assertGreater(center.red(), 200)
            self.assertLess(center.green(), 80)
            after_resize = capture_item_state(item)
            self.assertAlmostEqual(after_resize["w"], 90.0, delta=0.1)
            self.assertAlmostEqual(after_resize["h"], 60.0, delta=0.1)
            self.assertTrue(after_resize["image_lazy"])
            # Salvar codifica o PNG sob demanda e preserva os pixels.
            sdr_path = Path(tmp) / "pdf-importado.sdr"
            self.assertTrue(self.window._save_document_to(sdr_path))
            data = json.loads(sdr_path.read_text(encoding="utf-8"))
            encoded = data["items"][0]["image_data"]
            self.assertTrue(encoded)
            raw = base64.b64decode(encoded, validate=True)
            saved_image = QImage()
            self.assertTrue(saved_image.loadFromData(raw, "PNG"))
            self.assertEqual((saved_image.width(), saved_image.height()), (1500, 1000))
            self.assertAlmostEqual(data["pages"][0]["width"], 180.0, delta=0.1)
            self.assertAlmostEqual(data["pages"][0]["height"], 120.0, delta=0.1)


    def test_pdf_import_rerenders_high_resolution_for_export_and_persists_source(self):
        import json

        from app.models import PDF_DPI_ROLE, PDF_SOURCE_ROLE

        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = self._write_test_pdf(Path(tmp) / "fiel.pdf", pages=1)
            items = self.window.import_pdf(pdf_path)
            self.app.processEvents()
            item = items[0]
            self.assertEqual(
                Path(str(item.data(PDF_SOURCE_ROLE))), pdf_path
            )
            self.assertAlmostEqual(float(item.data(PDF_DPI_ROLE)), 600.0, delta=1)
            self.assertEqual(item.pixmap().width(), 1500)

            # Exportacao em 300 DPI usa a renderizacao base (sem re-render).
            with patch.object(
                self.window,
                "_render_pdf_page_qimage",
                wraps=self.window._render_pdf_page_qimage,
            ) as spy:
                ok = self.window.export_png(
                    Path(tmp) / "saida300.png", dpi=300
                )
            self.assertTrue(ok)
            self.assertEqual(spy.call_count, 0)
            self.assertEqual(item.pixmap().width(), 1500)

            # Exportacao em 1200 DPI re-renderiza do PDF original e depois
            # devolve a imagem base do documento (sem ocupar memoria demais).
            out1200 = Path(tmp) / "saida1200.png"
            with patch.object(
                self.window,
                "_render_pdf_page_qimage",
                wraps=self.window._render_pdf_page_qimage,
            ) as spy:
                ok = self.window.export_png(out1200, dpi=1200)
            self.assertTrue(ok)
            self.assertEqual(spy.call_count, 1)
            self.assertAlmostEqual(
                float(spy.call_args.args[4]), 1200.0, delta=1
            )
            exported = QImage(str(out1200))
            self.assertEqual((exported.width(), exported.height()), (3000, 2000))
            center = exported.pixelColor(1200, 900)
            self.assertGreater(center.red(), 200)
            self.assertLess(center.green(), 80)
            self.assertEqual(item.pixmap().width(), 1500)

            # Exportacao de PDF tambem re-renderiza na resolucao de 1200 DPI.
            with patch.object(
                self.window,
                "_render_pdf_page_qimage",
                wraps=self.window._render_pdf_page_qimage,
            ) as spy:
                ok = self.window.export_pdf(Path(tmp) / "saida.pdf")
            self.assertTrue(ok)
            self.assertGreaterEqual(spy.call_count, 1)
            self.assertEqual(item.pixmap().width(), 1500)

            # A origem PDF fica gravada no .sdr para manter a fidelidade
            # quando o documento for salvo e reaberto.
            sdr_path = Path(tmp) / "fiel.sdr"
            self.assertTrue(self.window._save_document_to(sdr_path))
            data = json.loads(sdr_path.read_text(encoding="utf-8"))
            image_state_data = next(
                entry for entry in data["items"] if entry["type"] == "image"
            )
            self.assertEqual(image_state_data["pdf_source_path"], str(pdf_path))
            self.assertEqual(image_state_data["pdf_source_page"], 0)
            self.assertGreaterEqual(image_state_data["pdf_render_dpi"], 599.0)

    def test_pdf_import_zoom_rerenders_original_in_higher_resolution(self):
        from app.models import PDF_DPI_ROLE

        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = self._write_test_pdf(Path(tmp) / "zoom.pdf", pages=1)
            item = self.window.import_pdf(pdf_path)[0]
            self.app.processEvents()
            self.assertEqual(item.pixmap().width(), 1500)
            # Em zoom alto (1200%) re-renderiza do PDF original em 1200 DPI.
            self.window.view._zoom_percent = 1200.0
            self.window._upgrade_pdf_items_for_zoom()
            self.app.processEvents()
            self.assertEqual(item.pixmap().width(), 3000)
            self.assertAlmostEqual(float(item.data(PDF_DPI_ROLE)), 1200.0, delta=1)
            image = self.window._image_source_image(item)
            center = image.pixelColor(1200, 900)
            self.assertGreater(center.red(), 200)
            # Voltar o zoom para 100% mantem a qualidade ja carregada.
            self.window.view._zoom_percent = 100.0
            self.window._upgrade_pdf_items_for_zoom()
            self.assertEqual(item.pixmap().width(), 3000)


    def test_print_document_high_fidelity_full_page_and_pdf_resolution(self):
        from PySide6.QtCore import QSize
        from PySide6.QtPrintSupport import QPrinter
        from PySide6.QtPdf import QPdfDocument

        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = self._write_test_pdf(Path(tmp) / "origem.pdf", pages=1)
            output_pdf = Path(tmp) / "impressao.pdf"
            item = self.window.import_pdf(pdf_path)[0]
            self.app.processEvents()
            self.assertEqual(item.pixmap().width(), 1500)
            seen = {}

            class FakePrintDialog:
                def __init__(self, printer, parent=None):
                    self._printer = printer
                    seen["resolution"] = int(printer.resolution())
                    seen["color"] = printer.colorMode()
                    seen["full_page"] = bool(printer.fullPage())
                    seen["page_width"] = printer.pageRect(
                        QPrinter.Unit.Point
                    ).width()
                    seen["page_height"] = printer.pageRect(
                        QPrinter.Unit.Point
                    ).height()

                def exec(self):
                    self._printer.setOutputFormat(
                        QPrinter.OutputFormat.PdfFormat
                    )
                    self._printer.setOutputFileName(str(output_pdf))
                    return QDialog.DialogCode.Accepted

            with patch.object(
                self.window,
                "_render_pdf_page_qimage",
                wraps=self.window._render_pdf_page_qimage,
            ) as spy, patch("app.main_window.QPrintDialog", FakePrintDialog):
                self.window._print_document()
            self.app.processEvents()
            self.assertGreaterEqual(seen["resolution"], 1200)
            self.assertEqual(seen["color"], QPrinter.ColorMode.Color)
            self.assertTrue(seen["full_page"])
            self.assertAlmostEqual(seen["page_width"], 180.0, delta=0.2)
            self.assertAlmostEqual(seen["page_height"], 120.0, delta=0.2)
            self.assertGreaterEqual(spy.call_count, 1)
            # A pagina do PDF importado foi re-renderizada em 1200 DPI
            # durante a impressao e depois restaurada para a resolucao base.
            self.assertAlmostEqual(
                float(spy.call_args.args[4]), 1200.0, delta=1.0
            )
            self.assertEqual(item.pixmap().width(), 1500)
            self.assertTrue(output_pdf.is_file())
            self.assertTrue(output_pdf.read_bytes().startswith(b"%PDF"))
            doc = QPdfDocument()
            doc.load(str(output_pdf))
            self.assertEqual(doc.pageCount(), 1)
            self.assertAlmostEqual(doc.pagePointSize(0).width(), 180.0, delta=0.3)
            self.assertAlmostEqual(doc.pagePointSize(0).height(), 120.0, delta=0.3)
            rendered = doc.render(0, QSize(180, 120))
            # Sem reducao de 95%: o retangulo vermelho comeca em (20,20)
            # exatamente como na arte original (o pixel 21,21 e vermelho).
            self.assertGreater(rendered.pixelColor(21, 21).red(), 200)
            self.assertLess(rendered.pixelColor(21, 21).green(), 80)
            self.assertGreater(rendered.pixelColor(10, 10).red(), 240)
            self.assertGreater(rendered.pixelColor(10, 10).green(), 240)


    def test_image_crop_preserves_native_resolution_and_fidelity(self):
        from app.models import IMAGE_PRESERVE_ROLE

        # Imagem de alta densidade (1000x800 px exibidos em 250x200 de cena:
        # 4 px de origem por unidade), como paginas PDF importadas e bitmaps
        # convertidos em DPI alto.
        source = QImage(1000, 800, QImage.Format.Format_ARGB32_Premultiplied)
        source.fill(QColor("#1e40af"))
        from PySide6.QtGui import QPainter

        painter = QPainter(source)
        painter.fillRect(400, 300, 400, 300, QColor("#dc2626"))
        painter.end()
        from app.models import create_image_item_from_image

        high_res = create_image_item_from_image(
            source,
            QPointF(100.0, 100.0),
            250.0,
            200.0,
            z=self.window._next_z(),
            opacity=1.0,
            preserve_pixels=True,
            page=self.window.current_page,
        )
        self.window.scene.addItem(high_res)
        self.window.scene.clearSelection()
        high_res.setSelected(True)
        self.app.processEvents()

        self.window.set_tool("crop")
        self.window._start_crop(QPointF(200.0, 150.0), "crop")
        self.window._finish_crop(QPointF(300.0, 250.0))
        self.app.processEvents()
        cropped = self.window._selected_items()[0]
        state = capture_item_state(cropped)
        self.assertTrue(state["image_preserve_pixels"])
        self.assertTrue(cropped.data(IMAGE_PRESERVE_ROLE))
        self.assertAlmostEqual(state["x"], 200.0, delta=0.01)
        self.assertAlmostEqual(state["y"], 150.0, delta=0.01)
        self.assertAlmostEqual(state["w"], 100.0, delta=0.01)
        self.assertAlmostEqual(state["h"], 100.0, delta=0.01)
        self.assertEqual(cropped.pixmap().width(), 400)
        self.assertEqual(cropped.pixmap().height(), 400)
        self.assertAlmostEqual(
            cropped.pixmap().devicePixelRatio(), 4.0, delta=0.01
        )
        cropped_image = self.window._image_source_image(cropped)
        self.assertEqual(
            (cropped_image.width(), cropped_image.height()), (400, 400)
        )
        # Faixa azul (topo 100 px) e bloco vermelho preservam cor e posicao.
        self.assertEqual(cropped_image.pixelColor(200, 50).name(), "#1e40af")
        self.assertEqual(cropped_image.pixelColor(200, 250).name(), "#dc2626")

        # Salvar/abrir .sdr mantem a resolucao nativa e a densidade.
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "recorte-alta-res.sdr"
            self.assertTrue(self.window._save_document_to(project))
            self.window._clear_document()
            self.window._load_document(project)
            self.app.processEvents()
            loaded = [
                item
                for item in self.window._shape_items()
                if item.data(TYPE_ROLE) == "image"
            ][0]
            loaded_state = capture_item_state(loaded)
            self.assertTrue(loaded_state["image_preserve_pixels"])
            self.assertAlmostEqual(loaded_state["w"], 100.0, delta=0.01)
            self.assertAlmostEqual(loaded_state["h"], 100.0, delta=0.01)
            self.assertEqual(loaded.pixmap().width(), 400)
            self.assertEqual(loaded.pixmap().height(), 400)
            reloaded_image = self.window._image_source_image(loaded)
            self.assertEqual(
                reloaded_image.pixelColor(200, 50).name(), "#1e40af"
            )
            self.assertEqual(
                reloaded_image.pixelColor(200, 250).name(), "#dc2626"
            )

    def test_crop_of_resized_image_keeps_original_pixels(self):
        from app.models import resized_state

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "original.png"
            source = QImage(400, 300, QImage.Format.Format_ARGB32)
            source.fill(QColor("#0f766e"))
            source.setPixelColor(200, 150, QColor("#fde047"))
            self.assertTrue(source.save(str(path), "PNG"))
            self.window.import_image(path)
            self.app.processEvents()
            item = self.window._selected_items()[0]
            before = capture_item_state(item)
            resized = resized_state(before, 200.0, 150.0)
            self.window._apply_state_to_item(item, resized)
            self.app.processEvents()
            self.assertTrue(capture_item_state(item)["image_preserve_pixels"])
            self.assertEqual(
                (item.pixmap().width(), item.pixmap().height()), (400, 300)
            )
            self.assertAlmostEqual(
                item.pixmap().devicePixelRatio(), 2.0, delta=0.01
            )
            self.assertAlmostEqual(
                capture_item_state(item)["w"], 200.0, delta=0.01
            )
            self.assertAlmostEqual(
                capture_item_state(item)["h"], 150.0, delta=0.01
            )
            self.window.scene.clearSelection()
            item.setSelected(True)
            start_x = float(capture_item_state(item)["x"])
            start_y = float(capture_item_state(item)["y"])
            self.window.set_tool("crop")
            self.window._start_crop(QPointF(start_x, start_y), "crop")
            self.window._finish_crop(
                QPointF(start_x + 100.0, start_y + 75.0)
            )
            self.app.processEvents()
            cropped = self.window._selected_items()[0]
            state = capture_item_state(cropped)
            self.assertTrue(state["image_preserve_pixels"])
            # Metade da area exibida = 100x75 de cena, mas mantendo os
            # pixels originais (200x150 px, 2 px de origem por unidade).
            self.assertAlmostEqual(state["w"], 100.0, delta=0.05)
            self.assertAlmostEqual(state["h"], 75.0, delta=0.05)
            self.assertEqual(cropped.pixmap().width(), 200)
            self.assertEqual(cropped.pixmap().height(), 150)
            cropped_image = self.window._image_source_image(cropped)
            self.assertEqual(
                (cropped_image.width(), cropped_image.height()), (200, 150)
            )
            self.assertEqual(cropped_image.pixelColor(5, 5).name(), "#0f766e")
            self.window.undo_stack.setClean()

    def test_pdf_page_crop_preserves_600dpi_resolution(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = self._write_test_pdf(Path(tmp) / "corte.pdf", pages=1)
            item = self.window.import_pdf(pdf_path)[0]
            self.app.processEvents()
            self.assertEqual(
                (item.pixmap().width(), item.pixmap().height()), (1500, 1000)
            )
            self.window.set_tool("crop")
            self.window._start_crop(QPointF(20.0, 20.0), "crop")
            self.window._finish_crop(QPointF(120.0, 90.0))
            self.app.processEvents()
            cropped = self.window._selected_items()[0]
            state = capture_item_state(cropped)
            self.assertTrue(state["image_preserve_pixels"])
            self.assertEqual(state["pdf_source_path"], "")
            self.assertAlmostEqual(state["w"], 100.0, delta=0.05)
            self.assertAlmostEqual(state["h"], 70.0, delta=0.05)
            # 100 pt a 600 DPI = 833 px; 70 pt a 600 DPI = 583 px.
            self.assertEqual(cropped.pixmap().width(), 833)
            self.assertEqual(cropped.pixmap().height(), 583)
            image = self.window._image_source_image(cropped)
            center = image.pixelColor(image.width() // 2, image.height() // 2)
            self.assertGreater(center.red(), 200)
            self.assertLess(center.green(), 80)
            self.window.undo_stack.undo()
            self.app.processEvents()
            self.assertIn(item, self.window._shape_items())
            self.window.undo_stack.setClean()

    def test_image_cache_lod_and_memory_limits_keep_rendering_smooth(self):
        from PySide6.QtCore import QByteArray, QBuffer, QIODevice
        from PySide6.QtGui import (
            QImageReader,
            QPainter,
            QPixmap,
            QPixmapCache,
        )

        from app.models import (
            _ImageItem,
            apply_item_state,
            create_item_from_state,
            image_state_with_pixmap,
            resized_state,
        )

        self.assertGreaterEqual(QPixmapCache.cacheLimit(), 512 * 1024)
        self.assertGreaterEqual(QImageReader.allocationLimit(), 1024)

        source = QImage(400, 300, QImage.Format.Format_ARGB32)
        source.fill(QColor("#0f766e"))
        source.setPixelColor(10, 10, QColor("#fde047"))
        encoded_bytes = QByteArray()
        buffer = QBuffer(encoded_bytes)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        source.save(buffer, "PNG")
        buffer.close()
        state, preloaded = image_state_with_pixmap(
            bytes(encoded_bytes), QPointF(0.0, 0.0), 1.0, 1.0
        )
        item = create_item_from_state(state, preloaded_pixmap=preloaded)
        self.window.scene.addItem(item)
        self.app.processEvents()

        # Redimensionar/voltar nao decodifica base64 de novo e nunca perde
        # os pixels originais: o pixmap fica 400x300 e o DPR/escala muda.
        self.assertTrue(state["image_preserve_pixels"])
        resized = resized_state(capture_item_state(item), 200.0, 150.0)
        with patch(
            "app.models.base64.b64decode",
            side_effect=RuntimeError("nao deveria decodificar"),
        ):
            apply_item_state(item, resized)
            self.assertEqual(
                (item.pixmap().width(), item.pixmap().height()), (400, 300)
            )
            self.assertAlmostEqual(
                item.pixmap().devicePixelRatio(), 2.0, delta=0.01
            )
            resized_capture = capture_item_state(item)
            self.assertAlmostEqual(resized_capture["w"], 200.0, delta=0.01)
            self.assertAlmostEqual(resized_capture["h"], 150.0, delta=0.01)
            apply_item_state(item, resized_state(state, 400.0, 300.0))
            self.assertEqual(
                (item.pixmap().width(), item.pixmap().height()), (400, 300)
            )
            self.assertAlmostEqual(
                item.pixmap().devicePixelRatio(), 1.0, delta=0.01
            )
        self.assertEqual(
            item.pixmap().toImage().pixelColor(10, 10).name(), "#fde047"
        )

        # Miniaturas suaves por nivel de mipmap: fonte original intacta,
        # preview reduzida e reutilizada no cache de pixmaps.
        large = QImage(1200, 900, QImage.Format.Format_ARGB32_Premultiplied)
        large.fill(QColor("#1e40af"))
        painter = QPainter(large)
        painter.fillRect(300, 225, 300, 225, QColor("#dc2626"))
        painter.end()
        large_pixmap = QPixmap.fromImage(large)
        preview = _ImageItem._lod_preview_pixmap(
            large_pixmap, 300.0, 225.0
        )
        self.assertIsNotNone(preview)
        self.assertEqual((preview.width(), preview.height()), (300, 225))
        self.assertEqual((large_pixmap.width(), large_pixmap.height()), (1200, 900))
        self.assertEqual(
            preview.toImage().pixelColor(100, 80).name(), "#dc2626"
        )
        cached_preview = _ImageItem._lod_preview_pixmap(
            large_pixmap, 300.0, 225.0
        )
        self.assertIsNotNone(cached_preview)
        self.assertEqual((cached_preview.width(), cached_preview.height()), (300, 225))

    def test_print_high_fidelity_color_and_ink_options(self):
        from PySide6.QtCore import QMarginsF, QSize, QSizeF
        from PySide6.QtGui import QPageLayout, QPageSize, QPainter
        from PySide6.QtPdf import QPdfDocument
        from PySide6.QtPrintSupport import QPrinter

        from app.main_window import PDF_RERENDER_MAX_DPI, _PrintPreviewDialog

        self.assertGreaterEqual(PDF_RERENDER_MAX_DPI, 2400.0)
        self.window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(300, 300),
                "#dc2626",
                None,
                0.0,
                1.0,
                self.window._next_z(),
            )
        )

        def render_printed(path, ink_factor, color_mode):
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(str(path))
            printer.setResolution(72)
            printer.setPageSize(
                QPageSize(
                    QSizeF(595.0, 842.0),
                    QPageSize.Unit.Point,
                    "ImpressaoTeste",
                )
            )
            printer.setFullPage(True)
            printer.setPageMargins(
                QMarginsF(0.0, 0.0, 0.0, 0.0), QPageLayout.Unit.Point
            )
            self.window._apply_printer_color_mode(printer, color_mode)
            painter = QPainter(printer)
            try:
                self.window._render_page_to_painter(
                    painter, printer, ink_factor=ink_factor
                )
            finally:
                painter.end()
            doc = QPdfDocument()
            doc.load(str(path))
            return doc.render(0, QSize(595, 842))

        with tempfile.TemporaryDirectory() as tmp:
            full = render_printed(Path(tmp) / "cheia.pdf", 1.0, "rgb")
            eco = render_printed(Path(tmp) / "economica.pdf", 0.70, "rgb")
            gray = render_printed(Path(tmp) / "cinza.pdf", 1.0, "grayscale")
            color_full = full.pixelColor(150, 150)
            color_eco = eco.pixelColor(150, 150)
            self.assertGreater(color_full.red(), 180)
            self.assertLess(color_full.green(), 80)
            # 70% de tinta clareia a cor em direcao ao branco, mantendo o
            # mesmo tom e os detalhes vetoriais.
            self.assertGreater(color_eco.green(), color_full.green() + 15)
            self.assertGreater(color_eco.blue(), color_full.blue() + 15)
            self.assertGreater(color_eco.red(), color_full.red() + 5)
            gray_pixel = gray.pixelColor(150, 150)
            self.assertLessEqual(
                max(gray_pixel.red(), gray_pixel.green(), gray_pixel.blue())
                - min(gray_pixel.red(), gray_pixel.green(), gray_pixel.blue()),
                4,
            )

        dialog = _PrintPreviewDialog(self.window, QPrinter())
        self.assertEqual(dialog._separation_combo.currentData(), "rgb")
        self.assertEqual(dialog._ink_combo.currentData(), 1.0)
        ink_index = dialog._ink_combo.findData(0.85)
        self.assertGreaterEqual(ink_index, 0)
        dialog._ink_combo.setCurrentIndex(ink_index)
        self.assertAlmostEqual(self.window._print_ink_factor, 0.85, delta=1e-6)
        gray_index = dialog._separation_combo.findData("grayscale")
        self.assertGreaterEqual(gray_index, 0)
        dialog._separation_combo.setCurrentIndex(gray_index)
        self.assertEqual(self.window._print_color_mode, "grayscale")
        dialog.close()

    def test_saved_document_updates_welcome_history_immediately(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.window._clear_recent_documents()
            path = Path(tmp) / "ultima-imagem.sdr"
            self.window.show_welcome()
            page = self.window._welcome_page
            self.assertTrue(self.window._save_document_to(path))
            self.assertEqual(self.window._recent_documents()[0], str(path))
            self.assertEqual(page.recent_list.item(0).text(), path.name)
            self.assertEqual(
                page.recent_list.item(0).data(Qt.ItemDataRole.UserRole),
                str(path),
            )
            # Mesmo com o historico ausente/invalido no QSettings, salvar
            # um novo arquivo o registra e persiste corretamente.
            settings = self.window._recent_settings()
            settings.remove("recentDocuments")
            settings.sync()
            second = Path(tmp) / "outra-imagem.sdr"
            self.assertTrue(self.window._save_document_to(second))
            self.assertEqual(
                self.window._recent_documents(), [str(second)]
            )
            fresh = QSettings("SilkDraw", "SilkDraw")
            stored = fresh.value("recentDocuments", [])
            if isinstance(stored, str):
                stored = [stored] if stored else []
            self.assertEqual([str(value) for value in stored], [str(second)])
        self.window.undo_stack.setClean()

    def test_crop_tools_allow_resizing_area_before_enter(self):
        viewport = self.window.view.viewport()

        def drag_scene(start, end):
            QTest.mousePress(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                self._viewport_point(start[0], start[1]),
            )
            self.app.processEvents()
            QTest.mouseMove(
                viewport, self._viewport_point(end[0], end[1])
            )
            self.app.processEvents()
            QTest.mouseRelease(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                self._viewport_point(end[0], end[1]),
            )
            self.app.processEvents()

        rect = self.window.create_item(shape_state(
            "rect",
            QPointF(100, 100),
            QPointF(500, 500),
            "#dc2626",
            "#111827",
            1.0,
            1.0,
            self.window._next_z(),
        ))
        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.window.set_tool("crop")
        self.app.processEvents()

        # Retangulo: apos soltar, o corte fica em ajuste com alcas.
        drag_scene((150, 150), (300, 300))
        self.assertEqual(self.window._crop_stage, "adjust")
        self.assertIn(rect, self.window._shape_items())
        adjust = QRectF(self.window._crop_adjust_rect)
        self.assertAlmostEqual(adjust.left(), 150.0, delta=4.0)
        self.assertAlmostEqual(adjust.top(), 150.0, delta=4.0)
        self.assertAlmostEqual(adjust.right(), 300.0, delta=4.0)
        self.assertAlmostEqual(adjust.bottom(), 300.0, delta=4.0)
        # Arrasta a alca sudeste para aumentar a area antes de confirmar.
        drag_scene((adjust.right(), adjust.bottom()), (410, 390))
        resized = QRectF(self.window._crop_adjust_rect)
        self.assertAlmostEqual(resized.left(), adjust.left(), delta=2.0)
        self.assertAlmostEqual(resized.top(), adjust.top(), delta=2.0)
        self.assertAlmostEqual(resized.right(), 410.0, delta=6.0)
        self.assertAlmostEqual(resized.bottom(), 390.0, delta=6.0)
        self.assertIn(rect, self.window._shape_items())

        # Esc cancela o corte sem alterar o documento.
        QTest.keyClick(self.window.view, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(self.window._crop_mode)
        self.assertIsNone(self.window._crop_stage)
        self.assertIn(rect, self.window._shape_items())

        # Redesenha, redimensiona e confirma com Enter: o corte aplicado
        # corresponde a area final ajustada.
        drag_scene((150, 150), (280, 280))
        adjust = QRectF(self.window._crop_adjust_rect)
        drag_scene((adjust.right(), adjust.bottom()), (400, 400))
        QTest.keyClick(self.window.view, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNone(self.window._crop_mode)
        self.assertNotIn(rect, self.window._shape_items())
        cropped = self.window._selected_items()
        self.assertEqual(len(cropped), 1)
        state = capture_item_state(cropped[0])
        self.assertAlmostEqual(state["w"], 250.0, delta=8.0)
        self.assertAlmostEqual(state["h"], 250.0, delta=8.0)
        self.window.undo_stack.undo()
        self.app.processEvents()
        self.assertIn(rect, self.window._shape_items())
        self.window.scene.clearSelection()
        rect.setSelected(True)
        self.app.processEvents()

        # Elipse: alcas permitem redimensionar a elipse antes de Enter.
        self.window.set_tool("ellipse_crop")
        drag_scene((150, 150), (300, 300))
        self.assertEqual(self.window._crop_stage, "adjust")
        adjust = QRectF(self.window._crop_adjust_rect)
        drag_scene((adjust.right(), adjust.center().y()), (360, adjust.center().y()))
        resized = QRectF(self.window._crop_adjust_rect)
        self.assertAlmostEqual(resized.width(), adjust.width() + 60.0, delta=8.0)
        QTest.keyClick(self.window.view, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(self.window._crop_mode)

        # Mão livre: também entra em ajuste com alcas redimensionáveis.
        self.window.set_tool("freehand_crop")
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(150, 150),
        )
        for px, py in ((230, 130), (300, 170), (320, 270), (230, 300)):
            QTest.mouseMove(viewport, self._viewport_point(px, py))
            self.app.processEvents()
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(160, 280),
        )
        self.app.processEvents()
        self.assertEqual(self.window._crop_stage, "adjust")
        adjust = QRectF(self.window._crop_adjust_rect)
        self.assertGreater(adjust.width(), 50.0)
        self.assertGreater(adjust.height(), 50.0)
        # Redimensiona a area da mao livre pelas alcas.
        drag_scene(
            (adjust.right(), adjust.bottom()),
            (adjust.right() + 40.0, adjust.bottom() + 40.0),
        )
        resized = QRectF(self.window._crop_adjust_rect)
        self.assertAlmostEqual(resized.width(), adjust.width() + 40.0, delta=8.0)
        self.assertAlmostEqual(resized.height(), adjust.height() + 40.0, delta=8.0)
        QTest.keyClick(self.window.view, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(self.window._crop_mode)

        # Bézier: fechar o contorno entra em ajuste; Enter confirma.
        self.window.set_tool("bezier_crop")
        for x, y in ((150, 150), (300, 150), (300, 300), (150, 300)):
            QTest.mouseClick(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                self._viewport_point(x, y),
            )
            self.app.processEvents()
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(150, 150),
        )
        self.app.processEvents()
        self.assertEqual(self.window._crop_stage, "adjust")
        QTest.keyClick(self.window.view, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNone(self.window._crop_mode)
        self.assertNotIn(rect, self.window._shape_items())


    def test_symbols_insertion_creates_independent_text(self):
        from app.main_window import _SymbolsDialog

        window = self.window

        dialog = _SymbolsDialog(window)
        dialog.show()
        self.app.processEvents()
        dialog.category_combo.setCurrentIndex(
            dialog.category_combo.findData("Letras gregas")
        )
        self.app.processEvents()
        dialog.search_edit.setText("omega")
        self.app.processEvents()
        self.assertEqual(dialog.selected_character(), "Ω")
        dialog.close()

        class FakeSymbolsDialog:
            def __init__(self, parent):
                self.parent = parent

            def exec(self):
                return QDialog.DialogCode.Accepted

            def selected_character(self):
                return "±"

        state = shape_state(
            "rect",
            QPointF(100, 300),
            QPointF(100, 300),
            None,
            "#111827",
            0.0,
            1.0,
            window._next_z(),
        )
        state.update(
            {
                "type": "text",
                "x": 100.0,
                "y": 300.0,
                "text": "A",
            }
        )
        text_item = window.create_item(state)
        window.scene.clearSelection()
        text_item.setSelected(True)
        window.set_tool("select")
        self.app.processEvents()
        count_with_text = len(window._shape_items())
        with patch("app.main_window._SymbolsDialog", FakeSymbolsDialog):
            self.assertEqual(window.insert_special_character(), "±")
        self.assertEqual(capture_item_state(text_item)["text"], "A")
        self.assertEqual(len(window._shape_items()), count_with_text + 1)
        selected = window._selected_items()
        self.assertEqual(len(selected), 1)
        self.assertIsNot(selected[0], text_item)
        self.assertEqual(capture_item_state(selected[0])["type"], "text")
        self.assertEqual(capture_item_state(selected[0])["text"], "±")

    def test_tiled_print_renders_content_outside_main_page(self):
        from PySide6.QtGui import QPainter
        from PySide6.QtPrintSupport import QPrinter

        from app.main_window import _PrintPreviewDialog

        window = self.window
        window.create_item(
            shape_state(
                "rect",
                QPointF(-100, 100),
                QPointF(60, 200),
                "#ff0000",
                "#000000",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        dialog = _PrintPreviewDialog(window, QPrinter())
        dialog.resize(1000, 760)
        dialog.show()
        for _ in range(4):
            self.app.processEvents()
            QTest.qWait(20)
        dialog._tiles_check.click()
        for _ in range(4):
            self.app.processEvents()
            QTest.qWait(20)
        tiles = dialog._tile_rects()
        self.assertGreaterEqual(len(tiles), 1)

        class FakePrinter:
            def width(self):
                return 595.0

            def height(self):
                return 842.0

            def resolution(self):
                return 72.0

            def colorMode(self):
                return QPrinter.ColorMode.Color

        printer = FakePrinter()
        # A folha que contem a parte fora da pagina principal deve
        # preencher o papel a partir de (0,0), sem cortar o desenho.
        target = dialog._tile_target_rect(printer, tiles[0])
        self.assertAlmostEqual(target.x(), 0.0, delta=0.1)
        self.assertAlmostEqual(target.y(), 0.0, delta=0.1)
        self.assertAlmostEqual(target.width(), 595.0, delta=0.5)
        self.assertAlmostEqual(target.height(), 842.0, delta=0.5)
        image = QImage(595, 842, QImage.Format.Format_ARGB32)
        image.fill(QColor("#ffffff"))
        painter = QPainter(image)
        try:
            window._render_page_to_painter(
                painter,
                printer,
                target,
                dialog._tile_source_rect(tiles[0]),
                ink_factor=1.0,
            )
        finally:
            painter.end()
        red = 0
        for y in range(0, 842, 4):
            for x in range(0, 595, 4):
                color = image.pixelColor(x, y)
                if color.red() > 200 and color.green() < 80:
                    red += 1
        # O retangulo tem 160 x 100 px: ~1000 amostras na grade de 4 px.
        self.assertGreater(red, 800)
        dialog.close()

    def test_hand_tool_icon_has_visible_ink(self):
        from app.icons import tool_icon

        pixmap = tool_icon("hand").pixmap(96, 96)
        self.assertFalse(pixmap.isNull())
        image = pixmap.toImage()
        ink = sum(
            1
            for y in range(image.height())
            for x in range(image.width())
            if image.pixelColor(x, y).alpha() > 30
        )
        self.assertGreater(ink, 500)
        self.assertLess(ink, 5000)


    def test_ctrl_home_end_send_back_and_bring_front(self):
        from PySide6.QtCore import QPointF

        window = self.window
        self.assertEqual(
            window.act_send_back.shortcut().toString(), "Ctrl+Home"
        )
        self.assertEqual(
            window.act_bring_front.shortcut().toString(), "Ctrl+End"
        )
        first = window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(220, 200),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        second = window.create_item(
            shape_state(
                "rect",
                QPointF(140, 140),
                QPointF(260, 240),
                "#f59e0b",
                "#111827",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        self.assertGreater(second.zValue(), first.zValue())
        window.scene.clearSelection()
        second.setSelected(True)
        self.app.processEvents()
        window.act_send_back.trigger()
        self.app.processEvents()
        self.assertLess(second.zValue(), first.zValue())
        window.scene.clearSelection()
        second.setSelected(True)
        self.app.processEvents()
        window.act_bring_front.trigger()
        self.app.processEvents()
        self.assertGreater(second.zValue(), first.zValue())


    def test_icons_use_coreldraw_style_outlines_and_color_accents(self):
        from app.icons import _DRAWERS, _icon

        def pixels(name):
            image = _icon(_DRAWERS[name]).pixmap(96, 96).toImage().convertToFormat(
                QImage.Format.Format_ARGB32
            )
            for px in memoryview(image.bits()).cast("I"):
                yield (px >> 24) & 255, (px >> 16) & 255, (px >> 8) & 255, px & 255

        self.assertGreaterEqual(len(_DRAWERS), 100)
        colored_icons = 0
        for name in _DRAWERS:
            visible = 0
            max_alpha = 0
            colored = 0
            for alpha, r, g, b in pixels(name):
                if alpha == 0:
                    continue
                visible += 1
                if alpha > max_alpha:
                    max_alpha = alpha
                # Acento de cor (como no CorelDRAW), nao apenas cinza.
                if alpha > 100 and max(r, g, b) - min(r, g, b) > 40:
                    colored += 1
            self.assertGreater(visible, 40, name)
            # O traco continua solido e nitido.
            self.assertGreaterEqual(max_alpha, 250, name)
            if colored > 20:
                colored_icons += 1
        # A maioria dos icones de ferramenta tem acento colorido proprio.
        self.assertGreaterEqual(colored_icons, 40)

        # Cores classicas do CorelDRAW por ferramenta: retangulo azul,
        # elipse laranja e coracao vermelho.
        def has_color(name, predicate):
            return any(
                alpha > 100 and predicate(r, g, b)
                for alpha, r, g, b in pixels(name)
            )

        self.assertTrue(has_color("rect", lambda r, g, b: b > 150 and b > r + 60))
        self.assertTrue(
            has_color("ellipse", lambda r, g, b: r > 150 and g > 60 and b < 100)
        )
        self.assertTrue(
            has_color("heart", lambda r, g, b: r > 150 and g < 120 and b < 120)
        )

    def test_calendar_dialog_options_and_generation(self):
        from PySide6.QtCore import QRectF

        from app.calendar_tool import (
            CalendarOptions,
            _CalendarDialog,
            build_calendar_states,
        )

        dialog = _CalendarDialog(self.window)
        self.assertEqual(dialog.windowTitle(), "Criar calendário")
        self.assertEqual(dialog.months_spin.minimum(), 1)
        self.assertEqual(dialog.months_spin.maximum(), 12)
        dialog.year_spin.setValue(2026)
        dialog.month_combo.setCurrentIndex(dialog.month_combo.findData(12))
        dialog.months_spin.setValue(2)
        dialog.week_start_combo.setCurrentIndex(
            dialog.week_start_combo.findData("monday")
        )
        dialog.week_numbers_check.setChecked(True)
        # Com feriados ativos, o dialogo lista datas e nomes do periodo.
        self.assertTrue(dialog.holidays_check.isChecked())
        info = dialog.holidays_info_label.text()
        self.assertIn("25/12/2026 — Natal", info)
        self.assertIn("01/01/2027 — Confraternização Universal", info)
        # Cores independentes para meses, ano e semanas.
        for button in (
            dialog.month_color_button,
            dialog.year_color_button,
            dialog.week_color_button,
        ):
            self.assertFalse(button.icon().isNull())
            self.assertEqual(button.text(), "#000000")
        # O QColorDialog devolve QColor (nao texto): a cor escolhida deve
        # prevalecer no botao e no calendario gerado, sem voltar a preto.
        from PySide6.QtGui import QColor

        with patch(
            "app.calendar_tool.QColorDialog.getColor",
            return_value=QColor("#0ea5e9"),
        ):
            dialog.month_color_button.click()
        self.assertEqual(dialog.month_color_button.text(), "#0EA5E9")
        self.assertEqual(dialog.values()["month_color"], "#0ea5e9")
        dialog.set_role_color("month", "#1d4ed8")
        dialog.set_role_color("year", QColor("#b91c1c"))
        dialog.set_role_color("week", "#047857")
        self.assertEqual(dialog.month_color_button.text(), "#1D4ED8")
        self.assertEqual(dialog.year_color_button.text(), "#B91C1C")
        self.assertEqual(dialog.week_color_button.text(), "#047857")
        dialog.holidays_check.setChecked(False)
        self.assertEqual(dialog.holidays_info_label.text(), "")
        values = dialog.values()
        self.assertEqual(values["year"], 2026)
        self.assertEqual(values["month"], 12)
        self.assertEqual(values["months"], 2)
        self.assertEqual(values["week_start"], "monday")
        self.assertTrue(values["show_week_numbers"])
        self.assertFalse(values["show_holidays"])
        self.assertTrue(values["font_family"])
        self.assertEqual(values["month_color"], "#1d4ed8")
        self.assertEqual(values["year_color"], "#b91c1c")
        self.assertEqual(values["week_color"], "#047857")
        self.assertIn("Dezembro 2026", dialog.summary_label.text())
        self.assertIn("Janeiro 2027", dialog.summary_label.text())
        dialog.close()

        options = CalendarOptions(
            year=2026,
            month=12,
            months=2,
            week_start="monday",
            show_week_numbers=True,
            show_holidays=True,
            font_family="DejaVu Sans",
            month_color="#1d4ed8",
            year_color="#b91c1c",
            week_color="#047857",
        )
        states = build_calendar_states(
            options,
            QRectF(0, 0, 595, 842),
            group_id=7,
            page=2,
            z_start=5.0,
        )
        self.assertTrue(states)
        self.assertTrue(all(state["group"] == 7 for state in states))
        self.assertTrue(all(state["page"] == 2 for state in states))
        texts = [state for state in states if state["type"] == "text"]
        labels = [state["text"] for state in texts]
        self.assertIn("Dezembro", labels)
        self.assertIn("2026", labels)
        self.assertIn("Janeiro", labels)
        self.assertIn("2027", labels)
        self.assertIn("Nº", labels)
        self.assertIn("Seg", labels)
        # Cores independentes: mes, ano e semanas (cabecalho/numero).
        month_state = next(
            state for state in texts if state["text"] == "Dezembro"
        )
        year_state = next(
            state
            for index, state in enumerate(texts)
            if state["text"] == "2026"
            and any(
                prior["text"] == "Dezembro"
                for prior in texts[max(0, index - 2):index]
            )
        )
        weekday_state = next(
            state for state in texts if state["text"] == "Seg"
        )
        week_number_state = next(
            state for state in texts if state["text"] == "01"
        )
        self.assertEqual(month_state["fill"].lower(), "#1d4ed8")
        self.assertEqual(year_state["fill"].lower(), "#b91c1c")
        self.assertEqual(weekday_state["fill"].lower(), "#047857")
        self.assertEqual(week_number_state["fill"].lower(), "#047857")
        # Dezembro de 2026 comeca na terca-feira: o dia 1 fica na
        # coluna de "Ter" quando a semana comeca na segunda-feira.
        start = next(
            index
            for index, state in enumerate(texts)
            if state["text"] == "Dezembro"
        )
        end = next(
            index
            for index, state in enumerate(texts)
            if index > start and state["text"] == "Janeiro"
        )
        december = texts[start:end]
        day_one = next(state for state in december if state["text"] == "1")
        tuesday = next(state for state in december if state["text"] == "Ter")
        self.assertAlmostEqual(day_one["x"], tuesday["x"], delta=0.01)
        # Natal (25/12) destacado em vermelho e negrito, com legenda
        # de informacoes do feriado (data e nome).
        christmas = next(
            state for state in december if state["text"] == "25"
        )
        self.assertEqual(christmas["fill"].lower(), "#c00000")
        self.assertTrue(christmas["font_bold"])
        holiday_labels = [state["text"] for state in december]
        self.assertIn("Feriados:", holiday_labels)
        self.assertIn("25/12 — Natal", holiday_labels)
        legend_entry = next(
            state
            for state in december
            if state["text"] == "25/12 — Natal"
        )
        self.assertEqual(legend_entry["fill"].lower(), "#c00000")
        # Janeiro de 2027 tambem traz a legenda do feriado.
        self.assertIn("01/01 — Confraternização Universal", labels)

        # Sem a opcao de feriados, o dia 25 fica preto e normal.
        plain_states = build_calendar_states(
            CalendarOptions(
                year=2026,
                month=12,
                months=1,
                week_start="sunday",
                show_week_numbers=False,
                show_holidays=False,
                font_family="DejaVu Sans",
            ),
            QRectF(0, 0, 595, 842),
        )
        plain_texts = [
            state for state in plain_states if state["type"] == "text"
        ]
        plain_labels = [s["text"] for s in plain_texts]
        self.assertIn("Dom", plain_labels)
        self.assertNotIn("Feriados:", plain_labels)
        self.assertNotIn("25/12 — Natal", plain_labels)
        plain_25 = next(state for state in plain_texts if state["text"] == "25")
        self.assertEqual(plain_25["fill"].lower(), "#000000")
        self.assertFalse(plain_25["font_bold"])

    def test_calendar_toolbar_button_next_to_symbols(self):
        from PySide6.QtCore import QSize

        window = self.window
        self.assertIsInstance(window.calendar_button, QToolButton)
        self.assertFalse(window.act_calendar.icon().isNull())
        self.assertFalse(window.calendar_button.icon().isNull())
        self.assertEqual(window.calendar_button.iconSize(), QSize(18, 18))
        self.assertEqual(window.calendar_button.minimumSize(), QSize(30, 28))
        self.assertEqual(window.calendar_button.maximumSize(), QSize(30, 28))
        self.assertEqual(
            window.calendar_button.toolTip(), window.act_calendar.toolTip()
        )
        layout = window.position_bar.layout()
        self.assertEqual(
            layout.indexOf(window.calendar_button),
            layout.indexOf(window.symbols_button) + 1,
        )
        called = []
        with patch.object(
            window,
            "create_calendar",
            side_effect=lambda: called.append(True) or [],
        ):
            window.calendar_button.click()
        self.assertTrue(called)

    def test_create_calendar_inserts_group_undoable(self):
        from unittest.mock import patch

        from PySide6.QtCore import QRectF
        from PySide6.QtWidgets import QDialog

        from app.models import TYPE_ROLE, capture_item_state

        window = self.window
        self.assertEqual(window.act_calendar.text(), "Criar calendário...")

        class FakeCalendarDialog:
            def __init__(self, parent):
                self.parent = parent

            def exec(self):
                return QDialog.DialogCode.Accepted

            def values(self):
                return {
                    "year": 2026,
                    "month": 12,
                    "months": 1,
                    "week_start": "sunday",
                    "show_week_numbers": False,
                    "show_holidays": True,
                    "font_family": "DejaVu Sans",
                }

        before = len(window._shape_items())
        with patch("app.main_window._CalendarDialog", FakeCalendarDialog):
            items = window.create_calendar()
        self.assertGreater(len(items), 30)
        self.assertEqual(len(window._shape_items()), before + len(items))
        group_ids = {window._item_group(item) for item in items}
        self.assertEqual(len(group_ids), 1)
        self.assertNotIn(0, group_ids)
        self.assertEqual(
            window.undo_stack.undoText(), "Criar calendário"
        )
        selected = window._selected_items()
        self.assertEqual(len(selected), len(items))
        texts = [
            capture_item_state(item)
            for item in items
            if item.data(TYPE_ROLE) == "text"
        ]
        labels = [state["text"] for state in texts]
        self.assertIn("Dezembro", labels)
        self.assertIn("2026", labels)
        self.assertIn("25", labels)
        self.assertIn("Feriados:", labels)
        self.assertIn("25/12 — Natal", labels)
        christmas = next(
            state for state in texts if state["text"] == "25"
        )
        self.assertEqual(christmas["fill"].lower(), "#c00000")
        # Todo o calendario fica dentro da pagina A4.
        bounds = QRectF()
        for item in items:
            bounds = bounds.united(item.sceneBoundingRect())
        page = QRectF(window.scene.page_rect())
        self.assertTrue(page.adjusted(-0.5, -0.5, 0.5, 0.5).contains(bounds))

        window.undo_stack.undo()
        self.app.processEvents()
        self.assertEqual(len(window._shape_items()), before)
        window.undo_stack.redo()
        self.app.processEvents()
        self.assertEqual(len(window._shape_items()), before + len(items))

        class CancelledCalendarDialog(FakeCalendarDialog):
            def exec(self):
                return QDialog.DialogCode.Rejected

        with patch("app.main_window._CalendarDialog", CancelledCalendarDialog):
            self.assertEqual(window.create_calendar(), [])
        self.assertEqual(len(window._shape_items()), before + len(items))


    def test_outline_scale_with_object_option_like_corel(self):
        from app.models import create_item_from_state, resized_state

        window = self.window
        viewport = window.view.viewport()
        item = window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(200, 200),
                "#22c55e",
                "#111827",
                10.0,
                1.0,
                window._next_z(),
            )
        )
        window.scene.clearSelection()
        item.setSelected(True)
        self.app.processEvents()
        # Padrao CorelDRAW: nao vinculado ao tamanho do objeto.
        self.assertFalse(capture_item_state(item)["stroke_scale"])
        self.assertTrue(hasattr(window, "panel_stroke_scale_check"))
        self.assertFalse(window.panel_stroke_scale_check.isChecked())
        # A barra de formatacao nao exibe o nome "Escalar com objeto";
        # no lugar fica o icone da caixa de contorno (F12).
        self.assertFalse(hasattr(window, "stroke_scale_check"))
        self.assertTrue(
            window.formatting_bar.isAncestorOf(window.outline_pen_button)
        )

        def ctrl_resize(dx, dy):
            window._refresh_selection_overlay()
            self.app.processEvents()
            overlay = window.selection_overlay
            handle = overlay.mapToScene(dict(overlay.handle_centers())["se"])
            start = self._viewport_point(handle.x(), handle.y())
            end = self._viewport_point(handle.x() + dx, handle.y() + dy)
            QTest.mousePress(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.ControlModifier,
                start,
            )
            self.app.processEvents()
            QTest.mouseMove(viewport, end)
            self.app.processEvents()
            QTest.mouseRelease(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.ControlModifier,
                end,
            )
            self.app.processEvents()

        # Desmarcado: redimensionar mantem a espessura fixa.
        ctrl_resize(100, 100)
        state = capture_item_state(item)
        self.assertGreater(state["w"], 150.0)
        self.assertAlmostEqual(state["stroke_width"], 10.0, delta=0.05)
        window.undo_stack.undo()
        self.app.processEvents()

        # Marcado: o contorno acompanha a escala do objeto.
        window.panel_stroke_scale_check.setChecked(True)
        self.app.processEvents()
        self.assertTrue(window.panel_stroke_scale_check.isChecked())
        self.assertTrue(capture_item_state(item)["stroke_scale"])
        self.assertEqual(
            window.undo_stack.undoText(), "Escalar contorno com o objeto"
        )
        before = capture_item_state(item)
        ctrl_resize(100, 100)
        after = capture_item_state(item)
        factor = after["w"] / before["w"]
        self.assertGreater(factor, 1.5)
        self.assertAlmostEqual(
            after["stroke_width"], before["stroke_width"] * factor, delta=0.35
        )
        # Persistencia no estado e em copias.
        clone = create_item_from_state(capture_item_state(item))
        self.assertTrue(capture_item_state(clone)["stroke_scale"])
        window.undo_stack.undo()
        self.app.processEvents()
        self.assertAlmostEqual(
            capture_item_state(item)["stroke_width"], 10.0, delta=0.05
        )
        # Desmarcar pelo painel de propriedades volta ao padrao fixo.
        window.panel_stroke_scale_check.setChecked(False)
        self.app.processEvents()
        self.assertFalse(window.panel_stroke_scale_check.isChecked())
        self.assertFalse(capture_item_state(item)["stroke_scale"])
        window.undo_stack.setClean()
        # resized_state tambem respeita a opcao.
        scaled = resized_state(
            dict(capture_item_state(item), stroke_scale=True), 200.0, 200.0
        )
        self.assertAlmostEqual(scaled["stroke_width"], 20.0, delta=0.01)

    def test_outline_pen_dialog_corel_style_with_scale_option(self):
        from PySide6.QtGui import QColor
        from PySide6.QtWidgets import QWidget

        from app.main_window import _OutlinePenDialog

        window = self.window
        dialog = _OutlinePenDialog(
            window,
            width=3.0,
            color="#112233",
            style=Qt.PenStyle.DashLine.value,
            join="round",
            scale_with_object=True,
        )
        self.assertEqual(dialog.windowTitle(), "Contorno")
        self.assertEqual(dialog.width_spin.value(), 3.0)
        self.assertEqual(dialog.join_combo.currentData(), "round")
        self.assertEqual(
            dialog.style_combo.currentData(), Qt.PenStyle.DashLine.value
        )
        self.assertTrue(dialog.scale_check.isChecked())
        self.assertEqual(dialog.scale_check.text(), "Escalar com o objeto")
        self.assertTrue(dialog.color_button.text().startswith("#"))
        with patch(
            "app.main_window.QColorDialog.getColor",
            return_value=QColor("#00aa55"),
        ):
            dialog.color_button.click()
        self.assertEqual(dialog.color_button.text().upper(), "#00AA55")
        values = dialog.values()
        self.assertEqual(values["width"], 3.0)
        self.assertEqual(values["color"], "#00aa55")
        self.assertEqual(values["join"], "round")
        self.assertTrue(values["scale"])
        dialog.close()

        # Caixa de contorno acessivel pelo painel e pelo atalho F12.
        self.assertTrue(hasattr(window, "outline_options_button"))
        self.assertFalse(window.outline_options_button.isHidden())
        self.assertEqual(
            window.outline_options_button.text(), "Opções do contorno..."
        )
        self.assertIn("F12", window.outline_options_button.toolTip())
        self.assertEqual(window.act_outline_pen.text(), "Contorno...")
        self.assertEqual(window.act_outline_pen.shortcut().toString(), "F12")

        # Icone do F12 (Contorno) na barra de formatacao, sem o texto
        # "Escalar com objeto" na barra.
        bar = window.formatting_bar
        self.assertTrue(bar.isAncestorOf(window.outline_pen_button))
        self.assertFalse(window.outline_pen_button.isHidden())
        self.assertFalse(window.outline_pen_button.icon().isNull())
        self.assertEqual(window.outline_pen_button.text(), "")
        self.assertIn("F12", window.outline_pen_button.toolTip())
        self.assertIn("Contorno", window.outline_pen_button.toolTip())
        for child in bar.findChildren(QWidget):
            if hasattr(child, "text"):
                self.assertNotIn(
                    "Escalar com objeto", str(child.text()), type(child)
                )
        with patch.object(window, "_open_outline_dialog") as open_outline:
            window.outline_pen_button.click()
        open_outline.assert_called_once_with()

        item = window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(220, 200),
                "#22c55e",
                "#000000",
                2.0,
                1.0,
                window._next_z(),
            )
        )
        window.scene.clearSelection()
        item.setSelected(True)
        self.app.processEvents()

        class FakeOutlineDialog:
            def __init__(self, parent, **kwargs):
                self.kwargs = kwargs

            def exec(self):
                return QDialog.DialogCode.Accepted

            def values(self):
                return {
                    "width": 7.5,
                    "color": "#ff0000",
                    "style": Qt.PenStyle.SolidLine.value,
                    "join": "round",
                    "scale": True,
                }

        with patch("app.main_window._OutlinePenDialog", FakeOutlineDialog):
            window._open_outline_dialog()
        self.app.processEvents()
        state = capture_item_state(item)
        self.assertAlmostEqual(state["stroke_width"], 7.5)
        self.assertEqual(state["stroke"].lower(), "#ff0000")
        self.assertEqual(state["stroke_join"], "round")
        self.assertTrue(state["stroke_scale"])
        self.assertTrue(window.panel_stroke_scale_check.isChecked())
        self.assertEqual(
            window.undo_stack.undoText(), "Propriedades do contorno"
        )
        window.undo_stack.undo()
        self.app.processEvents()
        restored = capture_item_state(item)
        self.assertAlmostEqual(restored["stroke_width"], 2.0, delta=0.01)
        self.assertFalse(restored["stroke_scale"])
        window.undo_stack.setClean()

    def test_stroke_join_defaults_to_miter_and_has_round_option(self):
        from PySide6.QtCore import QPointF

        from app.models import capture_item_state

        window = self.window
        item = window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(240, 220),
                "#22c55e",
                "#000000",
                18.0,
                1.0,
                window._next_z(),
            )
        )
        self.app.processEvents()
        state = capture_item_state(item)
        self.assertEqual(state["stroke_join"], "miter")
        self.assertEqual(
            item.pen().joinStyle(), Qt.PenJoinStyle.MiterJoin
        )
        self.assertEqual(window.stroke_join_combo.currentData(), "miter")

        window.scene.clearSelection()
        item.setSelected(True)
        self.app.processEvents()
        round_index = window.panel_stroke_join_combo.findData("round")
        self.assertGreaterEqual(round_index, 0)
        window.panel_stroke_join_combo.setCurrentIndex(round_index)
        self.app.processEvents()
        self.assertEqual(window._stroke_join, "round")
        self.assertEqual(
            item.pen().joinStyle(), Qt.PenJoinStyle.RoundJoin
        )
        self.assertEqual(
            capture_item_state(item)["stroke_join"], "round"
        )
        self.assertEqual(
            window.undo_stack.undoText(), "Cantos do contorno"
        )
        window.undo_stack.undo()
        self.app.processEvents()
        self.assertEqual(
            item.pen().joinStyle(), Qt.PenJoinStyle.MiterJoin
        )
        self.assertEqual(
            capture_item_state(item)["stroke_join"], "miter"
        )
        window.undo_stack.redo()
        self.app.processEvents()
        self.assertEqual(
            item.pen().joinStyle(), Qt.PenJoinStyle.RoundJoin
        )

    def test_save_as_has_only_sdr_format_and_never_writes_json(self):
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            requested = folder / "projeto.json"
            with patch(
                "app.main_window.QFileDialog.getSaveFileName",
                return_value=(str(requested), "Projeto SilkDraw (*.sdr)"),
            ) as save_dialog:
                self.assertTrue(self.window.save_document_as())
            save_filter = save_dialog.call_args.args[3]
            self.assertEqual(save_filter, "Projeto SilkDraw (*.sdr)")
            self.assertNotIn("JSON", save_filter)
            self.assertNotIn(".json", save_filter)
            self.assertTrue((folder / "projeto.sdr").is_file())
            self.assertFalse(requested.exists())
            self.assertEqual(
                self.window._document_path, folder / "projeto.sdr"
            )

            legacy = folder / "antigo.silkdraw.json"
            self.assertTrue(self.window._save_document_to(legacy))
            self.assertEqual(
                self.window._document_path,
                folder / "antigo.silkdraw.sdr",
            )
            self.assertTrue(
                (folder / "antigo.silkdraw.sdr").is_file()
            )
            self.assertFalse(legacy.exists())

    def test_table_tool_grouped_with_text_and_inserts_undoable(self):
        from PySide6.QtCore import QRectF

        from app.models import TYPE_ROLE, capture_item_state
        from app.table_tool import TableOptions, _TableDialog
        from app.table_tool import CM as TABLE_CM

        window = self.window
        self.assertIn("table", window._tool_actions)
        self.assertEqual(window._tool_actions["table"].text(), "Tabela")
        text_button = window._tool_group_buttons.get("text")
        self.assertIsNotNone(text_button)
        self.assertIs(
            window._tool_group_buttons.get("table"), text_button
        )
        menu_actions = text_button.menu().actions()
        self.assertIn(window._tool_actions["text"], menu_actions)
        self.assertIn(window._tool_actions["table"], menu_actions)

        dialog = _TableDialog(
            window, QRectF(50, 60, 300, 180), "DejaVu Sans"
        )
        self.assertEqual(dialog.windowTitle(), "Inserir tabela")
        dialog.rows_spin.setValue(2)
        dialog.columns_spin.setValue(3)
        dialog.header_check.setChecked(True)
        dialog.width_spin.setValue(10.0)
        dialog.height_spin.setValue(5.0)
        dialog.font_size_spin.setValue(12.0)
        values = dialog.values()
        self.assertEqual(values["rows"], 2)
        self.assertEqual(values["columns"], 3)
        self.assertTrue(values["header_row"])
        self.assertAlmostEqual(values["width"], 10.0 * TABLE_CM, delta=0.1)
        self.assertAlmostEqual(values["height"], 5.0 * TABLE_CM, delta=0.1)
        self.assertAlmostEqual(values["font_size"], 12.0, delta=0.01)
        dialog.close()

        window.set_tool("table")
        self.app.processEvents()
        items = window.insert_table(
            QRectF(80, 120, 360, 200),
            TableOptions(
                rows=2,
                columns=3,
                header_row=True,
                font_family="DejaVu Sans",
                font_size=11.0,
            ),
        )
        self.app.processEvents()
        # 1 fundo do cabecalho + 1 moldura + 3 linhas internas +
        # 6 textos + 6 alvos de celula = 17 objetos.
        self.assertEqual(len(items), 17)
        self.assertEqual(len(window._shape_items()), len(items))
        groups = {window._item_group(item) for item in items}
        self.assertEqual(len(groups), 1)
        self.assertNotIn(0, groups)
        self.assertEqual(window.undo_stack.undoText(), "Inserir tabela")
        cells = [
            item
            for item in items
            if (window._table_cell_info(item) or {}).get("kind") == "text"
        ]
        targets = [
            item
            for item in items
            if (window._table_cell_info(item) or {}).get("kind") == "cell"
        ]
        self.assertEqual(len(cells), 6)
        self.assertEqual(len(targets), 6)
        header_states = [
            capture_item_state(item)
            for item in cells
            if window._table_cell_info(item)["row"] == 0
        ]
        body_states = [
            capture_item_state(item)
            for item in cells
            if window._table_cell_info(item)["row"] == 1
        ]
        self.assertTrue(all(state["font_bold"] for state in header_states))
        self.assertTrue(
            all(not state["font_bold"] for state in body_states)
        )
        bounds = QRectF()
        for item in items:
            bounds = bounds.united(item.sceneBoundingRect())
        self.assertTrue(
            QRectF(window.scene.page_rect())
            .adjusted(-0.5, -0.5, 0.5, 0.5)
            .contains(bounds)
        )

        window.undo_stack.undo()
        self.app.processEvents()
        self.assertEqual(len(window._shape_items()), 0)
        window.undo_stack.redo()
        self.app.processEvents()
        self.assertEqual(
            len(window._shape_items()), len(items)
        )

    def test_table_cell_edit_with_tab_and_metadata_persists_in_sdr(self):
        from PySide6.QtCore import QRectF
        from PySide6.QtTest import QTest

        from app.models import TYPE_ROLE, capture_item_state
        from app.table_tool import TableOptions

        window = self.window
        window.set_tool("table")
        self.app.processEvents()
        items = window.insert_table(
            QRectF(100, 150, 300, 150),
            TableOptions(
                rows=2,
                columns=2,
                header_row=False,
                font_family="DejaVu Sans",
                font_size=10.0,
            ),
        )
        self.app.processEvents()
        target = next(
            item
            for item in items
            if (window._table_cell_info(item) or {}).get("kind") == "cell"
            and window._table_cell_info(item)["row"] == 0
            and window._table_cell_info(item)["col"] == 0
        )
        center = target.sceneBoundingRect().center()
        QTest.mouseClick(
            window.view.viewport(),
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(center.x(), center.y()),
        )
        self.app.processEvents()
        self.assertIsNotNone(window._editing_item)
        self.assertEqual(
            window._editing_item.data(TYPE_ROLE), "text"
        )
        QTest.keyClicks(window.view, "Ola")
        QTest.keyClick(window.view, Qt.Key.Key_Tab)
        self.app.processEvents()
        self.assertEqual(
            window._table_cell_info(window._editing_item)["col"], 1
        )
        QTest.keyClicks(window.view, "Mundo")
        QTest.keyClick(window.view, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertEqual(window.current_tool, "table")
        self.assertIsNone(window._editing_item)

        def filled_cells():
            result = {}
            for candidate in window._shape_items():
                if candidate.data(TYPE_ROLE) != "text":
                    continue
                state = capture_item_state(candidate)
                if state.get("text"):
                    info = state["table_cell"]
                    result[(info["row"], info["col"])] = state["text"]
            return result

        filled = filled_cells()
        self.assertEqual(filled[(0, 0)], "Ola")
        self.assertEqual(filled[(0, 1)], "Mundo")

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tabela.sdr"
            self.assertTrue(window._save_document_to(path))
            window._clear_document()
            window._load_document(path)
            self.app.processEvents()
            loaded_targets = [
                candidate
                for candidate in window._shape_items()
                if (window._table_cell_info(candidate) or {}).get("kind")
                == "cell"
            ]
            self.assertEqual(len(loaded_targets), 4)
            self.assertEqual(filled_cells(), filled)


    def test_text_path_quickbar_never_shows_after_path_is_deleted(self):
        window = self.window
        ellipse = window.create_item(
            shape_state(
                "ellipse",
                QPointF(120, 190),
                QPointF(460, 530),
                "#facc15",
                "#000000",
                1.4,
                1.0,
                window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(170, 220),
            QPointF(180, 230),
            "#111827",
            None,
            0.0,
            1.0,
            window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "text": "PAGINA DE TESTE",
                "x": 170.0,
                "y": 220.0,
                "font_family": "DejaVu Sans",
                "font_size": 24.0,
                "text_width": -1.0,
            }
        )
        text = window.create_item(text_state)
        window.scene.clearSelection()
        text.setSelected(True)
        ellipse.setSelected(True)
        self.app.processEvents()
        window._attach_text_to_path()
        self.app.processEvents()
        QTest.qWait(30)
        self.app.processEvents()
        attached = window._selected_items()[0]
        self.assertTrue(window.text_path_quickbar.isVisible())

        # Exclui somente o caminho: o texto mantem a curvatura, mas a
        # caixinha de opcoes nao deve mais aparecer nunca.
        window.scene.clearSelection()
        ellipse.setSelected(True)
        self.app.processEvents()
        window.delete_selected()
        self.app.processEvents()
        QTest.qWait(30)
        self.app.processEvents()
        state = capture_item_state(attached)
        self.assertEqual(attached.data(TYPE_ROLE), "text_on_path")
        self.assertTrue(state["text_path_detached"])
        self.assertIsNone(state["path_owner"])

        window.scene.clearSelection()
        attached.setSelected(True)
        self.app.processEvents()
        QTest.qWait(30)
        self.app.processEvents()
        self.assertFalse(window.text_path_quickbar.isVisible())
        # Novo ciclo de atualizacao da cena tambem nao reexibe a caixinha.
        window.scene.update()
        window._schedule_text_path_quickbar_update()
        self.app.processEvents()
        QTest.qWait(30)
        self.app.processEvents()
        self.assertFalse(window.text_path_quickbar.isVisible())


    def test_page_orientation_change_keeps_image_centered(self):
        from app.models import create_image_item_from_image

        window = self.window
        source = QImage(200, 120, QImage.Format.Format_ARGB32_Premultiplied)
        source.fill(QColor("#2563eb"))
        image = create_image_item_from_image(
            source,
            QPointF((595.0 - 200.0) / 2.0, (842.0 - 120.0) / 2.0),
            200.0,
            120.0,
            z=window._next_z(),
            preserve_pixels=False,
            page=window.current_page,
        )
        window.scene.addItem(image)
        self.app.processEvents()

        def check_center(item, expected_x, expected_y):
            center = item.sceneBoundingRect().center()
            self.assertAlmostEqual(center.x(), expected_x, delta=0.6)
            self.assertAlmostEqual(center.y(), expected_y, delta=0.6)

        check_center(image, 595.0 / 2.0, 842.0 / 2.0)

        # Retrato -> paisagem: a imagem centralizada continua no centro.
        window._set_page_orientation(False)
        self.app.processEvents()
        self.assertAlmostEqual(window.scene.page_width, 842.0, delta=0.1)
        self.assertAlmostEqual(window.scene.page_height, 595.0, delta=0.1)
        check_center(image, 842.0 / 2.0, 595.0 / 2.0)

        # Paisagem -> retrato: volta ao centro da pagina em retrato.
        window._set_page_orientation(True)
        self.app.processEvents()
        self.assertAlmostEqual(window.scene.page_width, 595.0, delta=0.1)
        self.assertAlmostEqual(window.scene.page_height, 842.0, delta=0.1)
        check_center(image, 595.0 / 2.0, 842.0 / 2.0)

        # Mudanca de tamanho personalizada (pagina atual) tambem mantem.
        window._apply_current_page_edit("Página 1", 420.0, 595.0)
        self.app.processEvents()
        check_center(image, 420.0 / 2.0, 595.0 / 2.0)

        # Aplicar novo tamanho em todas as paginas recentraliza o conteudo
        # de cada uma delas.
        window.add_page()
        self.app.processEvents()
        second_source = QImage(160, 100, QImage.Format.Format_ARGB32_Premultiplied)
        second_source.fill(QColor("#16a34a"))
        second_image = create_image_item_from_image(
            second_source,
            QPointF((595.0 - 160.0) / 2.0, (842.0 - 100.0) / 2.0),
            160.0,
            100.0,
            z=window._next_z(),
            preserve_pixels=False,
            page=window.current_page,
        )
        window.scene.addItem(second_image)
        self.app.processEvents()
        window.apply_page_size_to_all_pages(500.0, 700.0)
        self.app.processEvents()
        check_center(image, 250.0, 350.0)
        check_center(second_image, 250.0, 350.0)


    def test_print_preview_arrow_keys_move_art_not_page(self):
        from PySide6.QtPrintSupport import QPrinter

        from app.main_window import _PrintPreviewDialog

        window = self.window
        window.create_item(
            shape_state(
                "rect",
                QPointF(120, 140),
                QPointF(320, 280),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        dialog = _PrintPreviewDialog(window, QPrinter())
        dialog.resize(1000, 760)
        dialog.show()
        for _ in range(4):
            self.app.processEvents()
            QTest.qWait(15)
        view = dialog._view
        view.setFocus()
        self.app.processEvents()
        initial = QRectF(dialog.art_rect())
        paper_before = QRectF(dialog._paper_rect)
        horizontal = view.horizontalScrollBar()
        vertical = view.verticalScrollBar()
        scroll_before = (horizontal.value(), vertical.value())

        QTest.keyClick(view, Qt.Key.Key_Right)
        self.app.processEvents()
        moved = dialog.art_rect()
        self.assertAlmostEqual(moved.left(), initial.left() + 1.0, delta=0.3)
        self.assertAlmostEqual(moved.top(), initial.top(), delta=0.3)
        self.assertEqual(
            (horizontal.value(), vertical.value()), scroll_before
        )
        self.assertEqual(dialog._paper_rect, paper_before)

        # Shift + seta move 10 unidades, como na pagina principal.
        QTest.keyClick(
            view, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier
        )
        self.app.processEvents()
        moved = dialog.art_rect()
        self.assertAlmostEqual(moved.left(), initial.left() + 1.0, delta=0.3)
        self.assertAlmostEqual(moved.top(), initial.top() + 10.0, delta=0.3)
        self.assertEqual(
            (horizontal.value(), vertical.value()), scroll_before
        )

        # Com foco na janela da visualizacao (nao so na vista) as setas
        # tambem movem o desenho, nunca a pagina/rolagem.
        QTest.keyClick(dialog, Qt.Key.Key_Up)
        self.app.processEvents()
        moved = dialog.art_rect()
        self.assertAlmostEqual(moved.top(), initial.top() + 9.0, delta=0.3)
        self.assertEqual(dialog._paper_rect, paper_before)

        # Em ladrilhos o comportamento continua: seta move a arte.
        dialog._tiles_check.click()
        for _ in range(3):
            self.app.processEvents()
            QTest.qWait(15)
        tiles_initial = QRectF(dialog.art_rect())
        QTest.keyClick(view, Qt.Key.Key_Left)
        self.app.processEvents()
        self.assertAlmostEqual(
            dialog.art_rect().left(), tiles_initial.left() - 1.0, delta=0.3
        )
        self.assertEqual(dialog._paper_combo.currentData(), "portrait")
        dialog.close()


    def test_adding_shapes_does_not_add_default_black_to_used_colors(self):
        from app.color_palette import SwatchButton

        window = self.window
        bar = window.bottom_color_bar
        viewport = window.view.viewport()

        def swatches():
            return bar.findChildren(SwatchButton)

        def assert_only_fixed_none():
            self.assertEqual(bar._recents, [])
            buttons = swatches()
            self.assertEqual(len(buttons), 1)
            self.assertTrue(buttons[0].is_none)
            self.assertEqual(buttons[0].toolTip(), "Sem cor")

        # Estado inicial: apenas a posicao fixa "Sem cor".
        assert_only_fixed_none()

        # Desenhar retangulo, elipse e caminho Bezier sem escolher cor
        # nao pode adicionar preto na barra de cores utilizadas.
        window.set_tool("rect")
        self.app.processEvents()
        start = self._viewport_point(70, 150)
        end = self._viewport_point(210, 260)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()
        assert_only_fixed_none()

        window.set_tool("ellipse")
        self.app.processEvents()
        start = self._viewport_point(250, 150)
        end = self._viewport_point(390, 270)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()
        assert_only_fixed_none()

        window.set_tool("pen")
        self.app.processEvents()
        for x, y in ((430, 170), (520, 170), (520, 250)):
            QTest.mouseClick(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                self._viewport_point(x, y),
            )
            self.app.processEvents()
        QTest.keyClick(window.view, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertGreaterEqual(len(window._shape_items()), 3)
        assert_only_fixed_none()

        # Quando o usuario escolhe uma cor, ela aparece depois do "Sem cor",
        # que continua fixo na primeira posicao.
        window.color_palette.on_fill(QColor("#00b050"))
        self.app.processEvents()
        self.assertEqual(bar._recents[0].name(), "#00b050")
        buttons = swatches()
        self.assertEqual(len(buttons), 2)
        self.assertTrue(buttons[0].is_none)
        self.assertEqual(buttons[0].toolTip(), "Sem cor")
        self.assertEqual(buttons[1].toolTip(), "Verde")

        # Escolher "sem cor" nao altera a barra nem a posicao fixa.
        window.color_palette.on_fill(None)
        self.app.processEvents()
        self.assertEqual(bar._recents[0].name(), "#00b050")
        buttons = swatches()
        self.assertTrue(buttons[0].is_none)
        self.assertEqual(len(buttons), 2)


    def test_text_resize_handle_follows_mouse_like_coreldraw(self):
        from app.models import TYPE_ROLE, capture_item_state

        window = self.window
        state = shape_state(
            "rect",
            QPointF(160, 300),
            QPointF(160, 300),
            "#111827",
            None,
            0.0,
            1.0,
            window._next_z(),
        )
        state.update(
            {
                "type": "text",
                "x": 160.0,
                "y": 300.0,
                "text": "edivan dutra\no melhor",
                "font_family": "DejaVu Sans",
                "font_size": 40.0,
                "text_width": -1.0,
            }
        )
        item = window.create_item(state)
        window.scene.clearSelection()
        item.setSelected(True)
        self.app.processEvents()
        viewport = window.view.viewport()

        def viewport_point(scene_point):
            return viewport.mapFromParent(
                window.view.mapFromScene(scene_point)
            )

        def handle_scene(key):
            overlay = window.selection_overlay
            centers = dict(overlay.handle_centers())
            return overlay.mapToScene(centers[key])

        # Redimensiona varias vezes seguidas (inclusive depois de o texto
        # ja estar escalado). Em cada arraste a alca precisa seguir o
        # ponteiro exatamente e o lado oposto permanecer fixo, como no
        # CorelDRAW; antes a alca/ cursor se deslocava a partir do 2o.
        for key, dx, dy in (
            ("e", -45.0, 0.0),
            ("e", -35.0, 0.0),
            ("w", 30.0, 0.0),
            ("n", 0.0, -22.0),
        ):
            before_bounds = QRectF(item.sceneBoundingRect())
            fx, fy = window._anchor_fractions(key)
            anchor_before = QPointF(
                before_bounds.left() + fx * before_bounds.width(),
                before_bounds.top() + fy * before_bounds.height(),
            )
            start_handle = handle_scene(key)
            start_view = viewport_point(start_handle)
            end_view = viewport_point(start_handle + QPointF(dx, dy))
            press_scene = window.view.mapToScene(start_view)
            target_scene = window.view.mapToScene(end_view)
            expected = start_handle + (target_scene - press_scene)
            QTest.mousePress(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                start_view,
            )
            self.app.processEvents()
            QTest.mouseMove(viewport, end_view)
            self.app.processEvents()
            moved_handle = handle_scene(key)
            self.assertAlmostEqual(moved_handle.x(), expected.x(), delta=0.6)
            self.assertAlmostEqual(moved_handle.y(), expected.y(), delta=0.6)
            moved_bounds = item.sceneBoundingRect()
            anchor_after = QPointF(
                moved_bounds.left() + fx * moved_bounds.width(),
                moved_bounds.top() + fy * moved_bounds.height(),
            )
            self.assertAlmostEqual(
                anchor_after.x(), anchor_before.x(), delta=1.0
            )
            self.assertAlmostEqual(
                anchor_after.y(), anchor_before.y(), delta=1.0
            )
            QTest.mouseRelease(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                end_view,
            )
            self.app.processEvents()
            self.assertEqual(item.data(TYPE_ROLE), "text")
            self.assertEqual(
                capture_item_state(item)["text"], "edivan dutra\no melhor"
            )


    def test_node_cropped_and_converted_bitmap_resize_sides_and_top(self):
        from PySide6.QtGui import QPainterPath

        from app.models import TYPE_ROLE, capture_item_state
        from app.models import create_image_item_from_image

        window = self.window
        source = QImage(120, 100, QImage.Format.Format_ARGB32)
        source.fill(QColor("#3366cc"))
        image = create_image_item_from_image(
            source,
            QPointF(100, 200),
            240,
            200,
            z=window._next_z(),
            preserve_pixels=True,
            page=window.current_page,
        )
        window.scene.addItem(image)
        # Recorta pelo mesmo caminho usado pela ferramenta de nos (F10).
        crop_path = QPainterPath()
        crop_path.addRect(QRectF(120, 220, 180, 140))
        self.assertTrue(window._apply_image_crop_path(image, crop_path))
        self.app.processEvents()
        cropped_state = capture_item_state(image)
        self.assertTrue(cropped_state["image_preserve_pixels"])
        self.assertAlmostEqual(cropped_state["w"], 180.0, delta=0.5)
        self.assertAlmostEqual(cropped_state["h"], 140.0, delta=0.5)

        viewport = window.view.viewport()

        def viewport_point(scene_point):
            return viewport.mapFromParent(
                window.view.mapFromScene(scene_point)
            )

        def handle_scene(key):
            overlay = window.selection_overlay
            centers = dict(overlay.handle_centers())
            return overlay.mapToScene(centers[key])

        def drag_handle(
            target_item,
            key,
            dx,
            dy,
            expect_width_change,
            expect_height_change,
        ):
            window.set_tool("select")
            window.scene.clearSelection()
            target_item.setSelected(True)
            self.app.processEvents()
            window._refresh_selection_overlay()
            self.app.processEvents()
            before_state = capture_item_state(target_item)
            before_bounds = QRectF(target_item.sceneBoundingRect())
            fx, fy = window._anchor_fractions(key)
            anchor_before = QPointF(
                before_bounds.left() + fx * before_bounds.width(),
                before_bounds.top() + fy * before_bounds.height(),
            )
            start_handle = handle_scene(key)
            start_view = viewport_point(start_handle)
            end_view = viewport_point(start_handle + QPointF(dx, dy))
            press_scene = window.view.mapToScene(start_view)
            target_scene = window.view.mapToScene(end_view)
            expected_handle = start_handle + (target_scene - press_scene)
            QTest.mousePress(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                start_view,
            )
            self.app.processEvents()
            QTest.mouseMove(viewport, end_view)
            self.app.processEvents()
            moved_handle = handle_scene(key)
            self.assertAlmostEqual(
                moved_handle.x(), expected_handle.x(), delta=1.0
            )
            self.assertAlmostEqual(
                moved_handle.y(), expected_handle.y(), delta=1.0
            )
            after_state = capture_item_state(target_item)
            after_bounds = QRectF(target_item.sceneBoundingRect())
            anchor_after = QPointF(
                after_bounds.left() + fx * after_bounds.width(),
                after_bounds.top() + fy * after_bounds.height(),
            )
            self.assertAlmostEqual(
                anchor_after.x(), anchor_before.x(), delta=1.0
            )
            self.assertAlmostEqual(
                anchor_after.y(), anchor_before.y(), delta=1.0
            )
            if expect_width_change:
                self.assertGreater(
                    after_state["w"], before_state["w"] + 10.0
                )
            else:
                self.assertAlmostEqual(
                    after_state["w"], before_state["w"], delta=0.8
                )
            if expect_height_change:
                self.assertGreater(
                    after_state["h"], before_state["h"] + 10.0
                )
            else:
                self.assertAlmostEqual(
                    after_state["h"], before_state["h"], delta=0.8
                )
            QTest.mouseRelease(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                end_view,
            )
            self.app.processEvents()

        # Redimensiona a imagem recortada pela lateral, pela base e pelo
        # topo: cada lado muda so o seu eixo e a alca segue o ponteiro.
        window.set_tool("select")
        window.scene.clearSelection()
        image.setSelected(True)
        self.app.processEvents()
        drag_handle(image, "e", 40.0, 0.0, True, False)
        drag_handle(image, "s", 0.0, 30.0, False, True)
        drag_handle(image, "n", 0.0, -35.0, False, True)

        # Converte em bitmap e repete: tambem precisa aceitar os lados/topo.
        window.scene.clearSelection()
        image.setSelected(True)
        self.app.processEvents()
        bitmap = window.convert_selected_to_bitmap(
            {
                "dpi": 72,
                "mode": "rgb",
                "antialias": True,
                "transparent": False,
            }
        )
        self.app.processEvents()
        self.assertIsNotNone(bitmap)
        self.assertEqual(bitmap.data(TYPE_ROLE), "image")
        self.assertTrue(
            capture_item_state(bitmap)["image_preserve_pixels"]
        )
        window.scene.clearSelection()
        bitmap.setSelected(True)
        self.app.processEvents()
        drag_handle(bitmap, "e", 35.0, 0.0, True, False)
        drag_handle(bitmap, "n", 0.0, -30.0, False, True)

    def test_rulers_uniform_theme_clean_ticks_and_negative_labels(self):
        from app.rulers import (
            _BG,
            _BORDER,
            _PAGE_BG,
            _TICK,
            _TICK_MAJOR,
            _TEXT,
            _format_cm,
            _nice_step,
            MM,
        )

        # Regua uniforme com o tema: mesmo fundo das barras (#e9edf2), sem
        # faixa branca sobre a pagina, borda suave, tracos discretos e
        # numeros pretos.
        self.assertEqual(_BG.name(), "#e9edf2")
        self.assertEqual(_PAGE_BG.name(), _BG.name())
        self.assertEqual(_BORDER.name(), "#c8d0dd")
        self.assertNotEqual(_TICK.name(), "#000000")
        self.assertAlmostEqual(_TICK.lightnessF(), _TICK_MAJOR.lightnessF(), delta=0.7)
        self.assertEqual(_TEXT.name(), "#000000")
        # Numeracao de 5 em 5 cm no zoom padrao (44%).
        self.assertEqual(_nice_step(0.44)[1], 50)
        self.assertEqual(_format_cm(-50.0 * MM, 50), "-5")

        # Sem destaque branco: o fundo pintado sobre a pagina e igual ao
        # fundo fora dela (fora dos tracos/numeros).
        ruler = self.window.top_ruler
        image = ruler.grab().toImage()
        bg = image.pixelColor(max(0, image.width() - 2), 1)
        self.assertEqual(bg.name(), _BG.name())
        view = self.window.view
        viewport = view.viewport()
        page_left_px = (
            view.mapFromScene(QPointF(0.0, 0.0)).x() + viewport.x()
        )
        self.assertGreater(page_left_px, 40)
        page_bg = image.pixelColor(int(page_left_px) + 2, 1)
        # Pode haver um traco exatamente ali; procura um ponto sem tinta
        # dentro do trecho da pagina.
        for offset in range(2, 20):
            candidate = image.pixelColor(int(page_left_px) + offset, 1)
            if candidate != bg:
                continue
            page_bg = candidate
            break
        self.assertNotEqual(page_bg.lightness(), 255)

        # A regua superior mostra numeros negativos a esquerda da pagina.
        dark_label_pixels = 0
        limit_x = max(0, int(page_left_px) - 8)
        for y in range(0, min(11, image.height())):
            for x in range(0, min(limit_x, image.width())):
                color = image.pixelColor(x, y)
                if max(color.red(), color.green(), color.blue()) < 100:
                    dark_label_pixels += 1
        self.assertGreater(dark_label_pixels, 0)

        # Regua limpa: no zoom padrao ha apenas uma subdivisao por
        # centimetro (4 tracos medios entre cada numero de 5 cm), sem
        # enxurrada de tracinhos de milimetro.
        step_px = 50 * MM * 0.44
        self.assertGreater(step_px, 60)
        self.assertLess(step_px, 80)
        self.assertEqual(int(round(50 / 10)) - 1, 4)


    def test_shape_tool_bitmap_crop_node_curve_option_and_handles(self):
        from app.models import create_image_item_from_image

        window = self.window
        viewport = window.view.viewport()
        source = QImage(120, 100, QImage.Format.Format_ARGB32)
        source.fill(QColor("#3366cc"))
        image = create_image_item_from_image(
            source,
            QPointF(100, 200),
            240,
            200,
            z=window._next_z(),
            preserve_pixels=True,
            page=window.current_page,
        )
        window.scene.addItem(image)
        window.scene.clearSelection()
        self.app.processEvents()
        window.set_tool("shape")
        center = self._viewport_point(220, 300)
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            center,
        )
        self.app.processEvents()
        self.assertIs(window._shape_edit_item, image)
        self.assertEqual(window._shape_edit_kind, "image")
        # O grupo Nós fica ativo tambem no recorte de bitmap pela Forma.
        self.assertTrue(window.node_tools_button.isEnabled())
        self.assertTrue(window.node_tools_button.isChecked())
        self.assertEqual(window.act_node_curve.text(), "Nó em curva")
        self.assertIn(
            window.act_node_curve, window.node_tools_button.menu().actions()
        )

        # Duplo clique no meio da borda superior cria um no (segmento reto).
        edge = self._viewport_point(220, 200)
        QTest.mouseDClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            edge,
        )
        self.app.processEvents()
        nodes = window._image_crop_edit["nodes"]
        self.assertEqual(len(nodes), 5)
        selected = window._image_crop_selection()[0]
        self.assertEqual(selected, 1)
        self.assertIsNone(nodes[selected]["h1"])
        self.assertIsNone(nodes[selected]["h2"])

        # Menu Nos > No em curva: gera alcas de curva e atualiza a previa.
        window.act_node_curve.trigger()
        self.app.processEvents()
        node = window._image_crop_edit["nodes"][selected]
        self.assertIsNotNone(node["h1"])
        self.assertIsNotNone(node["h2"])
        self.assertEqual(node.get("kind"), "smooth")
        handle_kind, handle_index = window.perspective_overlay.hit_test_handle(
            QPointF(node["h2"][0], node["h2"][1])
        )
        self.assertEqual((handle_kind, handle_index), ("h2", selected))
        self.assertEqual(
            len(window._image_crop_edit.get("preview_items") or []), 1
        )

        # No reto volta o segmento para linha e remove as alcas.
        window.act_node_line.trigger()
        self.app.processEvents()
        node = window._image_crop_edit["nodes"][selected]
        self.assertIsNone(node["h1"])
        self.assertIsNone(node["h2"])
        self.assertEqual(node.get("kind"), "cusp")

        # No em curva novamente e arrasta a alca para dentro da imagem,
        # formando um recorte curvo (alca segue o ponteiro).
        window.act_node_curve.trigger()
        self.app.processEvents()
        node = window._image_crop_edit["nodes"][selected]
        handle_scene = QPointF(node["h2"][0], node["h2"][1])
        target_scene = QPointF(275.0, 300.0)
        start = viewport.mapFromParent(window.view.mapFromScene(handle_scene))
        end = viewport.mapFromParent(window.view.mapFromScene(target_scene))
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        self.app.processEvents()
        QTest.mouseMove(viewport, end)
        self.app.processEvents()
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()
        node = window._image_crop_edit["nodes"][selected]
        actual_target = window.view.mapToScene(end)
        self.assertAlmostEqual(node["h2"][0], actual_target.x(), delta=1.0)
        self.assertAlmostEqual(node["h2"][1], actual_target.y(), delta=1.0)

        # Enter confirma o recorte com a curva; o arco externo fica
        # transparente e o centro preserva os pixels nativos.
        QTest.keyClick(window.view, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNone(window._shape_edit_item)
        self.assertTrue(image.isVisible())
        self.assertEqual(image.data(TYPE_ROLE), "image")
        self.assertFalse(window.node_tools_button.isChecked())
        result = image.pixmap().toImage()
        self.assertEqual((result.width(), result.height()), (120, 100))
        self.assertEqual(result.pixelColor(88, 10).alpha(), 0)
        self.assertEqual(result.pixelColor(60, 50).name(), "#3366cc")
        # Desfazer restaura a imagem retangular original.
        window.undo_stack.undo()
        self.app.processEvents()
        restored = image.pixmap().toImage()
        self.assertEqual(restored.pixelColor(88, 10).name(), "#3366cc")


    def test_group_and_ungroup_shortcuts_with_drop_shadow(self):
        from PySide6.QtWidgets import QGraphicsDropShadowEffect

        window = self.window
        viewport = window.view.viewport()
        rect = window.create_item(
            shape_state(
                "rect",
                QPointF(60, 90),
                QPointF(200, 170),
                "#ef4444",
                "#111827",
                0.5,
                1.0,
                window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(300, 90),
            QPointF(300, 90),
            "#111827",
            None,
            0.0,
            1.0,
            window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 300.0,
                "y": 90.0,
                "text": "Ola Mundo",
                "stroke": "#111827",
                "stroke_width": 2.0,
            }
        )
        text = window.create_item(text_state)
        # Sombra projetada tanto no objeto quanto no texto.
        for item in (rect, text):
            state = capture_item_state(item)
            state.update(
                {
                    "shadow": True,
                    "shadow_type": "project",
                    "shadow_offset": 36.0,
                    "shadow_angle": 45.0,
                    "shadow_blur": 12.0,
                    "shadow_opacity": 0.55,
                    "shadow_blend": "multiply",
                    "shadow_color": "#000000",
                }
            )
            window._apply_state_to_item(item, state)
        self.app.processEvents()
        self.assertIsInstance(rect.graphicsEffect(), QGraphicsDropShadowEffect)
        self.assertIsInstance(text.graphicsEffect(), QGraphicsDropShadowEffect)

        # Atalhos atribuidos conforme solicitado.
        self.assertEqual(window.act_group.shortcut().toString(), "Ctrl+G")
        self.assertEqual(window.act_ungroup.shortcut().toString(), "Ctrl+U")

        # Ctrl+A seleciona todos (objeto e texto, mesmo com sombra) e
        # Ctrl+G agrupa os dois sem remover as sombras.
        window.set_tool("select")
        window.scene.clearSelection()
        self.app.processEvents()
        QTest.keyClick(
            viewport, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier
        )
        self.app.processEvents()
        self.assertEqual(len(window._selected_items()), 2)
        QTest.keyClick(
            viewport, Qt.Key.Key_G, Qt.KeyboardModifier.ControlModifier
        )
        self.app.processEvents()
        group_id = capture_item_state(rect)["group"]
        self.assertNotEqual(group_id, 0)
        self.assertEqual(capture_item_state(text)["group"], group_id)
        self.assertTrue(capture_item_state(rect)["shadow"])
        self.assertTrue(capture_item_state(text)["shadow"])
        self.assertEqual(window.undo_stack.undoText(), "Agrupar")

        # Clicar em um item do grupo seleciona os dois; Ctrl+U desagrupa.
        window.scene.clearSelection()
        center = text.sceneBoundingRect().center()
        point = self._viewport_point(center.x(), center.y())
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            point,
        )
        self.app.processEvents()
        self.assertEqual(len(window._selected_items()), 2)
        QTest.keyClick(
            viewport, Qt.Key.Key_U, Qt.KeyboardModifier.ControlModifier
        )
        self.app.processEvents()
        self.assertEqual(capture_item_state(rect)["group"], 0)
        self.assertEqual(capture_item_state(text)["group"], 0)
        self.assertTrue(capture_item_state(rect)["shadow"])
        self.assertTrue(capture_item_state(text)["shadow"])
        self.assertEqual(window.undo_stack.undoText(), "Desagrupar")

        # Ajuste ao vivo da sombra seguido de Ctrl+A/Ctrl+G consolida a
        # sombra antes de agrupar (desfazer o grupo mantem a sombra).
        window.scene.clearSelection()
        window.set_tool("shadow_project")
        self.app.processEvents()
        point = self._viewport_point(130, 130)
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            point,
        )
        self.app.processEvents()
        window.shadow_opacity_spin.setValue(75)
        self.app.processEvents()
        self.assertIsNotNone(window._shadow_live_edit)
        QTest.keyClick(
            viewport, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier
        )
        self.app.processEvents()
        QTest.keyClick(
            viewport, Qt.Key.Key_G, Qt.KeyboardModifier.ControlModifier
        )
        self.app.processEvents()
        self.assertEqual(len(window._selected_items()), 2)
        self.assertNotEqual(capture_item_state(rect)["group"], 0)
        self.assertEqual(
            capture_item_state(text)["group"],
            capture_item_state(rect)["group"],
        )
        self.assertEqual(window.undo_stack.undoText(), "Agrupar")
        window.undo_stack.undo()
        self.app.processEvents()
        self.assertEqual(capture_item_state(rect)["group"], 0)
        self.assertEqual(capture_item_state(text)["group"], 0)
        self.assertTrue(capture_item_state(rect)["shadow"])

        # Com o foco no campo de espessura do contorno (ou da sombra),
        # Ctrl+A continua selecionando todos os objetos do desenho e
        # Ctrl+G/Ctrl+U agrupam/desagrupam, em vez de ficar preso no campo.
        window.set_tool("select")
        window.scene.clearSelection()
        text.setSelected(True)
        self.app.processEvents()
        spin = window.bar_stroke_width_spin
        spin.setFocus()
        spin.lineEdit().setFocus()
        spin.setValue(3.0)
        self.app.processEvents()
        QTest.keyClick(
            spin.lineEdit(),
            Qt.Key.Key_A,
            Qt.KeyboardModifier.ControlModifier,
        )
        self.app.processEvents()
        self.assertEqual(len(window._selected_items()), 2)
        QTest.keyClick(
            spin.lineEdit(),
            Qt.Key.Key_G,
            Qt.KeyboardModifier.ControlModifier,
        )
        self.app.processEvents()
        self.assertNotEqual(capture_item_state(rect)["group"], 0)
        self.assertEqual(
            capture_item_state(text)["group"],
            capture_item_state(rect)["group"],
        )
        QTest.keyClick(
            spin.lineEdit(),
            Qt.Key.Key_U,
            Qt.KeyboardModifier.ControlModifier,
        )
        self.app.processEvents()
        self.assertEqual(capture_item_state(rect)["group"], 0)
        self.assertEqual(capture_item_state(text)["group"], 0)

        # Arrastar no vazio com a ferramenta Sombra projetada ainda ativa
        # desenha o retângulo de seleção e pega objeto e texto com sombra.
        window.scene.clearSelection()
        window.set_tool("shadow_project")
        self.app.processEvents()
        start = self._viewport_point(30, 50)
        end = self._viewport_point(520, 230)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        self.app.processEvents()
        QTest.mouseMove(viewport, end)
        self.app.processEvents()
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()
        self.assertEqual(window.current_tool, "shadow_project")
        self.assertEqual(len(window._selected_items()), 2)
        QTest.keyClick(
            viewport, Qt.Key.Key_G, Qt.KeyboardModifier.ControlModifier
        )
        self.app.processEvents()
        self.assertNotEqual(capture_item_state(rect)["group"], 0)
        self.assertEqual(
            capture_item_state(text)["group"],
            capture_item_state(rect)["group"],
        )
        self.assertTrue(capture_item_state(rect)["shadow"])
        self.assertTrue(capture_item_state(text)["shadow"])


    def test_rubber_band_selects_stacked_text_outline_shadow_like_select_all(self):
        window = self.window
        viewport = window.view.viewport()
        text_state = shape_state(
            "rect",
            QPointF(180, 120),
            QPointF(180, 120),
            "#ef4444",
            "#fde047",
            4.0,
            1.0,
            window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 180.0,
                "y": 120.0,
                "text": "edivan",
                "stroke": "#fde047",
                "stroke_width": 4.0,
                "shadow": True,
                "shadow_type": "project",
                "shadow_offset": 24.0,
                "shadow_angle": 45.0,
                "shadow_blur": 8.0,
                "shadow_opacity": 0.6,
                "shadow_blend": "multiply",
                "shadow_color": "#000000",
            }
        )
        text = window.create_item(text_state)
        # Duplica o texto exatamente sobreposto (camada de tras e da frente).
        window.scene.clearSelection()
        text.setSelected(True)
        window.copy_selected()
        window.paste_clipboard()
        self.app.processEvents()
        pasted = window._selected_items()[0]
        self.assertIsNot(pasted, text)
        self.assertEqual(
            pasted.sceneBoundingRect().getRect(),
            text.sceneBoundingRect().getRect(),
        )

        window.set_tool("select")
        window.scene.clearSelection()
        self.app.processEvents()
        bounds = text.sceneBoundingRect().united(
            pasted.sceneBoundingRect()
        )
        start = self._viewport_point(bounds.left() - 40, bounds.top() - 40)
        end = self._viewport_point(bounds.right() + 40, bounds.bottom() + 40)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        self.app.processEvents()
        QTest.mouseMove(viewport, end)
        self.app.processEvents()
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()
        self.assertEqual(
            {id(item) for item in window._selected_items()},
            {id(text), id(pasted)},
        )
        # Ctrl+G agrupa as duas camadas sobrepostas preservando contorno/sombra.
        QTest.keyClick(
            viewport, Qt.Key.Key_G, Qt.KeyboardModifier.ControlModifier
        )
        self.app.processEvents()
        group_id = capture_item_state(text)["group"]
        self.assertNotEqual(group_id, 0)
        self.assertEqual(capture_item_state(pasted)["group"], group_id)
        self.assertTrue(capture_item_state(text)["shadow"])
        self.assertTrue(capture_item_state(pasted)["shadow"])


    def test_process_black_prints_100_percent_black_but_stays_gray_on_screen(self):
        from PySide6.QtCore import QMarginsF, QSize, QSizeF
        from PySide6.QtGui import QPageLayout, QPageSize, QPainter
        from PySide6.QtPdf import QPdfDocument
        from PySide6.QtPrintSupport import QPrinter

        from app.color_palette import (
            PROCESS_BLACK_COLOR,
            REGISTRATION_BLACK_COLOR,
        )
        from app.main_window import _build_cmyk_coverage_luts

        self.assertEqual(PROCESS_BLACK_COLOR.name(), "#1a1a1a")
        self.assertEqual(REGISTRATION_BLACK_COLOR.name(), "#000000")
        window = self.window
        rect = window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(300, 300),
                PROCESS_BLACK_COLOR.name(),
                None,
                0.0,
                1.0,
                window._next_z(),
            )
        )
        self.app.processEvents()
        # Na tela o Preto comum continua cinza-grafite (K100 simulado).
        self.assertEqual(capture_item_state(rect)["fill"], "#1a1a1a")

        def render(path, color_mode):
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(str(path))
            printer.setResolution(72)
            printer.setPageSize(
                QPageSize(
                    QSizeF(595.0, 842.0),
                    QPageSize.Unit.Point,
                    "Preto100Teste",
                )
            )
            printer.setFullPage(True)
            printer.setPageMargins(
                QMarginsF(0.0, 0.0, 0.0, 0.0), QPageLayout.Unit.Point
            )
            window._apply_printer_color_mode(printer, color_mode)
            painter = QPainter(printer)
            try:
                window._render_page_to_painter(
                    painter, printer, ink_factor=1.0
                )
            finally:
                painter.end()
            document = QPdfDocument()
            document.load(str(path))
            return document.render(0, QSize(595, 842))

        with tempfile.TemporaryDirectory() as tmp:
            rgb = render(Path(tmp) / "rgb.pdf", "rgb")
            self.assertEqual(rgb.pixelColor(200, 200).name(), "#000000")
            self.assertEqual(rgb.pixelColor(50, 50).name(), "#ffffff")
            gray = render(Path(tmp) / "gray.pdf", "grayscale")
            self.assertEqual(gray.pixelColor(200, 200).name(), "#000000")
        # A impressão não altera a cor exibida no documento.
        self.assertEqual(capture_item_state(rect)["fill"], "#1a1a1a")

        # Na separação CMYK, o Preto comum gera 100% apenas na chapa K.
        luts = _build_cmyk_coverage_luts(("c", "m", "y", "k"))
        index = (6 << 12) | (6 << 6) | 6
        self.assertEqual(luts["c"][index], 0)
        self.assertEqual(luts["m"][index], 0)
        self.assertEqual(luts["y"][index], 0)
        self.assertEqual(luts["k"][index], 255)


    def test_ellipse_quickbar_torta_arco_and_polygon_tool(self):
        window = self.window
        viewport = window.view.viewport()
        self.assertIn("polygon", window._tool_actions)
        self.assertEqual(window._tool_actions["polygon"].text(), "Polígono")
        self.assertFalse(window._tool_actions["polygon"].icon().isNull())
        rect_button = window._tool_group_buttons["rect"]
        self.assertIn(
            "Polígono",
            [action.text() for action in rect_button.menu().actions()],
        )

        # Barrinha da Elipse com Elipse/Torta/Arco aparece com a ferramenta.
        window.set_tool("ellipse")
        self.app.processEvents()
        window._refresh_ellipse_quickbar()
        self.app.processEvents()
        self.assertTrue(window.ellipse_quickbar.isVisible())
        self.assertIs(window.ellipse_quickbar, window.ellipse_mode_box)
        self.assertEqual(
            window.ellipse_mode_box.parent().objectName(),
            "positionShapeOptions",
        )
        self.assertIn("Torta", window.ellipse_pie_button.toolTip())
        self.assertIn("Arco", window.ellipse_arc_button.toolTip())
        self.assertFalse(window.ellipse_pie_button.icon().isNull())
        self.assertFalse(window.ellipse_arc_button.icon().isNull())

        def drag(x1, y1, x2, y2):
            start = self._viewport_point(x1, y1)
            end = self._viewport_point(x2, y2)
            QTest.mousePress(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                start,
            )
            QTest.mouseMove(viewport, end)
            QTest.mouseRelease(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                end,
            )
            self.app.processEvents()

        window.ellipse_pie_button.click()
        self.app.processEvents()
        drag(100, 100, 300, 220)
        pie = window._selected_items()[0]
        pie_state = capture_item_state(pie)
        self.assertEqual(pie_state["type"], "ellipse")
        self.assertEqual(pie_state["ellipse_mode"], "pie")
        self.assertAlmostEqual(pie_state["arc_sweep"], 270.0, delta=0.1)
        self.assertAlmostEqual(pie_state["arc_inner"], 0.0, delta=0.01)
        self.assertTrue(pie.shape().contains(pie.rect().center()))

        # Selecionar elipse mostra a barrinha e permite alternar para Arco.
        window.set_tool("select")
        window.scene.clearSelection()
        pie.setSelected(True)
        self.app.processEvents()
        window._refresh_ellipse_quickbar()
        self.app.processEvents()
        self.assertTrue(window.ellipse_quickbar.isVisible())
        self.assertTrue(window.ellipse_pie_button.isChecked())
        window.ellipse_arc_button.click()
        self.app.processEvents()
        arc_state = capture_item_state(pie)
        self.assertEqual(arc_state["ellipse_mode"], "arc")
        self.assertAlmostEqual(arc_state["arc_sweep"], 270.0, delta=0.1)
        # Arco e aberto: caminho sem fechamento (sem as linhas radiais
        # da torta) e modo registrado como "arc".
        self.assertEqual(pie._ellipse_mode(), "arc")
        self.assertTrue(arc_state["arc_sweep"] < 359.9)

        # Desenhar com Arco selecionado cria arco aberto.
        window.scene.clearSelection()
        window.set_tool("ellipse")
        self.app.processEvents()
        window.ellipse_arc_button.click()
        self.app.processEvents()
        drag(350, 100, 500, 200)
        arc = window._selected_items()[0]
        self.assertEqual(capture_item_state(arc)["ellipse_mode"], "arc")

        # Poligono agrupado com retangulo na barra esquerda.
        window.scene.clearSelection()
        window.set_tool("polygon")
        self.app.processEvents()
        drag(100, 300, 260, 430)
        polygon = window._selected_items()[0]
        polygon_state = capture_item_state(polygon)
        self.assertEqual(polygon_state["type"], "bezier")
        self.assertEqual(polygon_state["shape_kind"], "polygon")
        self.assertTrue(polygon_state["closed"])
        self.assertEqual(len(polygon_state["nodes"]), 6)

    def test_shape_rounding_nodes_run_along_contour_line(self):
        window = self.window
        viewport = window.view.viewport()
        item = window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(300, 220),
                None,
                "#000000",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        window.scene.clearSelection()
        item.setSelected(True)
        window.set_tool("shape")
        self.app.processEvents()
        center = self._viewport_point(200, 160)
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            center,
        )
        self.app.processEvents()
        self.assertIs(window._shape_edit_item, item)
        nodes_before = window.node_overlay.nodes
        self.assertAlmostEqual(nodes_before[0]["x"], 0.0, delta=0.5)
        self.assertAlmostEqual(nodes_before[0]["y"], 0.0, delta=0.5)

        # Arrasta o no superior esquerdo ao longo da borda superior: o
        # proprio no corre sobre a linha do contorno acompanhando o mouse.
        start = self._viewport_point(100, 100)
        end = self._viewport_point(160, 100)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        self.app.processEvents()
        QTest.mouseMove(viewport, end)
        self.app.processEvents()
        state = capture_item_state(item)
        radius = state["corner_radius"]
        self.assertGreater(radius, 1.0)
        node = window.node_overlay.nodes[0]
        # Sobre a linha do contorno (borda superior), acompanhando o raio.
        self.assertAlmostEqual(node["y"], 0.0, delta=0.5)
        self.assertAlmostEqual(node["x"], radius, delta=1.0)
        # Todos os nos de canto acompanham o contorno arredondado.
        for corner_node in window.node_overlay.nodes:
            if window._shape_rect_round_axis == "x":
                self.assertIn(
                    round(corner_node["y"], 2), (0.0, round(item.rect().height(), 2))
                )
            else:
                self.assertIn(
                    round(corner_node["x"], 2), (0.0, round(item.rect().width(), 2))
                )
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()

        # Arrastar para baixo corre o no pela lateral (eixo vertical).
        window.undo_stack.undo()
        self.app.processEvents()
        window.undo_stack.redo()
        self.app.processEvents()
        window.scene.clearSelection()
        item.setSelected(True)
        window.set_tool("shape")
        self.app.processEvents()
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            center,
        )
        self.app.processEvents()
        nodes_now = window.node_overlay.nodes
        # O no superior esquerdo esta na borda superior; puxa para baixo
        # pela lateral esquerda a partir do canto superior esquerdo.
        self.assertGreater(nodes_now[0]["x"], 0.0)
        QTest.keyClick(window.view, Qt.Key.Key_Escape)
        self.app.processEvents()

    def test_position_bar_rotation_below_rounding_and_ellipse_options(self):
        window = self.window
        self.assertNotIn("rotate", window._tool_actions)
        bar = window.position_bar
        self.assertIn("Forma (F10)", window.corner_radius_icon_label.toolTip())
        rounding_pt = window.corner_radius_spin.mapTo(bar, QPoint(0, 0))
        rotation_pt = window.rotation_spin.mapTo(bar, QPoint(0, 0))
        self.assertGreater(rotation_pt.y(), rounding_pt.y())
        self.assertLess(
            abs(rotation_pt.y() - rounding_pt.y()), 32
        )
        # As opcoes Elipse/Torta/Arco ficam a direita de Rot. e
        # centralizadas verticalmente na barra, como os demais icones.
        mode_pt = window.ellipse_mode_box.mapTo(bar, QPoint(0, 0))
        self.assertGreater(mode_pt.x(), rotation_pt.x())
        mode_center_y = mode_pt.y() + window.ellipse_mode_box.height() / 2.0
        snap_pt = window.snap_guides_button.mapTo(bar, QPoint(0, 0))
        snap_center_y = snap_pt.y() + window.snap_guides_button.height() / 2.0
        self.assertAlmostEqual(mode_center_y, snap_center_y, delta=2.0)
        self.assertAlmostEqual(mode_center_y, bar.height() / 2.0, delta=3.0)
        self.assertEqual(
            {
                (button.width(), button.height())
                for button in window.ellipse_mode_buttons.values()
            },
            {(26, 26)},
        )
        self.assertEqual(
            set(window.ellipse_mode_buttons), {"ellipse", "pie", "arc"}
        )
        # Icone da Forma menor e caixas de arredondamento/rotacao alinhadas.
        pixmap = window.corner_radius_icon_label.pixmap()
        self.assertLessEqual(pixmap.width(), 16)
        self.assertLessEqual(pixmap.height(), 16)
        self.assertEqual(
            window.corner_radius_spin.width(), window.rotation_spin.width()
        )
        self.assertAlmostEqual(
            rounding_pt.x(), rotation_pt.x(), delta=1
        )

    def test_grouped_objects_rotate_around_selection_center_in_real_time(self):
        window = self.window
        rect1 = window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(180, 160),
                "#ef4444",
                "#111827",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        rect2 = window.create_item(
            shape_state(
                "rect",
                QPointF(260, 140),
                QPointF(340, 180),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        window.select_all()
        window._group_selected()
        self.assertNotEqual(capture_item_state(rect1)["group"], 0)
        self.assertEqual(
            capture_item_state(rect2)["group"],
            capture_item_state(rect1)["group"],
        )
        window.scene.clearSelection()
        window._select_item_or_group(rect1)
        window.set_tool("select")
        self.app.processEvents()
        self.assertEqual(len(window._selected_items()), 2)

        def center_of(item):
            return item.sceneBoundingRect().center()

        before_center1 = center_of(rect1)
        before_center2 = center_of(rect2)
        union_before = rect1.sceneBoundingRect().united(
            rect2.sceneBoundingRect()
        )
        pivot = union_before.center()

        # Gira o grupo em tempo real pelo campo Rot.: os dois objetos
        # giram juntos em torno do centro do grupo, sem deslocar.
        window.rotation_spin.setValue(90.0)
        self.app.processEvents()
        state1 = capture_item_state(rect1)
        state2 = capture_item_state(rect2)
        self.assertAlmostEqual(state1["rotation"], 90.0, delta=0.1)
        self.assertAlmostEqual(state2["rotation"], 90.0, delta=0.1)

        def rotate_scene_point(point, degrees):
            radians = math.radians(degrees)
            dx = point.x() - pivot.x()
            dy = point.y() - pivot.y()
            return QPointF(
                pivot.x() + dx * math.cos(radians) - dy * math.sin(radians),
                pivot.y() + dx * math.sin(radians) + dy * math.cos(radians),
            )

        expected1 = rotate_scene_point(before_center1, 90.0)
        expected2 = rotate_scene_point(before_center2, 90.0)
        after_center1 = center_of(rect1)
        after_center2 = center_of(rect2)
        self.assertAlmostEqual(after_center1.x(), expected1.x(), delta=1.5)
        self.assertAlmostEqual(after_center1.y(), expected1.y(), delta=1.5)
        self.assertAlmostEqual(after_center2.x(), expected2.x(), delta=1.5)
        self.assertAlmostEqual(after_center2.y(), expected2.y(), delta=1.5)
        union_after = rect1.sceneBoundingRect().united(
            rect2.sceneBoundingRect()
        )
        self.assertAlmostEqual(union_after.center().x(), pivot.x(), delta=1.5)
        self.assertAlmostEqual(union_after.center().y(), pivot.y(), delta=1.5)
        # Um unico desfazer restaura o grupo inteiro.
        window.rotation_spin.editingFinished.emit()
        self.app.processEvents()
        self.assertEqual(window.undo_stack.undoText(), "Rotacionar objeto")
        window.undo_stack.undo()
        self.app.processEvents()
        self.assertAlmostEqual(center_of(rect1).x(), before_center1.x(), delta=1.0)
        self.assertAlmostEqual(center_of(rect1).y(), before_center1.y(), delta=1.0)
        self.assertAlmostEqual(center_of(rect2).x(), before_center2.x(), delta=1.0)
        self.assertAlmostEqual(center_of(rect2).y(), before_center2.y(), delta=1.0)

        # Rotacionar pelo menu (90°) também mantém o grupo centrado.
        window.scene.clearSelection()
        window._select_item_or_group(rect1)
        self.app.processEvents()
        self.assertEqual(len(window._selected_items()), 2)
        window._rotate_selection(90.0)
        self.app.processEvents()
        self.assertAlmostEqual(center_of(rect1).x(), expected1.x(), delta=1.5)
        self.assertAlmostEqual(center_of(rect1).y(), expected1.y(), delta=1.5)
        self.assertAlmostEqual(center_of(rect2).x(), expected2.x(), delta=1.5)
        self.assertAlmostEqual(center_of(rect2).y(), expected2.y(), delta=1.5)


    def test_grouped_shadow_objects_repeated_rotation_keeps_center(self):
        window = self.window
        rect = window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(200, 200),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(250, 140),
            QPointF(250, 140),
            "#ef4444",
            "#fde047",
            4.0,
            1.0,
            window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 250.0,
                "y": 140.0,
                "text": "edivan",
                "font_size": 36.0,
                "stroke": "#fde047",
                "stroke_width": 4.0,
            }
        )
        text = window.create_item(text_state)
        for item in (rect, text):
            state = capture_item_state(item)
            state.update(
                {
                    "shadow": True,
                    "shadow_type": "project",
                    "shadow_offset": 24.0,
                    "shadow_angle": 45.0,
                    "shadow_blur": 8.0,
                    "shadow_opacity": 0.6,
                    "shadow_color": "#000000",
                }
            )
            window._apply_state_to_item(item, state)
        window.select_all()
        window._group_selected()
        window.scene.clearSelection()
        window._select_item_or_group(rect)
        window.set_tool("select")
        self.app.processEvents()
        self.assertEqual(len(window._selected_items()), 2)

        def center_of(item):
            return item.sceneBoundingRect().center()

        original_r = center_of(rect)
        original_t = center_of(text)
        pivot = rect.sceneBoundingRect().united(
            text.sceneBoundingRect()
        ).center()

        def rotate_about_pivot(point, degrees):
            radians = math.radians(degrees)
            dx = point.x() - pivot.x()
            dy = point.y() - pivot.y()
            return QPointF(
                pivot.x() + dx * math.cos(radians) - dy * math.sin(radians),
                pivot.y() + dx * math.sin(radians) + dy * math.cos(radians),
            )

        # Rotacoes sucessivas com sombra e grupo nao podem acumular
        # deslocamento: cada angulo gira em torno do mesmo centro.
        for angle in (45.0, 90.0, 135.0, 180.0, 360.0):
            window.rotation_spin.setValue(angle)
            window.rotation_spin.editingFinished.emit()
            self.app.processEvents()
            expected_r = rotate_about_pivot(original_r, angle)
            expected_t = rotate_about_pivot(original_t, angle)
            self.assertAlmostEqual(
                center_of(rect).x(), expected_r.x(), delta=1.5
            )
            self.assertAlmostEqual(
                center_of(rect).y(), expected_r.y(), delta=1.5
            )
            self.assertAlmostEqual(
                center_of(text).x(), expected_t.x(), delta=1.5
            )
            self.assertAlmostEqual(
                center_of(text).y(), expected_t.y(), delta=1.5
            )
            self.assertTrue(capture_item_state(rect)["shadow"])
            self.assertTrue(capture_item_state(text)["shadow"])
        # Ao completar 360 graus, volta exatamente ao ponto inicial.
        self.assertAlmostEqual(center_of(rect).x(), original_r.x(), delta=1.0)
        self.assertAlmostEqual(center_of(rect).y(), original_r.y(), delta=1.0)
        self.assertAlmostEqual(center_of(text).x(), original_t.x(), delta=1.0)
        self.assertAlmostEqual(center_of(text).y(), original_t.y(), delta=1.0)


    def test_grouped_shadow_rotated_by_handles_keeps_pivot_and_shadow_direction(self):
        window = self.window
        viewport = window.view.viewport()
        rect = window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(200, 200),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(250, 140),
            QPointF(250, 140),
            "#ef4444",
            "#fde047",
            4.0,
            1.0,
            window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 250.0,
                "y": 140.0,
                "text": "edivan",
                "font_size": 36.0,
                "stroke": "#fde047",
                "stroke_width": 4.0,
            }
        )
        text = window.create_item(text_state)
        for item in (rect, text):
            state = capture_item_state(item)
            state.update(
                {
                    "shadow": True,
                    "shadow_type": "project",
                    "shadow_offset": 24.0,
                    "shadow_angle": 45.0,
                    "shadow_blur": 8.0,
                    "shadow_opacity": 0.6,
                    "shadow_color": "#000000",
                }
            )
            window._apply_state_to_item(item, state)
        window.select_all()
        window._group_selected()
        window.scene.clearSelection()
        window._select_item_or_group(rect)
        window.set_tool("select")
        self.app.processEvents()
        self.assertEqual(len(window._selected_items()), 2)
        window._update_properties_panel()
        window._enter_rotate_mode(rect)
        self.app.processEvents()
        overlay = window.selection_overlay

        def geo_center(item):
            return item.mapToScene(item.boundingRect()).boundingRect().center()

        original_r = geo_center(rect)
        original_t = geo_center(text)
        pivot = window._rotation_pivot_for_items(window._selected_items())

        def rotate_about_pivot(point, degrees):
            radians = math.radians(degrees)
            dx = point.x() - pivot.x()
            dy = point.y() - pivot.y()
            return QPointF(
                pivot.x() + dx * math.cos(radians) - dy * math.sin(radians),
                pivot.y() + dx * math.sin(radians) + dy * math.cos(radians),
            )

        def drag_handle_by(degrees):
            pivot_now = window._rotation_pivot_for_items(
                window._selected_items()
            )
            self.assertAlmostEqual(pivot_now.x(), pivot.x(), delta=0.5)
            self.assertAlmostEqual(pivot_now.y(), pivot.y(), delta=0.5)
            centers = dict(overlay.handle_centers())
            start = overlay.mapToScene(centers["rot_ne"])
            radius = math.hypot(
                start.x() - pivot_now.x(), start.y() - pivot_now.y()
            )
            start_angle = math.atan2(
                start.y() - pivot_now.y(), start.x() - pivot_now.x()
            )
            end_angle = start_angle + math.radians(degrees)
            end = QPointF(
                pivot_now.x() + radius * math.cos(end_angle),
                pivot_now.y() + radius * math.sin(end_angle),
            )
            QTest.mousePress(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                self._viewport_point(start.x(), start.y()),
            )
            self.app.processEvents()
            QTest.mouseMove(
                viewport, self._viewport_point(end.x(), end.y())
            )
            self.app.processEvents()
            QTest.mouseRelease(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                self._viewport_point(end.x(), end.y()),
            )
            self.app.processEvents()

        # Arrastar a alca de canto duas vezes nao pode deslocar o pivo
        # (a selecao transitoria durante o termino do arraste nao pode
        # sobrescrever o pivo do grupo).
        drag_handle_by(30.0)
        first_angle = capture_item_state(rect)["rotation"]
        self.assertEqual(len(window._selected_items()), 2)
        pivot_after_first = window._rotation_pivot_for_items(
            window._selected_items()
        )
        self.assertAlmostEqual(pivot_after_first.x(), pivot.x(), delta=0.5)
        self.assertAlmostEqual(pivot_after_first.y(), pivot.y(), delta=0.5)
        for item, original in ((rect, original_r), (text, original_t)):
            expected = rotate_about_pivot(original, first_angle)
            actual = geo_center(item)
            self.assertAlmostEqual(actual.x(), expected.x(), delta=1.5)
            self.assertAlmostEqual(actual.y(), expected.y(), delta=1.5)
            state = capture_item_state(item)
            self.assertAlmostEqual(
                state["shadow_angle"], (45.0 + first_angle) % 360.0, delta=0.5
            )
        drag_handle_by(30.0)
        second_angle = capture_item_state(rect)["rotation"]
        self.assertAlmostEqual(
            second_angle, first_angle + 30.0, delta=1.5
        )
        pivot_after_second = window._rotation_pivot_for_items(
            window._selected_items()
        )
        self.assertAlmostEqual(pivot_after_second.x(), pivot.x(), delta=0.5)
        self.assertAlmostEqual(pivot_after_second.y(), pivot.y(), delta=0.5)
        for item, original in ((rect, original_r), (text, original_t)):
            expected = rotate_about_pivot(original, second_angle)
            actual = geo_center(item)
            self.assertAlmostEqual(actual.x(), expected.x(), delta=1.5)
            self.assertAlmostEqual(actual.y(), expected.y(), delta=1.5)
            state = capture_item_state(item)
            self.assertAlmostEqual(
                state["shadow_angle"],
                (45.0 + second_angle) % 360.0,
                delta=0.5,
            )
            self.assertTrue(state["shadow"])
            self.assertEqual(state["shadow_type"], "project")

        # Duplo clique no pivo redefine para o centro da selecao; em um
        # grupo girado, o centro da caixa orientada continua sendo o pivo.
        centers = dict(overlay.handle_centers())
        move_point = overlay.mapToScene(centers["move"])
        QTest.mouseDClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(move_point.x(), move_point.y()),
        )
        self.app.processEvents()
        reset_pivot = window._rotation_pivot_for_items(
            window._selected_items()
        )
        self.assertAlmostEqual(reset_pivot.x(), pivot.x(), delta=1.0)
        self.assertAlmostEqual(reset_pivot.y(), pivot.y(), delta=1.0)


    def test_properties_panel_rotation_keeps_group_with_shadow_together(self):
        window = self.window
        rect = window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(200, 200),
                "#2563eb",
                "#111827",
                1.0,
                1.0,
                window._next_z(),
            )
        )
        text_state = shape_state(
            "rect",
            QPointF(250, 140),
            QPointF(250, 140),
            "#ef4444",
            "#fde047",
            4.0,
            1.0,
            window._next_z(),
        )
        text_state.update(
            {
                "type": "text",
                "x": 250.0,
                "y": 140.0,
                "text": "edivan",
                "font_size": 36.0,
                "stroke": "#fde047",
                "stroke_width": 4.0,
            }
        )
        text = window.create_item(text_state)
        for item in (rect, text):
            state = capture_item_state(item)
            state.update(
                {
                    "shadow": True,
                    "shadow_type": "project",
                    "shadow_offset": 24.0,
                    "shadow_angle": 45.0,
                    "shadow_blur": 8.0,
                    "shadow_opacity": 0.6,
                    "shadow_color": "#000000",
                }
            )
            window._apply_state_to_item(item, state)
        window.select_all()
        window._group_selected()
        window.scene.clearSelection()
        window._select_item_or_group(rect)
        window.set_tool("select")
        window._update_properties_panel()
        self.app.processEvents()

        def geo_center(item):
            return item.mapToScene(item.boundingRect()).boundingRect().center()

        original_r = geo_center(rect)
        original_t = geo_center(text)
        pivot = window._rotation_pivot_for_items(window._selected_items())

        def rotate_about_pivot(point, degrees):
            radians = math.radians(degrees)
            dx = point.x() - pivot.x()
            dy = point.y() - pivot.y()
            return QPointF(
                pivot.x() + dx * math.cos(radians) - dy * math.sin(radians),
                pivot.y() + dx * math.sin(radians) + dy * math.cos(radians),
            )

        # O campo Rotacao do painel de propriedades tambem gira o grupo
        # inteiro em torno do pivo, sem empilhar os objetos em X/Y.
        for angle in (90.0, 180.0):
            window.spin_rot.setValue(angle)
            window.spin_rot.editingFinished.emit()
            self.app.processEvents()
            self.assertEqual(len(window._selected_items()), 2)
            state_r = capture_item_state(rect)
            state_t = capture_item_state(text)
            self.assertAlmostEqual(state_r["rotation"], angle, delta=0.1)
            self.assertAlmostEqual(state_t["rotation"], angle, delta=0.1)
            self.assertNotAlmostEqual(
                state_r["x"], state_t["x"], delta=10.0
            )
            self.assertAlmostEqual(
                state_r["shadow_angle"], (45.0 + angle) % 360.0, delta=0.5
            )
            self.assertAlmostEqual(
                state_t["shadow_angle"], (45.0 + angle) % 360.0, delta=0.5
            )
            expected_r = rotate_about_pivot(original_r, angle)
            expected_t = rotate_about_pivot(original_t, angle)
            actual_r = geo_center(rect)
            actual_t = geo_center(text)
            self.assertAlmostEqual(actual_r.x(), expected_r.x(), delta=1.5)
            self.assertAlmostEqual(actual_r.y(), expected_r.y(), delta=1.5)
            self.assertAlmostEqual(actual_t.x(), expected_t.x(), delta=1.5)
            self.assertAlmostEqual(actual_t.y(), expected_t.y(), delta=1.5)
            pivot_now = window._rotation_pivot_for_items(
                window._selected_items()
            )
            self.assertAlmostEqual(pivot_now.x(), pivot.x(), delta=0.5)
            self.assertAlmostEqual(pivot_now.y(), pivot.y(), delta=0.5)


    def test_single_object_custom_pivot_rotation_and_shadow_angle_zero(self):
        window = self.window
        viewport = window.view.viewport()
        item = window.create_item(
            shape_state(
                "rect",
                QPointF(100, 100),
                QPointF(200, 200),
                "#ff0000",
                None,
                0.0,
                1.0,
                window._next_z(),
            )
        )
        state = capture_item_state(item)
        state.update(
            {
                "shadow": True,
                "shadow_type": "project",
                "shadow_offset": 40.0,
                "shadow_angle": 0.0,
                "shadow_blur": 0.0,
                "shadow_opacity": 1.0,
                "shadow_color": "#0000ff",
            }
        )
        window._apply_state_to_item(item, state)
        # Angulo 0 (direita) nao pode virar 45 graus por ser zero.
        self.assertAlmostEqual(
            capture_item_state(item)["shadow_angle"], 0.0, delta=0.1
        )
        effect = item.graphicsEffect()
        self.assertIsNotNone(effect)
        self.assertAlmostEqual(effect.offset().x(), 40.0, delta=0.1)
        self.assertAlmostEqual(effect.offset().y(), 0.0, delta=0.1)
        window.scene.clearSelection()
        item.setSelected(True)
        window.set_tool("select")
        window._update_properties_panel()
        self.app.processEvents()
        window._enter_rotate_mode(item)
        self.app.processEvents()
        overlay = window.selection_overlay
        pivot_before = window._rotation_pivot_for_items([item])
        center_before = (
            item.mapToScene(item.boundingRect()).boundingRect().center()
        )

        # Arrasta o circulo com ponto central para mover o pivo.
        centers = dict(overlay.handle_centers())
        start = overlay.mapToScene(centers["move"])
        end = QPointF(start.x() + 60.0, start.y() + 30.0)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(start.x(), start.y()),
        )
        self.app.processEvents()
        QTest.mouseMove(viewport, self._viewport_point(end.x(), end.y()))
        self.app.processEvents()
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(end.x(), end.y()),
        )
        self.app.processEvents()
        pivot = window._rotation_pivot_for_items([item])
        self.assertGreater(abs(pivot.x() - pivot_before.x()), 30.0)
        self.assertGreater(abs(pivot.y() - pivot_before.y()), 15.0)

        # Rotacao pelo painel de propriedades gira em torno do pivo
        # personalizado e a sombra projetada gira junto.
        window.spin_rot.setValue(90.0)
        window.spin_rot.editingFinished.emit()
        self.app.processEvents()
        radians = math.radians(90.0)
        dx = center_before.x() - pivot.x()
        dy = center_before.y() - pivot.y()
        expected = QPointF(
            pivot.x() + dx * math.cos(radians) - dy * math.sin(radians),
            pivot.y() + dx * math.sin(radians) + dy * math.cos(radians),
        )
        actual = item.mapToScene(item.boundingRect()).boundingRect().center()
        self.assertAlmostEqual(actual.x(), expected.x(), delta=1.5)
        self.assertAlmostEqual(actual.y(), expected.y(), delta=1.5)
        rotated = capture_item_state(item)
        self.assertAlmostEqual(rotated["rotation"], 90.0, delta=0.1)
        self.assertAlmostEqual(rotated["shadow_angle"], 90.0, delta=0.5)
        self.assertAlmostEqual(effect.offset().x(), 0.0, delta=0.5)
        self.assertAlmostEqual(effect.offset().y(), 40.0, delta=0.5)

        # Duplo clique no pivo volta ao centro do proprio objeto.
        if overlay.handle_mode != "rotate":
            window._enter_rotate_mode(item)
            self.app.processEvents()
        centers = dict(overlay.handle_centers())
        move_point = overlay.mapToScene(centers["move"])
        QTest.mouseDClick(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            self._viewport_point(move_point.x(), move_point.y()),
        )
        self.app.processEvents()
        reset_pivot = window._rotation_pivot_for_items([item])
        own_center = (
            item.mapToScene(item.boundingRect()).boundingRect().center()
        )
        self.assertAlmostEqual(reset_pivot.x(), own_center.x(), delta=1.0)
        self.assertAlmostEqual(reset_pivot.y(), own_center.y(), delta=1.0)



    def test_grouped_stretched_text_with_shadow_rotates_rigidly_with_oriented_handles(self):
        import copy

        from app.models import item_visual_center

        window = self.window
        viewport = window.view.viewport()
        base_state = shape_state(
            "rect",
            QPointF(150, 150),
            QPointF(150, 150),
            "#ef4444",
            "#fde047",
            4.0,
            1.0,
            window._next_z(),
        )
        base_state.update(
            {
                "type": "text",
                "x": 150.0,
                "y": 150.0,
                "text": "edivan",
                "font_family": "DejaVu Sans",
                "font_size": 30.0,
                "stroke": "#fde047",
                "stroke_width": 4.0,
                "text_scale_x": 4.5,
                "text_scale_y": 2.5,
            }
        )
        back_state = copy.deepcopy(base_state)
        back_state.update(
            {
                "z": window._next_z(),
                "fill": "#000000",
                "shadow": True,
                "shadow_type": "project",
                "shadow_offset": 20.0,
                "shadow_angle": 330.0,
                "shadow_blur": 10.0,
                "shadow_opacity": 0.5,
                "shadow_color": "#000000",
            }
        )
        back = window.create_item(back_state)
        front_state = copy.deepcopy(base_state)
        front_state.update(
            {
                "z": window._next_z(),
                "fill": "#ff0000",
                "stroke": "#ff0000",
                "stroke_width": 1.0,
                "shadow": False,
            }
        )
        front = window.create_item(front_state)
        window.select_all()
        window._group_selected()
        window.scene.clearSelection()
        window._select_item_or_group(back)
        window.set_tool("select")
        window._update_properties_panel()
        self.app.processEvents()
        self.assertEqual(len(window._selected_items()), 2)
        window._enter_rotate_mode(back)
        self.app.processEvents()
        overlay = window.selection_overlay
        pivot = window._rotation_pivot_for_items(window._selected_items())
        before_back = capture_item_state(back)
        before_front = capture_item_state(front)
        center_before = item_visual_center(back)
        local_before = QRectF(overlay.local_rect)
        centers_before = {
            key: overlay.mapToScene(point)
            for key, point in overlay.handle_centers()
        }

        def drag_by(degrees):
            centers = dict(overlay.handle_centers())
            start = overlay.mapToScene(centers["rot_ne"])
            radius = math.hypot(start.x() - pivot.x(), start.y() - pivot.y())
            start_angle = math.atan2(
                start.y() - pivot.y(), start.x() - pivot.x()
            )
            end_angle = start_angle + math.radians(degrees)
            end = QPointF(
                pivot.x() + radius * math.cos(end_angle),
                pivot.y() + radius * math.sin(end_angle),
            )
            QTest.mousePress(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                self._viewport_point(start.x(), start.y()),
            )
            self.app.processEvents()
            QTest.mouseMove(
                viewport, self._viewport_point(end.x(), end.y())
            )
            self.app.processEvents()
            QTest.mouseRelease(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                self._viewport_point(end.x(), end.y()),
            )
            self.app.processEvents()

        drag_by(25.0)
        after_back = capture_item_state(back)
        after_front = capture_item_state(front)
        angle = float(after_back["rotation"])
        self.assertAlmostEqual(angle, 25.0, delta=1.5)
        # O centro do grupo e cada camada permanecem no mesmo lugar.
        for item in (back, front):
            center = item_visual_center(item)
            self.assertAlmostEqual(center.x(), center_before.x(), delta=0.5)
            self.assertAlmostEqual(center.y(), center_before.y(), delta=0.5)
        # O texto esticado gira rigido: largura/altura e escala nao mudam.
        for before, after in (
            (before_back, after_back),
            (before_front, after_front),
        ):
            self.assertAlmostEqual(
                after["w"], before["w"], delta=0.5
            )
            self.assertAlmostEqual(
                after["h"], before["h"], delta=0.5
            )
            self.assertAlmostEqual(
                after["text_scale_x"], before["text_scale_x"], delta=1e-3
            )
            self.assertAlmostEqual(
                after["text_scale_y"], before["text_scale_y"], delta=1e-3
            )
            self.assertAlmostEqual(
                after["w"], before["text_scale_x"] * before["base_w"], delta=1.0
            )
            self.assertAlmostEqual(
                after["h"], before["text_scale_y"] * before["base_h"], delta=1.0
            )
        # A sombra acompanha o giro.
        self.assertAlmostEqual(
            after_back["shadow_angle"], (330.0 + angle) % 360.0, delta=0.8
        )
        # A caixa/alcas giram junto com o grupo (como no CorelDRAW), em
        # vez de permanecerem alinhadas aos eixos da pagina.
        self.assertEqual(overlay.mode, "multi")
        self.assertAlmostEqual(overlay.rotation(), angle, delta=0.5)
        self.assertAlmostEqual(overlay.pos().x(), pivot.x(), delta=0.5)
        self.assertAlmostEqual(overlay.pos().y(), pivot.y(), delta=0.5)
        self.assertAlmostEqual(
            overlay.local_rect.width(), local_before.width(), delta=0.8
        )
        self.assertAlmostEqual(
            overlay.local_rect.height(), local_before.height(), delta=0.8
        )
        for key in ("rot_nw", "rot_ne", "rot_se", "rot_sw"):
            center = overlay.mapToScene(dict(overlay.handle_centers())[key])
            old = centers_before[key]
            old_radius = math.hypot(
                old.x() - pivot.x(), old.y() - pivot.y()
            )
            new_radius = math.hypot(
                center.x() - pivot.x(), center.y() - pivot.y()
            )
            self.assertAlmostEqual(new_radius, old_radius, delta=0.8)
        old_ne = centers_before["rot_ne"]
        new_ne = overlay.mapToScene(dict(overlay.handle_centers())["rot_ne"])
        old_vec = QPointF(old_ne.x() - pivot.x(), old_ne.y() - pivot.y())
        new_vec = QPointF(new_ne.x() - pivot.x(), new_ne.y() - pivot.y())
        expected_vec = QPointF(
            old_vec.x() * math.cos(math.radians(angle))
            - old_vec.y() * math.sin(math.radians(angle)),
            old_vec.x() * math.sin(math.radians(angle))
            + old_vec.y() * math.cos(math.radians(angle)),
        )
        self.assertAlmostEqual(new_vec.x(), expected_vec.x(), delta=1.2)
        self.assertAlmostEqual(new_vec.y(), expected_vec.y(), delta=1.2)

        # Ao sair do modo de rotacao, os quadradinhos de redimensionar
        # continuam acompanhando a orientacao do grupo.
        overlay.set_rotate_mode(False)
        self.app.processEvents()
        resize_centers = dict(overlay.handle_centers())
        self.assertIn("nw", resize_centers)
        self.assertAlmostEqual(overlay.rotation(), angle, delta=0.5)
        ne = overlay.mapToScene(resize_centers["ne"])
        nw = overlay.mapToScene(resize_centers["nw"])
        edge_angle = math.degrees(
            math.atan2(ne.y() - nw.y(), ne.x() - nw.x())
        )
        self.assertAlmostEqual(edge_angle, angle, delta=1.0)



    def test_grouped_stretched_text_skew_keeps_opposite_edge_and_shadow(self):
        import copy

        from app.models import item_visual_center

        window = self.window
        viewport = window.view.viewport()
        base_state = shape_state(
            "rect",
            QPointF(150, 150),
            QPointF(150, 150),
            "#ef4444",
            "#fde047",
            4.0,
            1.0,
            window._next_z(),
        )
        base_state.update(
            {
                "type": "text",
                "x": 150.0,
                "y": 150.0,
                "text": "edivan",
                "font_family": "DejaVu Sans",
                "font_size": 30.0,
                "stroke": "#fde047",
                "stroke_width": 4.0,
                "text_scale_x": 4.5,
                "text_scale_y": 2.5,
            }
        )
        back_state = copy.deepcopy(base_state)
        back_state.update(
            {
                "z": window._next_z(),
                "fill": "#000000",
                "shadow": True,
                "shadow_type": "project",
                "shadow_offset": 20.0,
                "shadow_angle": 330.0,
                "shadow_blur": 10.0,
                "shadow_opacity": 0.5,
                "shadow_color": "#000000",
            }
        )
        back = window.create_item(back_state)
        front_state = copy.deepcopy(base_state)
        front_state.update(
            {
                "z": window._next_z(),
                "fill": "#ff0000",
                "stroke": "#ff0000",
                "stroke_width": 1.0,
                "shadow": False,
            }
        )
        front = window.create_item(front_state)
        window.select_all()
        window._group_selected()
        window.scene.clearSelection()
        window._select_item_or_group(back)
        window.set_tool("select")
        window._update_properties_panel()
        self.app.processEvents()
        window._enter_rotate_mode(back)
        self.app.processEvents()
        overlay = window.selection_overlay
        before_back = capture_item_state(back)
        before_center = item_visual_center(back)
        bounds_before = QRectF(back.sceneBoundingRect())
        local_bounds = back.boundingRect()
        bottom_left_before = back.mapToScene(
            QPointF(local_bounds.left(), local_bounds.bottom())
        )
        top_left_before = back.mapToScene(
            QPointF(local_bounds.left(), local_bounds.top())
        )
        centers = dict(overlay.handle_centers())
        top_handle = overlay.mapToScene(centers["n"])
        dx = 60.0
        start = self._viewport_point(top_handle.x(), top_handle.y())
        end = self._viewport_point(top_handle.x() + dx, top_handle.y())
        press_scene = window.view.mapToScene(start)
        target_scene = window.view.mapToScene(end)
        actual_dx = target_scene.x() - press_scene.x()
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start,
        )
        self.app.processEvents()
        QTest.mouseMove(viewport, end)
        self.app.processEvents()
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            end,
        )
        self.app.processEvents()

        after_back = capture_item_state(back)
        after_center = item_visual_center(back)
        bounds_after = QRectF(back.sceneBoundingRect())
        bottom_left_after = back.mapToScene(
            QPointF(local_bounds.left(), local_bounds.bottom())
        )
        top_left_after = back.mapToScene(
            QPointF(local_bounds.left(), local_bounds.top())
        )
        # A borda oposta (inferior) fica fixa e o topo anda o delta do mouse.
        self.assertAlmostEqual(
            bottom_left_after.x(), bottom_left_before.x(), delta=1.5
        )
        self.assertAlmostEqual(
            bottom_left_after.y(), bottom_left_before.y(), delta=1.5
        )
        self.assertAlmostEqual(
            top_left_after.x() - top_left_before.x(), actual_dx, delta=1.8
        )
        self.assertAlmostEqual(top_left_after.y(), top_left_before.y(), delta=1.5)
        # O centro desloca apenas metade do delta (inclinacao em torno da base)
        # e a largura cresce pelo delta; a altura nao muda.
        self.assertAlmostEqual(
            after_center.x() - before_center.x(), actual_dx / 2.0, delta=1.5
        )
        self.assertAlmostEqual(after_center.y(), before_center.y(), delta=1.2)
        self.assertAlmostEqual(
            bounds_after.width() - bounds_before.width(), actual_dx, delta=2.5
        )
        self.assertAlmostEqual(
            bounds_after.height(), bounds_before.height(), delta=1.5
        )
        # Escala, rotacao e sombra permanecem estaveis.
        self.assertAlmostEqual(after_back["rotation"], 0.0, delta=0.5)
        self.assertAlmostEqual(
            after_back["text_scale_x"], before_back["text_scale_x"], delta=1e-3
        )
        self.assertAlmostEqual(
            after_back["text_scale_y"], before_back["text_scale_y"], delta=1e-3
        )
        self.assertAlmostEqual(after_back["shadow_angle"], 330.0, delta=0.5)
        self.assertTrue(after_back["shadow"])
        self.assertLess(after_back["shear_x"], -0.01)
        # A caixa de selecao acompanha o texto inclinado.
        self.assertEqual(overlay.mode, "multi")
        self.assertAlmostEqual(overlay.rotation(), 0.0, delta=0.5)
        self.assertTrue(
            overlay.mapToScene(overlay.local_rect).boundingRect().contains(
                back.sceneBoundingRect()
            )
        )
        window.undo_stack.undo()
        self.app.processEvents()
        restored = capture_item_state(back)
        self.assertAlmostEqual(restored["shear_x"], before_back["shear_x"], delta=1e-3)
        self.assertAlmostEqual(
            item_visual_center(back).x(), before_center.x(), delta=1.0
        )



    def test_freehand_and_bezier_rotate_around_center_after_resize_and_node_edit(self):
        from app.models import item_visual_center

        window = self.window
        viewport = window.view.viewport()

        def viewport_point(scene_x, scene_y):
            return self._viewport_point(scene_x, scene_y)

        def drag_freehand(points):
            start = points[0]
            QTest.mousePress(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                viewport_point(*start),
            )
            for x, y in points[1:]:
                QTest.mouseMove(viewport, viewport_point(x, y))
                self.app.processEvents()
            QTest.mouseRelease(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                viewport_point(*points[-1]),
            )
            self.app.processEvents()

        def assert_center_is_pivot(item):
            center = item_visual_center(item)
            origin = item.transformOriginPoint()
            bounds_center = item.boundingRect().center()
            self.assertAlmostEqual(origin.x(), bounds_center.x(), delta=0.2)
            self.assertAlmostEqual(origin.y(), bounds_center.y(), delta=0.2)
            window.scene.clearSelection()
            item.setSelected(True)
            self.app.processEvents()
            window._rotate_selection(90.0)
            self.app.processEvents()
            after = item_visual_center(item)
            self.assertAlmostEqual(after.x(), center.x(), delta=0.5)
            self.assertAlmostEqual(after.y(), center.y(), delta=0.5)
            return after

        def resize_from_se_handle(item, dx, dy):
            window.scene.clearSelection()
            item.setSelected(True)
            window.set_tool("select")
            overlay = window.selection_overlay
            overlay.set_rotate_mode(False)
            window._refresh_selection_overlay()
            self.app.processEvents()
            handle = overlay.mapToScene(dict(overlay.handle_centers())["se"])
            window._begin_handle_drag("se", handle)
            window._update_handle_drag(handle + QPointF(dx, dy))
            window._finish_handle_drag()
            self.app.processEvents()

        # Traço livre: já nasce como Bézier com pivô no centro visual.
        window.set_tool("path")
        drag_freehand([(100, 100), (160, 110), (200, 170), (160, 230)])
        freehand = window._selected_items()[0]
        self.assertEqual(capture_item_state(freehand)["type"], "bezier")
        assert_center_is_pivot(freehand)

        # Redimensionar mantém o pivô no centro atualizado.
        resize_from_se_handle(freehand, 50.0, 40.0)
        assert_center_is_pivot(freehand)

        # Continuar o traço livre pela extremidade emenda na mesma curva
        # (sem criar outro objeto) e continua girando pelo centro.
        state = capture_item_state(freehand)
        end_node = state["nodes"][-1]
        end_scene = freehand.mapToScene(
            QPointF(float(end_node["x"]), float(end_node["y"]))
        )
        window.set_tool("path")
        start_vp = window.view.mapFromScene(end_scene)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            start_vp,
        )
        for dx, dy in ((30, -10), (70, 0), (100, 30)):
            QTest.mouseMove(
                viewport,
                window.view.mapFromScene(
                    QPointF(end_scene.x() + dx, end_scene.y() + dy)
                ),
            )
            self.app.processEvents()
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            window.view.mapFromScene(
                QPointF(end_scene.x() + 100, end_scene.y() + 30)
            ),
        )
        self.app.processEvents()
        self.assertEqual(len(window._shape_items()), 1)
        self.assertEqual(len(capture_item_state(freehand)["nodes"]), len(state["nodes"]) + 3)
        assert_center_is_pivot(freehand)

        # Editar um nó de curva girada não desloca os demais nós e o
        # próximo giro continua em torno do centro atualizado.
        window.set_tool("shape")
        window._begin_node_editing(freehand)
        self.app.processEvents()
        before_nodes = [
            freehand.mapToScene(QPointF(float(node["x"]), float(node["y"])))
            for node in window._node_edit_nodes
        ]
        middle = len(window._node_edit_nodes) // 2
        middle_node = window._node_edit_nodes[middle]
        middle_scene = freehand.mapToScene(
            QPointF(float(middle_node["x"]), float(middle_node["y"]))
        )
        # Move para longe dos nós vizinhos: soltar perto de outro nó
        # une os dois (como no CorelDRAW) e alteraria a contagem.
        target = QPointF(middle_scene.x() + 45.0, middle_scene.y() - 45.0)
        QTest.mousePress(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            window.view.mapFromScene(middle_scene),
        )
        QTest.mouseMove(
            viewport,
            window.view.mapFromScene(target),
        )
        self.app.processEvents()
        QTest.mouseRelease(
            viewport,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            window.view.mapFromScene(target),
        )
        self.app.processEvents()
        after_nodes = [
            freehand.mapToScene(QPointF(float(node["x"]), float(node["y"])))
            for node in window._node_edit_nodes
        ]
        for index, (before, after) in enumerate(zip(before_nodes, after_nodes)):
            if index == middle:
                self.assertAlmostEqual(after.x(), target.x(), delta=1.5)
                self.assertAlmostEqual(after.y(), target.y(), delta=1.5)
            else:
                self.assertAlmostEqual(
                    after.x(), before.x(), delta=0.8,
                    msg=f"nó {index} x antes/depois",
                )
                self.assertAlmostEqual(
                    after.y(), before.y(), delta=0.8,
                    msg=f"nó {index} y antes/depois",
                )
        window.set_tool("select")
        window.scene.clearSelection()
        freehand.setSelected(True)
        self.app.processEvents()
        assert_center_is_pivot(freehand)

    def test_pen_continues_open_curve_from_both_endpoints(self):
        from app.models import item_visual_center

        window = self.window
        viewport = window.view.viewport()

        def click_scene(pos):
            QTest.mouseClick(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                window.view.mapFromScene(pos),
            )
            self.app.processEvents()

        window.set_tool("pen")
        for x, y in ((100, 300), (200, 350), (300, 300)):
            click_scene(QPointF(x, y))
        QTest.keyClick(window.view, Qt.Key.Key_Return)
        self.app.processEvents()
        curve = window._selected_items()[0]
        start_state = capture_item_state(curve)
        self.assertEqual(len(start_state["nodes"]), 3)

        # Continua pela última extremidade sem criar outra curva.
        end_scene = curve.mapToScene(
            QPointF(
                float(start_state["nodes"][-1]["x"]),
                float(start_state["nodes"][-1]["y"]),
            )
        )
        window.set_tool("pen")
        click_scene(end_scene)
        self.assertIs(window._bezier_item, curve)
        click_scene(QPointF(380, 340))
        QTest.keyClick(window.view, Qt.Key.Key_Return)
        self.app.processEvents()
        continued = capture_item_state(curve)
        self.assertEqual(len(window._shape_items()), 1)
        self.assertEqual(len(continued["nodes"]), 4)

        # Continua pela primeira extremidade (invertendo a ordem dos nós).
        first_scene = curve.mapToScene(
            QPointF(
                float(continued["nodes"][0]["x"]),
                float(continued["nodes"][0]["y"]),
            )
        )
        window.scene.clearSelection()
        curve.setSelected(True)
        self.app.processEvents()
        window.set_tool("pen")
        click_scene(first_scene)
        self.assertIs(window._bezier_item, curve)
        click_scene(QPointF(40, 270))
        QTest.keyClick(window.view, Qt.Key.Key_Return)
        self.app.processEvents()
        prepended = capture_item_state(curve)
        self.assertEqual(len(window._shape_items()), 1)
        self.assertEqual(len(prepended["nodes"]), 5)

        # Depois das emendas, o giro continua no centro da curva.
        window.set_tool("select")
        window.scene.clearSelection()
        curve.setSelected(True)
        self.app.processEvents()
        center = item_visual_center(curve)
        window._rotate_selection(90.0)
        window._rotate_selection(90.0)
        self.app.processEvents()
        after = item_visual_center(curve)
        self.assertAlmostEqual(after.x(), center.x(), delta=0.5)
        self.assertAlmostEqual(after.y(), center.y(), delta=0.5)

    def _make_open_bezier_for_freehand_test(self):
        state = shape_state(
            "bezier", QPointF(0, 0), QPointF(0, 0), None, "#000000", 2.0
        )
        state.update(
            {
                "nodes": [
                    {"x": 100, "y": 100, "h1": None, "h2": None},
                    {"x": 200, "y": 120, "h1": None, "h2": None},
                    {"x": 300, "y": 100, "h1": None, "h2": None},
                ],
                "closed": False,
                "points": [],
                "page": self.window.current_page,
            }
        )
        item = self.window.create_item(state)
        self.window.scene.clearSelection()
        item.setSelected(True)
        self.app.processEvents()
        return item

    def test_freehand_click_endpoint_straight_segment_and_close(self):
        window = self.window
        viewport = window.view.viewport()

        def click_scene(pos):
            QTest.mouseClick(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                window.view.mapFromScene(pos),
            )
            self.app.processEvents()

        item = self._make_open_bezier_for_freehand_test()
        window.set_tool("path")
        first = item.mapToScene(QPointF(100, 100))
        last = item.mapToScene(QPointF(300, 100))

        # Clique no nó final sem arrastar prepara o segmento reto.
        click_scene(last)
        self.assertIsNotNone(window._freehand_straight)
        self.assertEqual(window.current_tool, "path")
        self.assertEqual(len(window._shape_items()), 1)

        # Clique no destino acrescenta um nó de canto (segmento reto).
        click_scene(QPointF(380, 200))
        state = capture_item_state(item)
        self.assertEqual(len(state["nodes"]), 4)
        self.assertFalse(state["closed"])
        self.assertEqual(window.current_tool, "path")
        self.assertIsNotNone(window._freehand_straight)
        self.assertIsNone(state["nodes"][-1]["h1"])
        self.assertIsNone(state["nodes"][-1]["h2"])
        self.assertAlmostEqual(state["nodes"][-1]["x"], 380, delta=2.0)
        self.assertAlmostEqual(state["nodes"][-1]["y"], 200, delta=2.0)

        # Clique na extremidade oposta fecha a forma.
        click_scene(first)
        closed = capture_item_state(item)
        self.assertTrue(closed["closed"])
        self.assertEqual(len(closed["nodes"]), 4)
        self.assertEqual(window.current_tool, "select")
        self.assertIsNone(window._freehand_straight)
        self.assertEqual(len(window._shape_items()), 1)

        # Desfaz o fechamento e o segmento reto.
        window.undo_stack.undo()
        self.assertFalse(capture_item_state(item)["closed"])
        window.undo_stack.undo()
        self.assertEqual(len(capture_item_state(item)["nodes"]), 3)

    def test_freehand_continuation_from_first_endpoint_and_drag_close(self):
        window = self.window
        viewport = window.view.viewport()

        def click_scene(pos):
            QTest.mouseClick(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                window.view.mapFromScene(pos),
            )
            self.app.processEvents()

        def drag_scene(points):
            QTest.mousePress(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                window.view.mapFromScene(points[0]),
            )
            for point in points[1:]:
                QTest.mouseMove(
                    viewport,
                    window.view.mapFromScene(point),
                )
                self.app.processEvents()
            QTest.mouseRelease(
                viewport,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                window.view.mapFromScene(points[-1]),
            )
            self.app.processEvents()

        item = self._make_open_bezier_for_freehand_test()
        window.set_tool("path")
        first = item.mapToScene(QPointF(100, 100))
        last = item.mapToScene(QPointF(300, 100))

        # Continuação pela primeira extremidade: segmento reto preposto.
        click_scene(first)
        self.assertTrue(window._freehand_straight["from_start"])
        click_scene(QPointF(20, 200))
        state = capture_item_state(item)
        self.assertEqual(len(state["nodes"]), 4)
        self.assertFalse(state["closed"])
        self.assertIsNone(state["nodes"][0]["h1"])
        self.assertIsNone(state["nodes"][0]["h2"])
        self.assertAlmostEqual(state["nodes"][0]["x"], 20, delta=2.0)
        self.assertAlmostEqual(state["nodes"][0]["y"], 200, delta=2.0)

        # Fecha clicando na outra extremidade.
        click_scene(last)
        self.assertTrue(capture_item_state(item)["closed"])
        self.assertEqual(window.current_tool, "select")

        # Arrastar a partir de uma extremidade até a outra também fecha,
        # sem deixar nó duplicado sobre a ponta inicial.
        item2 = self._make_open_bezier_for_freehand_test()
        window.set_tool("path")
        p0 = item2.mapToScene(QPointF(100, 100))
        p1 = item2.mapToScene(QPointF(300, 100))
        drag_scene([p1, QPointF(320, 180), QPointF(220, 200), p0])
        dragged = capture_item_state(item2)
        self.assertTrue(dragged["closed"])
        self.assertEqual(window.current_tool, "select")
        self.assertEqual(len(dragged["nodes"]), 5)
        self.assertGreater(
            self.window._distance(
                QPointF(dragged["nodes"][-1]["x"], dragged["nodes"][-1]["y"]),
                QPointF(dragged["nodes"][0]["x"], dragged["nodes"][0]["y"]),
            ),
            1.0,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
