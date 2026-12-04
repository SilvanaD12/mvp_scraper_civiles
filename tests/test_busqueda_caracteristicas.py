"""Filtros de partidas sobre datos ya recuperados; sin OCR ni portales."""
import copy
import ast
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

RUTA = Path(__file__).resolve().parents[1] / "sistema_costos/services/consulta_resultados.py"
SPEC = importlib.util.spec_from_file_location("consulta_caracteristicas", RUTA)
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


class Servicio:
    def __init__(self, filas):
        self.filas = filas
        self.guardadas = None
        self.guardados = None

    def listar(self, guardadas=False):
        self.guardadas = guardadas
        return self.filas

    def guardar_seleccion(self, ids):
        self.guardados = ids
        return ids


def fila(id, descripcion, unidad="M", documento="doc", **campos):
    return dict(id=id, descripcion=descripcion, unidad=unidad,
                documento_id=documento, **campos)


class CaracteristicasTest(unittest.TestCase):
    def setUp(self):
        self.datos = [
            fila("dos", 'TUBERÍA P . V . C. 2" (50 MM)', obra="A", lugar="Pataz", anio=2023),
            fila("doce", 'TUBERIA PVC 12" (300MM)'),
            fila("medio", 'TUBERIA PVC 1/2"'),
            fila("mixto", 'TUBERIA PVC 1 1/2"'),
            fila("cpvc", 'TUBERIA CPVC 2"'),
            fila("nominal", "TUBERIA PVC DN 50"),
            fila("sinmedida", "TUBERIA PVC"),
            fila("area", 'PANEL PVC 2"', unidad="M2"),
        ]
        self.servicio = Servicio(self.datos)
        self.consulta = MOD.ConsultaResultados(self.servicio)

    def ids(self, **filtros):
        return [r["id"] for r in self.consulta.actualizar(**filtros)]

    def test_dos_pulgadas_no_incluye_doce_ni_medio(self):
        self.assertEqual(self.ids(diametro='2"', unidad="M"), ["dos", "cpvc"])

    def test_filtros_combinados_no_incluyen_cpvc(self):
        self.assertEqual(self.ids(termino="tuberia", diametro='2"', material="PVC",
                                  unidad="M", solo_descripcion=True), ["dos"])

    def test_fracciones_mixtas_y_decimales_equivalentes_en_misma_unidad(self):
        for texto in ['1 1/2"', '1.5"', '1,5 pulgadas', '1½″']:
            with self.subTest(texto=texto):
                self.assertEqual(self.ids(diametro=texto), ["mixto"])

    def test_medio_no_se_confunde_con_dos(self):
        self.assertEqual(self.ids(diametro='1/2"'), ["medio"])

    def test_milimetros_explicitos_sin_conversion(self):
        self.assertEqual(self.ids(diametro="50 mm"), ["dos"])
        self.assertEqual(self.ids(diametro="5 cm"), [])

    def test_dn_no_se_convierte_a_milimetros(self):
        self.assertEqual(self.ids(diametro="DN50"), ["nominal"])

    def test_aliases_de_pulgadas(self):
        for texto in ["2 pulgadas", "2 pulg", "2 in", 'Ø 2"']:
            with self.subTest(texto=texto):
                self.assertEqual(self.ids(diametro=texto, material="PVC", unidad="M"), ["dos"])

    def test_medida_invalida_no_modifica_resultados_anteriores(self):
        self.ids(diametro='2"')
        anterior = self.consulta.filas.copy()
        self.consulta.marcados.add("dos")
        for texto in ["2", "dos pulgadas", "1/0 pulgadas", "0 mm", "-2 mm", "50 m"]:
            with self.subTest(texto=texto):
                with self.assertRaises(ValueError):
                    self.ids(diametro=texto)
                self.assertEqual(self.consulta.filas, anterior)
                self.assertEqual(self.consulta.marcados, {"dos"})

    def test_unidad_exacta_no_mezcla_m_y_m2(self):
        self.assertEqual(self.ids(unidad="m²"), ["area"])
        self.assertNotIn("area", self.ids(unidad="M"))

    def test_no_infiere_unidad_ausente(self):
        self.servicio.filas = [fila("a", "Tuberia 2 pulgadas", unidad=None)]
        self.assertEqual(self.ids(unidad="M"), [])

    def test_material_distingue_palabras_completas_y_puntuacion(self):
        self.assertNotIn("cpvc", self.ids(material="PVC"))
        self.assertIn("dos", self.ids(material="P.V.C."))
        self.servicio.filas = [fila("a", "Acero galvanizado"), fila("b", "Acero")]
        self.assertEqual(self.ids(material="ACERO GALVANIZADO"), ["a"])

    def test_no_infiere_material_ausente(self):
        self.servicio.filas = [fila("a", 'TUBERIA 2"')]
        self.assertEqual(self.ids(material="PVC"), [])

    def test_solo_descripcion_no_coincide_por_nombre_del_documento(self):
        self.servicio.filas = [
            fila("a", "Concreto", documento_nombre="tuberia.pdf"),
            fila("b", "Tuberia"),
        ]
        self.assertEqual(self.ids(termino="tuberia", solo_descripcion=True), ["b"])
        self.assertEqual(self.ids(termino="tuberia"), ["a", "b"])

    def test_numero_de_busqueda_no_coincide_con_doce_ni_fraccion(self):
        ids = self.ids(termino="2", solo_descripcion=True)
        self.assertNotIn("doce", ids)
        self.assertNotIn("medio", ids)

    def test_filtros_de_contexto_siguen_combinandose(self):
        self.assertEqual(self.ids(diametro='2"', obra="A", lugar="Pataz",
                                  anio=2023, documento_id="doc"), ["dos"])
        self.assertEqual(self.ids(diametro='2"', documento_id="otro"), [])

    def test_ambas_vistas_conservan_el_id_y_guardado(self):
        resultados = self.consulta.actualizar(material="CPVC")
        self.assertIs(resultados[0], self.datos[4])
        self.consulta.alternar("cpvc")
        self.assertEqual(self.consulta.guardar(), ["cpvc"])
        self.assertEqual(self.ids(guardadas=True, material="CPVC"), ["cpvc"])
        self.assertTrue(self.servicio.guardadas)
        self.consulta.alternar("cpvc")
        self.assertEqual(self.consulta.marcados, set())

    def test_vacios_conservan_resultado_y_no_mutan_filas(self):
        original = copy.deepcopy(self.datos)
        self.assertEqual(len(self.ids()), len(self.datos))
        self.assertEqual(self.datos, original)

    def test_anio_invalido_sigue_validandose(self):
        with self.assertRaises(ValueError):
            self.ids(anio="23", diametro='2"')


class PantallaTest(unittest.TestCase):
    def panel(self):
        ruta = RUTA.parents[1] / "ui/procesamiento_panel.py"
        arbol = ast.parse(ruta.read_text(encoding="utf-8"))
        clase = next(n for n in arbol.body if isinstance(n, ast.ClassDef)
                     and n.name == "ProcesamientoPanel")
        clase.bases = [ast.Name(id="object", ctx=ast.Load())]
        ns = {}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[clase], type_ignores=[])),
                     str(ruta), "exec"), ns)
        p = object.__new__(ns["ProcesamientoPanel"])
        valores = {
            "busqueda": "tuberia", "filtro_obra": "", "filtro_anio": "",
            "filtro_lugar": "", "filtro_diametro": '2"',
            "filtro_material": "PVC", "filtro_unidad": "M",
            "vista": "Datos guardados", "ambito": "Todos los documentos",
        }
        for nombre, valor in valores.items():
            setattr(p, nombre, Mock(get=Mock(return_value=valor)))
        return p

    def test_pantalla_envia_filtros_y_ambito_de_descripcion(self):
        p = self.panel()
        p.actual = None
        p.consulta = SimpleNamespace(actualizar=Mock(return_value=[]), guardadas=True)
        p.resultados = Mock(get_children=Mock(return_value=[]))
        p.estado_vacio, p.contador = Mock(), Mock()
        p.contar, p.mostrar_vacio = Mock(), Mock()
        p.app = Mock()
        p.actualizar_resultados()
        p.consulta.actualizar.assert_called_once_with(
            guardadas=True, documento_id=None, solo_descripcion=True,
            termino="tuberia", obra="", anio="", lugar="",
            diametro='2"', material="PVC", unidad="M",
        )
        self.assertIn('Diámetro: 2"', p.contador.configure.call_args.kwargs["text"])

    def test_limpiar_incluye_caracteristicas_nuevas(self):
        p = self.panel()
        p.vaciar_filtros()
        for nombre in ("busqueda", "filtro_obra", "filtro_anio", "filtro_lugar",
                       "filtro_diametro", "filtro_material", "filtro_unidad"):
            getattr(p, nombre).delete.assert_called_once_with(0, "end")


if __name__ == "__main__":
    unittest.main()
