"""Orientación por título y selección de documentos, sin red ni Tk."""
import ast
import copy
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
import unicodedata


def cargar():
    ruta = Path(__file__).resolve().parents[1] / "sistema_costos/ui/references_app.py"
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))
    nodos = []
    for nodo in arbol.body:
        if isinstance(nodo, ast.FunctionDef):
            nodos.append(nodo)
        elif isinstance(nodo, ast.Assign):
            if any(isinstance(n, ast.Name) and n.id == "FILTROS_DOCUMENTOS"
                   for n in nodo.targets):
                nodos.append(nodo)
        elif isinstance(nodo, ast.ClassDef) and nodo.name == "PortalPanel":
            nodo.bases = [ast.Name(id="object", ctx=ast.Load())]
            nodos.append(nodo)
    entorno = {"unicodedata": unicodedata, "DISPONIBLE": "verde", "SECUNDARIO": "gris"}
    exec(compile(ast.fix_missing_locations(ast.Module(body=nodos, type_ignores=[])),
                 str(ruta), "exec"), entorno)
    return entorno


V = cargar()


class Campo:
    def __init__(self, valor=""):
        self.valor = valor
        self.config = {}

    def get(self):
        return self.valor

    def delete(self, *_):
        self.valor = ""

    def insert(self, _, value):
        self.valor = str(value)

    def configure(self, **kwargs):
        self.config.update(kwargs)


class Tabla:
    def __init__(self):
        self.filas = {}
        self.elegida = ()

    def selection(self):
        return self.elegida

    def get_children(self):
        return tuple(self.filas)

    def delete(self, *ids):
        for iid in ids:
            self.filas.pop(iid, None)
        self.elegida = ()

    def insert(self, _, __, iid, values):
        self.filas[iid] = values

    def selection_set(self, iid):
        if iid not in self.filas:
            raise AssertionError("Selección inexistente")
        self.elegida = (iid,)

    def see(self, iid):
        if iid not in self.filas:
            raise AssertionError("Fila oculta")


def panel(docs):
    p = object.__new__(V["PortalPanel"])
    p.detail_data = {"documentos": docs}
    p.documents = Tabla()
    p.filtro_documentos = Campo("Todos")
    p.documentos_estado = Campo()
    p.actualizar_acciones = Mock()
    return p


class OrientacionTest(unittest.TestCase):
    def orientar(self, titulo):
        return V["orientar_documento"]({"nombre": titulo})

    def test_presupuesto_no_se_presenta_como_precio_validado(self):
        o = self.orientar("PRESUPUESTO.pdf")
        self.assertEqual(o["grupo"], "unitarios")
        self.assertIn("Posibles", o["etiqueta"])
        self.assertIn("puede incluir totales", o["motivo"])

    def test_apu_por_palabra_completa(self):
        self.assertEqual(self.orientar("APU-obra.pdf")["grupo"], "unitarios")
        self.assertEqual(self.orientar("Acta Apurimac.pdf")["grupo"], "revisar")

    def test_acentos_y_separadores(self):
        o = self.orientar("ANÁLISIS_DE_PRECIOS_UNITARIOS.pdf")
        self.assertEqual(o["grupo"], "unitarios")

    def test_contrato_advierte_sobre_montos(self):
        o = self.orientar("Contrato firmado.pdf")
        self.assertEqual(o["grupo"], "generales")
        self.assertIn("No utilices un monto general", o["motivo"])

    def test_contratacion_no_se_interpreta_como_contrato(self):
        self.assertEqual(self.orientar("Convocatoria de contratacion.pdf")["grupo"], "revisar")

    def test_valor_referencial_es_orientativo(self):
        o = self.orientar("Valor referencial.pdf")
        self.assertEqual(o["etiqueta"], "Posibles montos generales")

    def test_expediente_es_referencia_amplia(self):
        o = self.orientar("Expediente técnico.zip")
        self.assertEqual(o["grupo"], "amplios")
        self.assertIn("no confirma precios", o["motivo"])

    def test_bases_no_se_presentan_como_ausencia_de_costos(self):
        self.assertEqual(self.orientar("Bases Integradas.pdf")["grupo"], "amplios")

    def test_metrados_no_son_precio_unitario(self):
        self.assertEqual(self.orientar("Metrados.pdf")["grupo"], "amplios")

    def test_nombre_generico_permanece_para_revision(self):
        o = self.orientar("87577268a41.pdf")
        self.assertEqual(o["grupo"], "revisar")
        self.assertIn("no significa", o["motivo"])

    def test_senales_mixtas_no_fuerzan_un_tipo(self):
        o = self.orientar("Contrato y presupuesto.pdf")
        self.assertEqual(o["grupo"], "revisar")
        self.assertIn("mixtas", o["etiqueta"])

    def test_nombre_ausente_y_clave_seace(self):
        self.assertEqual(V["orientar_documento"]({})["grupo"], "revisar")
        self.assertEqual(V["orientar_documento"]({"documento": "APU"})["grupo"], "unitarios")

    def test_todos_incluye_desconocidos_y_no_muta_payload(self):
        docs = [{"nombre": "sin_nombre.pdf"}, {"nombre": "Contrato.pdf"},
                {"nombre": "APU.pdf"}, {"nombre": "Bases Integradas.pdf"}]
        original = copy.deepcopy(docs)
        orientados = V["documentos_orientados"](docs)
        self.assertEqual(len(orientados), 4)
        self.assertEqual(docs, original)
        self.assertIs(orientados[0][0], docs[2])

    def test_filtro_revisar_incluye_mixtos_y_genericos(self):
        docs = [{"nombre": "Acta.pdf"}, {"nombre": "Contrato y APU.pdf"}, {"nombre": "APU.pdf"}]
        result = V["documentos_orientados"](docs, "Revisar contenido")
        self.assertEqual([d for d, _ in result], docs[:2])

    def test_filtro_no_conocido_no_oculta_documentos(self):
        self.assertEqual(len(V["documentos_orientados"]([{"nombre": "Acta"}], "anterior")), 1)

    def test_conserva_documento_seleccionado_si_sigue_visible(self):
        contrato = {"numero": 4, "nombre": "Contrato.pdf"}
        p = panel([contrato, {"nombre": "APU.pdf"}])
        p.filtrar_documentos()
        p.documents.selection_set("1")
        p.filtro_documentos.valor = "Posibles montos generales"
        p.filtrar_documentos()
        self.assertEqual(p.documents.selection(), ("0",))
        self.assertIs(p.visible_docs[0], contrato)

    def test_ocultar_seleccion_no_selecciona_otro_documento(self):
        p = panel([{"nombre": "Contrato.pdf"}, {"nombre": "APU.pdf"}])
        p.filtrar_documentos()
        p.documents.selection_set("1")
        p.filtro_documentos.valor = "Posibles precios / APU"
        p.filtrar_documentos()
        self.assertEqual(p.documents.selection(), ())

    def test_descargar_usa_documento_visible_despues_de_ordenar(self):
        doc = {"nombre": "APU.pdf", "numero": 8}
        p = panel([{"nombre": "Acta.pdf"}, doc])
        p.filtrar_documentos()
        p.documents.selection_set("0")
        p.app = SimpleNamespace(service=Mock(), run_task=Mock(), download_complete=Mock())
        p.download(procesar=True)
        _, job, complete = p.app.run_task.call_args.args
        job()
        p.app.service.download.assert_called_once_with(p.detail_data, doc)
        complete({"ok": True})
        p.app.download_complete.assert_called_once_with({"ok": True}, procesar=True)

    def test_filtro_vacio_permita_recuperar_todos(self):
        p = panel([{"nombre": "Acta.pdf"}])
        p.filtro_documentos.valor = "Posibles precios / APU"
        p.filtrar_documentos()
        self.assertFalse(p.visible_docs)
        self.assertIn("elige Todos", p.documentos_estado.config["text"])
        p.filtro_documentos.valor = "Todos"
        p.filtrar_documentos()
        self.assertEqual(len(p.visible_docs), 1)

    def test_otra_ficha_no_hereda_seleccion_igual(self):
        doc = {"nombre": "Acta.pdf"}
        p = panel([doc])
        p.filtrar_documentos()
        p.documents.selection_set("0")
        p.detail_data = {"documentos": [dict(doc)]}
        p.filtrar_documentos()
        self.assertEqual(p.documents.selection(), ())

    def test_guia_muestra_motivo_y_limite_para_el_documento_elegido(self):
        p = panel([{"nombre": "APU.pdf"}])
        p.filtrar_documentos()
        p.documents.selection_set("0")
        p.source = "INFOBRAS"
        p.recorrido = Campo()
        p.actualizar_recorrido()
        text = p.recorrido.config["text"]
        self.assertIn("Solo título; contenido no verificado", text)
        self.assertIn("Señales del título: apu", text)


    def test_ficha_guardada_no_mantiene_busqueda_ajena(self):
        p = panel([])
        p.source = "SEACE"
        p.search_data = {"termino": "consulta anterior", "registros": []}
        p.visible_indices = [0]
        p.applied_place = "Pataz"
        p.results = Tabla()
        p.results.insert("", "end", iid="0", values=("anterior",))
        p.term, p.place, p.year = Campo("anterior"), Campo("Pataz"), Campo("2024")
        p.scope, p.info = Campo(), Campo()
        p.app = SimpleNamespace(status=Campo())
        p.filtrar_documentos = Mock()
        data = {"procedimiento": {"nomenclatura": "FICHA-GUARDADA",
                "descripcion": "Descripción", "entidad": "Entidad"},
                "termino": "CAMPAMENTOS", "anio": 2023, "url_busqueda": "origen",
                "asunto": "FICHA-GUARDADA", "extraido_en": "2026-12-01", "documentos": []}
        p.show_detail(data, saved=True)
        self.assertIsNone(p.search_data)
        self.assertEqual(p.visible_indices, [])
        self.assertEqual(p.results.get_children(), ())
        self.assertEqual(p.place.get(), "")
        self.assertEqual((p.term.get(), p.year.get()), ("CAMPAMENTOS", "2023"))
        self.assertIn("GUARDADO", p.scope.config["text"])
        self.assertIn("FICHA-GUARDADA", p.scope.config["text"])
        self.assertNotIn("consulta anterior", p.scope.config["text"])


if __name__ == "__main__":
    unittest.main()
