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

import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from common.paths import is_frozen

log = logging.getLogger("sinav.compiler")

# zig cc, bir klasörde İLK kez program bağlarken C kütüphanesini (libc) derleyip önbelleğe alır;
# bu yavaş bilgisayarda bir dakikayı geçebilir. Bu yüzden süre sınırı geniş tutulur ve eğitmen
# uygulaması açılırken warm_up() önbelleği arka planda hazırlar (ilk öğrenci beklemesin).
COMPILE_TIMEOUT = 180         # sn
# zig, yeni kurulmuş/kopyalanmış bir klasörde nadiren kendi önbelleğine erişemeyip
# ("checking cache failed: manifest_create Unexpected") hata verebiliyor. Bu iç hatalarda
# derleme kendiliğinden bu kadar kez yeniden denenir (öğrenci kodundaki hatalar denenmez).
ZIG_CACHE_RETRIES = 2
_ZIG_CACHE_ERRORS = ("checking cache failed", "manifest_create", "sub-compilation of",
                     "unable to create compilation", "FileBusy", "AccessDenied")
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


def _bundled_zig():
    """ziglang paketinin içindeki zig çalıştırılabilir dosyası (exe paketine de dahil edilir)."""
    try:
        import ziglang
    except ImportError:
        return None
    exe = Path(ziglang.__file__).resolve().parent / ("zig.exe" if os.name == "nt" else "zig")
    return str(exe) if exe.exists() else None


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
    zig = _bundled_zig()
    if zig:
        candidates.append([zig, "cc"])
    if not is_frozen():
        # Exe içinde sys.executable uygulamanın kendisidir; "-m ziglang" ile çağırmak
        # derleyici yerine uygulamayı yeniden açardı. Orada yalnızca paketteki zig kullanılır.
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


def _clean_errors(text, workdir, source_name, family=None):
    text = text.replace(str(workdir) + os.sep, "").replace(str(workdir), "")
    text = text.replace(source_name, "kod.c")
    text = re.sub(r"[A-Za-z]:\\[^\s:]*\\", "", text)   # kalan mutlak yollar
    if family == "msvc":
        # cl.exe derlediği dosyanın adını tek başına bir satıra yazar; öğrenci için gereksiz.
        lines = [ln for ln in text.splitlines() if ln.strip() != "kod.c"]
        # "kod.c(12): error C2059" / "kod.c(12,5): ..." -> diğer derleyicilerle aynı "kod.c:12: ..."
        text = "\n".join(
            re.sub(r"^kod\.c\((\d+)(?:,(\d+))?\)\s*:",
                   lambda m: f"kod.c:{m.group(1)}:" + (f"{m.group(2)}:" if m.group(2) else ""),
                   ln)
            for ln in lines)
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
        if info.family in ("gcc", "zig") and os.name == "nt":
            # zig cc yeni sürümlerde MSVC tarzı "/STACK:" kabul etmiyor, GNU biçimi her ikisinde çalışır
            cmd.append(f"-Wl,--stack,{STACK_BYTES}")

    started = time.perf_counter()
    for attempt in range(1 + ZIG_CACHE_RETRIES):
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
        raw = proc.stderr + proc.stdout
        try:
            output = raw.decode("utf-8")
        except UnicodeDecodeError:
            # cl.exe konsol (OEM) kod sayfasıyla yazar (Türkçe Windows'ta cp857)
            codec = ("oem" if info.family == "msvc" else "mbcs") if os.name == "nt" else "latin-1"
            output = raw.decode(codec, errors="replace")
        # zig'in kendi önbellek hatası (dosya kilidi, antivirüs taraması...) öğrencinin suçu
        # değildir: kısa bir beklemeden sonra derleme yeniden denenir.
        if (proc.returncode != 0 and info.family == "zig" and attempt < ZIG_CACHE_RETRIES
                and any(marker in output for marker in _ZIG_CACHE_ERRORS)):
            log.warning("zig önbellek hatası, derleme yeniden deneniyor: %s", output.strip()[:200])
            time.sleep(1.0 + attempt)
            continue
        break

    ms = int((time.perf_counter() - started) * 1000)
    cleaned = _clean_errors(output, workdir, src.name, info.family)
    if proc.returncode != 0 or not exe.exists():
        return CompileResult(ok=False, compiler=info.name, errors=cleaned or "Derleme başarısız.",
                             ms=ms)
    return CompileResult(ok=True, exe_path=str(exe), compiler=info.name, ms=ms, warnings=cleaned)


# ---------------------------------------------------------------------------
# Önbellek ısıtma
# ---------------------------------------------------------------------------

_WARM_SOURCE = "#include <stdio.h>\n#include <math.h>\nint main(void) { printf(\"%d\\n\", (int)sqrt(4.0)); return 0; }\n"
_warm = {"started": False, "done": False, "ok": None, "ms": 0}
_warm_lock = threading.Lock()


def warm_up(background=True):
    """Derleyicinin önbelleğini hazırlamak için küçük bir programı derleyip bağlar.
    Süreç başına bir kez çalışır. background=True ise hemen döner (iş parçacığında çalışır)."""
    with _warm_lock:
        if _warm["started"]:
            return
        _warm["started"] = True

    def run():
        workdir = tempfile.mkdtemp(prefix="sinav_isitma_")
        try:
            result = compile_c(_WARM_SOURCE, workdir)
            _warm.update(ok=result.ok, ms=result.ms)
            log.info("Derleyici önbelleği hazırlandı (%s, %d ms)", "ok" if result.ok else "HATA", result.ms)
        except Exception:  # noqa: BLE001  ısıtma başarısızsa ilk derleme sadece yavaş olur
            log.exception("Derleyici önbelleği hazırlanamadı")
        finally:
            _warm["done"] = True
            shutil.rmtree(workdir, ignore_errors=True)

    if background:
        threading.Thread(target=run, daemon=True, name="compiler-warmup").start()
    else:
        run()


def warm_up_status():
    """Arayüz için: {'started', 'done', 'ok', 'ms'}"""
    return dict(_warm)
