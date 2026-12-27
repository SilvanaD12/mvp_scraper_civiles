"""Interfaz de referencias civiles. Solo el hilo principal toca los widgets."""

import json
import logging
import os
import queue
import threading
import unicodedata
from pathlib import Path
from tkinter import messagebox, ttk, filedialog

import customtkinter as ctk

from ..services.references_service import ReferencesService
from ..services.gestion_descargas import GestionDescargas

from .tema import (
    ACCION, ACCION_HOVER, ACENTO, BORDE, FONDO, FUENTE, PANEL, SELECCION,
    EntradaTematica, TablaTematica, configurar_customtkinter,
    ENCABEZADO, MenuTematico,
    BORDE_CAMPO, BORDE_DESHABILITADO,
    CONTRASTE, DISPONIBLE, ERROR, FONDO_DESHABILITADO, SECUNDARIO,
    SUPERFICIE, TEXTO, TEXTO_DESHABILITADO, aplicar_tema, estilo_texto,
)

from .navegacion import NavegacionLateral
from .distribucion import FilaAdaptable, SeccionAuxiliar, SeparadorTablas, TextoAviso, ajustar_limites_ventana
from .dialogo_error import DialogoError
from .errores_recuperables import presentar_error

PILOT = 'AS-SM-16-2023-OEC/PERPG-GRMOQ-1'


def normalizar_filtro(texto):
    """Compara sin distinguir mayúsculas, tildes ni espacios repetidos."""
    return " ".join("".join(
        c for c in unicodedata.normalize("NFD", str(texto or "").casefold())
        if unicodedata.category(c) != "Mn"
    ).split())


def indices_por_lugar(registros, fuente, lugar):
    """Filtro textual de la página; no verifica ubicación geográfica."""
    palabras = normalizar_filtro(lugar).split()
    campo = "NombreObra" if fuente == "INFOBRAS" else "descripcion"
    return [i for i, registro in enumerate(registros)
            if all(palabra in normalizar_filtro(registro.get(campo))
                   for palabra in palabras)]


def resumen_busqueda(data, cantidad_visible, lugar, saved=False):
    recuperados = len(data["registros"])
    filtros = f"Obra / descripción: {data['termino']}"
    if data["fuente"] == "SEACE":
        filtros += f" · Año: {data['anio']}"
    filtros += f" · Lugar en la descripción: {lugar or 'sin filtro'}"
    if data["fuente"] == "INFOBRAS":
        alcance = f"Página {data['pagina']} · {recuperados} resultados recuperados"
        etiqueta = "total registrado en esa consulta" if saved else "total informado por el portal"
        alcance += f" · {data['total']} {etiqueta} para obra / descripción"
    else:
        alcance = f"Solo primera página · {recuperados} resultados recuperados"
        if data.get("paginacion"):
            alcance += " · " + data["paginacion"]
    alcance += f" · {cantidad_visible} resultados visibles"
    nota = ("Lugar se compara solo con la descripción de esta página; "
            "no verifica ubicación geográfica ni filtra todas las coincidencias del portal.")
    origen = "GUARDADO" if saved else "Consulta realizada"
    return f"{origen} · {filtros}\n{alcance}\n{nota}"


FILTROS_DOCUMENTOS = {
    "Todos": None,
    "Posibles precios / APU": "unitarios",
    "Posibles montos generales": "generales",
    "Referencias amplias": "amplios",
    "Revisar contenido": "revisar",
}


def orientar_documento(documento):
    """Orientación del título; no prueba presencia ni ausencia de costos."""
    import re
    titulo = documento.get("documento") or documento.get("nombre") or ""
    texto = " " + " ".join(re.findall(r"[a-z0-9]+", normalizar_filtro(titulo))) + " "
    def senales(terminos):
        return [termino for termino in terminos if " " + termino + " " in texto]
    unitarios = senales((
        "apu", "analisis de precios unitarios", "analisis de costos unitarios",
        "precios unitarios", "precio unitario", "costos unitarios",
        "presupuesto", "presupuestos",
    ))
    generales = senales((
        "contrato", "contratos", "monto contractual", "valor referencial",
        "valor estimado", "monto de inversion", "costo total", "monto total",
    ))
    amplios = senales((
        "expediente tecnico", "expedientes tecnicos", "bases integradas",
        "bases administrativas", "resumen ejecutivo", "terminos de referencia",
        "especificaciones tecnicas", "memoria descriptiva", "metrado", "metrados",
    ))
    if unitarios and generales:
        return {"grupo": "revisar", "etiqueta": "Señales mixtas: revisar",
                "motivo": "El título combina señales de precios o presupuesto y montos generales. "
                          "Revisa el contenido para distinguirlos."}
    if unitarios:
        return {"grupo": "unitarios", "etiqueta": "Posibles precios / APU",
                "motivo": "Señales del título: " + ", ".join(unitarios) + ". "
                          "Un presupuesto puede incluir totales; comprueba columnas, precio y unidad."}
    if generales:
        return {"grupo": "generales", "etiqueta": "Posibles montos generales",
                "motivo": "Señales del título: " + ", ".join(generales) + ". "
                          "No utilices un monto general como precio unitario de una partida."}
    if amplios:
        return {"grupo": "amplios", "etiqueta": "Referencia amplia: revisar",
                "motivo": "Señales del título: " + ", ".join(amplios) + ". "
                          "Puede reunir anexos de distintos tipos; no confirma precios unitarios."}
    return {"grupo": "revisar", "etiqueta": "Sin señales: revisar",
            "motivo": "El título no permite orientar el tipo de costo. "
                      "Esto no significa que el documento carezca de costos."}


def documentos_orientados(documentos, filtro="Todos"):
    """Mantiene todos los originales; filtra solo la vista de la ficha actual."""
    grupo = FILTROS_DOCUMENTOS.get(filtro)
    prioridad = {"unitarios": 0, "generales": 1, "amplios": 2, "revisar": 3}
    orientados = [(doc, orientar_documento(doc)) for doc in documentos]
    return sorted((item for item in orientados if grupo is None or item[1]["grupo"] == grupo),
                  key=lambda item: prioridad[item[1]["grupo"]])


AYUDAS_DOCUMENTOS = {
    "Expediente técnico": {
        "terminos": ("expediente tecnico", "expedientes tecnicos"),
        "texto": (
            "Puede reunir memoria, planos, especificaciones, presupuesto, APU y metrados. "
            "Los anexos pueden estar separados o dentro de un ZIP/RAR.\n\n"
            "Busca títulos como expediente técnico y revisa también los documentos anexos. "
            "En Ver, Referencias amplias ayuda a revisar este tipo de referencia.\n\n"
            "El título no confirma que se hayan incluido todos los anexos ni que existan precios unitarios."
        ),
    },
    "Presupuesto": {
        "terminos": ("presupuesto", "presupuestos"),
        "texto": (
            "Busca la tabla de partidas y comprueba qué columnas corresponden a unidad, "
            "metrado, precio unitario y parcial.\n\n"
            "En Ver, Posibles precios / APU reúne títulos con señales de presupuesto o precios. "
            "El documento también puede contener totales generales.\n\n"
            "No uses el presupuesto total como precio de una partida. Coteja la fila y su unidad en el PDF."
        ),
    },
    "APU": {
        "terminos": ("apu", "analisis de precios unitarios", "analisis de costos unitarios",
                     "precios unitarios", "costos unitarios"),
        "texto": (
            "APU significa análisis de precios unitarios. Busca también títulos como "
            "análisis de costos unitarios o precios unitarios.\n\n"
            "En Ver, Posibles precios / APU orienta esta revisión. Dentro del PDF distingue "
            "el valor de la partida y su unidad de los componentes de materiales, mano de obra y equipos.\n\n"
            "Un componente o subtotal no equivale automáticamente al precio unitario de la partida."
        ),
    },
    "Metrados": {
        "terminos": ("metrado", "metrados"),
        "texto": (
            "Los metrados describen cantidades y unidades de las partidas. Busca metrado, "
            "metrados o planilla de metrados en los títulos y revisa sus tablas.\n\n"
            "En Ver, Referencias amplias permite revisar títulos con estas señales. "
            "Un metrado no demuestra un precio unitario.\n\n"
            "El metrado de la obra de referencia no es necesariamente el de tu proyecto; "
            "para estimar debes ingresar la cantidad que corresponda a tu proyecto."
        ),
    },
}


def titulos_relacionados(tipo, documentos):
    """Localiza palabras completas en títulos, sin alterar filtros ni descargar."""
    import re
    terminos = AYUDAS_DOCUMENTOS.get(tipo, {}).get("terminos", ())
    coincidencias = []
    for documento in documentos:
        titulo = documento.get("documento") or documento.get("nombre") or ""
        texto = " " + " ".join(re.findall(r"[a-z0-9]+", normalizar_filtro(titulo))) + " "
        if any(" " + termino + " " in texto for termino in terminos):
            coincidencias.append(titulo)
    return coincidencias


def texto_ayuda_documentos(tipo, documentos=None):
    ayuda = AYUDAS_DOCUMENTOS.get(tipo)
    if ayuda is None:
        return "Elige Expediente técnico, Presupuesto, APU o Metrados."
    texto = tipo + "\n\n" + ayuda["texto"]
    if documentos is None:
        texto += "\n\nAbre una ficha para localizar títulos relacionados en su lista de documentos."
    else:
        encontrados = titulos_relacionados(tipo, documentos)
        texto += (f"\n\nEn esta ficha: {len(encontrados)} títulos relacionados "
                  f"de {len(documentos)} documentos listados.")
        for titulo in encontrados[:5]:
            texto += "\n• " + (titulo if len(titulo) <= 110 else titulo[:107] + "...")
        if len(encontrados) > 5:
            texto += f"\nHay {len(encontrados) - 5} títulos relacionados más en la lista."
        if encontrados:
            texto += "\nElige Ver: Todos para acceder a la lista completa y seleccionar el documento."
        else:
            texto += "\nNo hay títulos relacionados; el contenido puede usar otros nombres. Revisa Ver: Todos."
    texto += ("\n\nEsta ayuda usa solo los títulos de la ficha abierta, incluidos los ocultos "
              "por el filtro. No busca en otras obras ni confirma el contenido del PDF.")
    return texto


class BotonAccion(ctk.CTkButton):
    def __init__(self, parent, *, fg_color, **kwargs):
        self.fondo_activo = fg_color
        kwargs.setdefault("border_width", 1)
        kwargs.setdefault("border_color", BORDE_CAMPO)
        self.borde_activo = kwargs["border_color"]
        super().__init__(parent, fg_color=fg_color, **kwargs)

    def configure(self, require_redraw=False, **kwargs):
        estado = kwargs.get("state")
        if estado is not None:
            kwargs["fg_color"] = FONDO_DESHABILITADO if estado == "disabled" else self.fondo_activo
            kwargs["border_color"] = BORDE_DESHABILITADO if estado == "disabled" else self.borde_activo
        super().configure(require_redraw=require_redraw, **kwargs)


def table(parent, columns, height=5):
    frame = ctk.CTkFrame(parent, fg_color=PANEL, border_color=BORDE, border_width=1, corner_radius=8)
    frame.grid_columnconfigure(0, weight=1)
    frame.grid_rowconfigure(0, weight=1)
    tree = TablaTematica(frame, columns=[key for key, _, _ in columns], show='headings', height=height, selectmode='browse')
    for key, label, width in columns:
        alineacion = 'e' if key in {'precio', 'monto', 'metrado', 'parcial', 'amount'} else 'w'
        tree.heading(key, text=label, anchor=alineacion)
        tree.column(key, width=width, minwidth=60, anchor=alineacion, stretch=width >= 180)
    tree.grid(row=0, column=0, sticky='nsew', padx=(2, 0), pady=(2, 0))
    ybar = ttk.Scrollbar(frame, orient='vertical', command=tree.yview)
    ybar.grid(row=0, column=1, sticky='ns')
    xbar = ttk.Scrollbar(frame, orient='horizontal', command=tree.xview)
    xbar.grid(row=1, column=0, sticky='ew')
    tree.configure(yscrollcommand=ybar.set, xscrollcommand=xbar.set)
    return frame, tree


def replace_rows(tree, rows):
    tree.delete(*tree.get_children())
    for index, row in enumerate(rows):
        tree.insert('', 'end', iid=str(index), values=row)


def set_text(widget, text):
    widget.configure(state='normal')
    widget.delete('1.0', 'end')
    widget.insert('1.0', text)
    widget.configure(state='disabled')


class PortalPanel(ctk.CTkFrame):
    def __init__(self, parent, app, source):
        super().__init__(parent, fg_color='transparent')
        self.app, self.source = app, source
        self.search_data = None
        self.detail_data = None
        self.visible_indices = []
        self.applied_place = ''
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        controls = ctk.CTkFrame(self, fg_color='transparent')
        controls.grid(row=0, column=0, sticky='ew', pady=(0, 4))
        controls.grid_columnconfigure(0, weight=3)
        controls.grid_columnconfigure(1, weight=2)
        ctk.CTkLabel(controls, text='Obra / descripci\u00f3n', height=18, anchor='w').grid(row=0, column=0, sticky='w')
        self.term = EntradaTematica(controls, width=180)
        self.term.insert(0, 'campamento' if source == 'INFOBRAS' else 'CAMPAMENTOS')
        self.term.grid(row=1, column=0, sticky='ew', padx=(0, 6))
        ctk.CTkLabel(controls, text='Lugar en la descripci\u00f3n', height=18, anchor='w').grid(row=0, column=1, sticky='w')
        self.place = EntradaTematica(controls, width=150, placeholder_text='Opcional, por ejemplo: Pataz')
        self.place.grid(row=1, column=1, sticky='ew', padx=(0, 6))
        app.inputs.extend([self.term, self.place])
        self.term.bind('<Return>', lambda _event: self.search())
        self.place.bind('<Return>', lambda _event: self.search())
        if source == 'SEACE':
            ctk.CTkLabel(controls, text='A\u00f1o', height=18, anchor='w').grid(row=0, column=2, sticky='w')
            self.year = EntradaTematica(controls, width=75)
            self.year.insert(0, '2023')
            self.year.grid(row=1, column=2, padx=(0, 6))
            self.year.bind('<Return>', lambda _event: self.search())
            app.inputs.append(self.year)
        self.buscar = self.app.button(controls, 'Buscar', self.search, variante='principal')
        self.buscar.grid(row=1, column=3, padx=3)
        self.limpiar = self.app.button(controls, 'Limpiar', self.clear_search)
        self.limpiar.grid(row=1, column=4, padx=3)
        self.scope = TextoAviso(self, text='Escribe una obra o descripci\u00f3n y pulsa Buscar. '
                                'Lugar filtra el texto de la p\u00e1gina recuperada.', height=38, text_color=SECUNDARIO)
        self.scope.grid(row=1, column=0, sticky='ew', pady=(0, 4))

        self.cuerpo = ctk.CTkFrame(self, fg_color='transparent')
        self.cuerpo.grid(row=2, column=0, sticky='nsew')
        self.cuerpo.grid_rowconfigure(0, weight=1)
        self.cuerpo.grid_columnconfigure(0, weight=1)
        self.separador = SeparadorTablas(self.cuerpo)
        self.separador.grid(row=0, column=0, sticky='nsew')
        self.zona_resultados = ctk.CTkFrame(self.separador, width=480, fg_color=PANEL)
        self.zona_documentos = ctk.CTkFrame(self.separador, width=320, fg_color=PANEL)
        for zona in (self.zona_resultados, self.zona_documentos):
            zona.grid_propagate(False)
            zona.grid_columnconfigure(0, weight=1)
            zona.grid_rowconfigure(1, weight=1)
        self.separador.iniciar(self.zona_resultados, self.zona_documentos)
        ctk.CTkLabel(self.zona_resultados, text='Resultados de la consulta', height=22, anchor='w').grid(row=0, column=0, sticky='ew')
        self.documentos_estado = ctk.CTkLabel(self.zona_documentos, text='Documentos: abre una ficha', height=22,
                                             anchor='w', text_color=SECUNDARIO)
        self.documentos_estado.grid(row=0, column=0, sticky='ew')
        cols = [('code', 'C\u00f3digo INFOBRAS', 130), ('name', 'Obra', 620), ('cui', 'CUI', 110)] if source == 'INFOBRAS' else [
            ('code', 'Nomenclatura', 270), ('name', 'Descripci\u00f3n del procedimiento', 450), ('entity', 'Entidad', 240), ('date', 'Publicaci\u00f3n', 130)]
        frame, self.results = table(self.zona_resultados, cols)
        frame.grid(row=1, column=0, sticky='nsew', padx=(0, 2))
        frame, self.documents = table(self.zona_documentos, [('number', 'N.\u00ba', 50), ('name', 'Documento', 420), ('cost', 'Orientaci\u00f3n por t\u00edtulo', 235), ('stage', 'Etapa / formato', 170), ('date', 'Publicaci\u00f3n', 130)], height=4)
        frame.grid(row=1, column=0, sticky='nsew', padx=(2, 0))
        self.results.bind('<<TreeviewSelect>>', self.actualizar_acciones)
        self.documents.bind('<<TreeviewSelect>>', self.actualizar_acciones)

        self.acciones = self.acciones_resultados = actions = FilaAdaptable(self.zona_resultados)
        actions.grid(row=2, column=0, sticky='new')
        self.consultar = actions.agregar(app.button(actions, 'Consultar selecci\u00f3n', self.open_selected))
        if source == 'INFOBRAS':
            self.code = actions.agregar(EntradaTematica(actions, width=92, placeholder_text='C\u00f3digo'))
            self.code.insert(0, '507544')
            app.inputs.append(self.code)
            actions.agregar(app.button(actions, 'Consultar c\u00f3digo', self.open_code))
            self.anterior = actions.agregar(app.button(actions, 'Anterior', lambda: self.page(-1)))
            self.siguiente = actions.agregar(app.button(actions, 'Siguiente', lambda: self.page(1)))
        else:
            self.piloto = actions.agregar(app.button(actions, 'Seleccionar caso piloto', self.select_pilot))
        self.boton_ficha = actions.agregar(app.button(actions, 'Ver ficha', self.alternar_ficha, registrar=False))
        self.acciones_documentos = actions = FilaAdaptable(self.zona_documentos)
        actions.grid(row=2, column=0, sticky='new')
        self.descargar = actions.agregar(app.button(actions, 'Descargar', self.download, variante='principal'))
        self.continuar = actions.agregar(app.button(actions, 'Descargar y procesar', lambda: self.download(procesar=True), variante='principal'))
        self.exportar = actions.agregar(app.button(actions, 'Exportar ficha', self.export))
        self.filtro_documentos = actions.agregar(MenuTematico(actions, values=list(FILTROS_DOCUMENTOS), width=200,
            command=lambda _: self.filtrar_documentos()))
        self.filtro_documentos.set('Todos')
        app.inputs.append(self.filtro_documentos)
        self.guia_documentos = MenuTematico(controls, values=list(AYUDAS_DOCUMENTOS), width=150,
                                           command=self.mostrar_ayuda_documentos)
        self.guia_documentos.set('Gu\u00eda de documentos')
        self.guia_documentos.grid(row=1, column=5, padx=(6, 0))
        self.acciones_resultados.al_distribuir = self._igualar_acciones
        self.acciones_documentos.al_distribuir = self._igualar_acciones
        self.ficha_frame = SeccionAuxiliar(self.cuerpo, lambda: None, width=300, fg_color=PANEL, border_width=1, border_color=BORDE)
        self.ficha_frame.grid(row=0, column=1, sticky='nsew', padx=(8, 0))
        self.ficha_frame.grid_propagate(False)
        self.ficha_frame.grid_columnconfigure(0, weight=1)
        self.ficha_frame.grid_rowconfigure(0, weight=1)
        self.ficha_frame.grid_rowconfigure(1, weight=1)
        self.info = ctk.CTkTextbox(self.ficha_frame, wrap='word', fg_color=FONDO, border_width=1, border_color=BORDE)
        self.info.grid(row=0, column=0, sticky='nsew', padx=6, pady=6)
        set_text(self.info, 'Seleccione un resultado para ver su ficha y documentos.' +
                 ('\nCaso de referencia: campamentos de Lomas de Ilo, c\u00f3digo 507544.' if source == 'INFOBRAS' else '\nCaso de referencia: ' + PILOT + '. Busque CAMPAMENTOS en 2023.'))
        self.recorrido = TextoAviso(self.ficha_frame, text='', text_color=SECUNDARIO)
        self.recorrido.grid(row=1, column=0, sticky='nsew', padx=6, pady=6)
        self.ficha_frame.grid_remove()

    def _igualar_acciones(self):
        alto = max(self.acciones_resultados.winfo_reqheight(), self.acciones_documentos.winfo_reqheight())
        for zona in (self.zona_resultados, self.zona_documentos):
            zona.grid_rowconfigure(2, minsize=alto)

    def alternar_ficha(self):
        if self.ficha_frame.winfo_manager():
            self.ficha_frame.grid_remove()
            self.boton_ficha.configure(text='Ver ficha')
        else:
            self.ficha_frame.grid()
            self.boton_ficha.configure(text='Cerrar ficha')

    def mostrar_ayuda_documentos(self, tipo):
        if self.app.busy:
            return
        documentos = self.detail_data.get('documentos', []) if self.detail_data is not None else None
        self.app.notice(texto_ayuda_documentos(tipo, documentos))

    def actualizar_acciones(self, _event=None):
        def estado(disponible):
            return 'normal' if disponible and not self.app.busy else 'disabled'

        self.consultar.configure(state=estado(self.results.selection()))
        self.descargar.configure(state=estado(self.documents.selection() and self.detail_data))
        self.exportar.configure(state=estado(self.detail_data))
        self.filtro_documentos.configure(state=estado(self.detail_data))
        datos = self.search_data or {}
        registros = [datos['registros'][i] for i in self.visible_indices] if datos else []
        if self.source == 'INFOBRAS':
            pagina = datos.get('pagina', 1)
            self.anterior.configure(state=estado(pagina > 1))
            self.siguiente.configure(state=estado(pagina * 20 < datos.get('total', 0)))
        else:
            self.piloto.configure(state=estado(sum(r.get('nomenclatura') == PILOT for r in registros) == 1))

        if hasattr(self, 'continuar'):
            self.continuar.configure(state=estado(self.documents.selection() and self.detail_data))
        self.actualizar_recorrido()

    def actualizar_recorrido(self):
        if not hasattr(self, 'recorrido'):
            return
        if not self.detail_data:
            texto = 'Paso 1 · Busca y abre una obra o procedimiento para consultar sus documentos.'
        else:
            detalle = self.detail_data
            obra = detalle.get('obra', {})
            procedimiento = detalle.get('procedimiento', {})
            referencia = (obra.get('nombre') or procedimiento.get('nomenclatura')
                          or detalle.get('asunto') or 'Sin referencia registrada')
            seleccion = self.documents.selection()
            documento = (self.visible_docs[int(seleccion[0])]
                         if seleccion and int(seleccion[0]) < len(self.visible_docs) else None)
            texto = f'Paso 1 · {self.source} · Referencia: {referencia[:160]}'
            if documento:
                nombre = documento.get('documento') or documento.get('nombre') or 'Sin nombre'
                orientacion = orientar_documento(documento)
                texto += f'\nDocumento seleccionado: {nombre[:120]}. {orientacion["etiqueta"]}.'
                texto += '\nSolo título; contenido no verificado. ' + orientacion['motivo']
                texto += '\nSiguiente: descarga y revisa el PDF antes de usar un precio.'
            else:
                texto += '\nOrientación solo por título; contenido no verificado. '
                texto += 'Selecciona un documento para ver el motivo y continuar.'
        self.recorrido.configure(text=texto)

    def search(self):
        if self.app.busy:
            return
        lugar = self.place.get().strip()
        term = self.term.get().strip()
        if not term:
            return self.app.notice('Ingrese un término de búsqueda.')
        if self.source == 'INFOBRAS':
            job = lambda: self.app.service.search_infobras(term)
        else:
            try:
                year = int(self.year.get())
                self.app.service._check_year(year)
            except ValueError:
                return self.app.notice('Ingrese un año válido desde 2000 hasta el año actual.')
            job = lambda: self.app.service.search_seace(term, year)
        self.app.run_task('Buscando en ' + self.source + '…', job, lambda data: self.show_search(data, lugar=lugar))

    def clear_search(self):
        if self.app.busy:
            return
        self.term.delete(0, 'end')
        self.place.delete(0, 'end')
        if self.source == 'SEACE':
            self.year.delete(0, 'end')
        self.search_data = None
        self.visible_indices = []
        self.applied_place = ''
        replace_rows(self.results, [])
        self.filtro_documentos.set('Todos')
        self.clear_detail()
        self.scope.configure(text='Sin consulta activa. Escribe una obra o descripción y pulsa Buscar. '
                             'Lugar filtra el texto de la página recuperada.')
        self.app.status.configure(text='Filtros y resultados limpiados. El historial guardado se conserva.',
                                  text_color=SECUNDARIO)
        self.actualizar_acciones()
        self.term.focus_set()

    def clear_detail(self):
        self.detail_data = None
        self.filtrar_documentos()
        set_text(self.info, 'Consulte una ficha para ver el detalle.')


    def show_search(self, data, saved=False, lugar=''):
        saved = saved or data.get('desde_historial', False)
        self.search_data = data
        self.applied_place = lugar
        self.visible_indices = indices_por_lugar(data['registros'], self.source, lugar)
        # Los controles muestran la consulta ejecutada, no un borrador posterior.
        for widget, value in [(self.term, data['termino']), (self.place, lugar)]:
            widget.delete(0, 'end')
            widget.insert(0, value)
        if self.source == 'SEACE':
            self.year.delete(0, 'end')
            self.year.insert(0, str(data['anio']))
        self.clear_detail()
        # El iid conserva el índice original, incluso cuando se ocultan filas.
        self.results.delete(*self.results.get_children())
        for index in self.visible_indices:
            r = data['registros'][index]
            values = ((r.get('Codigo'), r.get('NombreObra'), r.get('CUI'))
                      if self.source == 'INFOBRAS' else
                      (r['nomenclatura'], r['descripcion'], r['entidad'], r['publicado_en']))
            self.results.insert('', 'end', iid=str(index), values=values)
        self.actualizar_acciones()
        self.scope.configure(text=resumen_busqueda(data, len(self.visible_indices), lugar, saved))
        if not self.visible_indices:
            set_text(self.info, 'No hay coincidencias en la página consultada con estos filtros. '
                     'Cambie el lugar o el término; INFOBRAS permite consultar otras páginas. '
                     'Esto no confirma que no existan coincidencias en el portal.')
        aviso = f"{data['aviso']} " if data.get('desde_historial') else ''
        self.app.status.configure(text_color=DISPONIBLE, text=f"{aviso}{len(self.visible_indices)} visibles de "
                                  f"{len(data['registros'])} recuperados. Consulta "
                                  f"{'recuperada' if saved else 'guardada'} · {data['extraido_en']}")

    def page(self, delta):
        if not self.search_data:
            return self.app.notice('Realice primero una búsqueda.')
        if self.app.busy:
            return
        data = self.search_data
        lugar = self.applied_place
        page = data['pagina'] + delta
        if page < 1 or (page - 1) * 20 >= data['total']:
            return self.app.notice('No hay otra página en esa dirección.')
        self.app.run_task('Consultando página…', lambda: self.app.service.search_infobras(data['termino'], page),
                          lambda result: self.show_search(result, lugar=lugar))

    def open_code(self):
        code = self.code.get().strip()
        if not code.isdigit():
            return self.app.notice('Ingrese un código INFOBRAS numérico.')
        self.app.run_task('Consultando ficha y documentos…', lambda: self.app.service.detail_infobras(code), self.show_detail)

    def open_selected(self):
        selected = self.results.selection()
        if not selected or self.search_data is None:
            return self.app.notice('Seleccione una fila de resultados.')
        row = self.search_data['registros'][int(selected[0])]
        if self.source == 'INFOBRAS':
            code = str(row['Codigo'])
            job = lambda: self.app.service.detail_infobras(code)
        else:
            search = self.search_data
            job = lambda: self.app.service.detail_seace(search, row)
        self.app.run_task('Abriendo ficha y verificando la selección…', job, self.show_detail)

    def select_pilot(self):
        if self.search_data:
            matches = [i for i in self.visible_indices
                       if self.search_data['registros'][i].get('nomenclatura') == PILOT]
            if len(matches) == 1:
                self.results.selection_set(str(matches[0]))
                self.results.see(str(matches[0]))
                return self.open_selected()
        self.app.notice('Busque CAMPAMENTOS, año 2023. El caso piloto debe aparecer una sola vez entre los resultados visibles; revise también el filtro de lugar.')

    def show_detail(self, data, saved=False):
        if saved:
            # La ficha del historial no pertenece a la búsqueda que estaba visible.
            self.search_data = None
            self.visible_indices = []
            self.applied_place = ''
            replace_rows(self.results, [])
            for widget, value in [(self.term, data.get('termino', '')), (self.place, '')]:
                widget.delete(0, 'end')
                widget.insert(0, value)
            if self.source == 'SEACE':
                self.year.delete(0, 'end')
                self.year.insert(0, str(data.get('anio', '')))
        self.detail_data = data
        if self.source == 'INFOBRAS':
            r = data['obra']
            text = f"{r['nombre']}\nCódigo: {r['codigo_fuente']} · CUI: {r.get('cui') or 'Sin dato'}\nEntidad: {r.get('entidad') or 'Sin dato'}\nUbicación: {r.get('ubicacion') or 'Sin dato'}\nMonto publicado: {r.get('monto_aprobacion_texto') or 'Sin dato'} · Aprobación: {r.get('fecha_aprobacion_texto') or 'Sin dato'}\nFuente: {r['url']}"
        else:
            r = data['procedimiento']
            text = f"{r['nomenclatura']}\n{r['descripcion']}\nEntidad: {r['entidad']}\nMonto publicado: {r.get('monto_texto') or 'Sin dato'} {r.get('moneda') or ''} · Publicación: {r.get('publicado_en') or 'Sin dato'}\nFuente: {data['url_busqueda']}\nAlcance: primera página de documentos."
        text += '\nEste monto corresponde a la referencia publicada; no es una estimación de su proyecto.'
        if data.get('aviso'):
            text += '\n' + data['aviso']
        set_text(self.info, text)
        docs = data['documentos']
        self.filtrar_documentos()
        if self.search_data is None:
            self.scope.configure(text=f"{'GUARDADO · ' if saved else ''}Ficha: {data['asunto']} · {data['extraido_en']}")
        self.app.status.configure(text=f"Ficha {'recuperada' if saved else 'guardada'} · {len(docs)} documentos listados." + (' ' + data.get('aviso', '') if data.get('aviso') else ''))

    def filtrar_documentos(self):
        seleccion = self.documents.selection()
        anterior = None
        misma_ficha = getattr(self, '_detalle_documentos', None) is self.detail_data
        if misma_ficha and seleccion:
            indice = int(seleccion[0])
            if indice < len(getattr(self, 'visible_docs', [])):
                anterior = self.visible_docs[indice]
        docs = self.detail_data['documentos'] if self.detail_data else []
        orientados = documentos_orientados(docs, self.filtro_documentos.get())
        self.visible_docs = [doc for doc, _ in orientados]
        self._detalle_documentos = self.detail_data
        replace_rows(self.documents, [
            (doc.get('numero', i + 1), doc.get('documento') or doc.get('nombre') or 'Sin nombre',
             orientacion['etiqueta'], doc.get('etapa', doc.get('extension', '')),
             doc.get('publicado_en', ''))
            for i, (doc, orientacion) in enumerate(orientados)
        ])
        if anterior is not None:
            for indice, doc in enumerate(self.visible_docs):
                if doc is anterior:
                    self.documents.selection_set(str(indice))
                    self.documents.see(str(indice))
                    break
        if self.detail_data:
            mensaje = f'{len(self.visible_docs)} de {len(docs)} documentos'
            if not self.visible_docs:
                mensaje += ' · Sin coincidencias; elige Todos'
        else:
            mensaje = 'Abre una ficha para ver sus documentos'
        self.documentos_estado.configure(text=mensaje)
        self.actualizar_acciones()

    def download(self, procesar=False):
        selected = self.documents.selection()
        if not selected or self.detail_data is None:
            return self.app.notice('Seleccione un documento de la ficha.')
        detail = self.detail_data
        doc = self.visible_docs[int(selected[0])]
        self.app.run_task('Descargando y registrando procedencia…', lambda: self.app.service.download(detail, doc),
                          lambda data: self.app.download_complete(data, procesar=procesar))

    def export(self):
        if self.detail_data is None:
            return self.app.notice('Consulte primero una ficha.')
        path = filedialog.asksaveasfilename(parent=self, title='Exportar ficha y fuentes', defaultextension='.json', initialfile=f'ficha_{self.source.lower()}.json', filetypes=[('JSON', '*.json')])
        if path:
            try:
                Path(path).write_text(json.dumps(self.detail_data, ensure_ascii=False, indent=2), encoding='utf-8')
                self.app.status.configure(text='Ficha exportada: ' + path)
            except OSError as error:
                self.app.show_error(error)


class ReferencesApp(ctk.CTk):
    def __init__(self, settings, service=None):
        configurar_customtkinter()
        super().__init__(fg_color=FONDO)
        self.settings = settings
        self.service = service or ReferencesService(settings)
        self.buttons, self.inputs = [], []
        self.events = queue.Queue()
        self.busy = False
        self._ultimo_error = None
        self._tarea_etiqueta = None
        self.last_download = None
        self.origenes_documento = {}
        self.title('Ceniteg | Referencias de obras civiles')
        ajustar_limites_ventana(self, inicial=True)
        self.bind('<Configure>', lambda evento: ajustar_limites_ventana(self) if evento.widget is self else None, add='+')
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        aplicar_tema(self)
        self.header = header = ctk.CTkFrame(self, fg_color=ENCABEZADO, corner_radius=0)
        header.grid(row=0, column=0, sticky='ew')
        marca = ctk.CTkFrame(header, fg_color='transparent')
        marca.pack(side='left', padx=22, pady=8)
        ctk.CTkLabel(marca, text='CENITEG', text_color=CONTRASTE,
                     font=ctk.CTkFont(family=FUENTE, size=24, weight='bold')).pack(anchor='w')
        ctk.CTkLabel(marca, text='Referencias civiles y estimaci\u00f3n de costos', text_color=SUPERFICIE,
                     font=ctk.CTkFont(family=FUENTE, size=12)).pack(anchor='w')
        self.button(header, 'Abrir carpeta de datos', lambda: self.open_path(settings.data_dir)).pack(
            side='right', padx=22, pady=10)
        self.tabs = NavegacionLateral(self)
        self.tabs.grid(row=1, column=0, sticky='nsew')
        self.tabs.area.grid_configure(pady=(10, 8))
        self.panels = {}
        for source in ('INFOBRAS', 'SEACE'):
            tab = self.tabs.add(source)
            panel = PortalPanel(tab, self, source)
            panel.pack(fill='both', expand=True, padx=12, pady=4)
            self.panels[source] = panel
        self._build_history(self.tabs.add('Guardados'))
        from .procesamiento_panel import ProcesamientoPanel
        self.processing = ProcesamientoPanel(self.tabs.add('Procesar PDFs'), self)
        self.processing.pack(fill='both', expand=True, padx=12, pady=4)
        from costeo_mvp.app import CosteoPanel
        from .estimacion_partidas import EstimacionPartidas
        costeo = CosteoPanel(self.tabs.add('Estimador'), text_style=estilo_texto())
        costeo.pack(fill='both', expand=True)
        self.estimacion_partidas = EstimacionPartidas(costeo.tabs, self)
        costeo.tabs.add(self.estimacion_partidas, text='Por partidas')
        self.footer = footer = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=0,
                                              border_width=1, border_color=BORDE)
        footer.grid(row=2, column=0, sticky='ew')
        footer.grid_columnconfigure(0, weight=1)
        self.status = ctk.CTkLabel(footer, text='Listo', anchor='w', wraplength=600, text_color=SECUNDARIO)
        self.status.grid(row=0, column=0, sticky='w', padx=18, pady=6)
        self.button(footer, 'Abrir última descarga', self.open_last_download).grid(row=0, column=1, padx=5)
        self.boton_ultimo_error = self.button(
            footer, 'Ver último error', self.ver_ultimo_error, registrar=False,
        )
        self.boton_ultimo_error.grid(row=0, column=2, padx=(5, 18), pady=6)
        self.boton_ultimo_error.configure(state='disabled')
        self.progress = ctk.CTkProgressBar(footer, mode='indeterminate', height=4, fg_color=BORDE, progress_color=ACENTO)
        self.progress.grid(row=1, column=0, columnspan=3, sticky='ew', padx=18, pady=(0, 6))
        self.progress.grid_remove()
        self.refresh_history()
        self.actualizar_acciones()
        self.after(100, self._poll)
        self.protocol('WM_DELETE_WINDOW', self._close)

    def button(self, parent, text, command, *, variante='secundaria', registrar=True):
        fondo, hover = {
            'principal': (ACCION, ACCION_HOVER),
            'secundaria': (SUPERFICIE, SELECCION),
            'peligro': (PANEL, SUPERFICIE),
        }[variante]
        widget = BotonAccion(parent, text=text, command=command, height=36,
                               width=90, corner_radius=8, fg_color=fondo, hover_color=hover,
                               text_color={'principal': CONTRASTE, 'peligro': ERROR}.get(variante, TEXTO),
                               text_color_disabled=TEXTO_DESHABILITADO,
                               font=ctk.CTkFont(family=FUENTE, size=13))
        if registrar:
            self.buttons.append(widget)
        return widget

    def _build_history(self, parent):
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(1, weight=5)
        parent.grid_rowconfigure(3, weight=2)
        ctk.CTkLabel(parent, text='Consultas y descargas reales guardadas en este equipo. Reabrir una consulta no requiere Internet.', anchor='w').grid(row=0, column=0, sticky='ew', padx=8, pady=8)
        frame, self.history = table(parent, [('source', 'Fuente', 100), ('kind', 'Tipo', 100), ('subject', 'Referencia / búsqueda', 540), ('date', 'Fecha de consulta (UTC)', 230)], height=5)
        frame.grid(row=1, column=0, sticky='nsew', padx=8)
        bar = FilaAdaptable(parent)
        bar.grid(row=2, column=0, sticky='ew', padx=8, pady=4)
        bar.agregar(self.button(bar, 'Actualizar historial', self.refresh_history))
        self.reabrir = self.button(bar, 'Reabrir selección', self.reopen, variante='principal')
        bar.agregar(self.reabrir)
        self.procesar_guardado = self.button(bar, 'Procesar descarga', self.process_saved)
        bar.agregar(self.procesar_guardado)
        self.eliminar_guardado = self.button(bar, 'Eliminar descarga', self.delete_saved_download, variante='peligro')
        bar.agregar(self.eliminar_guardado)
        self.historial_estado = ctk.CTkLabel(bar, text_color=SECUNDARIO)
        bar.agregar(self.historial_estado)
        self.history_text = ctk.CTkTextbox(parent, height=90, wrap='word', fg_color=FONDO, border_color=BORDE, border_width=1, padx=10, pady=8)
        self.history_text.grid(row=3, column=0, sticky='nsew', padx=8, pady=(0, 8))
        self.history.bind('<<TreeviewSelect>>', self.show_history_payload)
        self.history.bind('<<TreeviewSelect>>', self.actualizar_acciones_historial, add='+')

    def refresh_history(self):
        self.history_rows = self.service.store.recent()
        replace_rows(self.history, [(r['source'], r['kind'], r['subject'], r['created_at']) for r in self.history_rows])
        self.historial_estado.configure(text=f'{len(self.history_rows)} registros')
        set_text(self.history_text, 'Selecciona un registro para ver el detalle.' if self.history_rows
                 else 'Aún no hay registros. Busca una obra o descarga un documento para empezar.')
        self.actualizar_acciones_historial()

    def actualizar_acciones_historial(self, _event=None):
        seleccion = self.history.selection()
        fila = self.history_rows[int(seleccion[0])] if seleccion else None
        self.reabrir.configure(state='normal' if fila and not self.busy else 'disabled')
        estado = 'normal' if fila and fila['kind'] == 'descarga' and not self.busy else 'disabled'
        self.procesar_guardado.configure(state=estado)
        self.eliminar_guardado.configure(state=estado)

    def history_payload(self):
        selected = self.history.selection()
        if not selected:
            raise ValueError('Seleccione una consulta o descarga del historial.')
        return self.service.store.get(self.history_rows[int(selected[0])]['id'])

    def show_history_payload(self, _event=None):
        try:
            payload = self.history_payload()
            lines = [payload['asunto'], '', 'Fuente: ' + payload['fuente'],
                     'Guardado el (UTC): ' + payload['extraido_en']]
            if payload['tipo'] == 'busqueda':
                lines += [f"Resultados guardados: {len(payload['registros'])}",
                          'Término: ' + payload['termino'],
                          'Use Reabrir selección para consultar esta lista sin conexión.']
            elif payload['tipo'] == 'ficha':
                row = payload.get('obra', payload.get('procedimiento', {}))
                lines += ['Entidad: ' + str(row.get('entidad') or 'Sin dato'),
                          'Monto publicado: ' + str(row.get('monto_aprobacion_texto', row.get('monto_texto')) or 'Sin dato'),
                          'El monto publicado no es una estimación para un proyecto nuevo.',
                          '', f"Documentos listados: {len(payload['documentos'])}"]
                lines += ['• ' + d.get('documento', d.get('nombre', 'Documento')) for d in payload['documentos']]
                lines += ['', 'Reabrir selección permite ver la ficha guardada. Descargar requiere Internet.']
            else:
                info = payload['descarga']
                lines += ['Documento: ' + info['documento'],
                          f"Tamaño: {info['tamanio_bytes']:,} bytes", 'Archivo: ' + info['ruta_local'],
                          'Procedencia: conservada en el JSON junto al archivo.',
                          'Huella SHA-256: ' + info['sha256'],
                          '', 'Reabrir selección abre el archivo local.']
            set_text(self.history_text, '\n'.join(lines))
        except ValueError:
            set_text(self.history_text, 'Seleccione un registro.')

    def reopen(self):
        try:
            data = self.history_payload()
            if data['tipo'] == 'descarga':
                self.last_download = Path(data['descarga']['ruta_local'])
                return self.open_last_download()
            panel = self.panels[data['fuente']]
            self.tabs.set(data['fuente'])
            if data['tipo'] == 'busqueda':
                panel.show_search(data, saved=True)
            else:
                panel.show_detail(data, saved=True)
        except (OSError, ValueError) as error:
            self.show_error(error)

    def process_saved(self):
        try:
            data = self.history_payload()
            if data['tipo'] != 'descarga':
                return self.notice('Seleccione una descarga del historial para procesar su PDF.')
            self.processing.procesar_descarga(data)
        except (OSError, ValueError) as error:
            self.show_error(error)

    def delete_saved_download(self):
        try:
            data = self.history_payload()
            if data['tipo'] != 'descarga':
                return self.notice('Selecciona una descarga del historial.')
        except ValueError as error:
            return self.notice(str(error))
        info = data['descarga']
        if not messagebox.askyesno(
            'Eliminar descarga',
            f"¿Eliminar «{info['documento']}» de este equipo?\n\n"
            'También se eliminarán sus hallazgos y datos guardados asociados.',
            parent=self,
        ):
            return
        self.run_task('Eliminando descarga…',
                      lambda: GestionDescargas(self.settings).eliminar(info['ruta_local']),
                      self.download_deleted)

    def download_deleted(self, resultado):
        if self.last_download and not self.last_download.is_file():
            self.last_download = None
        self.processing.actualizar()
        self.status.configure(text='Descarga eliminada y lista actualizada.', text_color=DISPONIBLE)
        if resultado.avisos:
            self.notice('\n'.join(resultado.avisos))

    def run_task(self, label, job, complete):
        if self.busy:
            return
        self.busy = True
        self._tarea_etiqueta = label
        for widget in self.buttons + self.inputs:
            widget.configure(state='disabled')
        self.status.configure(text=label, text_color=ACENTO)
        self.actualizar_acciones()
        self.progress.grid()
        self.progress.start()

        def work():
            try:
                self.events.put((True, job(), complete))
            except Exception as error:
                logging.exception('Fallo en consulta de referencias')
                self.events.put((False, error, complete))
        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        try:
            ok, result, complete = self.events.get_nowait()
        except queue.Empty:
            pass
        else:
            operacion = getattr(self, '_tarea_etiqueta', None)
            self._tarea_etiqueta = None
            self.busy = False
            self.progress.stop()
            self.progress.grid_remove()
            for widget in self.buttons + self.inputs:
                widget.configure(state='normal')
            try:
                if ok:
                    complete(result)
                    self.refresh_history()
                else:
                    self.show_error(result, operacion=operacion)
            except Exception as error:
                logging.exception('Fallo mostrando el resultado')
                self.show_error(error, operacion=operacion, fase='presentacion')
            finally:
                self.actualizar_acciones()
        self.after(100, self._poll)

    def actualizar_acciones(self):
        for panel in self.panels.values():
            panel.actualizar_acciones()
        self.actualizar_acciones_historial()
        self.processing.actualizar_acciones()

    def recordar_origen_documento(self, data):
        ruta = data.get('descarga', {}).get('ruta_local')
        if ruta and data.get('referencia'):
            self.origenes_documento[str(Path(ruta).resolve())] = data

    def volver_origen_documento(self, documento):
        if self.busy:
            return
        data = None
        for clave in ('ruta_local', 'archivo_origen'):
            ruta = documento.get(clave) if documento else None
            if ruta:
                data = self.origenes_documento.get(str(Path(ruta).resolve()))
                if data:
                    break
        if not data:
            self.tabs.set('Guardados')
            self.status.configure(text='No hay una ficha de origen disponible para este documento. '
                                  'Selecciona su registro en Guardados.', text_color=SECUNDARIO)
            return
        fuente = data.get('fuente')
        if fuente not in self.panels:
            return self.notice('La fuente del documento no tiene una pantalla de consulta.')
        panel = self.panels[fuente]
        # Una ficha recuperada no debe quedar bajo el resumen de otra búsqueda.
        panel.clear_search()
        panel.show_detail(data['referencia'], saved=True)
        esperado = data.get('documento', {})
        for index, doc in enumerate(panel.visible_docs):
            if doc == esperado:
                panel.documents.selection_set(str(index))
                panel.documents.see(str(index))
                break
        panel.actualizar_acciones()
        self.tabs.set(fuente)

    def download_complete(self, data, procesar=False):
        info = data['descarga']
        self.last_download = Path(info['ruta_local'])
        self.recordar_origen_documento(data)
        self.status.configure(text_color=DISPONIBLE, text=f"Descargado: {info['documento']} · {info['tamanio_bytes']:,} bytes. Archivo, procedencia y huella SHA-256 guardados.")
        if procesar or self.processing.automatico.get():
            self.processing.procesar_descarga(data)

    def open_last_download(self):
        if self.last_download is None:
            return self.notice('Descargue un documento o seleccione una descarga en Guardados.')
        self.open_path(self.last_download)

    def open_path(self, path):
        try:
            if not Path(path).exists():
                raise FileNotFoundError(f'El archivo ya no está en la ubicación guardada: {path}')
            os.startfile(str(path))
        except (OSError, ValueError, TypeError) as error:
            self.show_error(error, operacion='Abrir archivo o carpeta')

    def notice(self, text):
        messagebox.showinfo('Referencias civiles', text, parent=self)

    def show_error(self, error, *, operacion=None, fase='ejecucion'):
        self._ultimo_error = presentar_error(error, operacion=operacion, fase=fase)
        self.status.configure(text=self._ultimo_error['titulo'] + '. Consulta Ver último error.', text_color=ERROR)
        self.boton_ultimo_error.configure(state='normal')
        self.ver_ultimo_error()

    def ver_ultimo_error(self):
        informacion = getattr(self, '_ultimo_error', None)
        if informacion is None:
            return
        dialogo = DialogoError(self, dict(informacion))
        self.wait_window(dialogo)

    def ir_a_recuperacion(self, destino):
        if self.busy:
            return
        if destino == 'Guardados':
            self.tabs.set('Guardados')
        elif destino == 'Biblioteca':
            self.tabs.set('Procesar PDFs')
            self.processing.documentos_frame.grid()
            self.processing.boton_documentos.configure(text='Ocultar biblioteca')
        else:
            return
        self.status.configure(text='Revisa los registros disponibles antes de repetir la operación.',
                              text_color=SECUNDARIO)

    def _close(self):
        if self.busy:
            return self.notice('Hay una consulta o descarga en curso. Espere a que termine antes de cerrar.')
        self.destroy()
