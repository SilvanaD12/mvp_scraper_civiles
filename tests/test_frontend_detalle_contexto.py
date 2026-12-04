"""Contexto y evidencia de partidas con los datos existentes, sin red ni Tk."""
import ast
import copy
from decimal import Decimal
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


RAIZ = Path(__file__).resolve().parents[1]
UI = RAIZ / "sistema_costos/ui"
SPEC = importlib.util.spec_from_file_location("detalle_presentacion", UI / "detalle_partida.py")
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


def fila(**cambios):
    base = dict(
        id="p1", descripcion='TUBERÍA P.V.C. 8" (200MM)\nUNIÓN Y ACCESORIOS',
        unidad="M", moneda="PEN", precio_unitario_texto="63.08",
        tipo_monto="precio_unitario", cantidad_texto="3,50",
        obra="Obra registrada", obra_clave="clave interna", lugar="Pataz", anio=2023,
        documento_nombre="presupuesto.pdf", pagina=13, fuente="CARGA MANUAL",
        texto_evidencia="Descripción | Unidad | Precio unitario\nTUBERÍA PVC | M | 63.08",
    )
    return {**base, **cambios}


def referencia(disponible=True, aviso="", **cambios):
    return SimpleNamespace(**{
        "documento": "presupuesto.pdf", "pagina": 13,
        "disponible": disponible, "aviso": aviso, **cambios,
    })


class TextoDetalleTest(unittest.TestCase):
    def test_descripcion_y_evidencia_completas_sin_modificar_fila(self):
        dato = fila()
        antes = copy.deepcopy(dato)
        texto = MOD.texto_detalle_partida(dato, referencia())
        self.assertIn(dato["descripcion"], texto)
        self.assertIn(dato["texto_evidencia"], texto)
        for fragmento in ("Unidad registrada: M", "Moneda registrada: PEN",
                          "Precio unitario original: 63.08", "Obra registrada",
                          "Ubicación: Pataz", "Año: 2023", "Página de referencia: 13"):
            self.assertIn(fragmento, texto)
        self.assertEqual(dato, antes)

    def test_datos_ausentes_se_identifican_sin_inventar_contexto(self):
        texto = MOD.texto_detalle_partida({})
        for etiqueta in ("Obra / referencia", "Ubicación", "Año", "Fuente"):
            self.assertIn(etiqueta + ": Sin registrar", texto)
        self.assertIn("Sin evidencia registrada", texto)
        self.assertNotIn("None", texto)

    def test_obra_explicita_no_se_reemplaza_por_clave_interna(self):
        texto = MOD.texto_detalle_partida(fila())
        self.assertIn("Obra / referencia: Obra registrada", texto)
        self.assertNotIn("clave interna", texto)

    def test_obra_ausente_usa_referencia_existente(self):
        texto = MOD.texto_detalle_partida(fila(obra="   "))
        self.assertIn("Obra / referencia: clave interna", texto)

    def test_ano_no_se_deduce_del_nombre_del_pdf(self):
        texto = MOD.texto_detalle_partida(fila(anio=None, documento_nombre="obra_2026.pdf"))
        self.assertIn("Año: Sin registrar", texto)
        self.assertIn("obra_2026.pdf", texto)

    def test_ceros_recibidos_no_se_presentan_como_datos_ausentes(self):
        texto = MOD.texto_detalle_partida(fila(precio_unitario_texto="0", cantidad_texto="0"))
        self.assertIn("Precio unitario original: 0", texto)
        self.assertIn("Metrado del documento: 0", texto)

    def test_metrado_del_documento_y_calculo_del_proyecto_se_distinguen(self):
        dato = fila(metrado=Decimal("20"), precio=Decimal("63.08"), parcial=Decimal("1261.60"))
        texto = MOD.texto_detalle_partida(dato, estimacion=True)
        self.assertIn("Metrado del proyecto: 20 M", texto)
        self.assertIn("Metrado del documento: 3,50", texto)
        self.assertIn("Precio unitario utilizado: PEN 63.08", texto)
        self.assertIn("Parcial del proyecto: PEN 1261.60", texto)
        self.assertEqual(dato["parcial"], Decimal("1261.60"))

    def test_monto_general_no_se_muestra_como_precio_unitario(self):
        texto = MOD.texto_detalle_partida(fila(
            tipo_monto="presupuesto_total", precio_unitario_texto=None, monto_texto="450,00"))
        self.assertIn("Tipo de valor: Presupuesto total", texto)
        self.assertIn("Monto general original: 450,00", texto)
        self.assertIn("Precio unitario original: Sin registrar", texto)
        self.assertNotIn("Precio unitario original: 450,00", texto)

    def test_tipo_desconocido_no_se_clasifica_por_suposicion(self):
        self.assertIn("Tipo de valor: otro_tipo",
                      MOD.texto_detalle_partida(fila(tipo_monto="otro_tipo")))

    def test_precio_unitario_repetido_no_se_etiqueta_como_monto_general(self):
        texto = MOD.texto_detalle_partida(fila(
            precio_unitario_texto="37.28", monto_texto="37.28"))
        self.assertIn("Precio unitario original: 37.28", texto)
        self.assertNotIn("Monto general original", texto)
        self.assertNotIn("Importe registrado en origen", texto)

    def test_otro_importe_de_un_precio_unitario_se_muestra_sin_clasificar(self):
        dato = fila(monto_texto="100.00")
        antes = copy.deepcopy(dato)
        texto = MOD.texto_detalle_partida(dato)
        self.assertIn("Importe registrado en origen: 100.00", texto)
        self.assertNotIn("Monto general original", texto)
        self.assertEqual(dato, antes)

    def test_importe_sin_tipo_confirmado_no_se_presenta_como_monto_general(self):
        texto = MOD.texto_detalle_partida(fila(
            tipo_monto=None, monto_texto="450,00", precio_unitario_texto=None))
        self.assertIn("Tipo de valor: Sin registrar", texto)
        self.assertIn("Importe registrado en origen: 450,00", texto)
        self.assertNotIn("Monto general original", texto)

    def test_referencia_del_servicio_conserva_nombre_pagina_y_aviso(self):
        fuente = referencia(False, "El PDF ya no está disponible.", documento="nombre_original.pdf",
                            pagina=7)
        texto = MOD.texto_detalle_partida(fila(), fuente)
        self.assertIn("Documento: nombre_original.pdf", texto)
        self.assertIn("Página de referencia: 7", texto)
        self.assertIn("El PDF ya no está disponible.", texto)
        self.assertIn("Evidencia extraída del PDF", texto)

    def test_textos_largos_no_se_recortan_ni_reinterpretan(self):
        descripcion = 'PVC 2" / 50 mm; resistencia sin dato\n' + "A" * 6000
        evidencia = "encabezado\n" + "B" * 9000
        texto = MOD.texto_detalle_partida(fila(descripcion=descripcion, texto_evidencia=evidencia))
        self.assertIn(descripcion, texto)
        self.assertIn(evidencia, texto)

    def test_vista_de_referencia_no_incluye_calculo_del_proyecto(self):
        texto = MOD.texto_detalle_partida(fila(metrado=20, parcial=1261.60))
        self.assertNotIn("Estimación del proyecto", texto)
        self.assertNotIn("Parcial del proyecto", texto)


class PantallasDetalleTest(unittest.TestCase):
    def panel(self, archivo, nombre):
        ruta = UI / archivo
        arbol = ast.parse(ruta.read_text(encoding="utf-8"))
        clase = next(n for n in arbol.body if isinstance(n, ast.ClassDef) and n.name == nombre)
        clase.bases = [ast.Name(id="object", ctx=ast.Load())]
        ns = {"texto_detalle_partida": MOD.texto_detalle_partida}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[clase], type_ignores=[])),
                     str(ruta), "exec"), ns)
        p = object.__new__(ns[nombre])
        p.app = SimpleNamespace(busy=False)
        p.revision = SimpleNamespace(describir_fuente=Mock(return_value=referencia()))
        p.detalle_texto, p.boton_abrir_pdf, p.detalle_frame = Mock(), Mock(), Mock()
        p.resultados = Mock(selection=Mock(return_value=("p1",)))
        p.consulta = SimpleNamespace(guardadas=True, filas={"p1": fila()})
        p.tabla = Mock(selection=Mock(return_value=("p1",)))
        p.partidas = {"p1": fila(metrado=Decimal("20"), precio=Decimal("63.08"),
                                  parcial=Decimal("1261.60"))}
        return p

    def texto(self, p):
        return p.detalle_texto.insert.call_args.args[1]

    def test_datos_guardados_muestra_contexto_evidencia_y_solo_lectura(self):
        p = self.panel("procesamiento_panel.py", "ProcesamientoPanel")
        antes = copy.deepcopy(p.consulta.filas)
        p.actualizar_detalle()
        self.assertIn("Ubicación: Pataz", self.texto(p))
        self.assertIn(p.consulta.filas["p1"]["texto_evidencia"], self.texto(p))
        p.detalle_texto.configure.assert_called_with(state="disabled")
        p.detalle_texto.yview_moveto.assert_called_once_with(0)
        p.boton_abrir_pdf.configure.assert_called_once_with(state="normal")
        self.assertEqual(p.consulta.filas, antes)

    def test_cambiar_a_sin_seleccion_limpia_detalle_anterior(self):
        p = self.panel("procesamiento_panel.py", "ProcesamientoPanel")
        p.actualizar_detalle()
        p.resultados.selection.return_value = ()
        p.actualizar_detalle()
        self.assertNotIn("Obra registrada", self.texto(p))
        self.assertIn("Selecciona una partida", self.texto(p))
        p.boton_abrir_pdf.configure.assert_called_with(state="disabled")

    def test_sin_pdf_muestra_evidencia_y_desactiva_apertura(self):
        p = self.panel("procesamiento_panel.py", "ProcesamientoPanel")
        p.revision.describir_fuente.return_value = referencia(False, "PDF ausente")
        p.actualizar_detalle()
        self.assertIn("PDF ausente", self.texto(p))
        self.assertIn("Descripción | Unidad", self.texto(p))
        p.boton_abrir_pdf.configure.assert_called_once_with(state="disabled")

    def test_hallazgos_conservan_visibilidad_anterior_del_panel(self):
        p = self.panel("procesamiento_panel.py", "ProcesamientoPanel")
        p.consulta.guardadas = False
        p.actualizar_detalle()
        p.detalle_frame.grid_remove.assert_called_once()
        p.detalle_texto.insert.assert_not_called()

    def test_estimador_muestra_calculo_y_misma_evidencia(self):
        p = self.panel("estimacion_partidas.py", "EstimacionPartidas")
        p.actualizar_detalle()
        self.assertIn("Parcial del proyecto: PEN 1261.60", self.texto(p))
        self.assertIn("Ubicación: Pataz", self.texto(p))
        self.assertIn(p.partidas["p1"]["texto_evidencia"], self.texto(p))
        p.detalle_texto.configure.assert_called_with(state="disabled")
        p.detalle_texto.yview_moveto.assert_called_once_with(0)

    def test_estimador_sin_seleccion_no_conserva_fuente_anterior(self):
        p = self.panel("estimacion_partidas.py", "EstimacionPartidas")
        p.tabla.selection.return_value = ()
        p.actualizar_detalle()
        self.assertNotIn("presupuesto.pdf", self.texto(p))
        p.boton_abrir_pdf.configure.assert_called_once_with(state="disabled")


if __name__ == "__main__":
    unittest.main()
