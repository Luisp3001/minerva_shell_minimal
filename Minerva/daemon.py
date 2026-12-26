#!/usr/bin/env python3
"""Daemon Unix-socket para el backend persistente de Minerva.

Mantiene una sola instancia de `run-backend.sh` (`main.py`) hablando por
stdin/stdout JSON Lines y la expone en un socket Unix local (`0600`) dentro de
`$XDG_RUNTIME_DIR/minerva/minerva.sock`, sin abrir puertos TCP.

- Reenvía mensajes JSON Lines de cada cliente al stdin del backend.
- Distribuye los eventos del backend a todos los clientes conectados.
- Conserva un snapshot mínimo (`ready`, tareas, MCP, personalidad) para que
  los clientes que se conecten tarde se sincronicen al instante.
- Resuelve localmente `get_settings` y `daemon_status` sin modificar `main.py`
  ni afectar el modo directo usado por Quickshell/Hyprland.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import queue
import signal
import socket
import subprocess
import sys
import threading
import time
from typing import Any

MAX_IPC_LINE = 2 * 1024 * 1024
MAX_CLIENTS = 16
CLIENT_QUEUE_SIZE = 512
MAX_RESTART_ATTEMPTS = 3
RESTART_DELAY_SECONDS = 1.5
SHUTDOWN_WAIT_SECONDS = 3.0

MINERVA_ROOT = pathlib.Path(__file__).resolve().parent
HOME = pathlib.Path.home()
SETTINGS_FILE = HOME / ".config" / "minerva" / "settings.json"
LEGACY_SETTINGS_FILE = HOME / ".config" / "minerva_shell" / "plugin_settings.json"


def default_socket_path() -> pathlib.Path:
    """Devuelve la ruta por defecto del socket Unix en el runtime dir."""
    env_override = os.environ.get("MINERVA_SOCKET", "").strip()
    if env_override:
        return pathlib.Path(env_override).expanduser()
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR", "").strip()
    if runtime_dir:
        return pathlib.Path(runtime_dir) / "minerva" / "minerva.sock"
    return HOME / ".cache" / "minerva" / "minerva.sock"


def encode_jsonl(obj: dict[str, Any]) -> bytes:
    """Serializa un objeto a una línea JSON indivisible en UTF-8."""
    return (
        json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def load_settings_payload() -> dict[str, Any]:
    """Lee los ajustes privados sin exponer errores de formato al cliente."""
    for candidate, nested_only in (
        (SETTINGS_FILE, False),
        (LEGACY_SETTINGS_FILE, True),
    ):
        if not candidate.is_file():
            continue
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        nested = data.get("com.luisp.minerva")
        if isinstance(nested, dict):
            return nested
        if not nested_only:
            return data
    return {}


class ClientConnection:
    """Cliente conectado con cola acotada y escritura en hilo dedicado."""

    def __init__(self, conn: socket.socket, client_id: int) -> None:
        self.conn = conn
        self.client_id = client_id
        self.outbox: queue.Queue[bytes | None] = queue.Queue(maxsize=CLIENT_QUEUE_SIZE)
        self.closed = threading.Event()

    def enqueue(self, payload: bytes, *, droppable: bool = False) -> bool:
        """Encola una línea JSONL; devuelve False si el cliente debe cerrarse."""
        if self.closed.is_set():
            return False
        try:
            self.outbox.put_nowait(payload)
            return True
        except queue.Full:
            return droppable

    def close(self) -> None:
        if self.closed.is_set():
            return
        self.closed.set()
        try:
            self.outbox.put_nowait(None)
        except queue.Full:
            pass
        try:
            self.conn.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.conn.close()
        except OSError:
            pass


class MinervaDaemon:
    """Supervisor del backend y servidor multiplexor sobre Unix socket."""

    def __init__(
        self,
        socket_path: pathlib.Path,
        backend_cmd: list[str],
        working_dir: pathlib.Path,
    ) -> None:
        self.socket_path = socket_path
        self.backend_cmd = backend_cmd
        self.working_dir = working_dir

        self.shutdown_event = threading.Event()
        self.server_sock: socket.socket | None = None

        self._backend_lock = threading.Lock()
        self._backend_stdin_lock = threading.Lock()
        self._backend: subprocess.Popen[bytes] | None = None
        self._backend_ready = False
        self._restart_attempts = 0

        self._clients_lock = threading.Lock()
        self._clients: dict[int, ClientConnection] = {}
        self._next_client_id = 1

        self._state_lock = threading.Lock()
        self._cached_events: dict[str, bytes] = {}

    def _log(self, message: str) -> None:
        print(f"minerva-daemon: {message}", file=sys.stderr, flush=True)

    def _update_snapshot(self, msg_type: str, raw_line: bytes) -> None:
        with self._state_lock:
            if msg_type == "ready":
                self._cached_events["ready"] = raw_line
            elif msg_type in {"tasks_pending", "tasks_cleared"}:
                self._cached_events["tasks"] = raw_line
            elif msg_type == "mcp_servers_updated":
                self._cached_events["mcp_servers"] = raw_line
            elif msg_type == "personality_changed":
                self._cached_events["personality"] = raw_line

    def _snapshot_lines(self) -> list[bytes]:
        order = ("ready", "personality", "tasks", "mcp_servers")
        with self._state_lock:
            return [self._cached_events[k] for k in order if k in self._cached_events]

    def _broadcast(self, raw_line: bytes, *, droppable: bool = False) -> None:
        stale: list[ClientConnection] = []
        with self._clients_lock:
            clients = list(self._clients.values())
        for client in clients:
            if not client.enqueue(raw_line, droppable=droppable):
                stale.append(client)
        for client in stale:
            self._remove_client(client)

    def _broadcast_obj(self, obj: dict[str, Any]) -> None:
        self._broadcast(encode_jsonl(obj), droppable=obj.get("type") == "audio_data")

    def _send_to_client(self, client: ClientConnection, obj: dict[str, Any]) -> None:
        if not client.enqueue(encode_jsonl(obj), droppable=False):
            self._remove_client(client)

    def _remove_client(self, client: ClientConnection) -> None:
        client.close()
        with self._clients_lock:
            self._clients.pop(client.client_id, None)

    def _backend_is_running(self) -> bool:
        with self._backend_lock:
            return self._backend is not None and self._backend.poll() is None

    def _write_backend(self, raw_line: bytes) -> bool:
        with self._backend_lock:
            proc = self._backend
        if proc is None or proc.poll() is not None or proc.stdin is None:
            return False
        with self._backend_stdin_lock:
            try:
                proc.stdin.write(raw_line)
                proc.stdin.flush()
                return True
            except (BrokenPipeError, OSError, ValueError):
                return False

    def _signal_backend(self, proc: subprocess.Popen[bytes], sig: signal.Signals) -> None:
        try:
            os.killpg(proc.pid, sig)
        except (ProcessLookupError, PermissionError, OSError):
            try:
                proc.send_signal(sig)
            except (ProcessLookupError, OSError):
                pass

    def _stop_backend(self) -> None:
        with self._backend_lock:
            proc = self._backend
            self._backend = None
            self._backend_ready = False
        if proc is None or proc.poll() is not None:
            return
        self._signal_backend(proc, signal.SIGTERM)
        try:
            proc.wait(timeout=SHUTDOWN_WAIT_SECONDS)
        except subprocess.TimeoutExpired:
            self._signal_backend(proc, signal.SIGKILL)
            try:
                proc.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                pass

    def _read_backend_stderr(self, proc: subprocess.Popen[bytes]) -> None:
        assert proc.stderr is not None
        try:
            while True:
                line = proc.stderr.readline()
                if not line:
                    break
                sys.stderr.write(line.decode("utf-8", errors="replace"))
                sys.stderr.flush()
        except (OSError, ValueError):
            pass

    def _read_backend_stdout(self, proc: subprocess.Popen[bytes]) -> None:
        assert proc.stdout is not None
        try:
            while not self.shutdown_event.is_set():
                line = proc.stdout.readline(MAX_IPC_LINE + 1)
                if not line:
                    break
                if len(line) > MAX_IPC_LINE:
                    if not line.endswith(b"\n"):
                        while rest := proc.stdout.readline(MAX_IPC_LINE + 1):
                            if rest.endswith(b"\n"):
                                break
                    self._log("evento del backend descartado por exceder MAX_IPC_LINE")
                    continue
                if not line.endswith(b"\n"):
                    line += b"\n"
                stripped = line.strip()
                if not stripped:
                    continue
                droppable = False
                try:
                    decoded = json.loads(stripped)
                except json.JSONDecodeError:
                    self._log("evento JSON inválido en stdout del backend")
                    continue
                if isinstance(decoded, dict):
                    msg_type = str(decoded.get("type", ""))
                    droppable = msg_type == "audio_data"
                    if msg_type == "ready":
                        with self._backend_lock:
                            self._backend_ready = True
                            self._restart_attempts = 0
                    self._update_snapshot(msg_type, line)
                self._broadcast(line, droppable=droppable)
        except (OSError, ValueError):
            pass

    def _supervise_backend(self) -> None:
        while not self.shutdown_event.is_set():
            try:
                proc = subprocess.Popen(
                    self.backend_cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    cwd=str(self.working_dir),
                    start_new_session=True,
                    bufsize=0,
                )
            except OSError as exc:
                self._log(f"no se pudo iniciar el backend: {exc}")
                self._broadcast_obj(
                    {
                        "type": "error",
                        "message": f"No se pudo iniciar el backend: {exc}",
                    }
                )
                return

            with self._backend_lock:
                self._backend = proc
                self._backend_ready = False
            self._log(f"backend iniciado (pid={proc.pid})")

            stderr_thread = threading.Thread(
                target=self._read_backend_stderr,
                args=(proc,),
                name="daemon-backend-stderr",
                daemon=True,
            )
            stdout_thread = threading.Thread(
                target=self._read_backend_stdout,
                args=(proc,),
                name="daemon-backend-stdout",
                daemon=True,
            )
            stderr_thread.start()
            stdout_thread.start()

            exit_code = proc.wait()
            stdout_thread.join(timeout=1.0)
            stderr_thread.join(timeout=1.0)

            with self._backend_lock:
                if self._backend is proc:
                    self._backend = None
                self._backend_ready = False

            if self.shutdown_event.is_set():
                break

            with self._backend_lock:
                self._restart_attempts += 1
                attempts = self._restart_attempts

            self._log(f"backend finalizó (código {exit_code}, intento {attempts})")
            if attempts > MAX_RESTART_ATTEMPTS:
                self._broadcast_obj(
                    {
                        "type": "error",
                        "message": (
                            f"Backend terminó (código {exit_code}). "
                            "Se alcanzó el máximo de reinicios."
                        ),
                    }
                )
                break

            self._broadcast_obj(
                {
                    "type": "error",
                    "message": (
                        f"Backend terminó (código {exit_code}). Intentando reiniciar."
                    ),
                }
            )
            if self.shutdown_event.wait(RESTART_DELAY_SECONDS):
                break

    def _prepare_socket(self) -> socket.socket:
        parent = self.socket_path.parent
        parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        parent.chmod(0o700)

        if self.socket_path.exists():
            probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            probe.settimeout(0.5)
            try:
                probe.connect(str(self.socket_path))
            except OSError:
                self.socket_path.unlink(missing_ok=True)
            else:
                probe.close()
                raise RuntimeError(
                    f"Ya existe un daemon escuchando en {self.socket_path}"
                )
            finally:
                probe.close()

        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        old_umask = os.umask(0o077)
        try:
            server.bind(str(self.socket_path))
            os.chmod(self.socket_path, 0o600)
        finally:
            os.umask(old_umask)
        server.listen(MAX_CLIENTS)
        server.settimeout(0.5)
        return server

    def _client_writer(self, client: ClientConnection) -> None:
        try:
            while not client.closed.is_set():
                payload = client.outbox.get()
                if payload is None:
                    break
                try:
                    client.conn.sendall(payload)
                except OSError:
                    break
        finally:
            self._remove_client(client)

    def _handle_client_message(self, client: ClientConnection, raw_line: bytes) -> None:
        try:
            decoded = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            self._send_to_client(
                client, {"type": "error", "message": f"JSON inválido: {exc}"}
            )
            return
        if not isinstance(decoded, dict):
            self._send_to_client(
                client,
                {"type": "error", "message": "El mensaje IPC debe ser un objeto JSON"},
            )
            return

        msg_type = decoded.get("type")
        if msg_type == "get_settings":
            self._send_to_client(
                client,
                {
                    "type": "settings_loaded",
                    "settings": load_settings_payload(),
                    "home": str(HOME),
                },
            )
            return
        if msg_type == "daemon_status":
            with self._backend_lock:
                ready = self._backend_ready
                running = self._backend is not None and self._backend.poll() is None
            with self._clients_lock:
                client_count = len(self._clients)
            self._send_to_client(
                client,
                {
                    "type": "daemon_status",
                    "backend_running": running,
                    "backend_ready": ready,
                    "clients": client_count,
                    "socket": str(self.socket_path),
                    "home": str(HOME),
                },
            )
            return

        forwarded = encode_jsonl(decoded)
        if not self._write_backend(forwarded):
            self._send_to_client(
                client,
                {"type": "error", "message": "El backend no está disponible."},
            )

    def _client_reader(self, client: ClientConnection) -> None:
        buffer = bytearray()
        try:
            while not self.shutdown_event.is_set() and not client.closed.is_set():
                try:
                    chunk = client.conn.recv(65536)
                except OSError:
                    break
                if not chunk:
                    break
                buffer.extend(chunk)
                while True:
                    newline = buffer.find(b"\n")
                    if newline == -1:
                        if len(buffer) > MAX_IPC_LINE:
                            buffer.clear()
                            self._send_to_client(
                                client,
                                {
                                    "type": "error",
                                    "message": "Mensaje IPC demasiado grande",
                                },
                            )
                        break
                    raw_line = bytes(buffer[:newline]).strip()
                    del buffer[: newline + 1]
                    if not raw_line:
                        continue
                    if len(raw_line) > MAX_IPC_LINE:
                        self._send_to_client(
                            client,
                            {
                                "type": "error",
                                "message": "Mensaje IPC demasiado grande",
                            },
                        )
                        continue
                    self._handle_client_message(client, raw_line)
        finally:
            self._remove_client(client)

    def _accept_client(self, conn: socket.socket) -> None:
        with self._clients_lock:
            if len(self._clients) >= MAX_CLIENTS:
                try:
                    conn.sendall(
                        encode_jsonl(
                            {
                                "type": "error",
                                "message": "Límite de clientes conectados alcanzado.",
                            }
                        )
                    )
                except OSError:
                    pass
                conn.close()
                return
            client_id = self._next_client_id
            self._next_client_id += 1
            client = ClientConnection(conn, client_id)
            self._clients[client_id] = client

        for snapshot_line in self._snapshot_lines():
            client.enqueue(snapshot_line, droppable=False)

        threading.Thread(
            target=self._client_writer,
            args=(client,),
            name=f"daemon-client-w-{client_id}",
            daemon=True,
        ).start()
        threading.Thread(
            target=self._client_reader,
            args=(client,),
            name=f"daemon-client-r-{client_id}",
            daemon=True,
        ).start()

    def request_shutdown(self) -> None:
        self.shutdown_event.set()

    def run(self) -> int:
        try:
            self.server_sock = self._prepare_socket()
        except (OSError, RuntimeError) as exc:
            self._log(str(exc))
            return 1

        self._log(f"escuchando en {self.socket_path}")
        supervisor = threading.Thread(
            target=self._supervise_backend,
            name="daemon-supervisor",
            daemon=True,
        )
        supervisor.start()

        try:
            while not self.shutdown_event.is_set():
                try:
                    conn, _ = self.server_sock.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                self._accept_client(conn)
        finally:
            self.shutdown_event.set()
            if self.server_sock is not None:
                try:
                    self.server_sock.close()
                except OSError:
                    pass
            with self._clients_lock:
                clients = list(self._clients.values())
                self._clients.clear()
            for client in clients:
                client.close()
            self._stop_backend()
            supervisor.join(timeout=2.0)
            try:
                self.socket_path.unlink(missing_ok=True)
            except OSError:
                pass
            self._log("detenido")
        return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Daemon Unix-socket para el backend persistente de Minerva."
    )
    parser.add_argument(
        "--socket",
        type=pathlib.Path,
        default=default_socket_path(),
        help="Ruta del socket Unix (por defecto $XDG_RUNTIME_DIR/minerva/minerva.sock).",
    )
    parser.add_argument(
        "--backend-cmd",
        nargs=argparse.REMAINDER,
        default=None,
        help="Comando alternativo para el backend (uso de pruebas).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    backend_cmd = (
        args.backend_cmd
        if args.backend_cmd
        else [str(MINERVA_ROOT / "run-backend.sh")]
    )
    daemon = MinervaDaemon(
        socket_path=args.socket,
        backend_cmd=backend_cmd,
        working_dir=MINERVA_ROOT,
    )

    def _handle_signal(signum: int, _frame: object) -> None:
        daemon.request_shutdown()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)
    return daemon.run()


if __name__ == "__main__":
    raise SystemExit(main())
