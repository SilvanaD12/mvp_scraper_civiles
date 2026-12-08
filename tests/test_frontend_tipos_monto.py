"""Presentación de tipos recibidos y validación existente, sin red ni Tk."""
import ast
import copy
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from costeo_mvp.partidas import precio_partida
from sistema_costos.ui.revision_partida import etiqueta_revision, texto_revision_partida


RAIZ = Path(__file__).resolve().parents[1]
UI = RAIZ / "sistema_costos/ui"
SPEC = importlib.util.spec_from_file_location("tipos_presentacion", UI / "tipos_monto.py")
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


def fila(**cambios):
    return {**dict(
        id="p1", descripcion="Tubería PVC", unidad="M", moneda="PEN",
        tipo_monto="precio_unitario", precio_unitario_texto="63.08", monto_texto="63.08",
    ), **cambios}


def cargar(archivo, nombre, **entorno):
    ruta = UI / archivo
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))
    clase = next(n for n in arbol.body if isinstance(n, ast.ClassDef) and n.name == nombre)
    clase.bases = [ast.Name(id="object", ctx=ast.Load())]
    exec(compile(ast.fix_missing_locations(ast.Module(body=[clase], type_ignores=[])),
                 str(ruta), "exec"), entorno)
    return entorno[nombre]


class TiposMontoTest(unittest.TestCase):
    def test_etiquetas_de_los_tipos_existentes(self):
        esperadas = {
            "precio_unitario": "Precio unitario", "costo_directo": "Costo directo",
            "presupuesto_total": "Presupuesto total",
            "presupuesto_contractual": "Presupuesto contractual",
            "inversion_total": "Inversión total", "valor_referencial": "Valor referencial",
        }
        for tipo, esperado in esperadas.items():
            self.assertEqual(MOD.etiqueta_tipo_monto(fila(tipo_monto=tipo)), esperado)

    def test_ausente_no_se_clasifica_por_el_nombre_o_por_tener_precio(self):
        for tipo in (None, "", "  "):
            dato = fila(tipo_monto=tipo, descripcion="PRESUPUESTO TOTAL")
            self.assertEqual(MOD.etiqueta_tipo_monto(dato), "Sin registrar")
            self.assertIn("no está confirmado", MOD.aviso_tipo_monto(dato))

    def test_tipo_desconocido_se_mantiene_identificable(self):
        dato = fila(tipo_monto="nuevo_tipo")
        self.assertEqual(MOD.etiqueta_tipo_monto(dato), "No reconocido: nuevo_tipo")
        self.assertIn("nuevo_tipo", MOD.aviso_tipo_monto(dato))

    def test_precio_unitario_no_repite_el_mismo_importe_como_otro_monto(self):
        self.assertEqual(MOD.importes_visibles(fila()), ("63.08", ""))

    def test_importe_adicional_no_se_pierde_ni_se_calcula(self):
        dato = fila(monto_texto="630.80")
        self.assertEqual(MOD.importes_visibles(dato), ("63.08", "630.80"))

    def test_montos_generales_no_llenan_columna_de_precio_unitario(self):
        for tipo in ("costo_directo", "presupuesto_total", "presupuesto_contractual",
                     "inversion_total", "valor_referencial"):
            with self.subTest(tipo=tipo):
                dato = fila(tipo_monto=tipo, precio_unitario_texto="999", monto_texto="450,00")
                self.assertEqual(MOD.importes_visibles(dato), ("", "450,00"))
                self.assertIn("No lo uses como precio unitario", MOD.aviso_tipo_monto(dato))

    def test_general_con_importe_en_campo_anterior_lo_conserva_sin_llamarlo_precio(self):
        dato = fila(tipo_monto="costo_directo", precio_unitario_texto="450,00", monto_texto=None)
        self.assertEqual(MOD.importes_visibles(dato), ("", "450,00"))

    def test_tipo_ausente_conserva_textos_de_los_campos_recibidos(self):
        dato = fila(tipo_monto=None, precio_unitario_texto="1.234,50", monto_texto="9,99")
        self.assertEqual(MOD.importes_visibles(dato), ("1.234,50", "9,99"))

    def test_cero_no_se_convierte_en_ausente(self):
        dato = fila(tipo_monto="presupuesto_total", monto_texto=0)
        self.assertEqual(MOD.importes_visibles(dato), ("", "0"))

    def test_presentacion_no_modifica_ningun_dato(self):
        dato = fila(tipo_monto="costo_directo")
        anterior = copy.deepcopy(dato)
        MOD.etiqueta_tipo_monto(dato)
        MOD.importes_visibles(dato)
        MOD.aviso_tipo_monto(dato)
        self.assertEqual(dato, anterior)


class PantallaTiposTest(unittest.TestCase):
    def panel(self, dato=None, guardadas=True):
        clase = cargar(
            "procesamiento_panel.py", "ProcesamientoPanel",
            precio_partida=precio_partida,
            etiqueta_tipo_monto=MOD.etiqueta_tipo_monto,
            importes_visibles=MOD.importes_visibles,
            aviso_tipo_monto=MOD.aviso_tipo_monto,
            etiqueta_revision=etiqueta_revision,
            texto_revision_partida=texto_revision_partida,
        )
        p = object.__new__(clase)
        dato = fila() if dato is None else dato
        p.app = SimpleNamespace(busy=False, notice=Mock(), tabs=Mock())
        p.consulta = SimpleNamespace(
            guardadas=guardadas, filas={dato["id"]: dato}, marcados=set(),
            actualizar=Mock(return_value=[dato]),
        )
        p.actual, p.ruta_pendiente = None, None
        p.resultados = Mock(selection=Mock(return_value=(dato["id"],)),
                            get_children=Mock(return_value=[]))
        for nombre in ("boton_procesar", "boton_todos", "boton_guardar", "boton_cancelar",
                       "boton_estimar", "acciones_hallazgos", "ayuda_acciones", "contador",
                       "estado_vacio"):
            setattr(p, nombre, Mock())
        for nombre in ("actualizar_detalle", "actualizar_recorrido", "actualizar_biblioteca",
                       "contar", "mostrar_vacio"):
            setattr(p, nombre, Mock())
        for nombre in ("busqueda", "filtro_obra", "filtro_anio", "filtro_lugar",
                       "filtro_diametro", "filtro_material", "filtro_unidad"):
            setattr(p, nombre, Mock(get=Mock(return_value="")))
        p.ambito = Mock(get=Mock(return_value="Todos los documentos"))
        p.vista = Mock(get=Mock(return_value="Datos guardados" if guardadas else "Hallazgos sin incorporar"))
        return p

    def test_tabla_muestra_tipo_importe_y_mantiene_identificador(self):
        p = self.panel(fila(tipo_monto="presupuesto_total", precio_unitario_texto=None,
                            monto_texto="450,00"))
        p.actualizar_resultados()
        llamada = p.resultados.insert.call_args.kwargs
        self.assertEqual(llamada["iid"], "p1")
        self.assertEqual(llamada["values"][2:6], ("Presupuesto total", "M", "", "450,00"))

    def test_precio_valido_sigue_habilitando_estimador_con_ayuda_de_cotejo(self):
        p = self.panel()
        p.actualizar_acciones()
        p.boton_estimar.configure.assert_called_once_with(state="normal")
        texto = p.ayuda_acciones.configure.call_args.kwargs["text"]
        self.assertIn("Precio unitario", texto)
        self.assertIn("Coteja unidad, moneda y evidencia", texto)

    def test_general_guardado_no_se_puede_enviar_como_precio_unitario(self):
        p = self.panel(fila(tipo_monto="costo_directo", monto_texto="450,00"))
        p.actualizar_acciones()
        p.boton_estimar.configure.assert_called_once_with(state="disabled")
        self.assertIn("monto general", p.ayuda_acciones.configure.call_args.kwargs["text"])

    def test_legacy_sin_tipo_conserva_validacion_del_backend_y_avisa(self):
        p = self.panel(fila(tipo_monto=None))
        p.actualizar_acciones()
        p.boton_estimar.configure.assert_called_once_with(state="normal")
        self.assertIn("no está confirmado", p.ayuda_acciones.configure.call_args.kwargs["text"])

    def test_precio_sin_moneda_se_mantiene_inhabilitado(self):
        p = self.panel(fila(moneda=None))
        p.actualizar_acciones()
        p.boton_estimar.configure.assert_called_once_with(state="disabled")
        self.assertIn("moneda", p.ayuda_acciones.configure.call_args.kwargs["text"])

    def test_tipo_desconocido_no_se_presenta_como_precio_validado(self):
        p = self.panel(fila(tipo_monto="otro"))
        p.actualizar_acciones()
        p.boton_estimar.configure.assert_called_once_with(state="disabled")
        self.assertIn("Tipo no reconocido", p.ayuda_acciones.configure.call_args.kwargs["text"])

    def test_hallazgos_mantienen_guardado_y_ocultan_envio_al_estimador(self):
        p = self.panel(fila(tipo_monto="presupuesto_total"), guardadas=False)
        p.actualizar_acciones()
        p.boton_estimar.pack_forget.assert_called_once()
        p.acciones_hallazgos.pack.assert_called_once()
        self.assertIn("monto general", p.ayuda_acciones.configure.call_args.kwargs["text"])

    def test_incluso_si_se_invoca_la_accion_el_estimador_rechaza_un_general(self):
        p = self.panel(fila(tipo_monto="presupuesto_total"))
        dialogo = Mock()
        clase = cargar("estimacion_partidas.py", "EstimacionPartidas",
                       precio_partida=precio_partida, DialogoMetrado=dialogo)
        estimador = object.__new__(clase)
        estimador.app = p.app
        estimador.partidas = {}
        p.app.estimacion_partidas = estimador
        p.enviar_estimador()
        dialogo.assert_not_called()
        p.app.tabs.set.assert_not_called()
        self.assertEqual(estimador.partidas, {})
        p.app.notice.assert_called_once()

    def test_trabajo_en_curso_mantiene_accion_deshabilitada(self):
        p = self.panel()
        p.app.busy = True
        p.actualizar_acciones()
        p.boton_estimar.configure.assert_called_once_with(state="disabled")


class CompatibilidadImportesTest(unittest.TestCase):
    def test_tipos_emitidos_por_el_extractor_tienen_etiqueta(self):
        from sistema_costos.services.extraccion_costos import TIPOS_MONTO
        for tipo in set(TIPOS_MONTO.values()):
            self.assertIn(tipo, MOD.TIPOS_GENERALES)
            self.assertFalse(MOD.etiqueta_tipo_monto(fila(tipo_monto=tipo)).startswith("No reconocido"))

    def test_todos_los_generales_se_muestran_y_se_bloquean_para_estimar(self):
        for tipo in MOD.TIPOS_GENERALES:
            with self.subTest(tipo=tipo):
                dato = fila(tipo_monto=tipo, monto_texto="1.234,50")
                p = PantallaTiposTest().panel(dato)
                p.actualizar_resultados()
                self.assertEqual(p.resultados.insert.call_args.kwargs["values"][4:6], ("", "1.234,50"))
                p.actualizar_acciones()
                p.boton_estimar.configure.assert_called_with(state="disabled")

    def test_detalle_reconoce_los_nuevos_generales_y_conserva_evidencia(self):
        from sistema_costos.ui.detalle_partida import texto_detalle_partida
        for tipo in MOD.TIPOS_GENERALES:
            dato = fila(tipo_monto=tipo, precio_unitario_texto=None, monto_texto="123,45",
                        texto_evidencia="IGV 18% S/ 123,45", pagina=2)
            texto = texto_detalle_partida(dato)
            self.assertIn("Tipo de valor: " + MOD.ETIQUETAS_TIPO[tipo], texto)
            self.assertIn("Monto general original: 123,45", texto)
            self.assertIn(dato["texto_evidencia"], texto)
            self.assertIn("Precio unitario original: Sin registrar", texto)

    def test_detalle_de_general_legacy_no_lo_presenta_como_precio(self):
        from sistema_costos.ui.detalle_partida import texto_detalle_partida
        dato = fila(tipo_monto="igv", precio_unitario_texto="123,45", monto_texto=None)
        antes = copy.deepcopy(dato)
        texto = texto_detalle_partida(dato)
        self.assertIn("Monto general original: 123,45", texto)
        self.assertNotIn("Precio unitario original: 123,45", texto)
        self.assertEqual(dato, antes)

    def test_historico_no_invita_a_usar_un_precio_unitario(self):
        from sistema_costos.ui.detalle_partida import texto_detalle_partida
        dato = fila(vigente=0)
        aviso = MOD.aviso_tipo_monto(dato)
        self.assertIn("Extracción anterior", aviso)
        self.assertNotIn("Precio unitario: importe por unidad", aviso)
        self.assertIn("No está disponible para estimar", texto_detalle_partida(dato))

    def test_pantalla_conserva_rechazo_de_hallazgo_historico(self):
        p = PantallaTiposTest().panel(fila(vigente=0))
        p.actualizar_acciones()
        p.boton_estimar.configure.assert_called_with(state="disabled")
        self.assertIn("Extracción anterior", p.ayuda_acciones.configure.call_args.kwargs["text"])


if __name__ == "__main__":
    unittest.main()
