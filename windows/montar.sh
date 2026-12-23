#!/usr/bin/env bash
# Baixa o Python e o FFmpeg do Windows nas versões certas e monta tudo em saida/.
#   sudo apt install gcc-mingw-w64-x86-64 nsis      e o uv, de https://docs.astral.sh/uv
#   bash windows/montar.sh DONO/NOME                de onde o app instalado vai procurar versão nova
set -euo pipefail
cd "$(dirname "$0")/.."
PY=3.13.14
FF=imageio_ffmpeg-0.8.2-py3-none-win_amd64.whl                                   # traz o FFmpeg "essentials" do gyan.dev, sem mudança nenhuma
SHA=c5d528e1daa9c17c71d7a600c31e1a0983ca739a20dd014159b2b7431b0b1ea7
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
uv python install -q 3.13 >/dev/null
uv python install -q --install-dir "$tmp/py" "cpython-$PY-windows-x86_64-none"
uv run -q --no-project --python 3.13 --with pip python -m pip download -q --no-deps --only-binary=:all: --platform win_amd64 --python-version 3.13 -d "$tmp" imageio-ffmpeg==0.8.2
echo "$SHA  $tmp/$FF" | sha256sum -c --quiet
unzip -q "$tmp/$FF" -d "$tmp/ff"
rm -rf saida
uv run -q --no-project --python 3.13 python -B windows/montar.py --python "$(ls -d "$tmp"/py/cpython-"$PY"-windows-*)" --ffmpeg "$(ls "$tmp"/ff/imageio_ffmpeg/binaries/*.exe)" --repo "${1:-}" --saida saida
