"""Edición de cantidades con cálculo real y controles simulados, sin ventana Tk."""
import ast
import copy
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from costeo_mvp.partidas import calcular_partida, precio_partida, subtotales_por_moneda


RAIZ = Path(__file__).resolve().parents[1]


def cargar_clase(archivo, nombre, **entorno):
    ruta = RAIZ / "sistema_costos/ui" / archivo
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))
    clase = next(n for n in arbol.body if isinstance(n, ast.ClassDef) and n.name == nombre)
    clase.bases = [ast.Name(id="object", ctx=ast.Load())]
    exec(compile(ast.fix_missing_locations(ast.Module(body=[clase], type_ignores=[])),
                 str(ruta), "exec"), entorno)
    return entorno[nombre], entorno


class Tabla:
    def __init__(self):
        self.filas = {}
        self.seleccion = ()

    def selection(self):
        return self.seleccion

    def get_children(self):
        return tuple(self.filas)

    def delete(self, *ids):
        for iid in ids:
            self.filas.pop(iid, None)
        self.seleccion = ()

    def insert(self, parent, posicion, iid, values):
        if iid in self.filas:
            raise AssertionError("La partida se duplicó")
        self.filas[iid] = values

    def selection_set(self, iid):
        if iid not in self.filas:
            raise AssertionError("La selección perdió su partida")
        self.seleccion = (iid,)

    def see(self, iid):
        if iid not in self.filas:
            raise AssertionError("La partida no está visible")


class EditarMetradoTest(unittest.TestCase):
    def setUp(self):
        clase, self.entorno = cargar_clase(
            "estimacion_partidas.py", "EstimacionPartidas",
            precio_partida=precio_partida, subtotales_por_moneda=subtotales_por_moneda,
        )
        self.panel = p = object.__new__(clase)
        p.app = SimpleNamespace(busy=False, notice=Mock(), wait_window=Mock())
        original = dict(id="p1", descripcion="Tubería PVC 8 pulgadas", unidad="M",
                        moneda="PEN", precio_unitario_texto="63.08",
                        tipo_monto="precio_unitario", documento_nombre="fuente.pdf",
                        documento_id="doc1", pagina=13, fuente="CARGA MANUAL")
        p.partidas = {"p1": calcular_partida(original, "10")}
        p.tabla = Tabla()
        p.boton_editar, p.boton_quitar, p.total = Mock(), Mock(), Mock()
        p.boton_exportar = Mock()
        p.actualizar_detalle = Mock()
        p.actualizar()
        p.tabla.selection_set("p1")
        self.antes = copy.deepcopy(p.partidas)

    def dialogo(self, valor=None):
        def abrir(app, fila, precio, **opciones):
            d = SimpleNamespace(partida=None, fila=fila, entrada=Mock(), error=Mock(),
                                destroy=Mock())
            if valor is not None:
                clase, _ = cargar_clase("dialogo_metrado.py", "DialogoMetrado",
                                        calcular_partida=calcular_partida)
                d.entrada.get.return_value = valor
                clase.confirmar(d)
            return d
        fabrica = Mock(side_effect=abrir)
        self.entorno["DialogoMetrado"] = fabrica
        return fabrica

    def test_editar_recalcula_sin_duplicar_y_conserva_fuente(self):
        fabrica = self.dialogo("20")
        self.assertTrue(self.panel.editar_metrado())
        p = self.panel
        self.assertEqual(list(p.partidas), ["p1"])
        self.assertEqual(p.partidas["p1"]["metrado"], Decimal("20"))
        self.assertEqual(p.partidas["p1"]["parcial"], Decimal("1261.60"))
        for campo in self.antes["p1"]:
            if campo not in ("metrado", "parcial"):
                self.assertEqual(p.partidas["p1"][campo], self.antes["p1"][campo])
        self.assertEqual(p.tabla.selection(), ("p1",))
        self.assertEqual(p.tabla.filas["p1"][2:5],
                         (Decimal("20"), Decimal("63.08"), Decimal("1261.60")))
        self.assertEqual(p.total.configure.call_args.kwargs["text"],
                         "Subtotal por moneda: PEN 1,261.60")
        self.assertEqual(fabrica.call_args.kwargs,
                         dict(metrado_inicial="10", editar=True))

    def test_cancelar_conserva_cantidad_parcial_y_seleccion(self):
        self.dialogo()
        self.assertFalse(self.panel.editar_metrado())
        self.assertEqual(self.panel.partidas, self.antes)
        self.assertEqual(self.panel.tabla.selection(), ("p1",))

    def test_valores_invalidos_no_guardan_ni_cierran_dialogo(self):
        for valor in ("0", "-1", "texto", "", "1.23456"):
            with self.subTest(valor=valor):
                self.dialogo(valor)
                self.assertFalse(self.panel.editar_metrado())
                self.assertEqual(self.panel.partidas, self.antes)
                dialogo = self.panel.app.wait_window.call_args.args[0]
                dialogo.error.configure.assert_called_once()
                dialogo.destroy.assert_not_called()

    def test_decimal_con_coma_y_subtotales_por_moneda(self):
        p = self.panel
        otra = {**self.antes["p1"], "id": "p2", "moneda": "USD"}
        p.partidas["p2"] = calcular_partida(otra, "1")
        self.dialogo("1,5")
        self.assertTrue(p.editar_metrado())
        self.assertEqual(p.partidas["p1"]["parcial"], Decimal("94.62"))
        self.assertEqual(p.partidas["p2"]["parcial"], Decimal("63.08"))
        self.assertEqual(p.total.configure.call_args.kwargs["text"],
                         "Subtotal por moneda: PEN 94.62  ·  USD 63.08")

    def test_sin_seleccion_o_seleccion_obsoleta_no_abre_dialogo(self):
        fabrica = self.dialogo("20")
        for seleccion in ((), ("eliminada",)):
            self.panel.tabla.seleccion = seleccion
            self.assertFalse(self.panel.editar_metrado())
        fabrica.assert_not_called()
        self.assertEqual(self.panel.partidas, self.antes)

    def test_trabajo_en_curso_no_permite_editar(self):
        fabrica = self.dialogo("20")
        self.panel.app.busy = True
        self.assertFalse(self.panel.editar_metrado())
        fabrica.assert_not_called()
        self.assertEqual(self.panel.partidas, self.antes)

    def test_boton_depende_de_seleccion_valida_y_trabajo(self):
        p = self.panel
        for seleccion, busy, esperado in (((), False, "disabled"),
                                          (("p1",), False, "normal"),
                                          (("p1",), True, "disabled"),
                                          (("eliminada",), False, "disabled")):
            p.tabla.seleccion, p.app.busy = seleccion, busy
            p.actualizar_acciones()
            self.assertEqual(p.boton_editar.configure.call_args.kwargs["state"], esperado)

    def test_precio_invalido_no_reemplaza_partida(self):
        self.panel.partidas["p1"]["precio_unitario_texto"] = "0"
        anterior = copy.deepcopy(self.panel.partidas)
        fabrica = self.dialogo("20")
        self.assertFalse(self.panel.editar_metrado())
        fabrica.assert_not_called()
        self.assertEqual(self.panel.partidas, anterior)
        self.panel.app.notice.assert_called_once()


if __name__ == "__main__":
    unittest.main()
