#!/usr/bin/env bash
# Gera o pacote .deb do SilkDraw (Debian/Ubuntu/Linux Mint) usando PyInstaller.
set -euo pipefail

cd "$(dirname "$0")/.."
PROJECT_DIR="$PWD"
# Sequencia de versoes: 1.0, 1.1, ... 1.9 e depois 2.0 (ao chegar em
# 1.10 troca para 2.0), seguindo 2.1 ... 2.9 e 3.0.
VERSION="9.9.13"
ARCH="${DEB_ARCH:-$(dpkg --print-architecture)}"
PKG_NAME="silkdraw_${VERSION}_${ARCH}.deb"
OUT_DIR="$PROJECT_DIR/dist-deb"
mkdir -p "$OUT_DIR"

echo "==> Preparando ambiente Python..."
if [ ! -x ".venv/bin/python" ]; then
  python3 -m venv .venv
fi
if ! .venv/bin/python -c "import PySide6, PyInstaller" >/dev/null 2>&1; then
  .venv/bin/python -m pip install -q -r requirements.txt pyinstaller
fi

echo "==> Gerando PDF do manual..."
QT_QPA_PLATFORM=offscreen .venv/bin/python tools/generate_manual.py

echo "==> Gerando executavel com PyInstaller..."
rm -rf build/pyinstaller-dist build/pyinstaller-work
.venv/bin/python -m PyInstaller --noconfirm --clean --onedir --name SilkDraw \
  --distpath build/pyinstaller-dist \
  --workpath build/pyinstaller-work \
  --specpath build \
  --add-data "$PROJECT_DIR/app/assets:app/assets" \
  --add-data "$PROJECT_DIR/packaging/silkdraw.png:packaging" \
  --add-data "$PROJECT_DIR/packaging/SilkDraw-Manual.pdf:packaging" \
  --hidden-import PySide6.QtPdf \
  --hidden-import PySide6.QtPdfWidgets \
  main.py

echo "==> Montando estrutura do pacote..."
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
ROOT="$STAGE/root"
mkdir -p "$ROOT/usr/lib/silkdraw/lib"
mkdir -p "$ROOT/usr/bin"
mkdir -p "$ROOT/usr/share/applications"
mkdir -p "$ROOT/usr/share/icons/hicolor/256x256/apps"
mkdir -p "$ROOT/usr/share/mime/packages"
mkdir -p "$ROOT/usr/share/thumbnailers"
mkdir -p "$ROOT/usr/share/doc/silkdraw"
mkdir -p "$ROOT/DEBIAN"

cp -a build/pyinstaller-dist/SilkDraw/. "$ROOT/usr/lib/silkdraw/"
chmod 755 "$ROOT/usr/lib/silkdraw/SilkDraw"
chmod 755 "$ROOT/usr/lib/silkdraw/_internal/app/assets/native/linux-x86_64/cdr2svg" 2>/dev/null || true

# Biblioteca de cursor do X11 embarcada como reserva: em alguns Linux
# (ex.: Mint) a libxcb-cursor0 nao vem instalada e o Qt nao abre a janela.
if [ -f .local-libs/usr/lib/x86_64-linux-gnu/libxcb-cursor.so.0.0.0 ]; then
  cp -a .local-libs/usr/lib/x86_64-linux-gnu/libxcb-cursor.so.0.0.0 "$ROOT/usr/lib/silkdraw/lib/"
fi

cat > "$ROOT/usr/bin/silkdraw" <<'LAUNCHER'
#!/bin/sh
export LD_LIBRARY_PATH="/usr/lib/silkdraw/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec /usr/lib/silkdraw/SilkDraw "$@"
LAUNCHER
chmod 755 "$ROOT/usr/bin/silkdraw"

install -m 0644 packaging/silkdraw.desktop "$ROOT/usr/share/applications/silkdraw.desktop"
# Logo do SilkDraw em todos os tamanhos padrao do tema (barra de titulo,
# painel, menu de aplicativos e gerenciadores em X11 e Wayland).
for icon_file in packaging/icons/*/apps/silkdraw.png; do
  icon_size="$(basename "$(dirname "$(dirname "$icon_file")")")"
  mkdir -p "$ROOT/usr/share/icons/hicolor/$icon_size/apps"
  install -m 0644 "$icon_file" "$ROOT/usr/share/icons/hicolor/$icon_size/apps/silkdraw.png"
done
# Tipo MIME proprio dos arquivos .sdr e thumbnailer (miniaturas na pasta,
# como no CorelDRAW: Nautilus/Dolphin/Thunar chamam silkdraw --make-thumbnail).
install -m 0644 packaging/silkdraw.xml "$ROOT/usr/share/mime/packages/silkdraw.xml"
install -m 0644 packaging/silkdraw.thumbnailer "$ROOT/usr/share/thumbnailers/silkdraw.thumbnailer"
install -m 0644 packaging/SilkDraw-Manual.pdf "$ROOT/usr/share/doc/silkdraw/SilkDraw-Manual.pdf"
gzip -n -c README.md > "$ROOT/usr/share/doc/silkdraw/README.gz"

cat > "$ROOT/usr/share/doc/silkdraw/copyright" <<'COPYRIGHT'
Formato: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: SilkDraw
Source: pacote gerado localmente a partir do codigo-fonte

Files: *
Copyright: SilkDraw contributors
License: permissao local de uso e modificacao do codigo-fonte do projeto
COPYRIGHT

INSTALLED_SIZE="$(du -sk "$ROOT" | cut -f1)"

cat > "$ROOT/DEBIAN/control" <<CONTROL
Package: silkdraw
Version: $VERSION
Architecture: $ARCH
Maintainer: SilkDraw <silkdraw@localhost>
Installed-Size: $INSTALLED_SIZE
Depends: libc6 (>= 2.34), libegl1, libfontconfig1, libglib2.0-0, libgl1, libxcb-cursor0, libxcb1, libxkbcommon0, sane-utils
Recommends: libcdr-0.1-1
Section: graphics
Priority: optional
Description: SilkDraw - editor vetorial nativo estilo CorelDRAW
 Editor vetorial para Linux e Windows feito em Python + Qt (PySide6),
 inspirado no fluxo de trabalho do CorelDRAW.
 .
 Desenhe formas, caminhos Bezier com a caneta, texto na pagina,
 paleta de cores padrao, caixa de selecao com alcas para redimensionar
 e girar, e exporte em PNG e SVG.
CONTROL

cat > "$ROOT/DEBIAN/postinst" <<'POSTINST'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -q /usr/share/icons/hicolor || true
fi
if command -v update-mime-database >/dev/null 2>&1; then
  update-mime-database /usr/share/mime || true
fi
exit 0
POSTINST
chmod 755 "$ROOT/DEBIAN/postinst"

cat > "$ROOT/DEBIAN/postrm" <<'POSTRM'
#!/bin/sh
set -e
if command -v update-mime-database >/dev/null 2>&1; then
  update-mime-database /usr/share/mime || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
exit 0
POSTRM
chmod 755 "$ROOT/DEBIAN/postrm"

echo "==> Gerando $OUT_DIR/$PKG_NAME ..."
dpkg-deb --build --root-owner-group "$ROOT" "$OUT_DIR/$PKG_NAME"

echo
echo "Pacote gerado com sucesso:"
echo "  $OUT_DIR/$PKG_NAME"
ls -lh "$OUT_DIR/$PKG_NAME"
echo
echo "Para instalar:  sudo apt install ./dist-deb/$PKG_NAME"
echo "Para remover:   sudo apt remove silkdraw"
