"""Presentación de referencias reunidas en memoria durante esta sesión."""
from copy import deepcopy

from .detalle_partida import dato_detalle
from .revision_partida import etiqueta_revision, tiene_dato
from .tipos_monto import etiqueta_tipo_monto, importes_visibles

MAX_REFERENCIAS = 6


def agregar_referencia(referencias, fila):
    identificador = fila.get('id')
    if not tiene_dato(identificador):
        raise ValueError('Esta fila no tiene identificador para comparar.')
    if identificador not in referencias and len(referencias) >= MAX_REFERENCIAS:
        raise ValueError('La comparación admite hasta seis referencias. Quita una o vacía la comparación.')
    referencias[identificador] = deepcopy(fila)


def valores_referencia(fila, referencia=None):
    precio, importe = importes_visibles(fila)
    obra = fila.get('obra') if tiene_dato(fila.get('obra')) else fila.get('obra_clave')
    documento = getattr(referencia, 'documento', None) or fila.get('documento_nombre')
    pagina = getattr(referencia, 'pagina', None)
    if pagina is None:
        pagina = fila.get('pagina')
    return tuple(dato_detalle(v) for v in (
        fila.get('descripcion'), etiqueta_tipo_monto(fila), fila.get('unidad'),
        precio, importe, fila.get('moneda'), obra, fila.get('anio'), fila.get('lugar'),
        documento, pagina, fila.get('fuente'), etiqueta_revision(fila),
        'Actual' if fila.get('vigente', 1) else 'Extracción anterior',
    ))


def aviso_comparacion(filas):
    filas = list(filas)
    avisos = ['Comparación visual: comprueba descripción, especificaciones, año y lugar en cada fuente. '
              'Coincidir en unidad y moneda no confirma que las partidas sean equivalentes.']
    for campo, nombre in (('unidad', 'unidades'), ('moneda', 'monedas')):
        valores = [f.get(campo) for f in filas]
        if any(not tiene_dato(v) for v in valores):
            avisos.append(f'Hay {nombre} sin registrar.')
        # Se comparan los textos recibidos; no se deducen equivalencias.
        if len({str(v) for v in valores if tiene_dato(v)}) > 1:
            avisos.append(f'Las {nombre} registradas difieren; no se convierten ni se unifican.')
    if any(f.get('tipo_monto') != 'precio_unitario' for f in filas):
        avisos.append('Hay montos generales o tipos sin confirmar: no todos los importes son precios unitarios.')
    if any(not f.get('vigente', 1) for f in filas):
        avisos.append('Hay referencias de una extracción anterior.')
    if any(f.get('estado') != 'revisado' for f in filas):
        avisos.append('Hay referencias pendientes, rechazadas o sin estado confirmado. Revisa el detalle.')
    avisos.append('Copias de la sesión al añadir cada fila; volver a añadirla actualiza su copia. '
                  'No se guardan al cerrar la aplicación ni modifican la estimación o la revisión.')
    return '\n'.join(avisos)
