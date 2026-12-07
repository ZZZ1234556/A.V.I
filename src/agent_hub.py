"""Centro local de agentes para A.V.I.; eventos y aprobaciones explícitas."""
from __future__ import annotations
import json, os, secrets, shutil, threading, time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def _avi_dir() -> Path:
    root = Path(os.getenv("APPDATA") or Path.home()) / "AVI"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _read_json(path: Path, fallback):
    try: return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError): return fallback


class AgentHub:
    """Recibe eventos de agentes y coordina decisiones humanas en localhost."""
    def __init__(self):
        self.root = _avi_dir(); self.runtime_path = self.root / "agent_hub.json"
        self.sessions_path = self.root / "agent_sessions.json"
        self.token = secrets.token_urlsafe(32); self.server = None; self.thread = None
        self._lock = threading.RLock(); self._sessions = _read_json(self.sessions_path, {})
        if not isinstance(self._sessions, dict): self._sessions = {}
        self._pending = {}; self._resolved = {}

    def start(self):
        if self.server: return
        hub = self
        class Handler(BaseHTTPRequestHandler):
            def _payload(self):
                if self.headers.get("X-AVI-Token") != hub.token: raise PermissionError
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 64 * 1024: raise ValueError
                data = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(data, dict): raise ValueError
                return data
            def do_POST(self):
                try:
                    payload = self._payload()
                    if self.path == "/event":
                        hub.ingest(payload); self.send_response(204); self.end_headers(); return
                    if self.path == "/approval":
                        result = hub.request_approval(payload, timeout=110)
                        body = json.dumps(result).encode("utf-8")
                        self.send_response(200); self.send_header("Content-Type", "application/json")
                        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body); return
                    self.send_error(404)
                except PermissionError: self.send_error(403)
                except TimeoutError:
                    # Sin decisión humana, Claude Code vuelve a preguntar en su terminal.
                    body = json.dumps({"decision":"ask", "reason":"A.V.I. no recibió una decisión a tiempo."}).encode()
                    self.send_response(200); self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
                except Exception: self.send_error(400)
            def log_message(self, *_args): pass
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.runtime_path.write_text(json.dumps({"host":"127.0.0.1", "port":self.server.server_address[1], "token":self.token}), encoding="utf-8")
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True); self.thread.start()

    def stop(self):
        # No dejar operaciones esperando indefinidamente al cerrar A.V.I.
        with self._lock:
            for item in self._pending.values():
                item["decision"] = "deny"; item["reason"] = "A.V.I. se cerró"; item["event"].set()
        if self.server:
            self.server.shutdown(); self.server.server_close(); self.server = None
        try: self.runtime_path.unlink(missing_ok=True)
        except OSError: pass

    def request_approval(self, payload, timeout=110):
        approval_id = secrets.token_urlsafe(10)
        tool = str(payload.get("tool_name") or payload.get("toolName") or "Herramienta")[:100]
        session = str(payload.get("session_id") or payload.get("sessionId") or "")[:160]
        cwd = str(payload.get("cwd") or "")[:500]
        # Guardar sólo los campos útiles para revisión; limitar el tamaño del input.
        tool_input = payload.get("tool_input") or payload.get("input") or {}
        preview = json.dumps(tool_input, ensure_ascii=False, indent=2)[:12000] if isinstance(tool_input, (dict, list, str, int, float, bool)) else str(type(tool_input).__name__)
        record = {"id":approval_id, "tool":tool, "session_id":session, "cwd":cwd,
                  "preview":preview, "created_at":datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "event":threading.Event(), "decision":None, "reason":""}
        with self._lock: self._pending[approval_id] = record
        if not record["event"].wait(timeout):
            with self._lock: self._pending.pop(approval_id, None)
            raise TimeoutError
        with self._lock:
            decision = record["decision"] or "deny"; reason = record["reason"]
            self._pending.pop(approval_id, None)
            self._resolved[approval_id] = {"decision":decision, "reason":reason}
        return {"decision":decision, "reason":reason}

    def pending_approvals(self):
        with self._lock:
            return [{k:v for k,v in item.items() if k != "event"} for item in self._pending.values()]

    def resolve_approval(self, approval_id, allow):
        with self._lock:
            item = self._pending.get(approval_id)
            if not item: return False
            item["decision"] = "allow" if allow else "deny"
            item["reason"] = "Aprobado desde A.V.I." if allow else "Denegado desde A.V.I."
            item["event"].set(); return True

    def ingest(self, payload):
        event = str(payload.get("hook_event_name") or payload.get("event") or "Unknown")[:48]
        session_id = str(payload.get("session_id") or payload.get("sessionId") or "")[:160] or "sin-id-" + secrets.token_hex(6)
        agent = str(payload.get("coucou_agent") or payload.get("agent") or "claude-code")[:32]
        cwd = str(payload.get("cwd") or payload.get("project_dir") or "")[:500]
        tool = str(payload.get("tool_name") or payload.get("toolName") or "")[:80]
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        state_map = {"SessionStart":"Inactivo", "UserPromptSubmit":"Pensando", "PreToolUse":"Esperando aprobación",
            "PostToolUse":"Trabajando", "PostToolUseFailure":"Error", "Stop":"Finalizado", "StopFailure":"Error",
            "SessionEnd":"Finalizado", "Notification":"Necesita atención", "SubagentStart":"Subagente activo", "SubagentStop":"Trabajando"}
        with self._lock:
            item = self._sessions.get(session_id, {"session_id":session_id,"agent":agent,"cwd":cwd,"started_at":now,"events":0})
            item.update({"agent":agent,"cwd":cwd or item.get("cwd", ""),"state":state_map.get(event,item.get("state","Activo")),
                         "last_event":event,"last_tool":tool,"updated_at":now,"events":int(item.get("events",0))+1})
            if event in ("Stop","StopFailure","SessionEnd"): item["finished_at"] = now
            self._sessions[session_id] = item
            if len(self._sessions) > 150:
                ordered = sorted(self._sessions.items(), key=lambda pair:pair[1].get("updated_at", ""))
                for old_id,_ in ordered[:len(self._sessions)-150]: self._sessions.pop(old_id,None)
            self.sessions_path.write_text(json.dumps(self._sessions,indent=2,ensure_ascii=False),encoding="utf-8")

    def sessions(self):
        with self._lock: return sorted((dict(v) for v in self._sessions.values()),key=lambda x:x.get("updated_at",""),reverse=True)


def install_claude_hooks(hub_script: Path | None = None):
    """Instala hooks tras consentimiento; conserva configuración y crea backup."""
    root=_avi_dir(); hooks_dir=root/"hooks"; hooks_dir.mkdir(parents=True,exist_ok=True)
    source=Path(hub_script or Path(__file__).with_name("agent_hook.py")); target=hooks_dir/"agent_hook.py"
    if source.resolve()!=target.resolve(): shutil.copy2(source,target)
    settings=Path.home()/".claude"/"settings.json"; settings.parent.mkdir(parents=True,exist_ok=True)
    data=_read_json(settings,{})
    if not isinstance(data,dict): raise ValueError("La configuración de Claude Code no es JSON válido.")
    hooks=data.setdefault("hooks",{})
    if not isinstance(hooks,dict): raise ValueError("La sección hooks no es válida; no se modificó.")
    python=shutil.which("python") or shutil.which("py")
    if not python: raise RuntimeError("No se encontró Python para ejecutar el hook.")
    command=f'"{python}" "{target}"'
    events=["SessionStart","UserPromptSubmit","PreToolUse","PostToolUse","PostToolUseFailure","Stop","StopFailure","SessionEnd","Notification","SubagentStart","SubagentStop"]
    changed=False
    for event in events:
        entries=hooks.setdefault(event,[])
        if not isinstance(entries,list): continue
        if any(isinstance(entry,dict) and command in str(entry.get("command","")) for entry in entries): continue
        # PreToolUse puede esperar decisión humana; los demás eventos son instantáneos.
        timeout=120 if event=="PreToolUse" else 3
        entries.append({"matcher":"","hooks":[{"type":"command","command":command,"timeout":timeout}]}); changed=True
    if changed:
        if settings.exists(): shutil.copy2(settings,settings.with_name(f"settings.json.avi-backup-{time.strftime('%Y%m%d-%H%M%S')}"))
        settings.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding="utf-8")
    return settings,changed
