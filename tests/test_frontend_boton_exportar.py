"""Estados y mensaje del botón de exportación pendiente, sin archivos ni Tk."""
import ast
import copy
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


RAIZ = Path(__file__).resolve().parents[1]


class BotonExportarTest(unittest.TestCase):
    def setUp(self):
        ruta = RAIZ / "sistema_costos/ui/estimacion_partidas.py"
        arbol = ast.parse(ruta.read_text(encoding="utf-8"))
        clase = next(n for n in arbol.body if isinstance(n, ast.ClassDef)
                     and n.name == "EstimacionPartidas")
        clase.bases = [ast.Name(id="object", ctx=ast.Load())]
        entorno = {}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[clase], type_ignores=[])),
                     str(ruta), "exec"), entorno)
        self.panel = p = object.__new__(entorno["EstimacionPartidas"])
        p.app = SimpleNamespace(busy=False, notice=Mock())
        p.partidas = {"p1": {"id": "p1", "metrado": 20, "documento_nombre": "fuente.pdf"}}
        p.tabla = Mock(selection=Mock(return_value=()))
        p.boton_editar, p.boton_quitar, p.boton_exportar = Mock(), Mock(), Mock()
        p.actualizar_detalle = Mock()

    def test_pendiente_informa_y_conserva_partidas_y_seleccion(self):
        p = self.panel
        antes = copy.deepcopy(p.partidas)
        self.assertFalse(p.exportar_csv())
        p.app.notice.assert_called_once_with("La exportación CSV aún no está disponible.")
        self.assertEqual(p.partidas, antes)
        p.tabla.selection_set.assert_not_called()

    def test_sin_partidas_indica_que_hay_que_agregar(self):
        self.panel.partidas = {}
        self.assertFalse(self.panel.exportar_csv())
        self.panel.app.notice.assert_called_once_with(
            "Agrega al menos una partida antes de exportar.")

    def test_trabajo_en_curso_no_abre_mensaje(self):
        self.panel.app.busy = True
        self.assertFalse(self.panel.exportar_csv())
        self.panel.app.notice.assert_not_called()

    def test_boton_habilitado_con_partidas_aunque_no_haya_seleccion(self):
        self.panel.actualizar_acciones()
        self.panel.boton_exportar.configure.assert_called_once_with(state="normal")
        self.panel.boton_editar.configure.assert_called_once_with(state="disabled")

    def test_boton_deshabilitado_sin_partidas_o_durante_trabajo(self):
        for partidas, busy in (({}, False), ({"p1": {}}, True)):
            self.panel.partidas, self.panel.app.busy = partidas, busy
            self.panel.actualizar_acciones()
            self.assertEqual(
                self.panel.boton_exportar.configure.call_args.kwargs["state"], "disabled")


if __name__ == "__main__":
    unittest.main()
