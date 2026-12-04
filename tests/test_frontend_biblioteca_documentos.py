"""Biblioteca con resúmenes del servicio y controles simulados, sin OCR ni Tk."""
import ast
import copy
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


RAIZ = Path(__file__).resolve().parents[1]
RUTA = RAIZ / "sistema_costos/ui/procesamiento_panel.py"
ARBOL = ast.parse(RUTA.read_text(encoding="utf-8"))
NODOS = []
for nodo in ARBOL.body:
    if isinstance(nodo, ast.FunctionDef):
        NODOS.append(nodo)
    elif isinstance(nodo, ast.ClassDef) and nodo.name == "ProcesamientoPanel":
        nodo.bases = [ast.Name(id="object", ctx=ast.Load())]
        NODOS.append(nodo)
ENTORNO = {"Path": Path}
exec(compile(ast.fix_missing_locations(ast.Module(body=NODOS, type_ignores=[])),
             str(RUTA), "exec"), ENTORNO)


def documento(id="doc1", **datos):
    return dict(documento_id=id, nombre=datos.get("nombre", "Presupuesto.pdf"),
                ruta_local=datos.get("ruta_local", "/documentos/fuente.pdf"),
                fuente="CARGA MANUAL", estado=datos.get("estado", "candidatos_encontrados"),
                candidatos=datos.get("candidatos", 2),
                contexto=datos.get("contexto", {"obra": "Obra A", "lugar": "Pataz"}),
                **{k: v for k, v in datos.items()
                   if k not in ("nombre", "ruta_local", "estado", "candidatos", "contexto")})


class Tabla:
    def __init__(self):
        self.filas = {}
        self.elegida = ()

    def get_children(self):
        return tuple(self.filas)

    def delete(self, *ids):
        for iid in ids:
            self.filas.pop(iid, None)
        self.elegida = ()

    def insert(self, parent, posicion, iid, values):
        if iid in self.filas:
            raise AssertionError("Documento duplicado")
        self.filas[iid] = values

    def selection(self):
        return self.elegida

    def selection_set(self, iid):
        if iid not in self.filas:
            raise AssertionError("Documento no disponible")
        self.elegida = (iid,)


class MetadatosTest(unittest.TestCase):
    def test_contexto_nombre_fuente_fecha_y_cero_se_conservan(self):
        fila = documento(candidatos=0, procesado_en="2026-12-04T15:00:00+00:00")
        antes = copy.deepcopy(fila)
        self.assertEqual(ENTORNO["valores_documento"](fila), (
            "Presupuesto.pdf", "Obra A", "Pataz", "2026-12-04T15:00:00+00:00",
            "Hallazgos encontrados", "0", "CARGA MANUAL",
        ))
        self.assertEqual(fila, antes)

    def test_ausentes_no_se_convierten_en_cero_ni_fecha_actual(self):
        self.assertEqual(ENTORNO["valores_documento"]({}),
                         ("Sin registrar",) * 7)

    def test_referencia_no_inventa_ubicacion_ni_fecha_a_partir_del_anio(self):
        fila = documento(contexto={"anio": 2026}, obra_clave="Obra B")
        valores = ENTORNO["valores_documento"](fila)
        self.assertEqual(valores[1:4], ("Obra B", "Sin registrar", "Sin registrar"))

    def test_obra_del_contexto_tiene_prioridad_sobre_clave_interna(self):
        fila = documento(obra_clave="codigo-interno")
        self.assertEqual(ENTORNO["valores_documento"](fila)[1], "Obra A")

    def test_estados_recibidos_sin_afirmar_ausencia_definitiva_de_costos(self):
        esperado = {"sin_partidas_reconocidas": "Sin partidas reconocidas",
                    "requiere_ocr": "Requiere OCR / sin texto",
                    "error_etapa": "error_etapa"}
        for estado, texto in esperado.items():
            self.assertEqual(ENTORNO["valores_documento"](documento(estado=estado))[4], texto)


class BibliotecaTest(unittest.TestCase):
    def setUp(self):
        self.panel = p = object.__new__(ENTORNO["ProcesamientoPanel"])
        p.app = SimpleNamespace(busy=False, notice=Mock(), open_path=Mock())
        p.filas = [documento(), documento("doc2", nombre="Acta.pdf", candidatos=0,
                                         estado="sin_partidas_reconocidas", contexto={})]
        p.service = SimpleNamespace(listar=Mock(return_value=p.filas), procesar=Mock())
        p.actual = None
        p.tabla = Tabla()
        p.resumen, p.biblioteca_estado, p.boton_pdf_documento = Mock(), Mock(), Mock()
        p.actualizar_resultados = Mock()
        p.ruta_pendiente = None

    def test_actualizar_muestra_ambos_documentos_sin_lectura_ni_ocr(self):
        p = self.panel
        p.actualizar()
        self.assertEqual(list(p.tabla.filas), ["doc1", "doc2"])
        self.assertEqual(p.tabla.filas["doc2"][5], "0")
        p.service.procesar.assert_not_called()
        p.actualizar_resultados.assert_called_once()

    def test_actualizar_conserva_identidad_y_seleccion(self):
        p = self.panel
        p.actual = documento("doc2", nombre="anterior.pdf")
        p.actualizar()
        self.assertEqual(p.tabla.selection(), ("doc2",))
        self.assertIs(p.actual, p.filas[1])

    def test_documento_que_ya_no_existe_no_deja_pdf_anterior_activo(self):
        p = self.panel
        p.actual = documento("eliminado")
        p.actualizar()
        self.assertIsNone(p.actual)
        p.boton_pdf_documento.configure.assert_called_with(state="disabled")

    def test_seleccionar_actualiza_resumen_sin_reprocesar(self):
        p = self.panel
        p.actualizar()
        p.tabla.selection_set("doc2")
        p.seleccionar()
        self.assertEqual(p.actual["documento_id"], "doc2")
        self.assertIsNone(p.ruta_pendiente)
        p.service.procesar.assert_not_called()
        p.actualizar_resultados.assert_called()

    def test_pdf_sin_hallazgos_usa_ruta_del_documento(self):
        p = self.panel
        p.actual = p.filas[1]
        p.abrir_pdf_documento()
        p.app.open_path.assert_called_once_with(Path("/documentos/fuente.pdf"))
        p.app.notice.assert_not_called()

    def test_pdf_sin_seleccion_informa_sin_abrir_otro(self):
        self.panel.abrir_pdf_documento()
        self.panel.app.open_path.assert_not_called()
        self.panel.app.notice.assert_called_once_with("Selecciona un documento de la biblioteca.")

    def test_pdf_sin_ruta_informa_sin_inventarla(self):
        p = self.panel
        p.actual = documento(ruta_local=None)
        p.abrir_pdf_documento()
        p.app.open_path.assert_not_called()
        p.app.notice.assert_called_once_with("El documento no tiene una ruta de PDF registrada.")

    def test_pdf_no_se_abre_durante_una_operacion(self):
        p = self.panel
        p.actual = p.filas[0]
        p.app.busy = True
        p.abrir_pdf_documento()
        p.app.open_path.assert_not_called()

    def test_resumen_muestra_contexto_y_fecha_ausente(self):
        p = self.panel
        p.actual = p.filas[0]
        p.actualizar_biblioteca()
        texto = p.biblioteca_estado.configure.call_args.kwargs["text"]
        for fragmento in ("Documentos procesados: 2", "Presupuesto.pdf", "Obra A",
                          "Pataz", "Fecha: Sin registrar", "Hallazgos: 2"):
            self.assertIn(fragmento, texto)
        p.boton_pdf_documento.configure.assert_called_once_with(state="normal")

    def test_biblioteca_vacia_orienta_y_desactiva_apertura(self):
        p = self.panel
        p.filas = []
        p.actualizar_biblioteca()
        self.assertIn("Carga un PDF", p.biblioteca_estado.configure.call_args.kwargs["text"])
        p.boton_pdf_documento.configure.assert_called_once_with(state="disabled")

    def test_ocultar_y_mostrar_no_modifica_filas_ni_seleccion(self):
        p = self.panel
        p.documentos_frame, p.boton_documentos = Mock(), Mock()
        p.documentos_frame.winfo_ismapped.side_effect = [True, False]
        antes = copy.deepcopy(p.filas)
        p.alternar_documentos()
        p.documentos_frame.grid_remove.assert_called_once()
        p.boton_documentos.configure.assert_called_with(text="Ver biblioteca")
        p.alternar_documentos()
        p.documentos_frame.grid.assert_called_once()
        p.boton_documentos.configure.assert_called_with(text="Ocultar biblioteca")
        self.assertEqual(p.filas, antes)


if __name__ == "__main__":
    unittest.main()
