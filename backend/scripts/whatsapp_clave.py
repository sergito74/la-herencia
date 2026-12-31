"""Ventana para guardar (y volver a ver) la clave de 64 dígitos de la copia cifrada de WhatsApp.

La clave queda cifrada en la bóveda del sistema (misma clave maestra de Windows que las contraseñas de los portales),
como la credencial «WhatsApp - clave de copia cifrada». Nunca se escribe en archivos ni en registros.
Uso: doble clic en scripts/whatsapp_clave.cmd (o `python scripts/whatsapp_clave.py` desde backend).
"""
from __future__ import annotations

import re
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.db.connection import fetch_one  # noqa: E402
from src.features.boveda import cifrado, repository  # noqa: E402

NOMBRE = "WhatsApp - clave de copia cifrada"


def _id() -> int | None:
    f = fetch_one("SELECT IdCredencial AS id FROM dbo.Boveda_Credenciales WHERE Nombre = ? AND Activo = 1", (NOMBRE,))
    return f["id"] if f else None


def _normalizar(texto: str) -> str | None:
    d = re.sub(r"\s+", "", texto or "").lower()
    return d if re.fullmatch(r"[0-9a-f]{64}", d) else None


def _agrupar(clave: str) -> str:
    return " ".join(clave[i:i + 4] for i in range(0, 64, 4))


def guardar(texto: str, repetida: str) -> str:
    clave = _normalizar(texto)
    if not clave:
        return "La clave tiene que tener 64 caracteres (números y letras de la a a la f). Revisala."
    if clave != _normalizar(repetida):
        return "Las dos claves no coinciden."
    idc = _id()
    if idc:
        repository.cambiar_clave(idc, clave)
    else:
        repository.crear_credencial(NOMBRE, "empresa", None, None, clave, [])
    return ""


def leer() -> str | None:
    idc = _id()
    blob = repository.leer_clave_cifrada(idc) if idc else None
    return _agrupar(cifrado.descifrar(blob, cifrado.aad_clave(idc)).valor()) if blob else None


def main() -> None:
    v = tk.Tk()
    v.title("WhatsApp - clave de la copia cifrada")
    v.resizable(False, False)
    marco = tk.Frame(v, padx=16, pady=14)
    marco.pack()
    tk.Label(marco, text="Pegá la clave de 64 dígitos que te dio WhatsApp (con o sin espacios).", anchor="w").grid(row=0, column=0, columnspan=2, sticky="w")
    tk.Label(marco, text="Clave").grid(row=1, column=0, sticky="w", pady=(10, 2))
    e1 = tk.Entry(marco, width=84, show="•")
    e1.grid(row=1, column=1, pady=(10, 2))
    tk.Label(marco, text="Repetila").grid(row=2, column=0, sticky="w")
    e2 = tk.Entry(marco, width=84, show="•")
    e2.grid(row=2, column=1)
    estado = tk.StringVar(value="Ya hay una clave guardada." if _id() else "Todavía no hay clave guardada.")
    tk.Label(marco, textvariable=estado, fg="#555").grid(row=3, column=0, columnspan=2, sticky="w", pady=(8, 0))

    def on_guardar():
        error = guardar(e1.get(), e2.get())
        if error:
            messagebox.showwarning("Clave", error, parent=v)
            return
        e1.delete(0, tk.END)
        e2.delete(0, tk.END)
        estado.set("Clave guardada en la bóveda del sistema.")
        messagebox.showinfo("Clave", "Guardada. Igual conservá la copia en papel con los papeles de la empresa.", parent=v)

    def on_ver():
        clave = leer()
        if not clave:
            messagebox.showinfo("Clave", "Todavía no hay clave guardada.", parent=v)
            return
        w = tk.Toplevel(v)
        w.title("Clave guardada")
        t = tk.Text(w, width=80, height=2, font=("Consolas", 12))
        t.insert("1.0", clave)
        t.configure(state="disabled")
        t.pack(padx=14, pady=12)
        tk.Button(w, text="Cerrar", command=w.destroy).pack(pady=(0, 12))

    botones = tk.Frame(marco)
    botones.grid(row=4, column=0, columnspan=2, sticky="e", pady=(12, 0))
    tk.Button(botones, text="Ver la clave guardada", command=on_ver).pack(side="left", padx=4)
    tk.Button(botones, text="Guardar", command=on_guardar, default="active").pack(side="left", padx=4)
    tk.Button(botones, text="Cerrar", command=v.destroy).pack(side="left", padx=4)
    v.mainloop()


if __name__ == "__main__":
    main()
