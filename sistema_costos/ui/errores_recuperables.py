"""Mensajes de interfaz a partir del error recibido, sin reintentos ni escrituras."""
import sqlite3
from urllib.error import URLError


def cadena_errores(error):
    """Sigue causas explícitas sin recorrer dos veces el mismo error."""
    cadena, vistos = [], set()
    actual = error
    while isinstance(actual, BaseException) and id(actual) not in vistos:
        cadena.append(actual)
        vistos.add(id(actual))
        actual = actual.__cause__
    return cadena


def presentar_error(error, *, operacion=None, fase='ejecucion'):
    cadena = cadena_errores(error)
    operacion = str(operacion or 'Operación de la aplicación')
    if fase == 'presentacion':
        titulo = 'No se pudo mostrar o actualizar el resultado'
        guia = ('La tarea terminó, pero falló la presentación o la actualización de la pantalla. '
                'Revisa Guardados y la biblioteca antes de repetir la operación: puede haber resultados registrados.')
    elif any(isinstance(e, FileNotFoundError) for e in cadena):
        titulo = 'No se encontró un archivo o recurso necesario'
        guia = ('Comprueba en el detalle qué archivo o recurso falta. Si es el PDF, revisa su ubicación '
                'y vuelve a cargarlo desde Procesar PDFs, o descárgalo otra vez desde su fuente. '
                'Puedes consultar los resultados ya guardados sin volver a procesarlo.')
    elif any(isinstance(e, PermissionError) for e in cadena):
        titulo = 'No se pudo acceder al archivo o recurso'
        guia = ('Comprueba los permisos de la ubicación y si otra aplicación está usando el archivo. '
                'Después repite la acción manualmente. Puedes revisar los registros disponibles en Guardados y en la biblioteca.')
    elif any(isinstance(e, (TimeoutError, ConnectionError, URLError)) for e in cadena):
        titulo = 'No se completó la comunicación con el servicio'
        guia = ('Revisa tu conexión y vuelve a consultar el portal más tarde. '
                'Mientras tanto, puedes abrir las consultas y los documentos que ya estén guardados.')
    elif any(isinstance(e, sqlite3.Error) for e in cadena):
        titulo = 'No se completó la operación con los datos locales'
        guia = ('Revisa el detalle y cierra otras instancias de la aplicación si están usando los datos. '
                'Antes de repetir una acción de guardado, comprueba si su registro aparece. '
                'Si el problema continúa, conserva el detalle para comunicarlo.')
    elif any(isinstance(e, ValueError) for e in cadena):
        titulo = 'Revisa los datos o el documento de la operación'
        guia = ('Consulta el detalle para identificar el dato, formato o documento que requiere atención. '
                'Corrígelo y repite la acción manualmente. Para consultar información existente, usa Guardados o la biblioteca.')
    else:
        titulo = 'No se pudo completar la operación'
        guia = ('Consulta el detalle y comprueba el resultado en Guardados y en la biblioteca antes de repetir la acción. '
                'Si el problema continúa, copia el detalle para comunicarlo.')
    if cadena:
        detalle = '\n\nCausa recibida:\n'.join(
            f'{type(e).__name__}: {str(e) or "Sin mensaje adicional"}' for e in cadena)
    else:
        detalle = str(error) if error is not None else 'Sin detalle adicional'
    return {'titulo': titulo, 'operacion': operacion, 'guia': guia,
            'detalle': f'Operación: {operacion}\nFase: {fase}\n\n{detalle}',
            'nota': 'Esta ventana no repite la operación. Revisa lo registrado antes de volver a intentarlo.'}
