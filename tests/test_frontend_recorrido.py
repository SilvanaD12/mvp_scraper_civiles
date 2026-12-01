"""Pruebas del recorrido con controles simulados, sin red ni ventana Tk."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
import unicodedata

RAIZ = Path(__file__).resolve().parents[1]


def cargar(nombre, clases):
    archivo = RAIZ / "sistema_costos/ui" / nombre
    arbol = ast.parse(archivo.read_text(encoding="utf-8"))
    nodos = []
    for n in arbol.body:
        if isinstance(n, ast.FunctionDef):
            nodos.append(n)
        if isinstance(n, ast.ClassDef) and n.name in clases:
            n.bases = [ast.Name(id="object", ctx=ast.Load())]
            nodos.append(n)
    entorno = dict(Path=Path, unicodedata=unicodedata, DISPONIBLE="verde",
                   SECUNDARIO="gris", PILOT="piloto")
    exec(compile(ast.fix_missing_locations(ast.Module(body=nodos, type_ignores=[])),
                 str(archivo), "exec"), entorno)
    return entorno


REF = cargar("references_app.py", {"PortalPanel", "ReferencesApp"})
PROC = cargar("procesamiento_panel.py", {"ProcesamientoPanel"})
EST = cargar("estimacion_partidas.py", {"EstimacionPartidas"})


def instancia(entorno, nombre):
    return object.__new__(entorno[nombre])


class Campo:
    def __init__(self, valor=""):
        self.valor = valor
        self.config = {}

    def get(self):
        return self.valor

    def set(self, value):
        self.valor = value

    def configure(self, **kwargs):
        self.config.update(kwargs)


class Tabla:
    def __init__(self, filas=(), seleccion=()):
        self.filas = set(filas)
        self.elegida = seleccion

    def selection(self):
        return self.elegida

    def exists(self, iid):
        return iid in self.filas

    def selection_set(self, iid):
        if not self.exists(iid):
            raise AssertionError("Fila no disponible")
        self.elegida = (iid,)

    def selection_remove(self, *ids):
        self.elegida = tuple(iid for iid in self.elegida if iid not in ids)

    def see(self, iid):
        if not self.exists(iid):
            raise AssertionError("Fila no disponible")


def app():
    return SimpleNamespace(busy=False, tabs=Mock(), notice=Mock(),
                           status=Campo(), run_task=Mock())


class RecorridoTest(unittest.TestCase):
    def test_portal_sin_ficha_indica_primer_paso(self):
        p = instancia(REF, "PortalPanel")
        p.detail_data = None
        p.recorrido = Campo()
        p.actualizar_recorrido()
        self.assertIn("Paso 1", p.recorrido.config["text"])

    def test_portal_muestra_documento_real_seleccionado(self):
        p = instancia(REF, "PortalPanel")
        p.source = "INFOBRAS"
        p.detail_data = {"obra": {"nombre": "Obra de prueba"}}
        p.documents = Tabla(["0", "1"], ("1",))
        p.visible_docs = [{"nombre": "Otro.pdf"}, {"nombre": "Presupuesto.pdf"}]
        p.recorrido = Campo()
        p.actualizar_recorrido()
        self.assertIn("Presupuesto.pdf", p.recorrido.config["text"])
        self.assertNotIn("Otro.pdf", p.recorrido.config["text"])
        self.assertIn("Obra de prueba", p.recorrido.config["text"])

    def test_descargar_y_procesar_captura_documento_y_solicitud(self):
        p = instancia(REF, "PortalPanel")
        p.app = app()
        p.app.service = Mock()
        p.app.download_complete = Mock()
        p.detail_data = {"asunto": "Obra A"}
        doc = {"nombre": "A.pdf"}
        p.visible_docs = [doc]
        p.documents = Tabla(["0"], ("0",))
        p.download(procesar=True)
        _, job, complete = p.app.run_task.call_args.args
        p.visible_docs = [{"nombre": "B.pdf"}]
        job()
        p.app.service.download.assert_called_once_with(p.detail_data, doc)
        complete({"descarga": {}})
        p.app.download_complete.assert_called_once_with({"descarga": {}}, procesar=True)

    def test_descarga_sin_documento_no_inicia_trabajo(self):
        p = instancia(REF, "PortalPanel")
        p.app = app()
        p.detail_data = {}
        p.documents = Tabla()
        p.download(procesar=True)
        p.app.run_task.assert_not_called()

    def test_accion_explicita_procesa_aunque_automatico_este_apagado(self):
        a = instancia(REF, "ReferencesApp")
        a.processing = SimpleNamespace(automatico=Campo(0), procesar_descarga=Mock())
        a.status = Campo()
        a.origenes_documento = {}
        data = {"fuente": "INFOBRAS", "referencia": {"obra": {}},
                "descarga": {"ruta_local": "/tmp/a.pdf", "documento": "A.pdf",
                             "tamanio_bytes": 10}}
        a.download_complete(data, procesar=True)
        a.processing.procesar_descarga.assert_called_once_with(data)
        self.assertEqual(a.processing.automatico.get(), 0)
        self.assertEqual(a.origenes_documento[str(Path("/tmp/a.pdf").resolve())], data)

    def test_descarga_simple_respeta_automatico_apagado(self):
        a = instancia(REF, "ReferencesApp")
        a.processing = SimpleNamespace(automatico=Campo(0), procesar_descarga=Mock())
        a.status = Campo()
        a.origenes_documento = {}
        a.download_complete({"descarga": {"ruta_local": "/tmp/a.pdf",
                            "documento": "A.pdf", "tamanio_bytes": 10}})
        a.processing.procesar_descarga.assert_not_called()

    def test_origen_desconocido_no_abre_una_ficha_de_otro_documento(self):
        a = instancia(REF, "ReferencesApp")
        a.busy = False
        a.origenes_documento = {}
        a.tabs = Mock()
        a.status = Campo()
        a.volver_origen_documento({"ruta_local": "/tmp/no-vinculado.pdf"})
        a.tabs.set.assert_called_once_with("Guardados")

    def test_volver_recupera_ficha_y_documento_del_payload(self):
        a = instancia(REF, "ReferencesApp")
        a.busy = False
        doc = {"numero": 2, "nombre": "A.pdf"}
        data = {"fuente": "SEACE", "referencia": {"asunto": "Ficha A"},
                "documento": doc, "descarga": {"ruta_local": "/tmp/a.pdf"}}
        a.origenes_documento = {str(Path("/tmp/a.pdf").resolve()): data}
        p = SimpleNamespace(clear_search=Mock(), show_detail=Mock(),
                            visible_docs=[{"nombre": "Otro.pdf"}, doc],
                            documents=Tabla(["0", "1"]), actualizar_acciones=Mock())
        a.panels = {"SEACE": p}
        a.tabs = Mock()
        a.volver_origen_documento({"ruta_local": "/tmp/a.pdf"})
        p.clear_search.assert_called_once()
        p.show_detail.assert_called_once_with(data["referencia"], saved=True)
        self.assertEqual(p.documents.selection(), ("1",))
        a.tabs.set.assert_called_once_with("SEACE")

    def test_miembro_de_archivo_puede_volver_al_archivo_origen(self):
        a = instancia(REF, "ReferencesApp")
        a.busy = False
        data = {"fuente": "INFOBRAS", "referencia": {"asunto": "Archivo"},
                "documento": {"nombre": "expediente.zip"}}
        a.origenes_documento = {str(Path("/tmp/expediente.zip").resolve()): data}
        p = SimpleNamespace(clear_search=Mock(), show_detail=Mock(),
                            visible_docs=[], actualizar_acciones=Mock())
        a.panels = {"INFOBRAS": p}
        a.tabs = Mock()
        a.volver_origen_documento({"ruta_local": "/tmp/extraido.pdf",
                                 "archivo_origen": "/tmp/expediente.zip"})
        p.show_detail.assert_called_once_with(data["referencia"], saved=True)

    def test_volver_no_cambia_pantallas_si_hay_trabajo(self):
        a = instancia(REF, "ReferencesApp")
        a.busy = True
        a.tabs = Mock()
        a.volver_origen_documento({})
        a.tabs.set.assert_not_called()

    def test_vista_global_no_usa_documento_previamente_seleccionado(self):
        p = instancia(PROC, "ProcesamientoPanel")
        p.app = app()
        p.app.volver_origen_documento = Mock()
        p.actual = {"documento_id": "anterior", "ruta_local": "/tmp/anterior.pdf"}
        p.resultados = Tabla()
        p.consulta = SimpleNamespace(filas={})
        p.ruta_pendiente = None
        p.ambito = Campo("Todos los documentos")
        p.volver_origen()
        p.app.volver_origen_documento.assert_called_once_with(None)

    def test_partida_global_elige_su_documento_no_el_anterior(self):
        p = instancia(PROC, "ProcesamientoPanel")
        p.app = app()
        p.app.volver_origen_documento = Mock()
        p.actual = {"documento_id": "A"}
        correcto = {"documento_id": "B", "ruta_local": "/tmp/b.pdf"}
        p.filas = [p.actual, correcto]
        p.resultados = Tabla(["p1"], ("p1",))
        p.consulta = SimpleNamespace(filas={"p1": {"documento_id": "B"}})
        p.volver_origen()
        p.app.volver_origen_documento.assert_called_once_with(correcto)

    def test_partida_sin_documento_no_usa_origen_anterior(self):
        p = instancia(PROC, "ProcesamientoPanel")
        p.app = app()
        p.app.volver_origen_documento = Mock()
        p.actual = {"documento_id": "A"}
        p.filas = [p.actual]
        p.resultados = Tabla(["p1"], ("p1",))
        p.consulta = SimpleNamespace(filas={"p1": {"id": "p1"}})
        p.volver_origen()
        p.app.volver_origen_documento.assert_not_called()
        p.app.tabs.set.assert_called_once_with("Guardados")

    def test_retorno_a_partida_selecciona_por_id(self):
        p = instancia(PROC, "ProcesamientoPanel")
        p.app = app()
        p.ruta_pendiente = "anterior"
        p.vista, p.ambito = Campo(), Campo()
        p.vaciar_filtros = Mock()
        p.actualizar_resultados = Mock()
        p.resumir_resultado = Mock()
        p.resultados = Tabla(["p1", "p2"])
        p.tabla = Tabla(["anterior"], ("anterior",))
        p.actual = {"documento_id": "anterior"}
        p.volver_a_partida({"id": "p2"})
        self.assertEqual(p.resultados.selection(), ("p2",))
        self.assertEqual(p.tabla.selection(), ())
        self.assertIsNone(p.actual)
        self.assertEqual(p.vista.get(), "Datos guardados")
        self.assertEqual(p.ambito.get(), "Todos los documentos")
        p.app.notice.assert_not_called()

    def test_partida_eliminada_muestra_aviso(self):
        p = instancia(PROC, "ProcesamientoPanel")
        p.app = app()
        p.vista, p.ambito = Campo(), Campo()
        p.vaciar_filtros = Mock()
        p.actualizar_resultados = Mock()
        p.resultados = Tabla()
        p.tabla = Tabla()
        p.volver_a_partida({"id": "eliminada"})
        p.app.notice.assert_called_once()

    def test_volver_sin_partida_conserva_filtros(self):
        p = instancia(PROC, "ProcesamientoPanel")
        p.app = app()
        p.vista = Campo("Hallazgos sin incorporar")
        p.volver_a_partida(None)
        self.assertEqual(p.vista.get(), "Hallazgos sin incorporar")
        p.app.tabs.set.assert_called_once_with("Procesar PDFs")

    def test_estimador_regresa_a_la_partida_elegida(self):
        p = instancia(EST, "EstimacionPartidas")
        p.app = app()
        p.app.processing = SimpleNamespace(volver_a_partida=Mock())
        p.tabla = Tabla(["a", "b"], ("b",))
        p.partidas = {"a": {"id": "a"}, "b": {"id": "b"}}
        p.volver_partidas()
        p.app.processing.volver_a_partida.assert_called_once_with({"id": "b"})

    def test_indicacion_carga_manual_no_hereda_obra_anterior(self):
        p = instancia(PROC, "ProcesamientoPanel")
        p.resumen = Campo()
        p.resultados = Tabla()
        p.consulta = SimpleNamespace(filas={})
        p.ruta_pendiente = Path("/tmp/manual.pdf")
        p.actual = {"nombre": "viejo.pdf"}
        p.actualizar_recorrido()
        self.assertIn("manual.pdf", p.resumen.config["text"])
        self.assertNotIn("viejo", p.resumen.config["text"])



    def test_seleccion_global_quita_documento_ajeno_y_no_reprocesa(self):
        p = instancia(PROC, "ProcesamientoPanel")
        p.ambito = Campo("Todos los documentos")
        p.resultados = Tabla(["partida-manual"], ("partida-manual",))
        p.tabla = Tabla(["acta"], ("acta",))
        p.actual = {"documento_id": "acta"}
        p.ruta_pendiente = Path("/tmp/anterior.pdf")
        p.actualizar_acciones = Mock()
        p.resumir_resultado()
        self.assertEqual(p.tabla.selection(), ())
        self.assertIsNone(p.actual)
        self.assertIsNone(p.ruta_pendiente)
        self.assertEqual(p.resultados.selection(), ("partida-manual",))
        p.actualizar_acciones.assert_called_once()

    def test_seleccion_en_ambito_documento_conserva_documento(self):
        p = instancia(PROC, "ProcesamientoPanel")
        p.ambito = Campo("Documento seleccionado")
        p.resultados = Tabla(["p"], ("p",))
        p.tabla = Tabla(["doc"], ("doc",))
        p.actual = {"documento_id": "doc"}
        p.actualizar_acciones = Mock()
        p.resumir_resultado()
        self.assertEqual(p.tabla.selection(), ("doc",))
        self.assertEqual(p.actual["documento_id"], "doc")

if __name__ == "__main__":
    unittest.main()
