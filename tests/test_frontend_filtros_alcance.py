"""Regresión de la vista sin iniciar Tk ni conectar con los portales."""
import ast
import copy
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
import unicodedata


def cargar_vista():
    ruta = Path(__file__).resolve().parents[1] / "sistema_costos/ui/references_app.py"
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))
    funciones = {"normalizar_filtro", "indices_por_lugar", "resumen_busqueda",
                 "replace_rows", "set_text"}
    nodos = []
    for nodo in arbol.body:
        if isinstance(nodo, ast.FunctionDef) and nodo.name in funciones:
            nodos.append(nodo)
        elif isinstance(nodo, ast.ClassDef) and nodo.name == "PortalPanel":
            nodo.bases = [ast.Name(id="object", ctx=ast.Load())]
            nodos.append(nodo)
    espacio = {
        "unicodedata": unicodedata, "DISPONIBLE": "verde", "SECUNDARIO": "gris",
        "PILOT": "AS-SM-16-2023-OEC/PERPG-GRMOQ-1",
    }
    exec(compile(ast.fix_missing_locations(ast.Module(body=nodos, type_ignores=[])),
                 str(ruta), "exec"), espacio)
    return espacio


VISTA = cargar_vista()


class Campo:
    def __init__(self, valor=""):
        self.valor = valor
        self.config = {}

    def get(self):
        return self.valor

    def delete(self, *_):
        self.valor = ""

    def insert(self, _, texto):
        self.valor = str(texto)

    def configure(self, **kwargs):
        self.config.update(kwargs)

    def set(self, value):
        self.valor = value

    def deselect(self):
        self.valor = 0

    def focus_set(self):
        pass


class Tabla:
    def __init__(self):
        self.filas = {}
        self.seleccion = ()

    def get_children(self):
        return tuple(self.filas)

    def delete(self, *ids):
        for iid in ids:
            self.filas.pop(iid, None)
        self.seleccion = ()

    def insert(self, _, __, iid, values):
        self.filas[iid] = values

    def selection(self):
        return self.seleccion

    def selection_set(self, iid):
        if iid not in self.filas:
            raise AssertionError("Se intentó seleccionar una fila oculta")
        self.seleccion = (iid,)

    def see(self, iid):
        if iid not in self.filas:
            raise AssertionError("La fila no existe")


def panel(fuente="INFOBRAS"):
    p = object.__new__(VISTA["PortalPanel"])
    p.source = fuente
    p.search_data = p.detail_data = None
    p.visible_indices = []
    p.applied_place = ""
    for nombre in ("term", "place", "year", "info", "scope", "filtro_documentos",
                   "consultar", "descargar", "exportar", "anterior", "siguiente",
                   "piloto", "documentos_estado"):
        setattr(p, nombre, Campo())
    p.results = Tabla()
    p.documents = Tabla()
    p.app = SimpleNamespace(busy=False, service=Mock(), notice=Mock(), status=Campo(),
                            run_task=Mock())
    p.filtrar_documentos = Mock()
    return p


def datos(fuente="INFOBRAS"):
    registros = [
        {"Codigo": "10", "NombreObra": "Losa en Lima", "CUI": "1"},
        {"Codigo": "20", "NombreObra": "Losa en Huánuco", "CUI": "2"},
        {"Codigo": "30", "NombreObra": "Losa en Pataz", "CUI": "3"},
    ] if fuente == "INFOBRAS" else [
        {"nomenclatura": "OTRO", "descripcion": "Campamento en Lima",
         "entidad": "Entidad de Pataz", "publicado_en": "01/01/2023"},
        {"nomenclatura": VISTA["PILOT"], "descripcion": "Campamento en Pataz",
         "entidad": "Entidad", "publicado_en": "01/02/2023"},
    ]
    return dict(fuente=fuente, termino="losa" if fuente == "INFOBRAS" else "CAMPAMENTOS",
                pagina=1, total=43, anio=2023, registros=registros,
                extraido_en="2026-11-30", paginacion="Mostrando 1 a 2")


class FiltrosAlcanceTest(unittest.TestCase):
    def test_tildes_mayusculas_y_espacios(self):
        p = panel()
        p.show_search(datos(), lugar="  HUANUCO ")
        self.assertEqual(p.visible_indices, [1])
        self.assertEqual(tuple(p.results.filas), ("1",))

    def test_abrir_conserva_la_ficha_original_tras_filtrar(self):
        p = panel()
        p.show_search(datos(), lugar="Pataz")
        p.results.selection_set("2")
        p.open_selected()
        _, job, _ = p.app.run_task.call_args.args
        job()
        p.app.service.detail_infobras.assert_called_once_with("30")

    def test_no_confunde_entidad_con_ubicacion_de_la_obra(self):
        p = panel("SEACE")
        p.show_search(datos("SEACE"), lugar="Pataz")
        self.assertEqual(p.visible_indices, [1])
        p.select_pilot()
        _, job, _ = p.app.run_task.call_args.args
        job()
        self.assertEqual(p.app.service.detail_seace.call_args.args[1]["nomenclatura"],
                         VISTA["PILOT"])

    def test_piloto_oculto_no_se_puede_seleccionar(self):
        p = panel("SEACE")
        p.show_search(datos("SEACE"), lugar="Lima")
        p.select_pilot()
        p.app.run_task.assert_not_called()
        p.app.notice.assert_called_once()
        self.assertEqual(p.piloto.config["state"], "disabled")

    def test_cero_coincidencias_no_impide_pagina_siguiente(self):
        p = panel()
        p.show_search(datos(), lugar="Cusco")
        self.assertFalse(p.results.filas)
        self.assertEqual(p.siguiente.config["state"], "normal")
        self.assertIn("0 resultados visibles", p.scope.config["text"])
        self.assertIn("no confirma", p.info.valor)

    def test_paginacion_conserva_filtros_ejecutados(self):
        p = panel()
        p.show_search(datos(), lugar="Pataz")
        p.term.valor, p.place.valor = "borrador distinto", "Lima"
        p.page(1)
        _, job, complete = p.app.run_task.call_args.args
        siguiente = datos()
        siguiente["pagina"] = 2
        p.app.service.search_infobras.return_value = siguiente
        resultado = job()
        p.app.service.search_infobras.assert_called_once_with("losa", 2)
        complete(resultado)
        self.assertEqual(p.applied_place, "Pataz")
        self.assertEqual(p.term.valor, "losa")
        self.assertIn("Página 2", p.scope.config["text"])

    def test_historial_muestra_consulta_recuperada_sin_filtro_anterior(self):
        p = panel()
        p.show_search(datos(), lugar="Pataz")
        p.show_search(datos(), saved=True)
        self.assertEqual(p.visible_indices, [0, 1, 2])
        self.assertEqual(p.place.valor, "")
        self.assertIn("GUARDADO", p.scope.config["text"])
        self.assertIn("total registrado", p.scope.config["text"])

    def test_respaldo_por_caida_del_portal_conserva_aviso_y_filtro(self):
        p = panel()
        d = datos()
        d.update(desde_historial=True, aviso="Portal no disponible")
        p.show_search(d, lugar="Pataz")
        self.assertIn("GUARDADO", p.scope.config["text"])
        self.assertIn("Portal no disponible", p.app.status.config["text"])
        self.assertEqual(p.visible_indices, [2])

    def test_resumen_distingue_totales_y_alcance(self):
        p = panel()
        d = datos()
        original = copy.deepcopy(d)
        p.show_search(d, lugar="Pataz")
        resumen = p.scope.config["text"]
        for fragmento in ("3 resultados recuperados", "1 resultados visibles",
                          "43 total informado", "no verifica ubicación"):
            self.assertIn(fragmento, resumen)
        self.assertEqual(d, original)
        p = panel("SEACE")
        p.show_search(datos("SEACE"))
        self.assertIn("Solo primera página", p.scope.config["text"])
        self.assertNotIn("43", p.scope.config["text"])

    def test_limpiar_no_invoca_servicio_ni_borra_historial(self):
        p = panel("SEACE")
        p.show_search(datos("SEACE"), lugar="Pataz")
        p.clear_search()
        self.assertEqual((p.term.valor, p.place.valor, p.year.valor), ("", "", ""))
        self.assertIsNone(p.search_data)
        self.assertEqual(p.visible_indices, [])
        self.assertFalse(p.results.filas)
        self.assertIsNone(p.detail_data)
        self.assertEqual(p.piloto.config["state"], "disabled")
        self.assertFalse(p.app.service.mock_calls)
        self.assertIn("historial guardado se conserva", p.app.status.config["text"])

    def test_no_limpia_ni_busca_mientras_hay_trabajo(self):
        p = panel()
        p.term.valor = "losa"
        p.app.busy = True
        p.clear_search()
        p.search()
        self.assertEqual(p.term.valor, "losa")
        p.app.run_task.assert_not_called()

    def test_lugar_se_captura_antes_del_trabajo_asincrono(self):
        p = panel()
        p.term.valor, p.place.valor = "losa", "Pataz"
        p.search()
        _, _, complete = p.app.run_task.call_args.args
        p.place.valor = "otro borrador"
        complete(datos())
        self.assertEqual(p.applied_place, "Pataz")

    def test_no_se_ejecuta_busqueda_solo_con_lugar(self):
        p = panel()
        p.place.valor = "Pataz"
        p.search()
        p.app.run_task.assert_not_called()
        p.app.notice.assert_called_once()

    def test_seace_valida_anio_antes_de_consultar(self):
        p = panel("SEACE")
        p.term.valor = "campamentos"
        p.year.valor = "no válido"
        p.search()
        p.app.run_task.assert_not_called()
        p.app.notice.assert_called_once()


if __name__ == "__main__":
    unittest.main()
