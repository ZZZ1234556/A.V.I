"""Hook de Claude Code: reporta eventos y solicita aprobación humana en PreToolUse."""
import json, os, sys, urllib.request
from pathlib import Path


def main():
    try:
        raw=sys.stdin.read(64*1024); payload=json.loads(raw or "{}")
        if not isinstance(payload,dict): return 0
        root=Path(os.getenv("APPDATA") or Path.home())/"AVI"
        runtime=json.loads((root/"agent_hub.json").read_text(encoding="utf-8"))
        base=f"http://{runtime['host']}:{int(runtime['port'])}"
        is_tool=payload.get("hook_event_name")=="PreToolUse"
        endpoint="/approval" if is_tool else "/event"
        body=json.dumps(payload,ensure_ascii=False).encode("utf-8")
        request=urllib.request.Request(base+endpoint,data=body,method="POST",headers={"Content-Type":"application/json","X-AVI-Token":runtime["token"]})
        with urllib.request.urlopen(request,timeout=115 if is_tool else 1.5) as response:
            if is_tool:
                result=json.loads(response.read().decode("utf-8"))
                decision=result.get("decision","ask")
                # Si no hubo decisión (timeout), no responder: Claude Code pregunta en terminal.
                if decision in ("allow", "deny"):
                    output={"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":decision,
                        "permissionDecisionReason":str(result.get("reason") or "Decisión de A.V.I.")[:500]}}
                    print(json.dumps(output,ensure_ascii=False))
    except Exception:
        # Si A.V.I. no responde, no emitir permiso: el agente conserva su prompt normal.
        pass
    return 0

if __name__=="__main__": raise SystemExit(main())
