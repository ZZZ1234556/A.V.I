"""Descarga e instalación aislada del runtime oficial de Ollama para Windows."""
from __future__ import annotations

import hashlib
import os
import platform
import shutil
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

import httpx

import config

GITHUB_RELEASE_API = "https://api.github.com/repos/ollama/ollama/releases/latest"
ASSET_AMD64 = "ollama-windows-amd64.zip"
ASSET_ARM64 = "ollama-windows-arm64.zip"


def runtime_dir() -> Path:
    base = config.app_dir() if config.is_portable() else config.data_dir()
    return base / "runtime" / "ollama"


def _safe_extract(zip_path: Path, destination: Path, progress=None) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        members = archive.infolist()
        for index, member in enumerate(members, 1):
            # Evita rutas absolutas o traversal dentro del ZIP.
            name = member.filename.replace("\\", "/")
            pure = PurePosixPath(name)
            if pure.is_absolute() or ".." in pure.parts:
                raise RuntimeError("El paquete oficial contiene una ruta de extracción no válida.")
            target = (destination / Path(*pure.parts)).resolve()
            if destination.resolve() not in target.parents and target != destination.resolve():
                raise RuntimeError("Se bloqueó una ruta de extracción fuera del runtime.")
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, open(target, "wb") as output:
                shutil.copyfileobj(source, output, length=1024 * 1024)
            if progress and (index % 40 == 0 or index == len(members)):
                progress(f"Extrayendo componentes de Ollama ({index}/{len(members)})…")


def _find_executable(folder: Path) -> Path | None:
    matches = list(folder.rglob("ollama.exe"))
    if not matches:
        return None
    # Preferir el ejecutable en la raíz o el nivel más cercano.
    return min(matches, key=lambda item: len(item.parts))


def install_latest(progress=None) -> str:
    """Descarga el ZIP oficial de GitHub y lo instala en runtime/ollama."""
    if os.name != "nt":
        raise RuntimeError("La instalación automática de Ollama está preparada para Windows.")
    machine = platform.machine().lower()
    asset_name = ASSET_ARM64 if machine in ("arm64", "aarch64") else ASSET_AMD64

    if progress:
        progress("Consultando la versión oficial de Ollama en GitHub…")
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "AVI-Dependency-Manager"}
    with httpx.Client(timeout=httpx.Timeout(60.0, connect=20.0), follow_redirects=True,
                       headers=headers) as client:
        response = client.get(GITHUB_RELEASE_API)
        response.raise_for_status()
        release = response.json()
        asset = next((item for item in release.get("assets", [])
                      if item.get("name") == asset_name), None)
        if not asset or not asset.get("browser_download_url"):
            raise RuntimeError(f"GitHub no publicó el paquete {asset_name} en la última versión.")
        url = asset["browser_download_url"]
        expected_digest = (asset.get("digest") or "").removeprefix("sha256:")
        total = int(asset.get("size") or 0)

        fd, archive_name = tempfile.mkstemp(prefix="avi-ollama-", suffix=".zip")
        os.close(fd)
        archive_path = Path(archive_name)
        try:
            digest = hashlib.sha256()
            downloaded = 0
            if progress:
                size_text = f" ({total / (1024**3):.1f} GB)" if total else ""
                progress(f"Descargando Ollama oficial{size_text}…")
            with client.stream("GET", url) as stream:
                stream.raise_for_status()
                with open(archive_path, "wb") as output:
                    for chunk in stream.iter_bytes(1024 * 1024):
                        if not chunk:
                            continue
                        output.write(chunk)
                        digest.update(chunk)
                        downloaded += len(chunk)
                        if progress and total:
                            percent = min(100, int(downloaded * 100 / total))
                            progress(f"Descargando Ollama: {percent}% ({downloaded / (1024**2):.0f} MB)")
            if expected_digest and digest.hexdigest().lower() != expected_digest.lower():
                raise RuntimeError("La verificación SHA-256 del paquete de Ollama no coincide.")

            target = runtime_dir()
            target.parent.mkdir(parents=True, exist_ok=True)
            staging = target.parent / "ollama_staging"
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)
            staging.mkdir(parents=True, exist_ok=True)
            try:
                if progress:
                    progress("Extrayendo Ollama y sus bibliotecas…")
                _safe_extract(archive_path, staging, progress)
                executable = _find_executable(staging)
                if not executable:
                    raise RuntimeError("El paquete descargado no contiene ollama.exe.")
                source_root = executable.parent
                # Si el ZIP contiene una carpeta contenedora, conservar su estructura interna.
                if target.exists():
                    shutil.rmtree(target, ignore_errors=True)
                target.mkdir(parents=True, exist_ok=True)
                for item in source_root.iterdir():
                    destination = target / item.name
                    if item.is_dir():
                        shutil.copytree(item, destination, dirs_exist_ok=True)
                    else:
                        shutil.copy2(item, destination)
                final_exe = target / "ollama.exe"
                if not final_exe.is_file():
                    raise RuntimeError("No se pudo instalar ollama.exe en la carpeta runtime.")
                if progress:
                    progress("Comprobando el motor Ollama instalado…")
                check = __import__("subprocess").run(
                    [str(final_exe), "--version"], capture_output=True, text=True,
                    timeout=20, creationflags=getattr(__import__("subprocess"), "CREATE_NO_WINDOW", 0)
                    if os.name == "nt" else 0
                )
                if check.returncode != 0:
                    detail = (check.stderr or check.stdout or "").strip()
                    raise RuntimeError("Ollama se extrajo, pero no superó la prueba de versión. " + detail[:300])
                return str(final_exe)
            finally:
                shutil.rmtree(staging, ignore_errors=True)
        finally:
            try:
                archive_path.unlink(missing_ok=True)
            except OSError:
                pass


def is_usable(executable: str | None) -> bool:
    """Comprueba que el binario puede cargarse en este Windows."""
    if not executable or not Path(executable).is_file():
        return False
    import subprocess
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    try:
        result = subprocess.run(
            [str(executable), "--version"], capture_output=True, text=True,
            timeout=15, creationflags=flags
        )
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False
