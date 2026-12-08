"""Avisos de revisión y datos ausentes a partir del registro recibido."""

from sistema_costos.ui.tipos_monto import TIPOS_GENERALES, importes_visibles


ETIQUETAS_REVISION = {
    "pendiente": "Pendiente de revisión",
    "revisado": "Revisado (registro)",
    "rechazado": "Rechazado",
}


def tiene_dato(valor):
    return valor is not None and bool(str(valor).strip())


def etiqueta_revision(fila):
    estado = fila.get("estado")
    if not tiene_dato(estado):
        return "Sin registrar"
    return ETIQUETAS_REVISION.get(estado, f"No reconocido: {estado}")


def datos_ausentes(fila, referencia=None):
    """Distingue ausencia de invalidez; cero es un valor recibido, no un vacío."""
    datos = []
    if not tiene_dato(fila.get("descripcion")):
        datos.append("descripción")
    if not tiene_dato(fila.get("tipo_monto")):
        datos.append("tipo de valor")
    if not tiene_dato(fila.get("moneda")):
        datos.append("moneda")
    if fila.get("tipo_monto") in TIPOS_GENERALES:
        _, importe = importes_visibles(fila)
        if not tiene_dato(importe):
            datos.append("importe")
    else:
        for campo, nombre in (("unidad", "unidad"), ("precio_unitario_texto", "precio unitario")):
            if not tiene_dato(fila.get(campo)):
                datos.append(nombre)
    if not tiene_dato(fila.get("obra")) and not tiene_dato(fila.get("obra_clave")):
        datos.append("obra / referencia")
    for campo, nombre in (("anio", "año"), ("lugar", "lugar")):
        if not tiene_dato(fila.get(campo)):
            datos.append(nombre)
    documento = getattr(referencia, "documento", None)
    if not tiene_dato(documento):
        documento = fila.get("documento_nombre")
    pagina = getattr(referencia, "pagina", None)
    if pagina is None:
        pagina = fila.get("pagina")
    for valor, nombre in ((documento, "documento"), (pagina, "página"),
                          (fila.get("fuente"), "fuente"), (fila.get("texto_evidencia"), "evidencia")):
        if not tiene_dato(valor):
            datos.append(nombre)
    return datos


def texto_revision_partida(fila, referencia=None):
    lineas = [f"Estado de revisión registrado: {etiqueta_revision(fila)}."]
    estado = fila.get("estado")
    if estado == "rechazado":
        lineas.append("Registro rechazado: no está disponible para estimar.")
    elif estado == "pendiente":
        lineas.append("Pendiente de cotejo con el documento de origen.")
    elif estado == "revisado":
        lineas.append("El estado revisado no acredita por sí solo la validación técnica del precio.")
    else:
        lineas.append("Comprueba el estado de revisión antes de usar la referencia.")
    ausentes = datos_ausentes(fila, referencia)
    if ausentes:
        lineas.append("Datos sin registrar: " + ", ".join(ausentes) + ".")
    else:
        lineas.append("Los campos consultados contienen datos; su exactitud requiere cotejo.")
    lineas.append("Guardar una selección no equivale a validar técnicamente un precio.")
    return "\n".join(lineas)
