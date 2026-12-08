"""Ventana de solo lectura para cotejar fila, página y PDF original."""

import customtkinter as ctk

from .cotejo_partida import contexto_pagina, etiqueta_metodo
from .detalle_partida import dato_detalle, texto_detalle_partida
from .tipos_monto import etiqueta_tipo_monto, importes_visibles
from .tema import PANEL, SECUNDARIO, SUPERFICIE, TEXTO


class DialogoCotejo(ctk.CTkToplevel):
    def __init__(self, app, fila, referencia, consultar_paginas, *, estimacion=False):
        super().__init__(app)
        self.app = app
        self.referencia = referencia
        self.title("Cotejar fuente de la partida")
        self.geometry("1000x640")
        self.minsize(900, 560)
        self.configure(fg_color=PANEL)
        self.transient(app)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        contexto = contexto_pagina(fila, consultar_paginas)
        documento = getattr(referencia, "documento", None) or fila.get("documento_nombre")
        pagina = getattr(referencia, "pagina", None)
        if pagina is None:
            pagina = fila.get("pagina")
        precio, importe = importes_visibles(fila)
        ctk.CTkLabel(
            self, text="Cotejar fila y contexto de la página",
            font=ctk.CTkFont(size=20, weight="bold"), anchor="w", text_color=TEXTO,
        ).grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 4))
        ctk.CTkLabel(
            self,
            text=(f"Documento: {dato_detalle(documento)}\n"
                  f"Página de referencia: {dato_detalle(pagina)} · Lectura registrada: {etiqueta_metodo(contexto['metodo'])}\n"
                  f"Tipo: {etiqueta_tipo_monto(fila)} · Unidad: {dato_detalle(fila.get('unidad'))} · "
                  f"Moneda: {dato_detalle(fila.get('moneda'))} · Precio unitario: {dato_detalle(precio)} · "
                  f"Importe registrado: {dato_detalle(importe)}"),
            text_color=TEXTO, anchor="w", justify="left", wraplength=850,
        ).grid(row=1, column=0, sticky="ew", padx=20, pady=4)
        avisos = ["Busca los encabezados en el contexto de la página y comprueba la posición de la fila "
                  "en el PDF. El texto extraído puede alterar el orden de las columnas."]
        if contexto["aviso"]:
            avisos.append(contexto["aviso"])
        aviso_pdf = getattr(referencia, "aviso", "")
        if aviso_pdf:
            avisos.append(aviso_pdf)
        ctk.CTkLabel(
            self, text="\n".join(avisos), text_color=SECUNDARIO, anchor="w",
            justify="left", wraplength=850,
        ).grid(row=2, column=0, sticky="ew", padx=20, pady=4)

        comparacion = ctk.CTkFrame(self, fg_color="transparent")
        comparacion.grid(row=3, column=0, sticky="nsew", padx=16, pady=4)
        comparacion.grid_columnconfigure((0, 1), weight=1, uniform="cotejo")
        comparacion.grid_rowconfigure(0, weight=1)
        izquierda, derecha = ctk.CTkTabview(comparacion), ctk.CTkTabview(comparacion)
        izquierda.grid(row=0, column=0, sticky="nsew", padx=4)
        derecha.grid(row=0, column=1, sticky="nsew", padx=4)
        self.agregar_texto(izquierda, "Fila extraída", fila.get("texto_evidencia"),
                           "Sin evidencia de fila registrada.")
        self.agregar_texto(izquierda, "Detalle", texto_detalle_partida(fila, referencia, estimacion=estimacion), "")
        self.agregar_texto(derecha, "Página guardada", contexto["texto"], "Sin texto de página guardado.")
        self.agregar_texto(derecha, "Digital", contexto["texto_pdf"], "Sin texto digital separado registrado.")
        self.agregar_texto(derecha, "OCR", contexto["texto_ocr"], "Sin texto OCR separado registrado.")
        izquierda.set("Fila extraída")
        derecha.set("Página guardada")

        pie = ctk.CTkFrame(self, fg_color="transparent")
        pie.grid(row=4, column=0, sticky="ew", padx=20, pady=(4, 16))
        ctk.CTkLabel(
            pie, text="Abre el PDF y navega a la página indicada. Este cotejo no cambia el estado de revisión.",
            text_color=SECUNDARIO, wraplength=570, anchor="w", justify="left",
        ).pack(side="left", fill="x", expand=True)
        boton = app.button(pie, "Abrir PDF original", self.abrir_pdf, registrar=False)
        boton.pack(side="left", padx=6)
        boton.configure(state="normal" if referencia and referencia.disponible else "disabled")
        app.button(pie, "Cerrar", self.destroy, registrar=False).pack(side="left", padx=4)
        self.bind("<Escape>", lambda _evento: self.destroy())
        self.wait_visibility()
        self.grab_set()

    def agregar_texto(self, pestanas, nombre, texto, ausente):
        marco = pestanas.add(nombre)
        marco.grid_columnconfigure(0, weight=1)
        marco.grid_rowconfigure(0, weight=1)
        cuadro = ctk.CTkTextbox(
            marco, wrap="none", fg_color=SUPERFICIE, text_color=TEXTO,
            font=ctk.CTkFont(family="Consolas", size=12),
        )
        cuadro.grid(row=0, column=0, sticky="nsew")
        cuadro.insert("1.0", dato_detalle(texto, ausente))
        cuadro.configure(state="disabled")

    def abrir_pdf(self):
        if self.app.busy:
            return
        if self.referencia and self.referencia.disponible:
            self.app.open_path(self.referencia.ruta_local)
        else:
            self.app.notice("El PDF no está disponible. Puedes consultar la evidencia y el texto guardados.")
