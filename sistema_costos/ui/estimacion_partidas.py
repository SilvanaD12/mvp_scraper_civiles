"""Vista de estimación preliminar por partidas seleccionadas."""

import webbrowser
from tkinter import ttk

import customtkinter as ctk

from costeo_mvp.partidas import (
    precio_partida,
    subtotales_por_moneda,
)
from sistema_costos.database.candidatos_repository import CandidatosRepository
from sistema_costos.database.partidas_seleccionadas_repository import (
    PartidasSeleccionadasRepository,
)
from sistema_costos.services.revision_candidatos import RevisionCandidatosService

from .dialogo_metrado import DialogoMetrado
from .dialogo_cotejo import DialogoCotejo
from .detalle_partida import texto_detalle_partida
from .tema import PANEL, TEXTO


class EstimacionPartidas(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=12)
        from .references_app import table

        self.app = app
        self.partidas = {}

        ruta = app.settings.database_path
        self.revision = RevisionCandidatosService(
            CandidatosRepository(ruta),
            PartidasSeleccionadasRepository(ruta),
        )

        cabecera = ttk.Frame(self)
        cabecera.pack(fill="x", pady=(0, 4))
        self.boton_volver = ttk.Button(
            cabecera, text="Volver a partidas", command=self.volver_partidas,
        )
        self.boton_volver.pack(side="right")
        ttk.Label(
            cabecera,
            text="Paso 3 · Partidas de la estimación",
            style="Section.TLabel",
        ).pack(anchor="w", pady=(0, 4))

        ttk.Label(
            self,
            style="Muted.TLabel",
            text=(
                "En Procesar PDFs → Datos guardados, elige una partida "
                "y pulsa Enviar al estimador."
            ),
            wraplength=750,
        ).pack(anchor="w", pady=(0, 8))

        frame, self.tabla = table(
            self,
            [
                ("descripcion", "Partida", 235),
                ("unidad", "Unidad", 65),
                ("metrado", "Metrado", 80),
                ("precio", "Precio unitario", 105),
                ("parcial", "Parcial", 105),
                ("moneda", "Moneda", 70),
                ("documento", "Documento", 200),
                ("pagina", "Página", 65),
                ("fuente", "Fuente", 110),
            ],
        )
        frame.pack(fill="both", expand=True)

        acciones = ttk.Frame(self)
        acciones.pack(fill="x", pady=6)
        self.boton_editar = ttk.Button(
            acciones,
            text="Editar metrado",
            command=self.editar_metrado,
            state="disabled",
        )
        self.boton_editar.pack(side="left", padx=(0, 8))
        self.boton_quitar = ttk.Button(
            acciones,
            text="Quitar partida",
            command=self.quitar,
            state="disabled",
        )
        self.boton_quitar.pack(side="left")
        self.boton_exportar = ttk.Button(
            acciones,
            text="Exportar CSV",
            command=self.exportar_csv,
            state="disabled",
        )
        self.boton_exportar.pack(side="left", padx=(8, 0))
        self.tabla.bind("<<TreeviewSelect>>", self.actualizar_acciones)

        self.total = ttk.Label(
            self,
            text="Sin partidas en el cálculo.",
            style="Total.TLabel",
        )
        self.total.pack(anchor="w")

        ttk.Label(
            self,
            text=(
                "Costo directo preliminar de las partidas incluidas. "
                "Requiere revisión de Ingeniería."
            ),
            wraplength=750,
        ).pack(anchor="w", pady=(4, 0))

        detalle = ttk.Frame(self, padding=10)
        detalle.pack(fill="x", pady=(10, 0))
        detalle.columnconfigure(0, weight=1)

        ttk.Label(
            detalle,
            text="Detalle y evidencia de la partida",
            style="Section.TLabel",
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))

        self.boton_cotejar = ttk.Button(
            detalle, text="Cotejar fuente", command=self.cotejar_resultado, state="disabled",
        )
        self.boton_cotejar.grid(row=0, column=1, sticky="e", padx=6, pady=(0, 6))
        self.boton_abrir_pdf = ttk.Button(
            detalle,
            text="Abrir PDF",
            command=self.abrir_pdf_resultado,
            state="disabled",
        )
        self.boton_abrir_pdf.grid(
            row=0, column=2, sticky="e", pady=(0, 6),
        )

        self.detalle_texto = ctk.CTkTextbox(
            detalle,
            height=180,
            wrap="word",
            fg_color=PANEL,
            text_color=TEXTO,
        )
        self.detalle_texto.grid(
            row=1, column=0, columnspan=3, sticky="ew",
        )
        self.actualizar_detalle()

    def volver_partidas(self):
        if self.app.busy:
            return
        seleccion = self.tabla.selection()
        fila = self.partidas.get(seleccion[0]) if seleccion else None
        if fila is not None:
            fila = {**fila, "id": seleccion[0]}
        self.app.processing.volver_a_partida(fila)

    def agregar(self, fila, *, editar=False):
        try:
            precio = precio_partida(fila)
        except ValueError as error:
            self.app.notice(str(error))
            return False

        anterior = self.partidas.get(fila["id"])
        metrado_inicial = str(anterior["metrado"]) if anterior else ""

        dialogo = DialogoMetrado(
            self.app,
            fila,
            precio,
            metrado_inicial=metrado_inicial,
            editar=editar,
        )
        self.app.wait_window(dialogo)

        if dialogo.partida is None:
            return False

        self.partidas[fila["id"]] = dialogo.partida
        self.actualizar()
        self.tabla.selection_set(fila["id"])
        self.tabla.see(fila["id"])
        self.actualizar_acciones()
        return True

    def actualizar_acciones(self, _event=None):
        seleccion = self.tabla.selection()
        editable = bool(seleccion and seleccion[0] in self.partidas and not self.app.busy)
        self.boton_editar.configure(state="normal" if editable else "disabled")
        self.boton_exportar.configure(
            state="normal" if self.partidas and not self.app.busy else "disabled",
        )
        self.boton_quitar.configure(
            state="normal" if self.tabla.selection() else "disabled",
        )
        self.actualizar_detalle()

    def editar_metrado(self):
        if self.app.busy:
            return False
        seleccion = self.tabla.selection()
        fila = self.partidas.get(seleccion[0]) if seleccion else None
        if fila is None:
            self.app.notice("Selecciona una partida para editar su metrado.")
            return False
        return self.agregar({**fila, "id": seleccion[0]}, editar=True)

    def quitar(self):
        seleccion = self.tabla.selection()
        if seleccion:
            self.partidas.pop(seleccion[0], None)
            self.actualizar()

    def exportar_csv(self):
        """Punto de conexión para exportar self.partidas.values() desde el backend."""
        if self.app.busy:
            return False
        if not self.partidas:
            self.app.notice("Agrega al menos una partida antes de exportar.")
            return False
        self.app.notice("La exportación CSV aún no está disponible.")
        return False

    def actualizar(self):
        self.tabla.delete(*self.tabla.get_children())

        for identificador, fila in self.partidas.items():
            self.tabla.insert(
                "",
                "end",
                iid=identificador,
                values=(
                    fila["descripcion"],
                    fila["unidad"],
                    fila["metrado"],
                    fila["precio"],
                    fila["parcial"],
                    fila["moneda"],
                    fila["documento_nombre"],
                    fila["pagina"],
                    fila["fuente"],
                ),
            )

        self.actualizar_acciones()
        subtotales = subtotales_por_moneda(self.partidas.values())
        texto = "  ·  ".join(
            f"{moneda} {importe:,.2f}"
            for moneda, importe in sorted(subtotales.items())
        )
        self.total.configure(
            text=(
                f"Subtotal por moneda: {texto}"
                if texto
                else "Sin partidas en el cálculo."
            ),
        )

    def actualizar_detalle(self):
        seleccion = self.tabla.selection()
        fila = self.partidas.get(seleccion[0]) if seleccion else None
        texto = (
            "Selecciona una partida de la estimación "
            "para consultar su fuente."
        )
        boton_cotejar = getattr(self, "boton_cotejar", None)
        if boton_cotejar is not None:
            boton_cotejar.configure(state="normal" if fila and not self.app.busy else "disabled")
        referencia = self.revision.describir_fuente(fila) if fila else None

        if fila and referencia:
            texto = texto_detalle_partida(fila, referencia, estimacion=True)

        self.detalle_texto.configure(state="normal")
        self.detalle_texto.delete("1.0", "end")
        self.detalle_texto.insert("1.0", texto)
        self.detalle_texto.yview_moveto(0)
        self.detalle_texto.configure(state="disabled")
        self.boton_abrir_pdf.configure(
            state="normal" if referencia and referencia.disponible else "disabled",
        )

    def cotejar_resultado(self):
        if self.app.busy:
            return
        seleccion = self.tabla.selection()
        fila = self.partidas.get(seleccion[0]) if seleccion else None
        if fila is None:
            self.app.notice("Selecciona una partida de la estimación para cotejar su fuente.")
            return
        referencia = self.revision.describir_fuente(fila)
        dialogo = DialogoCotejo(
            self.app, dict(fila), referencia, self.app.processing.service.paginas, estimacion=True,
        )
        self.app.wait_window(dialogo)

    def abrir_pdf_resultado(self):
        seleccion = self.tabla.selection()
        fila = self.partidas.get(seleccion[0]) if seleccion else None

        if not fila:
            self.app.notice("Selecciona una partida de la estimación.")
            return

        try:
            ruta = self.revision.obtener_ruta_pdf(fila["id"])
            abierto = webbrowser.open(ruta.as_uri())
            if not abierto:
                self.app.notice(
                    "No se pudo abrir el PDF. "
                    "Comprueba tu navegador predeterminado."
                )
        except (ValueError, FileNotFoundError, OSError) as error:
            self.app.notice(str(error))
