from datetime import datetime

FORMATO_FECHA = "%d/%m/%Y"
FORMATO_FECHA_FORMULARIO = "%Y-%m-%d"
FORMATO_HORA = "%H:%M"


def parsear_fecha(fecha):
    """Convierte un texto "DD/MM/AAAA" en date."""
    if not fecha:
        raise ValueError("El campo fecha no puede estar vacío")
    try:
        return datetime.strptime(fecha, FORMATO_FECHA).date()
    except ValueError:
        raise ValueError(f"Formato de fecha inválido: '{fecha}' (se espera DD/MM/AAAA)")


def parsear_hora(hora, tipo_de_horario):
    """Convierte un texto "HH:MM" en time. tipo_de_horario se usa en el mensaje de error."""
    if not hora:
        raise ValueError(f"El campo {tipo_de_horario} no puede estar vacío")
    try:
        return datetime.strptime(hora, FORMATO_HORA).time()
    except ValueError:
        raise ValueError(f"Formato de {tipo_de_horario} inválido: '{hora}' (se espera HH:MM)")


def parsear_horario(fecha, hora_inicio, hora_fin):
    """Parsea juntos la fecha y las dos horas de un evento. Devuelve (fecha, hora_inicio, hora_fin)."""
    return (
        parsear_fecha(fecha),
        parsear_hora(hora_inicio, "hora de inicio"),
        parsear_hora(hora_fin, "hora de finalización"),
    )


def fecha_del_formulario(texto):
    """Pasa la fecha de un <input type="date"> ("AAAA-MM-DD") al formato del dominio ("DD/MM/AAAA")."""
    if not texto:
        raise ValueError("El campo fecha no puede estar vacío")
    try:
        return datetime.strptime(texto, FORMATO_FECHA_FORMULARIO).strftime(FORMATO_FECHA)
    except ValueError:
        raise ValueError(f"Formato de fecha inválido: '{texto}'")
