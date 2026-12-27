"""Documentos, resultados y filtros en una sola pantalla."""

from pathlib import Path
from queue import Empty, Queue
from tkinter import filedialog, Frame

import customtkinter as ctk
import webbrowser

from ..database.candidatos_repository import CandidatosRepository
from ..database.partidas_seleccionadas_repository import (
    PartidasSeleccionadasRepository,
)
from ..services.procesamiento_documentos import ProcesamientoDocumentos
from ..services.revision_candidatos import RevisionCandidatosService
from ..services.consulta_resultados import ConsultaResultados


from costeo_mvp.partidas import precio_partida

from .tema import BORDE, DISPONIBLE, PANEL, SECUNDARIO, SUPERFICIE, TEXTO, EntradaTematica, MenuTematico, SELECCION
from .distribucion import FilaAdaptable, SeccionAuxiliar, TextoAviso, accesible_por_teclado
from .detalle_partida import texto_detalle_partida
from .dialogo_cotejo import DialogoCotejo
from .dialogo_comparacion import DialogoComparacion
from .comparacion_referencias import agregar_referencia
from .tipos_monto import etiqueta_tipo_monto, importes_visibles, aviso_tipo_monto
from .progreso_pdf import EstadoProgresoPDF
from .revision_partida import etiqueta_revision, texto_revision_partida


def dato_biblioteca(valor):
    """Presenta los datos recibidos sin completar información ausente."""
    texto = "" if valor is None else str(valor).strip()
    return texto or "Sin registrar"


def valores_documento(fila):
    contexto = fila.get("contexto") or {}
    etiquetas = {
        "requiere_ocr": "Requiere OCR / sin texto",
        "candidatos_encontrados": "Hallazgos encontrados",
        "sin_partidas_reconocidas": "Sin partidas reconocidas",
    }
    estado = fila.get("estado")
    return (
        dato_biblioteca(fila.get("nombre")),
        dato_biblioteca(contexto.get("obra") or fila.get("obra_clave")),
        dato_biblioteca(contexto.get("lugar")),
        dato_biblioteca(fila.get("procesado_en")),
        etiquetas.get(estado, dato_biblioteca(estado)),
        dato_biblioteca(fila.get("candidatos")),
        dato_biblioteca(fila.get("fuente")),
    )


def texto_resultado_procesamiento(resultado):
    if resultado.get("desde_cache"):
        origen = "Recuperado del guardado, sin repetir la extracción"
    elif resultado.get("ocr_incompleto"):
        origen = "Lectura incompleta del PDF"
    else:
        origen = "Nueva lectura del PDF"
    return f"{origen}: {resultado['nombre']} · {resultado['candidatos']} hallazgos."


class ProcesamientoPanel(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(
            parent, fg_color="transparent", corner_radius=0,
        )
        from .references_app import table

        self.app = app
        self.referencias_comparacion = {}
        self.service = ProcesamientoDocumentos(app.settings)

        ruta = app.settings.database_path
        self.revision = RevisionCandidatosService(
            CandidatosRepository(ruta),
            PartidasSeleccionadasRepository(ruta),
        )
        self.consulta = ConsultaResultados(self.revision)

        self.filas = []
        self.actual = None
        self.ruta_pendiente = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1, minsize=70)
        self.acciones_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.comparacion_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.estado_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.estado_frame.grid(row=7, column=0, sticky="ew")
        self.estado_frame.grid_columnconfigure(0, weight=1)
        self.estado_frame.grid_rowconfigure(0, weight=1)
        self.estado_frame.configure(height=56)
        self.estado_frame.grid_propagate(False)
        self.centro = ctk.CTkFrame(self, fg_color="transparent")
        self.centro.grid(row=4, column=0, sticky="nsew", pady=0)
        self.centro.grid_columnconfigure(0, weight=1)
        self.centro.grid_rowconfigure(0, weight=1)
        self.auxiliar = ctk.CTkScrollableFrame(self.centro, width=300, corner_radius=8)
        app.button(self.auxiliar, "Cerrar panel auxiliar", self.cerrar_auxiliar, registrar=False).grid(
            row=0, column=0, sticky="ew", padx=6, pady=4)
        self.auxiliar.grid_columnconfigure(0, weight=1)

        barra = FilaAdaptable(self)
        barra.grid(row=0, column=0, sticky="ew", pady=0)

        barra.agregar(app.button(barra, "Cargar PDF", self.cargar))
        self.boton_procesar = app.button(barra, "Procesar", self.procesar, variante="principal")
        barra.agregar(self.boton_procesar)
        barra.agregar(app.button(barra, "Actualizar", self.actualizar))

        self.boton_documentos = app.button(
            barra, "Ver biblioteca", self.alternar_documentos
        )
        barra.agregar(self.boton_documentos)

        self.automatico = ctk.CTkCheckBox(
            self.acciones_frame, text="Procesar al descargar"
        )
        self.automatico.select()
        self.automatico.pack(side="right", padx=4)

        app.inputs.append(self.automatico)

        barra.agregar(app.button(barra, "Volver al origen", self.volver_origen))
        barra.agregar(app.button(barra, "Ver estimación", self.ver_estimacion))

        self.contexto_frame = resumen_frame = ctk.CTkFrame(self.estado_frame, fg_color="transparent")
        resumen_frame.grid(row=0, column=0, sticky="nsew")
        self.resumen = TextoAviso(
            resumen_frame,
            text="Cargue un PDF y pulse Procesar, o consulte sus resultados guardados.",
            anchor="w", justify="left", wraplength=900, height=56,
        )
        self.resumen.pack(fill="both", expand=True)
        self.progreso_texto = TextoAviso(
            resumen_frame, text="", height=56, anchor="w", justify="left",
            text_color=SECUNDARIO,
        )
        self.progreso_texto.pack_forget()
        self.progreso_barra = ctk.CTkProgressBar(resumen_frame, mode="determinate")
        self.progreso_barra.set(0)
        self.progreso_barra.pack_forget()
        self._operacion_progreso = None

        self.documentos_frame = SeccionAuxiliar(self.auxiliar, self._sincronizar_auxiliar)
        self.documentos_frame.grid(row=2, column=0, sticky="ew", pady=4)
        self.documentos_frame.grid_columnconfigure(0, weight=1)

        cabecera_biblioteca = ctk.CTkFrame(self.documentos_frame, fg_color="transparent")
        cabecera_biblioteca.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 0))
        ctk.CTkLabel(
            cabecera_biblioteca,
            text="Biblioteca de documentos procesados", wraplength=260,
            font=ctk.CTkFont(weight="bold"),
        ).pack(fill="x")
        self.boton_pdf_documento = app.button(
            cabecera_biblioteca, "Abrir PDF del documento",
            self.abrir_pdf_documento, registrar=False,
        )
        self.boton_pdf_documento.pack(anchor="w", padx=4)
        self.boton_pdf_documento.configure(state="disabled")

        self.referencia = EntradaTematica(
            self.documentos_frame,
            placeholder_text="Obra / referencia opcional para la próxima carga",
        )
        self.referencia.grid(row=1, column=0, sticky="ew", padx=6, pady=6)
        app.inputs.append(self.referencia)

        frame, self.tabla = table(
            self.documentos_frame,
            [
                ("nombre", "Documento", 290),
                ("obra", "Obra / referencia", 220),
                ("lugar", "Ubicación registrada", 160),
                ("fecha", "Fecha de procesamiento", 200),
                ("estado", "Estado", 230),
                ("candidatos", "Hallazgos", 90),
                ("fuente", "Fuente", 130),
            ],
            height=3,
        )
        frame.grid(row=2, column=0, sticky="ew", padx=6, pady=4)
        self.tabla.bind("<<TreeviewSelect>>", self.seleccionar)
        acciones_documento = FilaAdaptable(self.documentos_frame)
        acciones_documento.grid(row=3, column=0, sticky="ew", padx=6, pady=4)
        self.boton_ver_resultados = app.button(
            acciones_documento, "Ver resultados guardados", self.ver_resultados,
            registrar=False,
        )
        acciones_documento.agregar(self.boton_ver_resultados)
        self.boton_reprocesar = app.button(
            acciones_documento, "Reprocesar PDF", self.reprocesar,
            registrar=False,
        )
        acciones_documento.agregar(self.boton_reprocesar)
        ctk.CTkLabel(
            self.documentos_frame,
            text=("Ver resultados consulta lo guardado. Reprocesar vuelve a leer "
                  "el PDF y puede tardar si requiere OCR."),
            anchor="w", justify="left", wraplength=260, text_color=SECUNDARIO,
        ).grid(row=4, column=0, sticky="ew", padx=6, pady=2)
        self.biblioteca_estado = ctk.CTkLabel(
            self.documentos_frame, text="", anchor="w", justify="left",
            wraplength=260, text_color=SECUNDARIO,
        )
        self.biblioteca_estado.grid(row=5, column=0, sticky="ew", padx=6, pady=(0, 6))
        self.documentos_frame.grid_remove()

        bloque_filtros = ctk.CTkFrame(
            self, fg_color="transparent"
        )
        bloque_filtros.grid(
            row=3, column=0, sticky="ew", pady=0
        )

        filtros = ctk.CTkFrame(bloque_filtros, fg_color="transparent")
        filtros.pack(fill="x")
        filtros.grid_columnconfigure(2, weight=1, minsize=96)
        self.vista = MenuTematico(filtros, values=["Hallazgos sin incorporar", "Datos guardados"],
                                  width=185, command=lambda _: self.actualizar_resultados())
        self.vista.grid(row=0, column=0, padx=2)
        self.ambito = MenuTematico(filtros, values=["Documento seleccionado", "Todos los documentos"],
                                   width=195, command=lambda _: self.actualizar_resultados())
        self.ambito.set("Todos los documentos")
        self.ambito.grid(row=0, column=1, padx=2)
        self.busqueda = EntradaTematica(filtros, width=96, placeholder_text="Descripci\u00f3n de la partida")
        self.busqueda.grid(row=0, column=2, sticky="ew", padx=2)
        self.boton_buscar = app.button(filtros, "Buscar", self.actualizar_resultados)
        self.boton_buscar.configure(width=72)
        self.boton_buscar.grid(row=0, column=3, padx=2)
        self.boton_limpiar = app.button(filtros, "Limpiar", self.limpiar_busqueda)
        self.boton_limpiar.configure(width=72)
        self.boton_limpiar.grid(row=0, column=4, padx=2)
        self.boton_avanzados = app.button(filtros, "Avanzados (0)", self.alternar_avanzados, registrar=False)
        accesible_por_teclado(self.boton_avanzados)
        self.boton_avanzados.configure(width=148)
        self.boton_avanzados.grid(row=0, column=5, padx=2)
        self.filtros_avanzados = SeccionAuxiliar(self.auxiliar, self._sincronizar_auxiliar)
        self.filtros_avanzados.grid(row=1, column=0, sticky="ew", pady=4)
        self.filtros_avanzados.grid_columnconfigure(0, weight=1)
        self._variables_avanzadas = []
        for numero, (atributo, etiqueta, ejemplo) in enumerate((
            ("filtro_obra", "Obra", "Todas las obras"),
            ("filtro_anio", "A\u00f1o", "AAAA"),
            ("filtro_lugar", "Lugar", "Todos los lugares"),
            ("filtro_diametro", "Di\u00e1metro", 'Ej.: 2" o 50 mm'),
            ("filtro_material", "Material", "Ej.: PVC"),
            ("filtro_unidad", "Unidad", "Ej.: M"),
        )):
            ctk.CTkLabel(self.filtros_avanzados, text=etiqueta, height=20, anchor="w").grid(
                row=numero * 2, column=0, sticky="ew", padx=6)
            variable = ctk.StringVar()
            entrada = EntradaTematica(self.filtros_avanzados, width=200, placeholder_text=ejemplo,
                                       textvariable=variable)
            entrada.grid(row=numero * 2 + 1, column=0, sticky="ew", padx=6, pady=(0, 5))
            setattr(self, atributo, entrada)
            self._variables_avanzadas.append(variable)
        ctk.CTkLabel(self.filtros_avanzados, text="Solo texto; sin equivalencias.",
                     text_color=SECUNDARIO, wraplength=260).grid(row=12, column=0, sticky="ew", padx=6)
        for variable in self._variables_avanzadas:
            variable.trace_add("write", self._resumir_avanzados)
        self.filtros_avanzados.grid_remove()

        for entrada in (
            self.busqueda,
            self.filtro_obra,
            self.filtro_anio,
            self.filtro_lugar,
            self.filtro_diametro,
            self.filtro_material,
            self.filtro_unidad,
        ):
            entrada.bind(
                "<Return>",
                lambda _: self.actualizar_resultados(),
            )

        app.inputs.extend([
            self.vista,
            self.ambito,
            self.busqueda,
            self.filtro_obra,
            self.filtro_anio,
            self.filtro_lugar,
            self.filtro_diametro,
            self.filtro_material,
            self.filtro_unidad,
        ])

        frame, self.resultados = table(
            self.centro,
            [
                ("elegir", "Elegir", 70),
                ("descripcion", "Descripción", 380),
                ("tipo_monto", "Tipo de valor", 180),
                ("unidad", "Unidad", 70),
                ("precio", "Precio unitario", 130),
                ("monto", "Importe registrado", 140),
                ("moneda", "Moneda", 80),
                ("revision", "Revisión", 170),
                ("fuente", "Fuente", 100),
                ("obra", "Obra / referencia", 240),
                ("anio", "Año", 80),
                ("lugar", "Lugar", 170),
            ],
            height=8,
        )
        frame.grid(row=0, column=0, sticky="nsew")
        self.resultados.grid_configure(pady=0)
        self.estado_vacio = ctk.CTkLabel(
            frame, text="", wraplength=600, fg_color=PANEL,
            text_color=SECUNDARIO,
        )

        self.resultados.column(
            "elegir",
            stretch=False,
            anchor="center",
            minwidth=60,
        )
        self.resultados.bind("<Button-1>", self.alternar_marca)
        self.resultados.bind("<<TreeviewSelect>>", self.resumir_resultado)

        pie = self.acciones_frame
        pie.grid(row=5, column=0, sticky="ew", pady=0)

        self.acciones_hallazgos = ctk.CTkFrame(pie, fg_color="transparent")
        self.boton_guardar = app.button(
            self.acciones_hallazgos, "Guardar selección", self.guardar, variante="principal"
        )
        self.boton_guardar.pack(side="left", padx=4)

        self.boton_todos = app.button(
            self.acciones_hallazgos, "Marcar visibles", self.seleccionar_todos
        )
        self.boton_todos.pack(side="left", padx=4)

        self.boton_cancelar = app.button(
            self.acciones_hallazgos, "Desmarcar todo", self.cancelar
        )
        self.boton_cancelar.pack(side="left", padx=4)

        self.boton_estimar = app.button(
            pie, "Enviar al estimador", self.enviar_estimador,
            variante="principal", registrar=False,
        )

        self.boton_cotejar = app.button(
            pie, "Cotejar fuente", self.cotejar_resultado, registrar=False,
        )
        self.boton_cotejar.pack(side="right", padx=4)

        barra_comparacion = self.comparacion_frame
        barra_comparacion.grid(row=6, column=0, sticky="ew", pady=0)
        self.boton_agregar_comparacion = app.button(
            barra_comparacion, "Añadir a comparación", self.agregar_comparacion, registrar=False,
        )
        self.boton_agregar_comparacion.pack(side="left", padx=4)

        self.boton_comparacion = app.button(
            barra_comparacion, "Ver comparación (0)", self.ver_comparacion, registrar=False,
        )
        self.boton_comparacion.pack(side="left", padx=4)

        self.boton_vaciar_comparacion = app.button(
            barra_comparacion, "Vaciar comparación", self.vaciar_comparacion, registrar=False,
        )
        self.boton_vaciar_comparacion.pack(side="left", padx=4)

        self.contador = TextoAviso(
            self.estado_frame, text="", height=56, text_color=TEXTO
        )
        self.contador.grid(row=0, column=0, sticky="nsew")

        self.ayuda_acciones = TextoAviso(
            self.estado_frame, text="", text_color=SECUNDARIO, anchor="w",
            justify="left", wraplength=1000, height=56,
        )
        self.ayuda_acciones.grid(row=0, column=0, sticky="nsew")
        self.selector_mensajes = ctk.CTkSegmentedButton(
            barra_comparacion, values=["Resultados", "Contexto", "Avisos"],
            height=32, command=self.mostrar_mensaje)
        self.selector_mensajes.pack(side="right", padx=4)
        self.boton_ampliar_avisos = app.button(
            barra_comparacion, "Ampliar", self.alternar_altura_avisos, registrar=False)
        self.boton_ampliar_avisos.configure(width=78, height=32)
        self.boton_ampliar_avisos.pack(side="right", padx=2)
        self._vistas_mensajes = {"Resultados": self.contador, "Contexto": self.contexto_frame,
                                 "Avisos": self.ayuda_acciones}
        self._ultimo_aviso_tecnico = ""
        self.ayuda_acciones.al_actualizar = self._actualizar_avisos
        self.resumen.al_actualizar = self._restaurar_contexto
        self._contexto_es_progreso = False
        self.mostrar_mensaje("Contexto")
        for grupo in (barra, self.acciones_hallazgos, pie, barra_comparacion):
            for control in grupo.winfo_children():
                if isinstance(control, ctk.CTkButton):
                    control.configure(height=32)
        barra.distribuir()

        self.detalle_frame = SeccionAuxiliar(
            self.auxiliar, self._sincronizar_auxiliar, fg_color=PANEL, border_color=BORDE, border_width=1,
        )
        self.detalle_frame.grid(
            row=3, column=0, sticky="ew", padx=4, pady=(6, 4),
        )
        self.detalle_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            self.detalle_frame,
            text="Detalle y evidencia de la partida",
            text_color=TEXTO,
            anchor="w",
            font=ctk.CTkFont(weight="bold"), wraplength=250,
        ).grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 4))

        self.boton_abrir_pdf = app.button(
            self.detalle_frame,
            "Abrir PDF",
            self.abrir_pdf_resultado,
            registrar=False,
        )
        self.boton_abrir_pdf.grid(
            row=1, column=0, padx=12, pady=(0, 4),
        )

        self.detalle_texto = ctk.CTkTextbox(
            self.detalle_frame,
            height=220,
            wrap="word",
            fg_color=PANEL,
            text_color=TEXTO,
        )
        self.detalle_texto.grid(
            row=2, column=0,
            sticky="ew", padx=8, pady=(0, 8),
        )
        self.detalle_texto.configure(state="disabled")
        self.detalle_frame.grid_remove()

        self.actualizar()

    def mostrar_mensaje(self, nombre):
        self._vistas_mensajes[nombre].lift()
        self.selector_mensajes.set(nombre)
        self.mensaje_visible = nombre

    def _actualizar_avisos(self, texto):
        nuevo = texto.strip() and texto != self._ultimo_aviso_tecnico
        self._ultimo_aviso_tecnico = texto
        if nuevo:
            self.mostrar_mensaje("Avisos")

    def _restaurar_contexto(self, _texto):
        if self._contexto_es_progreso and not self.app.busy:
            self.progreso_texto.pack_forget()
            self.progreso_barra.stop()
            self.progreso_barra.pack_forget()
            self.resumen.pack(fill="both", expand=True)
            self._contexto_es_progreso = False

    def alternar_altura_avisos(self):
        ampliado = self.estado_frame.cget("height") > 56
        self.estado_frame.configure(height=56 if ampliado else 120)
        self.boton_ampliar_avisos.configure(text="Ampliar" if ampliado else "Reducir")

    def _sincronizar_auxiliar(self):
        secciones = [getattr(self, nombre, None) for nombre in
                     ("documentos_frame", "filtros_avanzados", "detalle_frame")]
        if any(seccion is not None and seccion.winfo_manager() == "grid" for seccion in secciones):
            self.auxiliar.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        else:
            self.auxiliar.grid_forget()

    def _resumir_avanzados(self, *_):
        cantidad = sum(bool(entrada.get().strip()) for entrada in (
            self.filtro_obra, self.filtro_anio, self.filtro_lugar,
            self.filtro_diametro, self.filtro_material, self.filtro_unidad))
        texto = f"Avanzados ({cantidad} activos)" if cantidad else "Avanzados (0)"
        self.boton_avanzados.configure(text=texto)
        return cantidad

    def alternar_avanzados(self):
        if self.filtros_avanzados.winfo_manager() == "grid":
            self.filtros_avanzados.grid_remove()
            Frame.focus_set(self.boton_avanzados)
        else:
            self.filtros_avanzados.grid()
        self._resumir_avanzados()

    def cerrar_auxiliar(self):
        for seccion in (self.documentos_frame, self.filtros_avanzados, self.detalle_frame):
            seccion.grid_remove()
        self.boton_documentos.configure(text="Ver biblioteca")
        self._resumir_avanzados()

    def volver_origen(self):
        if self.app.busy:
            return
        documento = self.actual
        # En una vista global puede estar seleccionada una partida de otro PDF.
        seleccion = self.resultados.selection()
        fila = self.consulta.filas.get(seleccion[0]) if seleccion else None
        if fila:
            doc_id = fila.get("documento_id")
            documento = next((d for d in self.filas if d["documento_id"] == doc_id), None)
            if documento is None:
                self.app.tabs.set("Guardados")
                self.app.status.configure(text="Selecciona en Guardados el documento de la partida.")
                return
        elif self.ruta_pendiente:
            documento = {"ruta_local": str(self.ruta_pendiente)}
        elif self.ambito.get() == "Todos los documentos":
            documento = None
        self.app.volver_origen_documento(documento)

    def ver_estimacion(self):
        if self.app.busy:
            return
        estimador = self.app.estimacion_partidas
        self.app.tabs.set("Estimador")
        estimador.master.select(estimador)

    def volver_a_partida(self, fila):
        if self.app.busy:
            return
        self.app.tabs.set("Procesar PDFs")
        if not fila:
            return
        self.ruta_pendiente = None
        self.actual = None
        self.tabla.selection_remove(*self.tabla.selection())
        self.vista.set("Datos guardados")
        self.ambito.set("Todos los documentos")
        self.vaciar_filtros()
        self.actualizar_resultados()
        identificador = str(fila["id"])
        if self.resultados.exists(identificador):
            self.resultados.selection_set(identificador)
            self.resultados.see(identificador)
            self.resumir_resultado()
        else:
            self.app.notice("La partida ya no aparece entre los datos guardados. "
                            "Revisa el documento antes de volver a usarla.")

    def actualizar_recorrido(self):
        if not hasattr(self, "resumen"):
            return
        seleccion = self.resultados.selection()
        fila = self.consulta.filas.get(seleccion[0]) if seleccion else None
        if self.ruta_pendiente:
            texto = (f"Paso 2 · PDF cargado: {self.ruta_pendiente.name}"
                     "\nSiguiente: pulsa Procesar para consultar sus hallazgos.")
        elif fila:
            obra = fila.get("obra") or fila.get("obra_clave") or "Sin registrar"
            fuente = fila.get("fuente") or "Sin registrar"
            texto = (f"Paso 2 · Fuente: {fuente} · Obra / referencia: {obra}"
                     f"\nPartida: {fila.get('descripcion') or 'Sin descripción'}"
                     f" · Página: {fila.get('pagina') or 'Sin registrar'}")
            if self.consulta.guardadas:
                texto += "\nSiguiente: coteja el PDF y envía una partida apta al estimador."
            else:
                texto += "\nSiguiente: marca y guarda los hallazgos; luego consulta Datos guardados."
        elif self.actual and self.ambito.get() == "Documento seleccionado":
            texto = (f"Paso 2 · Documento: {self.actual['nombre']} · "
                     f"Fuente: {self.actual.get('fuente') or 'Sin registrar'}"
                     "\nSiguiente: revisa los hallazgos o consulta Datos guardados.")
        else:
            texto = (f"Paso 2 · {self.ambito.get()} · {self.vista.get()}"
                     "\nSelecciona un documento o una partida, o carga un PDF para continuar.")
        self.resumen.configure(text=texto)

    def alternar_documentos(self):
        if self.documentos_frame.winfo_ismapped():
            self.documentos_frame.grid_remove()
            self.boton_documentos.configure(text="Ver biblioteca")
        else:
            self.documentos_frame.grid()
            self.boton_documentos.configure(text="Ocultar biblioteca")

    def actualizar_biblioteca(self):
        # Puede llegar un evento de selección durante la construcción de la tabla.
        if not hasattr(self, "biblioteca_estado"):
            return
        texto = f"Documentos procesados: {len(self.filas)}."
        if self.actual:
            nombre, obra, lugar, fecha, estado, cantidad, fuente = valores_documento(self.actual)
            texto += (f" Seleccionado: {nombre}\n"
                      f"Obra / referencia: {obra} · Ubicación: {lugar} · Fecha: {fecha}"
                      f" · Estado: {estado} · Hallazgos: {cantidad} · Fuente: {fuente}")
        elif self.filas:
            texto += " Selecciona uno y pulsa Ver resultados guardados, o abre su PDF."
        else:
            texto += " Carga un PDF para incorporarlo a la biblioteca."
        self.biblioteca_estado.configure(text=texto)
        disponible = bool(self.actual and self.actual.get("ruta_local") and not self.app.busy)
        self.boton_pdf_documento.configure(state="normal" if disponible else "disabled")
        self.actualizar_acciones_documento()

    def actualizar_acciones_documento(self):
        # Los eventos de selección pueden llegar mientras se construye la biblioteca.
        disponible = bool(self.actual and not self.app.busy)
        for nombre, habilitado in (
            ("boton_ver_resultados", disponible),
            ("boton_reprocesar", disponible and bool(self.actual.get("ruta_local"))),
        ):
            boton = getattr(self, nombre, None)
            if boton is not None:
                boton.configure(state="normal" if habilitado else "disabled")

    def ver_resultados(self):
        if self.app.busy:
            return
        if not self.actual:
            self.app.notice("Selecciona un documento de la biblioteca para consultar sus resultados guardados.")
            return
        self.limpiar_progreso()
        self.ruta_pendiente = None
        self.ambito.set("Documento seleccionado")
        self.vaciar_filtros()
        self.actualizar()
        if not self.actual:
            self.app.notice("El documento ya no está en la biblioteca. Selecciona otro documento.")
            return
        self.app.status.configure(
            text_color=DISPONIBLE,
            text=(f"Resultados guardados: {self.actual['nombre']} · "
                  f"{self.actual['candidatos']} hallazgos. No se volvió a procesar el PDF."),
        )

    def abrir_pdf_documento(self):
        if self.app.busy:
            return
        if not self.actual:
            self.app.notice("Selecciona un documento de la biblioteca.")
            return
        ruta = self.actual.get("ruta_local")
        if not ruta:
            self.app.notice("El documento no tiene una ruta de PDF registrada.")
            return
        self.app.open_path(Path(ruta))

    def mensaje(self, texto):
        """Las validaciones, errores y confirmaciones deben verse al producirse."""
        self.contador.configure(text=texto)
        if hasattr(self, "selector_mensajes"):
            self.mostrar_mensaje("Resultados")

    def actualizar(self):
        conservar = (
            self.actual.get("documento_id")
            if self.actual else None
        )
        self.filas = self.service.listar()
        self.actual = None
        self.tabla.delete(*self.tabla.get_children())

        for fila in self.filas:
            self.tabla.insert(
                "",
                "end",
                iid=fila["documento_id"],
                values=valores_documento(fila),
            )
            if fila["documento_id"] == conservar:
                self.actual = fila

        if self.actual:
            self.tabla.selection_set(conservar)
        elif conservar:
            self.resumen.configure(text="Seleccione un documento.")

        self.actualizar_biblioteca()
        self.actualizar_resultados()

    def cargar(self):
        ruta = filedialog.askopenfilename(
            parent=self,
            title="Cargar PDF",
            filetypes=[("Documento PDF", "*.pdf")],
        )
        if not ruta:
            return

        self.limpiar_progreso()
        self.ruta_pendiente = Path(ruta)
        self.actual = None
        self.tabla.selection_remove(*self.tabla.selection())
        self.ambito.set("Documento seleccionado")
        self.actualizar_resultados()
        self.resumen.configure(
            text=f"Listo para procesar: {self.ruta_pendiente.name}"
        )

    def limpiar_progreso(self):
        if self.app.busy:
            return
        self._operacion_progreso = None
        for nombre in ("progreso_texto", "progreso_barra"):
            widget = getattr(self, nombre, None)
            if widget is not None:
                if nombre == "progreso_texto":
                    widget.configure(text="")
                else:
                    widget.stop()
                    widget.pack_forget()
        if hasattr(self, "selector_mensajes"):
            self._restaurar_contexto("")

    def ejecutar_procesamiento(self, etiqueta, trabajo, *, lote=False):
        if self.app.busy:
            return
        token, canal = object(), Queue()
        self._operacion_progreso = token
        self._canal_progreso = canal
        self._estado_progreso = EstadoProgresoPDF(lote=lote)
        self.mostrar_progreso()

        def informar(evento):
            # Se ejecuta en el hilo de trabajo: solo escribe en la cola.
            canal.put(dict(evento))

        def ejecutar():
            try:
                resultado = trabajo(informar)
            except Exception:
                canal.put({"etapa": "error"})
                raise
            canal.put({"etapa": "fin", "resultado": resultado})
            return resultado

        self.app.run_task(etiqueta, ejecutar, self.completado)
        self.after(80, self.revisar_progreso, token)

    def revisar_progreso(self, token):
        if token is not self._operacion_progreso:
            return
        # Limita cada lectura para que la interfaz atienda también otros eventos.
        for _ in range(200):
            try:
                evento = self._canal_progreso.get_nowait()
            except Empty:
                break
            self._estado_progreso.actualizar(evento)
        self.mostrar_progreso()
        if not self._estado_progreso.terminado:
            self.after(80, self.revisar_progreso, token)

    def mostrar_progreso(self):
        if hasattr(self, "selector_mensajes"):
            self.resumen.pack_forget()
            self._contexto_es_progreso = True
            self.mostrar_mensaje("Contexto")
            # Pack reserva primero la franja inferior; el texto usa el espacio restante.
            self.progreso_barra.pack(side="bottom", fill="x", padx=2, pady=(2, 3))
            self.progreso_texto.pack(side="top", fill="both", expand=True)
        else:
            self.progreso_barra.pack(side="bottom", fill="x", pady=(2, 3))
            self.progreso_texto.pack(fill="x", pady=(2, 0))
        estado = self._estado_progreso
        self.progreso_texto.configure(text=estado.texto)
        self.progreso_barra.stop()
        if estado.fraccion is None:
            # Sin total fiable no se inventa un porcentaje ni se oculta el indicador.
            self.progreso_barra.configure(mode="indeterminate")
            if not getattr(estado, "terminado", False):
                self.progreso_barra.start()
        else:
            self.progreso_barra.configure(mode="determinate")
            self.progreso_barra.set(estado.fraccion)

    def procesar(self, *, reprocesar=False):
        if self.app.busy:
            return
        if self.actual and not self.ruta_pendiente and not reprocesar:
            self.ver_resultados()
            return
        if self.ruta_pendiente:
            ruta = self.ruta_pendiente
            obra = self.referencia.get().strip() or None
            self.ejecutar_procesamiento(
                "Procesando PDF…",
                lambda informar: self.service.procesar(
                    ruta, obra_clave=obra, reprocesar=reprocesar, progreso=informar
                ),
            )
        elif self.actual:
            fila = dict(self.actual)
            if not fila.get("ruta_local"):
                self.app.notice("El documento no tiene una ruta de PDF registrada. Puedes consultar sus resultados guardados.")
                return
            self.ejecutar_procesamiento(
                "Reprocesando PDF: nueva lectura del documento…",
                lambda informar: self.service.procesar(
                    fila["ruta_local"],
                    nombre=fila["nombre"],
                    fuente=fila["fuente"],
                    obra_clave=fila.get("obra_clave"),
                    contexto=fila.get("contexto"),
                    archivo_origen=fila.get("archivo_origen"),
                    miembro_archivo=fila.get("miembro_archivo"),
                    reprocesar=reprocesar,
                    progreso=informar,
                ),
            )
        else:
            self.mensaje(
                "Cargue un PDF o seleccione un documento para procesar."
            )

    def procesar_descarga(self, payload):
        self.app.recordar_origen_documento(payload)
        ruta = Path(payload["descarga"]["ruta_local"])
        if ruta.suffix.lower() not in (".pdf", ".zip", ".rar"):
            return self.app.notice("La descarga se conservó. Se admiten PDF, ZIP y RAR.")

        self.app.tabs.set("Procesar PDFs")
        self.ejecutar_procesamiento(
            "Procesando documento descargado…",
            lambda informar: self.service.procesar_descarga(payload, progreso=informar),
            lote=ruta.suffix.lower() in (".zip", ".rar"),
        )

    def reprocesar(self):
        if self.app.busy:
            return
        if not self.actual or self.ruta_pendiente:
            self.app.notice("Selecciona un documento de la biblioteca para reprocesar su PDF. Para una carga nueva, pulsa Procesar.")
            return
        self.procesar(reprocesar=True)

    def vaciar_filtros(self):
        for entrada in (
            self.busqueda,
            self.filtro_obra,
            self.filtro_anio,
            self.filtro_lugar,
            self.filtro_diametro,
            self.filtro_material,
            self.filtro_unidad,
        ):
            entrada.delete(0, "end")

    def completado(self, resultado):
        self.ruta_pendiente = None
        self.referencia.delete(0, "end")
        self.actual = resultado
        self.vista.set("Hallazgos sin incorporar")
        self.ambito.set("Documento seleccionado")
        self.vaciar_filtros()
        self.actualizar()

        if self.actual:
            self.tabla.see(self.actual["documento_id"])
            self.seleccionar()

        self.app.tabs.set("Procesar PDFs")
        if lote := resultado.get("lote"):
            self.app.status.configure(text_color=DISPONIBLE, text=(
                f"{lote['archivo']} · {lote['documentos_procesados']} PDFs procesados · "
                f"{lote['candidatos']} hallazgos."
            ))
            if lote["avisos"]:
                self.app.notice("El archivo se procesó con avisos:\n" + "\n".join(lote["avisos"][:5]))
            return
        self.app.status.configure(
            text_color=DISPONIBLE,
            text=texto_resultado_procesamiento(resultado),
        )

    def seleccionar(self, _evento=None):
        seleccion = self.tabla.selection()
        if not seleccion:
            return

        self.actual = next(
            (
                fila for fila in self.filas
                if fila["documento_id"] == seleccion[0]
            ),
            None,
        )
        if not self.actual:
            return

        self.ruta_pendiente = None
        self.resumen.configure(
            text=(
                f"{self.actual['nombre']} · "
                f"{self.actual['candidatos']} hallazgos"
            )
        )
        self.actualizar_resultados()

    def actualizar_resultados(self):
        if (
            self.ambito.get() == "Documento seleccionado"
            and not self.actual
        ):
            self.consulta.cancelar()
            self.consulta.guardadas = self.vista.get() == "Datos guardados"
            self.consulta.filas = {}
            self.resultados.delete(*self.resultados.get_children())
            self.contar()
            self.mostrar_vacio(
                "Pulsa Procesar para leer el PDF cargado." if self.ruta_pendiente
                else "Selecciona un documento para ver sus datos."
            )
            return

        doc = None
        if (
            self.actual
            and self.ambito.get() == "Documento seleccionado"
        ):
            doc = self.actual["documento_id"]

        filtros = {
            'termino': self.busqueda.get().strip(),
            'obra': self.filtro_obra.get().strip(),
            'anio': self.filtro_anio.get().strip(),
            'lugar': self.filtro_lugar.get().strip(),
            'diametro': self.filtro_diametro.get().strip(),
            'material': self.filtro_material.get().strip(),
            'unidad': self.filtro_unidad.get().strip(),
        }
        try:
            filas = self.consulta.actualizar(
                guardadas=self.vista.get() == "Datos guardados",
                documento_id=doc,
                solo_descripcion=True,
                **filtros,
            )
        except ValueError as error:
            self.mensaje(str(error))
            return
        except Exception as error:
            self.app.show_error(error)
            return

        self.resultados.delete(*self.resultados.get_children())
        self.estado_vacio.place_forget()

        for fila in filas:
            precio, importe = importes_visibles(fila)
            self.resultados.insert(
                "",
                "end",
                iid=fila["id"],
                values=(
                    "Guardado" if self.consulta.guardadas else "☐",
                    fila["descripcion"],
                    etiqueta_tipo_monto(fila),
                    fila.get("unidad") or "Sin extraer",
                    precio,
                    importe,
                    fila.get("moneda") or "Sin registrar",
                    etiqueta_revision(fila),
                    fila.get("fuente") or "Sin registrar",
                    fila.get("obra")
                    or fila.get("obra_clave")
                    or "Sin registrar",
                    fila.get("anio") or "Sin registrar",
                    fila.get("lugar") or "Sin registrar",
                ),
            )

        self.contar()
        etiquetas = {'termino': 'Descripción', 'obra': 'Obra', 'anio': 'Año', 'lugar': 'Lugar',
                     'diametro': 'Diámetro', 'material': 'Material', 'unidad': 'Unidad'}
        activos = [f"{etiquetas[nombre]}: {valor}" for nombre, valor in filtros.items() if valor]
        alcance = self.ambito.get() + " · " + self.vista.get()
        self.contador.configure(text=f"Resultados: {len(filas)} · {alcance}"
                               + (" · " + " · ".join(activos) if activos else " · Sin filtros"))
        if not filas:
            if doc and not self.actual["candidatos"]:
                texto = "No se encontraron datos en este documento."
            elif any(filtros.values()):
                texto = "Sin coincidencias. Ajusta los filtros o pulsa Limpiar."
            elif self.consulta.guardadas:
                texto = "Sin datos guardados. Marca y guarda hallazgos para consultarlos aquí."
            elif doc:
                texto = "No hay hallazgos pendientes. Consulta Datos guardados."
            else:
                texto = "Sin hallazgos pendientes. Carga un PDF o revisa Datos guardados."
            self.mostrar_vacio(texto)

    def mostrar_vacio(self, texto):
        self.estado_vacio.configure(text=texto)
        self.estado_vacio.place(relx=.5, rely=.5, anchor="center")

    def enviar_estimador(self):
        if getattr(self.app, "busy", False):
            return
        seleccion = self.resultados.selection()
        fila = self.consulta.filas.get(seleccion[0]) if seleccion else None
        if self.vista.get() != "Datos guardados" or not fila:
            self.app.notice("Selecciona una partida de Datos guardados.")
            return
        estimador = self.app.estimacion_partidas
        if estimador.agregar(fila):
            self.app.tabs.set("Estimador")
            estimador.master.select(estimador)

    def actualizar_acciones(self):
        ocupado = self.app.busy
        pendientes = not self.consulta.guardadas
        marcados = bool(self.consulta.marcados)
        hay_filas = bool(self.consulta.filas)

        if pendientes:
            self.boton_estimar.pack_forget()
            self.acciones_hallazgos.pack(side="left")
        else:
            self.acciones_hallazgos.pack_forget()
            self.boton_estimar.pack(side="left", padx=4)

        def estado(disponible):
            return "normal" if disponible and not ocupado else "disabled"

        self.boton_procesar.configure(state=estado(bool(self.ruta_pendiente)))
        self.boton_todos.configure(state=estado(pendientes and hay_filas))
        self.boton_guardar.configure(state=estado(pendientes and marcados))
        self.boton_cancelar.configure(state=estado(pendientes and marcados))

        seleccion = self.resultados.selection()
        fila = self.consulta.filas.get(seleccion[0]) if seleccion else None
        puede_estimar = False
        ayuda = ""
        if self.consulta.guardadas and hay_filas:
            ayuda = "Selecciona una partida guardada para estimar."
            if fila:
                try:
                    precio_partida(fila)
                except ValueError as error:
                    ayuda = str(error)
                else:
                    puede_estimar = True
                    ayuda = "Partida seleccionada. Pulsa Enviar al estimador."
        elif pendientes and hay_filas and not marcados:
            ayuda = "Marca las filas que quieres guardar en la columna Elegir."

        if fila:
            aviso = aviso_tipo_monto(fila)
            revision = texto_revision_partida(fila)
            ayuda = f"{aviso}\n{revision}\n{ayuda}".strip()

        boton_cotejar = getattr(self, "boton_cotejar", None)
        if boton_cotejar is not None:
            boton_cotejar.configure(state=estado(bool(fila)))
        self.actualizar_comparacion(fila)
        self.boton_estimar.configure(state=estado(puede_estimar))
        self.ayuda_acciones.configure(text=ayuda)
        self.actualizar_detalle()
        self.actualizar_recorrido()
        self.actualizar_biblioteca()

    def contar(self):
        self.actualizar_acciones()
        estado = (
            "Datos guardados"
            if self.consulta.guardadas
            else f"Seleccionados: {len(self.consulta.marcados)}"
        )
        self.contador.configure(
            text=f"Resultados: {len(self.consulta.filas)} · {estado}"
        )

    def alternar_marca(self, evento):
        if (
            getattr(self.app, "busy", False)
            or self.consulta.guardadas
        ):
            return

        if self.resultados.identify_region(
            evento.x, evento.y
        ) != "cell":
            return

        if self.resultados.identify_column(evento.x) != "#1":
            return

        clave = self.resultados.identify_row(evento.y)
        if not clave:
            return

        self.consulta.alternar(clave)
        self.resultados.set(
            clave,
            "elegir",
            "☑" if clave in self.consulta.marcados else "☐",
        )
        self.resultados.selection_set(clave)
        self.contar()
        return "break"

    def seleccionar_todos(self):
        if (
            getattr(self.app, "busy", False)
            or self.consulta.guardadas
        ):
            return

        self.consulta.seleccionar_todos()
        for clave in self.consulta.marcados:
            self.resultados.set(clave, "elegir", "☑")
        self.contar()

    def cancelar(self):
        if (
            getattr(self.app, "busy", False)
            or self.consulta.guardadas
        ):
            return

        self.consulta.cancelar()
        for clave in self.consulta.filas:
            self.resultados.set(clave, "elegir", "☐")

        self.contar()
        self.mensaje(
            "Selección cancelada. No se guardaron datos adicionales."
        )

    def guardar(self):
        if (
            getattr(self.app, "busy", False)
            or self.consulta.guardadas
        ):
            return

        try:
            nuevos = self.consulta.guardar()
        except Exception as error:
            self.mensaje(str(error))
            return

        self.actualizar_resultados()
        self.mensaje(
            f"{nuevos} datos nuevos guardados. "
            "Consulte Datos guardados."
        )

    def limpiar_busqueda(self):
        self.vaciar_filtros()
        self.actualizar_resultados()

    def actualizar_detalle(self):
        seleccion = self.resultados.selection()
        fila = self.consulta.filas.get(seleccion[0]) if seleccion else None

        if not self.consulta.guardadas:
            self.detalle_frame.grid_remove()
            self.boton_abrir_pdf.configure(state="disabled")
            return

        self.detalle_frame.grid()
        texto = "Selecciona una partida para consultar sus datos y su documento."
        referencia = self.revision.describir_fuente(fila) if fila else None

        if fila and referencia:
            texto = texto_detalle_partida(fila, referencia)

        self.detalle_texto.configure(state="normal")
        self.detalle_texto.delete("1.0", "end")
        self.detalle_texto.insert("1.0", texto)
        self.detalle_texto.yview_moveto(0)
        self.detalle_texto.configure(state="disabled")

        disponible = referencia is not None and referencia.disponible and not self.app.busy
        self.boton_abrir_pdf.configure(
            state="normal" if disponible else "disabled",
        )

    def actualizar_comparacion(self, fila=None):
        referencias = getattr(self, "referencias_comparacion", {})
        boton = getattr(self, "boton_agregar_comparacion", None)
        if boton is not None:
            boton.configure(state="normal" if fila and not self.app.busy else "disabled")
        boton = getattr(self, "boton_comparacion", None)
        if boton is not None:
            boton.configure(text=f"Ver comparación ({len(referencias)})",
                            state="normal" if len(referencias) >= 2 and not self.app.busy else "disabled")

        boton = getattr(self, "boton_vaciar_comparacion", None)
        if boton is not None:
            boton.configure(state="normal" if referencias and not self.app.busy else "disabled")

    def vaciar_comparacion(self):
        if self.app.busy:
            return
        self.referencias_comparacion.clear()
        seleccion = self.resultados.selection()
        fila = self.consulta.filas.get(seleccion[0]) if seleccion else None
        self.actualizar_comparacion(fila)
        self.app.notice("Comparación vacía. Los hallazgos y las partidas guardadas se conservan.")

    def agregar_comparacion(self):
        if self.app.busy:
            return
        seleccion = self.resultados.selection()
        fila = self.consulta.filas.get(seleccion[0]) if seleccion else None
        if not fila:
            self.app.notice("Selecciona una fila para añadirla a la comparación.")
            return
        try:
            agregar_referencia(self.referencias_comparacion, fila)
        except ValueError as error:
            self.app.notice(str(error))
            return
        self.actualizar_comparacion(fila)
        self.app.notice(f"Referencias en comparación: {len(self.referencias_comparacion)}. "
                        "Añade otra fila y pulsa Ver comparación. Se conservan al cambiar filtros.")

    def ver_comparacion(self):
        if self.app.busy:
            return
        if len(self.referencias_comparacion) < 2:
            self.app.notice("Añade al menos dos referencias para comparar.")
            return
        dialogo = DialogoComparacion(self.app, self.referencias_comparacion,
                                    self.revision, self.service.paginas)
        self.app.wait_window(dialogo)
        seleccion = self.resultados.selection()
        fila = self.consulta.filas.get(seleccion[0]) if seleccion else None
        self.actualizar_comparacion(fila)

    def cotejar_resultado(self):
        if self.app.busy:
            return
        seleccion = self.resultados.selection()
        fila = self.consulta.filas.get(seleccion[0]) if seleccion else None
        if fila is None:
            self.app.notice("Selecciona una partida para cotejar su fuente.")
            return
        referencia = self.revision.describir_fuente(fila)
        dialogo = DialogoCotejo(self.app, dict(fila), referencia, self.service.paginas)
        self.app.wait_window(dialogo)

    def abrir_pdf_resultado(self):
        if self.app.busy:
            return

        seleccion = self.resultados.selection()
        fila = self.consulta.filas.get(seleccion[0]) if seleccion else None
        if not self.consulta.guardadas or not fila:
            self.app.notice("Selecciona una partida de Datos guardados.")
            return

        try:
            ruta = self.revision.obtener_ruta_pdf(fila["id"])
            abierto = webbrowser.open(ruta.as_uri())
            if not abierto:
                self.app.notice(
                    "No se pudo abrir el PDF. Comprueba tu navegador predeterminado."
                )
        except (ValueError, FileNotFoundError, OSError) as error:
            self.app.notice(str(error))

    def resumir_resultado(self, _evento=None):
        if (self.ambito.get() == "Todos los documentos"
                and self.resultados.selection()):
            # Una partida global no debe heredar el PDF elegido anteriormente.
            self.actual = None
            self.ruta_pendiente = None
            self.tabla.selection_remove(*self.tabla.selection())
        self.actualizar_acciones()

    def revisar(self):
        self.actualizar_resultados()
        self.resultados.focus_set()
