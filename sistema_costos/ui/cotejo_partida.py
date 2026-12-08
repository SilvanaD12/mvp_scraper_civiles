"""Consulta de contexto ya almacenado para cotejo visual, sin extracción."""


def contexto_pagina(fila, consultar_paginas):
    contenido = dict(texto=None, texto_pdf=None, texto_ocr=None, metodo=None)
    avisos = []
    if not fila.get("vigente", 1):
        avisos.append("Hallazgo de una extracción anterior: el texto de página disponible puede "
                      "corresponder a una extracción más reciente. Coteja el PDF original.")
    documento, pagina = fila.get("documento_id"), fila.get("pagina")
    if not isinstance(documento, str) or not documento.strip() or type(pagina) is not int or pagina < 1:
        avisos.append("Falta un documento o una página de referencia válida para consultar el contexto guardado.")
    else:
        try:
            registros = consultar_paginas(documento)
            registro = next((p for p in registros
                             if p.get("documento_id") == documento
                             and type(p.get("pagina")) is int and p["pagina"] == pagina), None)
        except Exception as error:
            avisos.append(f"No se pudo consultar el texto guardado: {error}. "
                          "La evidencia de la fila sigue disponible; puedes volver a abrir esta ventana.")
        else:
            if registro is None:
                avisos.append("No hay texto de esta página en el procesamiento guardado. "
                              "La evidencia de la fila sigue disponible.")
            else:
                for campo in contenido:
                    contenido[campo] = registro.get(campo)
                if not str(contenido["texto"] or "").strip():
                    avisos.append("La página no tiene texto de contexto registrado. Revisa el PDF original.")
    contenido["aviso"] = "\n".join(avisos)
    return contenido


def etiqueta_metodo(metodo):
    etiquetas = {"texto_pdf": "Texto digital", "ocr": "OCR", "mixto": "Texto digital y OCR",
                 "sin_texto": "Sin texto recuperado"}
    if metodo is None or not str(metodo).strip():
        return "Sin registrar"
    return etiquetas.get(metodo, f"No reconocido: {metodo}")
