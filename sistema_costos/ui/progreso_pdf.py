"""Presentación del avance informado por el servicio; no procesa documentos."""


class EstadoProgresoPDF:
    def __init__(self, *, lote=False):
        self.lote = lote
        self.texto = "Preparando el procesamiento…"
        self.fraccion = None
        self.terminado = False

    def actualizar(self, evento):
        if self.terminado:
            return
        etapa = evento.get("etapa")
        self.fraccion = None
        prefijo = "PDF actual del archivo comprimido · " if self.lote else ""
        if etapa in ("lectura", "ocr", "pagina_completa"):
            pagina, total = evento.get("pagina"), evento.get("total_paginas")
            valido = (type(pagina) is int and type(total) is int
                      and total > 0 and 1 <= pagina <= total)
            accion = {"lectura": "Leyendo", "ocr": "Aplicando OCR a",
                      "pagina_completa": "Revisada"}[etapa]
            if valido:
                completadas = pagina if etapa == "pagina_completa" else pagina - 1
                self.fraccion = completadas / total
                self.texto = (f"{prefijo}{accion} la página {pagina} de {total}. "
                              f"Páginas recorridas: {completadas}/{total} "
                              f"({self.fraccion:.0%}).")
                if etapa == "pagina_completa" and pagina == total:
                    self.texto += " Recorrido de páginas terminado; esperando el resultado."
            else:
                self.texto = f"{prefijo}{accion} el PDF. Total de páginas no disponible."
        elif etapa == "cache":
            self.texto = f"{prefijo}Recuperando resultados guardados, sin repetir la extracción…"
        elif etapa == "guardado":
            self.texto = f"{prefijo}Resultados guardados; esperando el resumen de la operación."
        elif etapa == "fin":
            resultado = evento.get("resultado") or {}
            self.terminado = True
            if resultado.get("lote"):
                lote = resultado["lote"]
                self.texto = (f"Archivo comprimido procesado: {lote['documentos_procesados']} PDFs. "
                              "Consulta el resumen y los avisos de la operación.")
            elif resultado.get("ocr_incompleto"):
                self.texto = "Lectura terminada con OCR incompleto. Revisa los avisos antes de usar los resultados."
            elif resultado.get("desde_cache"):
                self.texto = "Resultados recuperados del guardado, sin repetir la extracción."
            else:
                self.texto = "Nueva lectura del PDF terminada. Revisa los hallazgos y sus avisos."
        elif etapa == "error":
            self.terminado = True
            self.texto = "No se completó el procesamiento. Revisa el mensaje de error antes de volver a intentarlo."
        else:
            self.texto = f"{prefijo}Procesando PDF; esperando información de avance…"
