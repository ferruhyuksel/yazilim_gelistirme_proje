"""
judge/compiler.py
C derleyicisini bulur ve öğrenci kodunu derler.

Derleyici arama sırası:
  1. SINAV_CC ortam değişkeni (örn. "gcc" ya da "C:\\mingw64\\bin\\gcc.exe")
  2. PATH üzerindeki gcc, cc, clang, tcc
  3. Python paketi "ziglang" (pip install ziglang)  ->  "python -m ziglang cc"

Derleme çıktısı (hata mesajları) öğrenciye gösterilebilsin diye çalışma klasörü yolu
temizlenip satır numaralı hâliyle döner.
"""

import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

COMPILE_TIMEOUT = 60          # sn (zig'in ilk derlemesi önbelleği kurarken uzun sürebilir)
MAX_SOURCE_CHARS = 20000
MAX_ERROR_CHARS = 4000
STACK_BYTES = 256 * 1024 * 1024   # özyinelemeli çözümler için büyük yığın

_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


@dataclass
class CompilerInfo:
    command: list            # örn. ["gcc"] veya [python, "-m", "ziglang", "cc"] veya ["cl.exe"]
    name: str                # arayüzde gösterilecek ad
    family: str              # "gcc" | "clang" | "zig" | "tcc" | "msvc" | "other"
    env: dict = None         # MSVC için vcvars64.bat ortam değişkenleri (isteğe bağlı)


@dataclass
class CompileResult:
    ok: bool
    errors: str = ""
    exe_path: str = ""
    compiler: str = ""
    ms: int = 0
    warnings: str = ""


_cached = {"info": None, "searched": False}


def _family(command):
    joined = " ".join(command).lower()
    if "ziglang" in joined or "zig" in Path(command[0]).stem.lower():
        return "zig"
    stem = Path(command[0]).stem.lower()
    if "clang" in stem:
        return "clang"
    if "tcc" in stem:
        return "tcc"
    if "gcc" in stem or stem in ("cc", "mingw32-gcc") or stem.endswith("-gcc"):
        return "gcc"
    return "other"


def _works(command):
    """Derleyici gerçekten çalışıyor mu? (--version dener)"""
    try:
        out = subprocess.run(
            command + ["--version"], capture_output=True, timeout=30,
            creationflags=_CREATE_NO_WINDOW,
        )
        return out.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _venv_candidates():
    """Proje sanal ortamındaki Python (ziglang orada kurulu olabilir)."""
    root = Path(__file__).resolve().parent.parent
    for rel in (".venv/Scripts/python.exe", ".venv/bin/python"):
        p = root / rel
        if p.exists():
            yield str(p)


def _find_msvc():
    """Windows'ta kurulu Visual Studio MSVC (cl.exe) derleyicisini ve ortamını bulur."""
    if os.name != "nt":
        return None
    cl_in_path = shutil.which("cl")
    if cl_in_path:
        return CompilerInfo(command=[cl_in_path], name="MSVC (cl.exe)", family="msvc")

    bases = [Path(p) / "Microsoft Visual Studio"
             for p in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                       os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))]
    vcvars = None
    for base in bases:
        if not base.exists():
            continue
        for hit in sorted(base.glob("*/*/VC/Auxiliary/Build/vcvars64.bat"), reverse=True):
            vcvars = hit
            break
        if vcvars:
            break
    if not vcvars:
        return None

    try:
        proc = subprocess.run(
            ["cmd", "/c", "call", str(vcvars), "&&", "set"],
            capture_output=True, timeout=30, creationflags=_CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None

    env = {}
    for line in proc.stdout.decode("utf-8", errors="replace").splitlines():
        if "=" in line and not line.startswith("*"):
            k, v = line.split("=", 1)
            if k and " " not in k:
                env[k] = v
    path_val = env.get("PATH") or env.get("Path") or ""
    cl_path = shutil.which("cl", path=path_val)
    if not cl_path:
        return None
    return CompilerInfo(command=[cl_path], name="MSVC (cl.exe)", family="msvc", env=env)


def find_compiler(refresh=False):
    """Kullanılabilir derleyiciyi döner, yoksa None."""
    if _cached["searched"] and not refresh:
        return _cached["info"]
    info = None

    env = os.environ.get("SINAV_CC")
    candidates = []
    if env:
        candidates.append([env])
    for name in ("gcc", "cc", "clang", "tcc"):
        path = shutil.which(name)
        if path:
            candidates.append([path])
    for python in dict.fromkeys([sys.executable, *_venv_candidates()]):
        candidates.append([python, "-m", "ziglang", "cc"])

    for command in candidates:
        if _works(command):
            fam = _family(command)
            label = {"zig": "zig cc (ziglang)", "gcc": "gcc", "clang": "clang",
                     "tcc": "tcc"}.get(fam, Path(command[0]).name)
            info = CompilerInfo(command=command, name=label, family=fam)
            break

    if info is None:
        info = _find_msvc()

    _cached["info"] = info
    _cached["searched"] = True
    return info


def describe():
    info = find_compiler()
    return info.name if info else None


def _clean_errors(text, workdir, source_name):
    text = text.replace(str(workdir) + os.sep, "").replace(str(workdir), "")
    text = text.replace(source_name, "kod.c")
    text = re.sub(r"[A-Za-z]:\\[^\s:]*\\", "", text)   # kalan mutlak yollar
    text = text.strip()
    if len(text) > MAX_ERROR_CHARS:
        text = text[:MAX_ERROR_CHARS] + "\n... (devamı kısaltıldı)"
    return text


def compile_c(source, workdir):
    """source (C kodu) dosyasını workdir içinde derler. CompileResult döner.
    Derleyici yoksa ok=False ve açıklayıcı bir hata mesajı döner."""
    info = find_compiler()
    if info is None:
        return CompileResult(
            ok=False, compiler="-",
            errors="Sunucuda C derleyicisi bulunamadı. Eğitmen 'pip install ziglang' "
                   "ya da gcc kurmalıdır.")
    if not isinstance(source, str) or not source.strip():
        return CompileResult(ok=False, compiler=info.name, errors="Kod boş.")
    if len(source) > MAX_SOURCE_CHARS:
        return CompileResult(ok=False, compiler=info.name,
                             errors=f"Kod çok uzun (en fazla {MAX_SOURCE_CHARS} karakter).")

    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    src = workdir / "kod.c"
    exe = workdir / ("kod.exe" if os.name == "nt" else "kod")
    src.write_text(source, encoding="utf-8", newline="\n")

    if info.family == "msvc":
        obj = workdir / "kod.obj"
        cmd = info.command + [
            "/nologo", "/Od", "/std:c11", "/W3", "/D_CRT_SECURE_NO_WARNINGS",
            f"/Fo:{obj}", f"/Fe:{exe}", str(src),
            "/link", "/NODEFAULTLIB:OLDNAMES", f"/STACK:{STACK_BYTES}",
        ]
    else:
        # -O0: derleyici boş döngüleri silip karmaşıklık ölçümünü bozmasın
        flags = ["-O0", "-std=gnu11", "-Wall"]
        if info.family in ("zig", "clang"):
            flags.append("-fno-sanitize=undefined")
        cmd = info.command + flags + [str(src), "-o", str(exe)]
        if info.family != "tcc":
            cmd.append("-lm")
        if info.family == "gcc" and os.name == "nt":
            cmd.append(f"-Wl,--stack,{STACK_BYTES}")
        elif info.family == "zig" and os.name == "nt":
            cmd.append(f"-Wl,/STACK:{STACK_BYTES}")

    started = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd, capture_output=True, timeout=COMPILE_TIMEOUT, cwd=str(workdir),
            env=info.env, creationflags=_CREATE_NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        return CompileResult(ok=False, compiler=info.name, errors="Derleme zaman aşımına uğradı.",
                             ms=int((time.perf_counter() - started) * 1000))
    except OSError as e:
        return CompileResult(ok=False, compiler=info.name, errors=f"Derleyici çalıştırılamadı: {e}")

    ms = int((time.perf_counter() - started) * 1000)
    raw = proc.stderr + proc.stdout
    try:
        output = raw.decode("utf-8")
    except UnicodeDecodeError:
        output = raw.decode("mbcs" if os.name == "nt" else "latin-1", errors="replace")
    cleaned = _clean_errors(output, workdir, src.name)
    if proc.returncode != 0 or not exe.exists():
        return CompileResult(ok=False, compiler=info.name, errors=cleaned or "Derleme başarısız.",
                             ms=ms)
    return CompileResult(ok=True, exe_path=str(exe), compiler=info.name, ms=ms, warnings=cleaned)
