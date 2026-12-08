"""Estados y ausencia de datos sin convertir la selección en validación técnica."""
import copy
from decimal import Decimal
from types import SimpleNamespace
import unittest

import test_frontend_tipos_monto as tipos_test
from sistema_costos.ui.revision_partida import etiqueta_revision, datos_ausentes, texto_revision_partida
from sistema_costos.ui.detalle_partida import texto_detalle_partida


def fila(**cambios):
    return {**dict(id='p1', descripcion='Tubería PVC', estado='pendiente', vigente=1,
                   tipo_monto='precio_unitario', unidad='M', moneda='PEN',
                   precio_unitario_texto='63.08', obra='Obra A', anio=2023, lugar='Pataz',
                   documento_nombre='costos.pdf', pagina=13, fuente='CARGA MANUAL',
                   texto_evidencia='Tubería | M | 63.08'), **cambios}


class RevisionDatosTest(unittest.TestCase):
    def test_estados_conocidos_se_presentan_sin_aprobar_el_precio(self):
        for estado, etiqueta in [('pendiente','Pendiente de revisión'),
                                  ('revisado','Revisado (registro)'), ('rechazado','Rechazado')]:
            self.assertEqual(etiqueta_revision(fila(estado=estado)), etiqueta)
            self.assertIn('Guardar una selección no equivale a validar técnicamente', texto_revision_partida(fila(estado=estado)))

    def test_guardar_no_implica_revisado_ni_completa_estado_ausente(self):
        for estado in (None, '', '  '):
            dato = fila(estado=estado, guardado_en='2026-12-08')
            self.assertEqual(etiqueta_revision(dato), 'Sin registrar')
            self.assertIn('Comprueba el estado', texto_revision_partida(dato))

    def test_estado_desconocido_se_conserva_identificable(self):
        self.assertEqual(etiqueta_revision(fila(estado='por_verificar')), 'No reconocido: por_verificar')

    def test_precio_unitario_sin_campos_clave_se_senala(self):
        faltan = datos_ausentes(fila(unidad=None, moneda=' ', precio_unitario_texto=None))
        self.assertEqual(faltan, ['moneda', 'unidad', 'precio unitario'])

    def test_ceros_no_se_confunden_con_ausencias(self):
        self.assertEqual(datos_ausentes(fila(precio_unitario_texto='0', anio=0, pagina=0)), [])

    def test_valor_invalido_recibido_no_se_etiqueta_como_ausente(self):
        self.assertNotIn('precio unitario', datos_ausentes(fila(precio_unitario_texto='texto')))

    def test_general_sin_unidad_no_se_describe_como_partida_incompleta(self):
        dato = fila(tipo_monto='igv', unidad=None, precio_unitario_texto=None, monto_texto='0')
        self.assertEqual(datos_ausentes(dato), [])

    def test_general_legacy_conserva_importe_del_campo_anterior(self):
        dato = fila(tipo_monto='presupuesto_total', unidad=None, monto_texto=None)
        self.assertNotIn('importe', datos_ausentes(dato))
        self.assertNotIn('unidad', datos_ausentes(dato))

    def test_general_sin_ningun_importe_se_senala(self):
        dato = fila(tipo_monto='igv', unidad=None, precio_unitario_texto=None, monto_texto=' ')
        self.assertEqual(datos_ausentes(dato), ['importe'])

    def test_contexto_faltante_no_se_deduce_de_nombre_y_descripcion(self):
        faltan = datos_ausentes(fila(obra=None, anio=None, lugar=None, documento_nombre='Pataz_2026.pdf'))
        self.assertEqual(faltan, ['obra / referencia', 'año', 'lugar'])

    def test_clave_de_obra_existente_es_referencia_sin_inventar_datos(self):
        self.assertNotIn('obra / referencia', datos_ausentes(fila(obra=' ', obra_clave='507544')))

    def test_procedencia_y_evidencia_ausentes_se_identifican(self):
        faltan = datos_ausentes(fila(documento_nombre=None, pagina=None, fuente='', texto_evidencia=' '))
        self.assertEqual(faltan, ['documento', 'página', 'fuente', 'evidencia'])

    def test_referencia_disponible_completa_solo_la_presentacion(self):
        dato = fila(documento_nombre=None, pagina=None)
        antes = copy.deepcopy(dato)
        self.assertEqual(datos_ausentes(dato, SimpleNamespace(documento='fuente.pdf', pagina=2)), [])
        self.assertEqual(dato, antes)

    def test_campos_presentes_no_se_declaran_tecnicamente_validados(self):
        texto = texto_revision_partida(fila(estado='revisado'))
        self.assertIn('no acredita por sí solo la validación técnica', texto)
        self.assertIn('su exactitud requiere cotejo', texto)

    def test_tipo_ausente_se_senala_sin_inferirlo_del_importe(self):
        self.assertIn('tipo de valor', datos_ausentes(fila(tipo_monto=None)))


class RevisionPantallaTest(unittest.TestCase):
    def test_revision_en_tabla_conserva_id_y_casilla_de_eleccion(self):
        p = tipos_test.PantallaTiposTest().panel(fila(estado='pendiente'), guardadas=False)
        p.actualizar_resultados()
        datos = p.resultados.insert.call_args.kwargs
        self.assertEqual(datos['iid'], 'p1')
        self.assertEqual(datos['values'][0], '☐')
        self.assertEqual(datos['values'][7], 'Pendiente de revisión')

    def test_guardado_pendiente_se_advierte_sin_cambiar_validacion_existente(self):
        p = tipos_test.PantallaTiposTest().panel(fila())
        p.actualizar_acciones()
        p.boton_estimar.configure.assert_called_with(state='normal')
        texto = p.ayuda_acciones.configure.call_args.kwargs['text']
        self.assertIn('Pendiente de revisión', texto)
        self.assertIn('no equivale a validar técnicamente', texto)

    def test_rechazado_no_se_envia_a_estimar_aunque_tenga_datos(self):
        p = tipos_test.PantallaTiposTest().panel(fila(estado='rechazado'))
        p.actualizar_acciones()
        p.boton_estimar.configure.assert_called_with(state='disabled')
        self.assertIn('Registro rechazado', p.ayuda_acciones.configure.call_args.kwargs['text'])

    def test_revisado_con_precio_invalido_conserva_bloqueo_del_servicio(self):
        p = tipos_test.PantallaTiposTest().panel(fila(estado='revisado', precio_unitario_texto='0'))
        p.actualizar_acciones()
        p.boton_estimar.configure.assert_called_with(state='disabled')
        self.assertIn('mayor que cero', p.ayuda_acciones.configure.call_args.kwargs['text'])

    def test_historico_conserva_estado_de_revision_y_aviso_de_no_vigencia(self):
        p = tipos_test.PantallaTiposTest().panel(fila(estado='revisado', vigente=0))
        p.actualizar_acciones()
        p.boton_estimar.configure.assert_called_with(state='disabled')
        texto = p.ayuda_acciones.configure.call_args.kwargs['text']
        self.assertIn('Extracción anterior', texto)
        self.assertIn('Revisado (registro)', texto)

    def test_detalle_y_estimador_muestran_revision_sin_modificar_calculo(self):
        dato = fila(estado='pendiente', metrado=Decimal('10'), precio=Decimal('63.08'), parcial=Decimal('630.80'))
        antes = copy.deepcopy(dato)
        for estimacion in (False, True):
            texto = texto_detalle_partida(dato, estimacion=estimacion)
            self.assertIn('Revisión y datos disponibles', texto)
            self.assertIn('Pendiente de revisión', texto)
            self.assertIn(dato['texto_evidencia'], texto)
        self.assertEqual(dato, antes)


if __name__ == '__main__':
    unittest.main()
