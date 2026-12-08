"""Etiquetas y avisos de interfaz para tipos recibidos del backend."""


ETIQUETAS_TIPO = {
    "precio_unitario": "Precio unitario",
    "costo_directo": "Costo directo",
    "presupuesto_total": "Presupuesto total",
    "presupuesto_contractual": "Presupuesto contractual",
    "inversion_total": "Inversión total",
    "valor_referencial": "Valor referencial",
    "costo_total": "Costo total",
    "presupuesto_base": "Presupuesto base",
    "valor_estimado": "Valor estimado",
    "monto_adjudicado": "Monto adjudicado",
    "monto_oferta": "Monto de oferta",
    "gastos_generales": "Gastos generales",
    "utilidad": "Utilidad",
    "igv": "IGV",
}
TIPOS_GENERALES = frozenset(ETIQUETAS_TIPO) - {"precio_unitario"}


def etiqueta_tipo_monto(fila):
    tipo = fila.get("tipo_monto")
    if tipo is None or not str(tipo).strip():
        return "Sin registrar"
    return ETIQUETAS_TIPO.get(tipo, f"No reconocido: {tipo}")


def texto_importe(valor):
    return "" if valor is None else str(valor)


def importes_visibles(fila):
    """Ubica textos originales según su tipo registrado, sin convertirlos."""
    precio = texto_importe(fila.get("precio_unitario_texto"))
    monto = texto_importe(fila.get("monto_texto"))
    tipo = fila.get("tipo_monto")
    if tipo in TIPOS_GENERALES:
        return "", monto if monto.strip() else precio
    if tipo == "precio_unitario" and precio.strip() == monto.strip():
        monto = ""
    return precio, monto


def aviso_tipo_monto(fila):
    if not fila.get("vigente", 1):
        return ("Extracción anterior: este hallazgo se conserva como historial. "
                "No está disponible para estimar; revisa el documento actualizado.")
    tipo = fila.get("tipo_monto")
    if tipo == "precio_unitario":
        return "Precio unitario: importe por unidad. Coteja unidad, moneda y evidencia en el PDF."
    if tipo in TIPOS_GENERALES:
        return (f"{etiqueta_tipo_monto(fila)}: registrado como monto general. "
                "No lo uses como precio unitario de una partida.")
    if tipo is None or not str(tipo).strip():
        return ("Tipo de valor sin registrar. Revisa el PDF antes de usar el importe; "
                "el tipo no está confirmado.")
    return f"Tipo no reconocido: {tipo}. Revisa el documento para identificar el importe."
