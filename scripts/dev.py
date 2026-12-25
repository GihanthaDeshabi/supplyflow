"""Runs SupplyFlow on this computer without Docker (Windows, Linux or macOS).

    python scripts/dev.py start     set up whatever is missing, then run everything
    python scripts/dev.py stop      stop a running instance from another terminal
    python scripts/dev.py setup     install, create databases, migrate, seed, build
    python scripts/dev.py seed      delete all data and load the demo data again
    python scripts/dev.py clear     delete all data and start with empty tables (keeps the accounts)
    python scripts/dev.py db        show the PostgreSQL tables; `db orders` shows the newest rows
    python scripts/dev.py test      run the backend tests (arguments go to pytest)
    python scripts/dev.py e2e       run the Playwright tests against a running instance

`start --dev` uses the Next.js dev server with hot reload (it needs more memory).
Only the standard library is imported here, so any Python 3.12+ can run this file.
"""

import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCAL = ROOT / ".local"
LOGS = LOCAL / "logs"
PGDATA = LOCAL / "pgdata"
STOP_FILE = LOCAL / "stop"
FRONTEND = ROOT / "frontend"
WINDOWS = os.name == "nt"
VENV_PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
SERVICES = {"identity": 8001, "inventory": 8002, "order": 8003}


class DevError(Exception):
    pass


def say(message: str) -> None:
    print(f"> {message}", flush=True)


def run(*command: object, **kwargs) -> subprocess.CompletedProcess:
    result = subprocess.run([str(c) for c in command], **kwargs)
    if result.returncode:
        raise DevError(f"Command failed ({result.returncode}): {' '.join(map(str, command))}")
    return result


# --- configuration ---


def load_env() -> dict[str, str]:
    path = ROOT / ".env"
    if not path.exists():
        text = (ROOT / ".env.example").read_text(encoding="utf-8")
        text = re.sub(r"(?m)(?<==)change-me$", lambda _: secrets.token_urlsafe(36), text)
        path.write_text(text, encoding="utf-8")
        say("Created .env with random secrets")
    env = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            env[key.strip()] = value.strip()
    return env


def db_url(env: dict[str, str], service: str, *, test: bool = False) -> str:
    password = env[f"{service.upper()}_DB_PASSWORD"]
    name = f"supplyflow_{service}" + ("_test" if test else "")
    return f"postgresql+asyncpg://supplyflow_{service}:{password}@127.0.0.1:{env['POSTGRES_PORT']}/{name}"


def service_env(env: dict[str, str], service: str, *, test: bool = False) -> dict[str, str]:
    return {
        **os.environ,
        "PYTHONUNBUFFERED": "1",
        "PYTHONUTF8": "1",
        "DATABASE_URL": db_url(env, service, test=test),
        "JWT_SECRET": env["JWT_SECRET"],
        "INTERNAL_API_TOKEN": env["INTERNAL_API_TOKEN"],
        "REDIS_URL": env.get("REDIS_URL", ""),
        "LOG_LEVEL": env.get("LOG_LEVEL", "INFO"),
        "TAX_RATE": env.get("TAX_RATE", "0.08"),
        "IDENTITY_SERVICE_URL": "http://127.0.0.1:8001",
        "INVENTORY_SERVICE_URL": "http://127.0.0.1:8002",
        # Tests start recovery themselves, at the moment they want to observe.
        **({"RECOVERY_INTERVAL_SECONDS": "0", "REDIS_URL": "", "TAX_RATE": "0.08"} if test else {}),
    }


# --- PostgreSQL ---


def pg_bin() -> Path:
    candidates = [Path(os.environ["PG_BIN"])] if os.environ.get("PG_BIN") else []
    if WINDOWS:
        base = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "PostgreSQL"
    else:
        base = Path("/usr/lib/postgresql")
    # An existing cluster can only be opened by the major version that created it.
    pinned = (PGDATA / "PG_VERSION").read_text().strip() if (PGDATA / "PG_VERSION").exists() else ""
    if base.exists():
        versions = [d for d in base.iterdir() if d.name.isdigit() and int(d.name) >= 14]
        versions.sort(key=lambda d: (d.name != pinned, int(d.name)))
        candidates += [d / "bin" for d in versions]
    if found := shutil.which("pg_ctl"):
        candidates.append(Path(found).parent)
    for folder in candidates:
        if (folder / f"initdb{'.exe' if WINDOWS else ''}").exists():
            return folder
    raise DevError(
        "PostgreSQL was not found. Install version 14 or newer from postgresql.org, or set PG_BIN "
        "to the folder that contains initdb."
    )


def uses_system_postgres(env: dict[str, str]) -> bool:
    return env.get("USE_SYSTEM_POSTGRES", "false").lower() == "true"


def pg_running() -> bool:
    return (PGDATA / "PG_VERSION").exists() and not subprocess.run(
        [str(pg_bin() / "pg_ctl"), "-D", str(PGDATA), "status"], stdout=subprocess.DEVNULL
    ).returncode


def pg_start(env: dict[str, str]) -> bool:
    """Returns True if this call started the server."""
    if uses_system_postgres(env):
        return False
    LOGS.mkdir(parents=True, exist_ok=True)
    if not (PGDATA / "PG_VERSION").exists():
        say("Creating a private PostgreSQL cluster in .local/pgdata")
        password_file = LOCAL / "pw"
        password_file.write_text(env["POSTGRES_ADMIN_PASSWORD"], encoding="utf-8")
        try:
            run(
                pg_bin() / "initdb", "-D", PGDATA, "-U", "postgres", "-E", "UTF8", "--locale=C",
                "-A", "scram-sha-256", f"--pwfile={password_file}", stdout=subprocess.DEVNULL,
            )  # fmt: skip
        finally:
            password_file.unlink(missing_ok=True)
    if pg_running():
        return False
    say(f"Starting PostgreSQL on port {env['POSTGRES_PORT']}")
    options = f"-p {env['POSTGRES_PORT']} -c listen_addresses=127.0.0.1 -c max_connections=80"
    if not WINDOWS:
        options += f" -k {LOCAL}"
    # Output goes to a file, never a pipe: the server would keep a pipe open and block us.
    run(
        pg_bin() / "pg_ctl", "-D", PGDATA, "-l", LOGS / "postgres.log", "-o", options, "-w", "start",
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    return True


def pg_stop(env: dict[str, str]) -> None:
    if not uses_system_postgres(env) and pg_running():
        subprocess.run(
            [str(pg_bin() / "pg_ctl"), "-D", str(PGDATA), "-m", "fast", "-w", "stop"],
            stdout=subprocess.DEVNULL,
        )


def create_databases(env: dict[str, str], *, test: bool = False) -> None:
    run(
        VENV_PYTHON, ROOT / "scripts" / "create_databases.py", *(["--test"] if test else []),
        env={**os.environ, **env},
    )  # fmt: skip


# --- steps ---


def install_python() -> None:
    lock = ROOT / "services" / "requirements-dev.txt"
    stamp = ROOT / ".venv" / ".installed"
    if VENV_PYTHON.exists() and stamp.exists() and stamp.read_text() == lock.read_text():
        return
    say("Installing Python packages")
    common = ROOT / "services" / "common"
    if uv := shutil.which("uv"):
        if not VENV_PYTHON.exists():
            run(uv, "venv", "-q", ROOT / ".venv", cwd=ROOT)
        run(uv, "pip", "install", "-q", "-p", VENV_PYTHON, "-r", lock, "-e", common, cwd=ROOT)
    else:
        if not VENV_PYTHON.exists():
            run(sys.executable, "-m", "venv", ROOT / ".venv")
        run(VENV_PYTHON, "-m", "pip", "install", "-q", "-r", lock, "-e", common)
    stamp.write_text(lock.read_text())


def node() -> str:
    path = shutil.which("node")
    if not path:
        raise DevError("Node.js was not found. Install version 20.9 or newer from nodejs.org.")
    return path


def install_node() -> None:
    node()
    if not (FRONTEND / "node_modules" / "next").exists():
        say("Installing frontend packages (a few minutes the first time)")
        run(shutil.which("npm"), "ci", "--no-audit", "--no-fund", cwd=FRONTEND)


def migrate(env: dict[str, str]) -> None:
    for service in SERVICES:
        run(
            VENV_PYTHON, "-m", "alembic", "upgrade", "head",
            cwd=ROOT / "services" / f"{service}-service", env=service_env(env, service),
        )  # fmt: skip


def data_script(env: dict[str, str], name: str, *args: str) -> None:
    urls = {f"{s.upper()}_DATABASE_URL": db_url(env, s) for s in SERVICES}
    run(
        VENV_PYTHON, ROOT / "scripts" / name, *args,
        env={**os.environ, **env, **urls, "PYTHONUTF8": "1"},
    )  # fmt: skip


def seed(env: dict[str, str], *, reset: bool) -> None:
    data_script(env, "seed.py", *(["--reset"] if reset else []))


def newest_source() -> float:
    folders = [FRONTEND / "src", FRONTEND / "public"]
    files = [p for f in folders if f.exists() for p in f.rglob("*") if p.is_file()]
    files += [p for p in (FRONTEND / "next.config.ts", FRONTEND / "package.json") if p.exists()]
    return max(p.stat().st_mtime for p in files)


def build_frontend() -> None:
    marker = FRONTEND / ".next" / "BUILD_ID"
    if marker.exists() and marker.stat().st_mtime > newest_source():
        return
    say("Building the frontend")
    run(node(), "node_modules/next/dist/bin/next", "build", cwd=FRONTEND)


def setup(env: dict[str, str], *, build: bool = True) -> bool:
    install_python()
    install_node()
    started = pg_start(env)
    create_databases(env)
    migrate(env)
    seed(env, reset=False)
    if build:
        build_frontend()
    return started


# --- running ---


def healthy(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            return response.status == 200
    except (urllib.error.URLError, OSError):
        return False


def web_port(env: dict[str, str]) -> int:
    return int(os.environ.get("WEB_PORT") or env.get("WEB_PORT") or 3000)


def start(env: dict[str, str], *, dev: bool) -> None:
    port_web = web_port(env)
    for name, port in {**SERVICES, "web": port_web}.items():
        path = "/login" if name == "web" else "/health/live"
        if healthy(f"http://127.0.0.1:{port}{path}"):
            raise DevError(
                f"Port {port} is already in use. Is SupplyFlow already running? "
                "The web port can be changed with WEB_PORT in .env."
            )
    processes: dict[str, subprocess.Popen] = {}
    logs = []
    STOP_FILE.unlink(missing_ok=True)

    def launch(name: str, command: list, cwd: Path, process_env: dict[str, str]) -> None:
        log = open(LOGS / f"{name}.log", "w", encoding="utf-8")  # noqa: SIM115
        logs.append(log)
        processes[name] = subprocess.Popen(
            [str(c) for c in command], cwd=cwd, env=process_env, stdout=log, stderr=subprocess.STDOUT
        )

    try:
        setup(env, build=not dev)
        for service, port in SERVICES.items():
            launch(
                service,
                [VENV_PYTHON, "-m", "uvicorn", "app.main:app", "--port", port,
                 "--forwarded-allow-ips", "127.0.0.1", *(["--reload"] if dev else [])],
                ROOT / "services" / f"{service}-service",
                service_env(env, service),
            )  # fmt: skip
        next_command = ["dev" if dev else "start", "-p", port_web, "-H", "127.0.0.1"]
        launch("web", [node(), "node_modules/next/dist/bin/next", *next_command], FRONTEND, dict(os.environ))

        waiting = {n: f"http://127.0.0.1:{p}/health/ready" for n, p in SERVICES.items()}
        waiting["web"] = f"http://127.0.0.1:{port_web}/login"
        deadline = time.monotonic() + 120
        while waiting:
            for name in list(waiting):
                if processes[name].poll() is not None:
                    raise DevError(f"{name} stopped. See .local/logs/{name}.log")
                if healthy(waiting[name]):
                    del waiting[name]
            if time.monotonic() > deadline:
                raise DevError(f"Still waiting for: {', '.join(waiting)}. See .local/logs/")
            time.sleep(0.5)

        print(
            f"\n  SupplyFlow is running\n\n"
            f"    App        http://localhost:{port_web}\n"
            f"    API docs   http://localhost:8001/docs  (also 8002, 8003)\n"
            f"    Sign in    admin@supplyflow.example / {env.get('DEMO_PASSWORD')}\n"
            f"    Logs       .local/logs/\n\n  Press Ctrl+C to stop.\n",
            flush=True,
        )
        while not STOP_FILE.exists():
            for name, process in processes.items():
                if process.poll() is not None:
                    raise DevError(f"{name} stopped unexpectedly. See .local/logs/{name}.log")
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        # A second Ctrl+C must not interrupt the clean shutdown of the database.
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        say("Stopping")
        for process in processes.values():
            if process.poll() is None:
                if WINDOWS:  # also ends the workers of --reload and next dev
                    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
                else:
                    process.terminate()
        for process in processes.values():
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
        for log in logs:
            log.close()
        pg_stop(env)
        STOP_FILE.unlink(missing_ok=True)


def test(env: dict[str, str], extra: list[str]) -> None:
    install_python()
    started = pg_start(env)
    try:
        create_databases(env, test=True)
        # The suites use separate databases, so they can run side by side.
        LOGS.mkdir(parents=True, exist_ok=True)
        jobs = {}
        for service in SERVICES:
            out = open(LOGS / f"test-{service}.log", "w+", encoding="utf-8")  # noqa: SIM115
            jobs[service] = (
                subprocess.Popen(
                    [str(VENV_PYTHON), "-m", "pytest", *extra],
                    cwd=ROOT / "services" / f"{service}-service",
                    env=service_env(env, service, test=True),
                    stdout=out,
                    stderr=subprocess.STDOUT,
                ),
                out,
            )
        failed = []
        for service, (process, out) in jobs.items():
            code = process.wait()
            out.seek(0)
            print(f"\n=== {service}-service ===\n{out.read()}", flush=True)
            out.close()
            if code:
                failed.append(service)
        if failed:
            raise DevError(f"Tests failed: {', '.join(failed)}")
        say("All backend tests passed")
    finally:
        if started:
            pg_stop(env)


def main() -> None:
    if sys.version_info < (3, 12):
        raise DevError("Python 3.12 or newer is required.")
    args = sys.argv[1:] or ["help"]
    command, rest = args[0], args[1:]
    if command == "stop":
        LOCAL.mkdir(exist_ok=True)
        STOP_FILE.touch()
        say("Asked SupplyFlow to stop")
        return
    if command not in ("start", "setup", "seed", "clear", "db", "test", "e2e", "env"):
        print(__doc__)
        return
    LOCAL.mkdir(exist_ok=True)
    env = load_env()
    if command == "start":
        start(env, dev="--dev" in rest)
    elif command == "setup":
        if setup(env):
            pg_stop(env)
        say("Ready. Run: python scripts/dev.py start")
    elif command in ("seed", "clear", "db"):
        started = pg_start(env)
        try:
            if command == "db":
                data_script(env, "show_tables.py", *rest[:1])
            else:
                data_script(env, "seed.py", "--reset" if command == "seed" else "--empty")
        finally:
            if started:
                pg_stop(env)
    elif command == "test":
        test(env, rest)
    elif command == "e2e":
        run(
            node(), "node_modules/@playwright/test/cli.js", "test", *rest,
            cwd=FRONTEND, env={
                **os.environ,
                "DEMO_PASSWORD": env["DEMO_PASSWORD"],
                "BASE_URL": f"http://localhost:{web_port(env)}",
            },
        )  # fmt: skip
    elif command == "env":  # used by the performance scripts
        print(json.dumps({s: db_url(env, s) for s in SERVICES}))


if __name__ == "__main__":
    try:
        main()
    except DevError as error:
        print(f"\nERROR: {error}", file=sys.stderr)
        sys.exit(1)
