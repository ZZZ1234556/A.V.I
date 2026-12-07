from datetime import datetime
from html import escape
from pathlib import Path
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (QDialog,QHBoxLayout,QLabel,QListWidget,QListWidgetItem,
    QMessageBox,QPushButton,QTextBrowser,QVBoxLayout)
from agent_hub import install_claude_hooks


class AgentDashboard(QDialog):
    def __init__(self, hub, parent=None):
        super().__init__(parent); self.hub=hub
        self.setWindowTitle("Centro de agentes · A.V.I."); self.setMinimumSize(850,560)
        self.setStyleSheet("""
          QDialog{background:#090E17;color:#E8F3FF} QLabel{color:#E8F3FF}
          QListWidget,QTextBrowser{background:#101A29;color:#E8F3FF;border:1px solid #263D57;border-radius:9px;padding:6px}
          QPushButton{background:#12658A;color:white;border:0;border-radius:7px;padding:8px 12px}
          QPushButton:hover{background:#168AB8} QPushButton:disabled{background:#354454;color:#9AA9B8}
        """)
        root=QVBoxLayout(self); header=QHBoxLayout(); title=QLabel("Agentes y sesiones")
        title.setStyleSheet("font-size:20px;font-weight:600"); header.addWidget(title); header.addStretch()
        self.status=QLabel("Monitor local activo · sin telemetría"); self.status.setStyleSheet("color:#71D5A2"); header.addWidget(self.status); root.addLayout(header)
        body=QHBoxLayout(); self.sessions=QListWidget(); self.sessions.setMinimumWidth(270)
        self.details=QTextBrowser(); self.details.setOpenExternalLinks(False); body.addWidget(self.sessions,1); body.addWidget(self.details,2); root.addLayout(body,1)
        approval_title=QLabel("Acciones que esperan tu permiso")
        approval_title.setStyleSheet("font-size:15px;font-weight:600;color:#FFD27A"); root.addWidget(approval_title)
        approval_row=QHBoxLayout(); self.pending=QListWidget(); self.pending.setMaximumHeight(145); approval_row.addWidget(self.pending,1)
        self.approval_details=QTextBrowser(); self.approval_details.setMinimumHeight(145); approval_row.addWidget(self.approval_details,2)
        actions=QVBoxLayout(); self.allow_button=QPushButton("Permitir acción"); self.deny_button=QPushButton("Denegar acción")
        self.allow_button.clicked.connect(lambda:self.resolve_selected(True)); self.deny_button.clicked.connect(lambda:self.resolve_selected(False))
        actions.addWidget(self.allow_button); actions.addWidget(self.deny_button); actions.addStretch(); approval_row.addLayout(actions); root.addLayout(approval_row)
        footer=QHBoxLayout(); self.install_button=QPushButton("Conectar Claude Code"); self.install_button.clicked.connect(self.install_claude); footer.addWidget(self.install_button)
        note=QLabel("PreToolUse se pausa hasta que permitas o deniegues. Si vence el tiempo, se deniega."); note.setStyleSheet("color:#91A8BE;font-size:11px"); footer.addWidget(note,1)
        close=QPushButton("Cerrar"); close.clicked.connect(self.accept); footer.addWidget(close); root.addLayout(footer)
        self.sessions.currentItemChanged.connect(self.show_details); self.pending.currentItemChanged.connect(self.update_action_buttons)
        self.timer=QTimer(self); self.timer.timeout.connect(self.refresh); self.timer.start(700); self.refresh()

    def refresh(self):
        current=self.sessions.currentItem(); current_id=current.data(Qt.ItemDataRole.UserRole) if current else None
        records=self.hub.sessions(); self.sessions.blockSignals(True); self.sessions.clear(); selected=None
        for record in records:
            project=Path(record.get("cwd") or "").name or "Proyecto desconocido"
            item=QListWidgetItem(f"{record.get('agent','claude-code')} · {project}\n{record.get('state','Activo')}")
            item.setData(Qt.ItemDataRole.UserRole,record.get("session_id")); self.sessions.addItem(item)
            if record.get("session_id")==current_id: selected=item
        if selected is None and self.sessions.count(): selected=self.sessions.item(0)
        if selected: self.sessions.setCurrentItem(selected)
        self.sessions.blockSignals(False)
        if selected: self.show_details(selected,None)
        else: self.details.setHtml("<h3>Esperando actividad</h3><p>Conecta Claude Code para ver sus sesiones. Los eventos se reciben únicamente desde este PC.</p>")
        current_pending=self.pending.currentItem(); pending_id=current_pending.data(Qt.ItemDataRole.UserRole) if current_pending else None
        self.pending.blockSignals(True); self.pending.clear(); chosen=None
        for item_data in self.hub.pending_approvals():
            project=Path(item_data.get("cwd") or "").name or "proyecto"
            item=QListWidgetItem(f"{item_data['tool']} · {project}\nSesión: {item_data.get('session_id') or 'sin ID'}")
            item.setData(Qt.ItemDataRole.UserRole,item_data["id"]); self.pending.addItem(item)
            if item_data["id"]==pending_id: chosen=item
        if chosen is None and self.pending.count(): chosen=self.pending.item(0)
        if chosen: self.pending.setCurrentItem(chosen)
        self.pending.blockSignals(False); self.update_action_buttons()
        count=self.pending.count(); self.status.setText(f"{count} acción(es) esperando permiso" if count else "Monitor local activo · sin telemetría")
        self.status.setStyleSheet("color:#FFD27A" if count else "color:#71D5A2")

    def update_action_buttons(self,*_):
        item=self.pending.currentItem()
        enabled=item is not None
        self.allow_button.setEnabled(enabled); self.deny_button.setEnabled(enabled)
        if not item:
            self.approval_details.setHtml("<p>Selecciona una solicitud para revisar sus detalles.</p>")
            return
        approval_id=item.data(Qt.ItemDataRole.UserRole)
        record=next((x for x in self.hub.pending_approvals() if x.get("id")==approval_id),None)
        if not record: return
        fields=[("Agente",record.get("agent","Claude Code")),("Herramienta",record.get("tool","—")),
                ("Proyecto",record.get("cwd","—")),("Sesión",record.get("session_id") or "sin ID"),
                ("Hora",record.get("created_at","—"))]
        html="<h3>Revisión antes de decidir</h3>"+"".join(
            f"<p><b>{escape(k)}:</b> {escape(str(v))}</p>" for k,v in fields)
        html+="<p><b>Argumentos solicitados:</b></p><pre>"+escape(str(record.get("preview") or "Sin argumentos"))+"</pre>"
        html+="<p style='color:#d7ad65'>Revisa rutas, comandos y cambios antes de permitir. Puede incluir información sensible.</p>"
        self.approval_details.setHtml(html)

    def resolve_selected(self,allow):
        item=self.pending.currentItem()
        if not item: return
        approval_id=item.data(Qt.ItemDataRole.UserRole)
        record=next((x for x in self.hub.pending_approvals() if x.get("id")==approval_id),None)
        if not record: self.refresh(); return
        action="PERMITIR" if allow else "DENEGAR"
        preview=str(record.get("preview") or "Sin argumentos")[:3000]
        answer=QMessageBox.question(self,"Confirmar decisión",
            f"¿Quieres {action.lower()} esta acción?\n\nHerramienta: {record.get('tool','—')}\n"
            f"Proyecto: {record.get('cwd','—')}\n\nArgumentos:\n{preview}",
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer!=QMessageBox.StandardButton.Yes: return
        if self.hub.resolve_approval(approval_id,allow): self.refresh()

    def show_details(self,item,_previous):
        if not item:return
        sid=item.data(Qt.ItemDataRole.UserRole); record=next((x for x in self.hub.sessions() if x.get("session_id")==sid),None)
        if not record:return
        fields=[("Agente",record.get("agent","—")),("Estado",record.get("state","—")),("Proyecto",record.get("cwd","—")),
          ("Último evento",record.get("last_event","—")),("Herramienta",record.get("last_tool","—")),
          ("Eventos recibidos",str(record.get("events",0))),("Inicio",record.get("started_at","—")),("Última actividad",record.get("updated_at","—"))]
        html="<h2>Sesión de agente</h2>"+"".join(f"<p><b>{escape(k)}:</b> {escape(str(v))}</p>" for k,v in fields)
        html+="<hr><p>Las acciones de herramientas se detienen en PreToolUse hasta recibir tu decisión.</p>"; self.details.setHtml(html)

    def install_claude(self):
        answer=QMessageBox.question(self,"Conectar Claude Code",
          "A.V.I. añadirá hooks a ~/.claude/settings.json para observar sesiones y pausar cada uso de herramienta hasta que lo permitas o deniegues.\n\n"
          "Se conservarán los hooks existentes y se creará una copia de seguridad antes de modificar el archivo. Si A.V.I. no responde o vence el tiempo, la acción se deniega.\n\n¿Continuar?",
          QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
        if answer!=QMessageBox.StandardButton.Yes:return
        try:
            path,changed=install_claude_hooks(); message="Hooks instalados correctamente." if changed else "Los hooks ya estaban instalados."
            QMessageBox.information(self,"Claude Code",f"{message}\n\nArchivo: {path}"); self.refresh()
        except Exception as error: QMessageBox.critical(self,"No se pudo conectar",str(error))
