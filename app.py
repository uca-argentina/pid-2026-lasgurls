"""JuntApp: rutas de Flask y armado de los datos que muestran las plantillas.

Organización del archivo (buscá los títulos en mayúsculas):
    CONFIGURACIÓN · AYUDAS PARA LAS RUTAS · TEXTOS Y FECHAS · DATOS QUE SE REUSAN EN UN MISMO PEDIDO
    HEADER · REGISTRO Y LOGIN · PERFIL · EVENTOS DEL USUARIO · INICIO · CALENDARIO
    FORMULARIOS CON HORARIO (EVENTO Y JUNTADA) · ACCIONES SOBRE JUNTADAS · ENCUESTAS · CHECK-IN
    COMENTARIOS Y GASTOS · AMISTADES · GRUPOS · CATEGORÍAS · NOTIFICACIONES · DISPONIBILIDAD

Regla general de cada ruta POST:
    1. leer el formulario,
    2. crear el objeto del dominio (valida y lanza ValueError si algo está mal),
    3. guardarlo con el módulo de base_datos correspondiente,
    4. redirigir (o volver a mostrar el formulario con el error y código 400).
"""

import calendar as modulo_calendario
import os
import secrets
import time as modulo_tiempo
import unicodedata
from datetime import date, datetime, time, timedelta
from functools import wraps

if hasattr(modulo_tiempo, "tzset"):
    os.environ.setdefault("TZ", "America/Argentina/Buenos_Aires")
    modulo_tiempo.tzset()

from flask import Flask, request, render_template, session, redirect, url_for, g, flash

from base_datos import (
    agenda_acciones,
    categoria_acciones,
    comentario_acciones,
    disponibilidad_amigo_acciones,
    encuesta_acciones,
    gamificacion_acciones,
    gasto_acciones,
    grupo_acciones,
    juntada_acciones,
    notificacion_acciones,
    solicitud_acciones,
    usuario_acciones,
)
from base_datos.configuracion import USA_AIVEN
from base_datos.preparar_local import asegurar_base_local
from base_datos.secretos import SECRET_KEY
from dominio.agenda.agenda import Agenda
from dominio.categoria import Categoria, COLORES
from dominio.comentario import Comentario
from dominio.disponibilidad.buscador_huecos import buscar_huecos, huecos_del_dia, proxima_media_hora
from dominio.encuesta import Encuesta, MINIMO_OPCIONES, MAXIMO_OPCIONES
from dominio.gamificacion.checkin import (
    Posicion,
    generar_codigo,
    leer_codigo,
    se_puede_hacer_checkin,
    se_puede_habilitar,
    checkin_cerrado,
    SEGUNDOS_POR_CODIGO,
)
from dominio.gamificacion.logros import Logros, Estilo, resumen_del_mes, COLORES_AVATAR, FORMAS, MARCOS, TITULOS
from dominio.gasto import Gasto, leer_monto
from dominio.grupo import Grupo
from dominio.juntada.juntada import Juntada
from dominio.juntada.recurrencia import Recurrencia, un_anio_despues, texto_de_repeticion
from dominio.juntada.reprogramacion import Reprogramacion
from dominio.modulo_utilidades.parseo_hora_fecha import fecha_del_formulario, parsear_fecha
from dominio.modulo_utilidades.rango_horario import rango_del_evento, termina_al_dia_siguiente, ya_empezo
from dominio.ubicacion import Ubicacion
from dominio.usuario import Usuario

# ======================================================================================================
# CONFIGURACIÓN
# ======================================================================================================

NOMBRES_MES = [
    "", "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]  # fmt: skip
DIAS_SEMANA = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
DIAS_SEMANA_LARGO = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
DURACIONES_JUNTADA = [
    (30, "30 min"), (60, "1 h"), (90, "1 h 30 min"), (120, "2 h"), (180, "3 h"),
    (240, "4 h"), (360, "6 h"), (480, "8 h"), (720, "12 h"),
]  # fmt: skip
HORA_INICIO_SEMANA = 8  # la mini semana del inicio arranca a esta hora (o antes, si hay algo más temprano)
MAXIMO_PROXIMAS = 5
MENSAJE_FORMULARIO_VENCIDO = "El formulario venció. Recargá la página e intentá nuevamente."

app = Flask(__name__)
app.config["SECRET_KEY"] = SECRET_KEY
asegurar_base_local()


# ======================================================================================================
# AYUDAS PARA LAS RUTAS
# ======================================================================================================


def login_requerido(vista):
    """Decorador: si no hay sesión (o la cuenta se dio de baja) manda al login. Si hay, deja el usuario en g.usuario."""

    @wraps(vista)
    def decorador(*args, **kwargs):
        if "usuario_id" not in session:
            return redirect(url_for("mostrar_login"))
        usuario = usuario_acciones.buscar_por_id(session["usuario_id"])
        if usuario is None or not usuario.activo:
            session.clear()
            return redirect(url_for("mostrar_login"))
        g.usuario = usuario
        return vista(*args, **kwargs)

    return decorador


def volver_a(destino_por_defecto):
    """Redirige al campo "volver" del formulario (si es una ruta interna segura) o al destino por defecto."""
    destino = request.form.get("volver", "")
    if destino.startswith("/") and not destino.startswith("//") and "\\" not in destino:
        return redirect(destino)
    return redirect(destino_por_defecto)


def volver_al_calendario():
    fecha_parametro = request.form.get("fecha")
    if fecha_parametro:
        return volver_a(url_for("mostrar_calendario", fecha=fecha_parametro))
    return volver_a(url_for("mostrar_calendario"))


def token_del_perfil_valido():
    """Los formularios del perfil llevan un token guardado en la sesión, para que no se puedan enviar desde otro sitio."""
    token = session.get("perfil_token")
    return bool(token) and secrets.compare_digest(request.form.get("token", ""), token)


def ids_del_formulario(campo):
    """Lista de ids (enteros) de un campo que se repite, por ejemplo las casillas de invitados."""
    return request.form.getlist(campo, type=int)


def son_todos_amigos(ids, amigos):
    return set(ids).issubset({amigo.id for amigo in amigos})


def solo_amigos(ids, amigos):
    """Los ids que son de amigos (en el mismo orden en que vinieron)."""
    amigos_ids = {amigo.id for amigo in amigos}
    return [id_elegido for id_elegido in ids if id_elegido in amigos_ids]


def categoria_del_formulario(usuario_id):
    """Id de la categoría elegida (o None). Lanza ValueError si no es una categoría que el usuario pueda usar."""
    categoria_id = request.form.get("categoria", type=int)
    if categoria_id is not None and not categoria_acciones.puede_usar_categoria(categoria_id, usuario_id):
        raise ValueError("Elegí una categoría válida")
    return categoria_id


# ======================================================================================================
# TEXTOS Y FECHAS
# ======================================================================================================


@app.template_filter("hace")
def hace(momento):
    minutos = int((datetime.now() - momento).total_seconds() // 60)
    if minutos < 1:
        return "Recién"
    if minutos < 60:
        return f"Hace {minutos} min"
    if minutos < 24 * 60:
        return f"Hace {minutos // 60} h"
    if (date.today() - momento.date()).days == 1:
        return f"Ayer, {momento:%H:%M}"
    return f"{momento:%d/%m, %H:%M}"


@app.template_filter("iniciales")
def iniciales(nombre):
    return "".join(parte[0] for parte in nombre.split()[:2]).upper() or "?"


@app.template_global()
def texto_horario(fecha, hora_inicio, hora_fin):
    """ "18:00 a 21:00", con "(+1)" si termina al día siguiente."""
    texto = f"{hora_inicio:%H:%M} a {hora_fin:%H:%M}"
    return texto + " (+1)" if termina_al_dia_siguiente(fecha, hora_inicio, hora_fin) else texto


def nombre_del_dia(dia):
    """ "Viernes 27 de noviembre"."""
    return f"{DIAS_SEMANA_LARGO[dia.weekday()].capitalize()} {dia.day} de {NOMBRES_MES[dia.month]}"


def fecha_corta(fecha):
    """ "Vie 27/11"."""
    return f"{DIAS_SEMANA[fecha.weekday()].capitalize()} {fecha.day}/{fecha.month}"


def texto_cuando(fecha, hora_inicio, hora_fin, formato_fecha=nombre_del_dia):
    """ "Viernes 27 de noviembre · 18:00 a 21:00"."""
    return f"{formato_fecha(fecha)} · {texto_horario(fecha, hora_inicio, hora_fin)}"


def texto_repeticion(juntada):
    """ " · Todos los viernes" si la juntada se repite; "" si no."""
    texto = texto_de_repeticion(juntada.repeticion, juntada.fecha)
    return f" · {texto}" if texto else ""

def texto_descripcion(juntada):
    if juntada.descripcion=="No hay elementos para llevar":
        return ""
    texto = f"Descripcion para llevar:{juntada.descripcion, juntada.cantidad_elemento} "
    return f" · {texto}" 


def texto_monto(monto):
    """Decimal("1234.5") -> "$ 1.234,50"."""
    entero, decimales = f"{monto:,.2f}".split(".")
    return "$ " + entero.replace(",", ".") + "," + decimales


def a_texto(momento):
    """datetime -> "2026-11-27T18:00" (el formato que entiende JavaScript)."""
    return momento.strftime("%Y-%m-%dT%H:%M")


def dias_de_la_semana(lunes):
    return [lunes + timedelta(days=i) for i in range(7)]


def dia_de_la_grilla(dia):
    return {
        "fecha": dia.isoformat(),
        "titulo": DIAS_SEMANA[dia.weekday()].capitalize(),
        "numero": dia.day,
        "nombre": nombre_del_dia(dia),
    }


def titulo_semana(lunes):
    domingo = lunes + timedelta(days=6)
    if lunes.month == domingo.month:
        return f"{lunes.day} – {domingo.day} de {NOMBRES_MES[lunes.month]} de {domingo.year}"
    return (
        f"{lunes.day} de {NOMBRES_MES[lunes.month]} – {domingo.day} de {NOMBRES_MES[domingo.month]} de {domingo.year}"
    )


def sin_acentos(texto):
    return "".join(
        letra for letra in unicodedata.normalize("NFD", texto.casefold()) if not unicodedata.combining(letra)
    )


def nombre_visible(persona_id, nombre):
    """ "Vos" si la persona es el usuario logueado; si no, su nombre."""
    return "Vos" if persona_id == g.usuario.id else nombre


def persona(nombre, estado, usuario_id, es_vos=False):
    return {"id": usuario_id, "nombre": "Vos" if es_vos else nombre, "iniciales": iniciales(nombre), "estado": estado}


def datos_de_lugar(texto):
    ubicacion = Ubicacion(texto)
    if not ubicacion.texto:
        return None
    return {"texto": ubicacion.texto, "mapa": ubicacion.enlace_mapa(), "embebido": ubicacion.enlace_embebido()}


# ======================================================================================================
# DATOS QUE SE REUSAN EN UN MISMO PEDIDO
# Se guardan en g (que dura un solo pedido) para no consultar la base dos veces.
# ======================================================================================================


def invitaciones_del_usuario(inicio, fin):
    if "invitaciones" not in g:
        g.invitaciones = juntada_acciones.obtener_invitaciones_del_calendario(g.usuario.id, inicio, fin)
    return g.invitaciones


def logros_de(usuarios_ids):
    """{usuario_id: Logros}. Calcula solo los que todavía no se calcularon en este pedido."""
    if "logros" not in g:
        g.logros = {}
        g.historiales = {}
    faltan = [usuario_id for usuario_id in set(usuarios_ids) if usuario_id not in g.logros]
    if faltan:
        g.historiales.update(gamificacion_acciones.historiales(faltan, datetime.now()))
        for usuario_id in faltan:
            g.logros[usuario_id] = Logros([item["cumplio"] for item in g.historiales.get(usuario_id, [])])
    return g.logros


def estilos_visibles(usuarios_ids):
    """{usuario_id: estilo del avatar} con lo que eligió cada uno y su racha."""
    if "estilos" not in g:
        g.estilos = {}
    faltan = [usuario_id for usuario_id in set(usuarios_ids) if usuario_id not in g.estilos]
    if faltan:
        logros = logros_de(faltan)
        guardados = gamificacion_acciones.estilos_de(faltan)
        for usuario_id in faltan:
            estilo = guardados.get(usuario_id)
            g.estilos[usuario_id] = {
                "color": estilo.color if estilo else None,
                "forma": estilo.forma if estilo else None,
                "marco": estilo.marco if estilo else None,
                "titulo": estilo.titulo if estilo else None,
                "degrade": bool(estilo and estilo.degrade),
                "racha": logros[usuario_id].racha_actual if logros[usuario_id].tiene_fuego else 0,
            }
    return g.estilos


@app.template_global()
def estilos_de_usuarios(usuarios_ids):
    return estilos_visibles(usuarios_ids)


def estilo_del_usuario_actual():
    return estilos_visibles([g.usuario.id])[g.usuario.id]


def solicitudes_recibidas():
    if "solicitudes" not in g:
        g.solicitudes = [
            {"solicitud": solicitud, "emisor": emisor}
            for solicitud, emisor in solicitud_acciones.obtener_recibidas(g.usuario.id)
        ]
    return g.solicitudes


# ======================================================================================================
# HEADER
# El context_processor agrega estas variables a TODAS las plantillas (el header las usa en cada página).
# ======================================================================================================


@app.context_processor
def datos_del_header():
    usuario = g.get("usuario")
    if usuario is None:
        return {}

    hoy = date.today()
    invitaciones = [
        {"juntada": juntada, "estado": invitacion.estado, "organizador": organizador}
        for invitacion, juntada, organizador, *_ in invitaciones_del_usuario(hoy, hoy)
        if invitacion.estado in ("Pendiente", "Tal vez") and juntada.fecha >= hoy
    ]
    invitaciones.sort(key=lambda item: (item["juntada"].fecha, item["juntada"].hora_inicio))
    invitaciones = agrupar_por_serie(invitaciones)
    reprogramadas = notificacion_acciones.juntadas_reprogramadas(
        usuario.id, [item["juntada"].id for item in invitaciones]
    )
    for item in invitaciones:
        item["reprogramada"] = item["juntada"].id in reprogramadas

    solicitudes = solicitudes_recibidas()
    avisos = [
        aviso
        for aviso in notificacion_acciones.obtener_no_leidas(usuario.id)
        if not (aviso.tipo == "reprogramacion" and aviso.juntada_id in reprogramadas)
    ]
    pendientes = len(solicitudes) + len(avisos) + sum(1 for item in invitaciones if item["estado"] == "Pendiente")

    return {
        "usuario_actual": usuario,
        "estilo_actual": estilo_del_usuario_actual,
        "notificaciones_juntadas": invitaciones,
        "notificaciones_amistad": solicitudes,
        "notificaciones_avisos": avisos,
        "notificaciones_pendientes": pendientes,
    }


def agrupar_por_serie(invitaciones):
    """Junta en un solo ítem las invitaciones de una misma serie con el mismo estado (y cuenta cuántas fechas son)."""
    agrupadas = []
    por_serie = {}
    for item in invitaciones:
        serie_id = item["juntada"].serie_id
        clave = (serie_id, item["estado"])
        if serie_id is not None and clave in por_serie:
            por_serie[clave]["fechas"] += 1
            continue
        item["fechas"] = 1
        item["repeticion"] = texto_de_repeticion(item["juntada"].repeticion, item["juntada"].fecha)
        if serie_id is not None:
            por_serie[clave] = item
        agrupadas.append(item)
    return agrupadas


# ======================================================================================================
# REGISTRO Y LOGIN
# ======================================================================================================


@app.route("/registro", methods=["GET"])
def mostrar_registro():
    return render_template("registro.html", error=None, nombre="", email="")


@app.route("/registro", methods=["POST"])
def registro():
    nombre = request.form.get("nombre")
    email = request.form.get("email")
    password = request.form.get("password")
    try:
        usuario_acciones.guardar(Usuario(email, password, nombre))
    except ValueError as error:
        return render_template("registro.html", error=str(error), nombre=nombre, email=email), 400
    return redirect(url_for("mostrar_login", registrado="1"))


@app.route("/login", methods=["GET"])
def mostrar_login():
    return render_template("login.html")


@app.route("/login", methods=["POST"])
def login():
    usuario = usuario_acciones.verificar_login(request.form.get("email"), request.form.get("password"))
    if usuario is None:
        return render_template("login.html", error="Email o contraseña incorrectos"), 401
    session.clear()
    session["usuario_id"] = usuario.id
    return redirect(url_for("mostrar_inicio"))


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("mostrar_login"))


# ======================================================================================================
# PERFIL
# ======================================================================================================


def datos_de_logros():
    usuario_id = g.usuario.id
    logros = logros_de([usuario_id])[usuario_id]
    hoy = date.today()
    cumplidas = [item for item in g.historiales.get(usuario_id, []) if item["cumplio"]]
    return {
        "logros": logros,
        "desbloqueados": logros.desbloqueados(),
        "progreso": logros.progreso(),
        "proximo": logros.proximo(),
        "estilo": estilo_del_usuario_actual(),
        "colores_avatar": COLORES_AVATAR,
        "formas": FORMAS,
        "marcos": MARCOS,
        "titulos": TITULOS,
        "resumen": resumen_del_mes(cumplidas, hoy.year, hoy.month),
        "nombre_mes": NOMBRES_MES[hoy.month],
    }


def pagina_perfil(nombre, email, error, guardado):
    return render_template(
        "perfil.html",
        nombre=nombre,
        email=email,
        error=error,
        guardado=guardado,
        categorias=categoria_acciones.obtener_categorias(g.usuario.id),
        colores=COLORES,
        compartir_disponibilidad=g.usuario.compartir_disponibilidad,
        **datos_de_logros(),
    )


@app.route("/perfil", methods=["GET", "POST"])
@login_requerido
def mostrar_perfil():
    usuario = g.usuario
    if "perfil_token" not in session:
        session["perfil_token"] = secrets.token_hex(32)
    nombre = usuario.nombre
    error = None
    estado = 200

    if request.method == "POST":
        if not token_del_perfil_valido():
            return MENSAJE_FORMULARIO_VENCIDO, 400
        nombre = request.form.get("nombre", "")
        try:
            usuario_acciones.actualizar_perfil(usuario.id, nombre)
            usuario_acciones.actualizar_compartir_disponibilidad(usuario.id, "compartir_disponibilidad" in request.form)
        except ValueError as problema:
            error = str(problema)
            estado = 400
        else:
            session["perfil_guardado"] = True
            return redirect(url_for("mostrar_perfil"))

    guardado = session.pop("perfil_guardado", False)
    return pagina_perfil(nombre, usuario.email, error, guardado), estado


@app.route("/perfil/estilo", methods=["POST"])
@login_requerido
def guardar_estilo_propio():
    if not token_del_perfil_valido():
        return MENSAJE_FORMULARIO_VENCIDO, 400
    usuario = g.usuario
    logros = logros_de([usuario.id])[usuario.id]
    try:
        estilo = Estilo(
            request.form.get("color"),
            request.form.get("forma"),
            request.form.get("marco"),
            request.form.get("titulo"),
            "degrade" in request.form,
            logros.desbloqueados(),
        )
    except ValueError as error:
        return pagina_perfil(usuario.nombre, usuario.email, str(error), False), 400
    gamificacion_acciones.guardar_estilo(usuario.id, estilo)
    session["perfil_guardado"] = True
    return redirect(url_for("mostrar_perfil") + "#mi-estilo")


@app.route("/perfil/baja", methods=["POST"])
@login_requerido
def baja_cuenta():
    if not token_del_perfil_valido():
        return MENSAJE_FORMULARIO_VENCIDO, 400
    usuario = g.usuario
    try:
        if request.form.get("confirmar") != "si":
            raise ValueError("Confirmá que querés dar de baja tu cuenta")
        usuario_acciones.dar_de_baja(usuario.id, request.form.get("password", ""))
    except ValueError as error:
        return pagina_perfil(usuario.nombre, usuario.email, str(error), False), 400
    session.clear()
    return redirect(url_for("mostrar_login", baja="1"))


# ======================================================================================================
# EVENTOS DEL USUARIO
# Junta en una sola lista (con el mismo formato) los eventos personales, las juntadas que organiza
# y las juntadas a las que está invitado. La usan el inicio y el calendario.
# ======================================================================================================


def eventos_del_usuario(usuario_id, desde, hasta):
    eventos = []

    for agenda, categoria, color in agenda_acciones.obtener_por_usuario(usuario_id, desde, hasta):
        muestra_titulo = agenda.visibilidad == "detalle" and g.usuario.compartir_disponibilidad
        if agenda.visibilidad == "oculto":
            que_ven = "Tus amigos no ven este evento."
        elif muestra_titulo:
            que_ven = "Tus amigos ven el título."
        else:
            que_ven = "Tus amigos solo ven que estás ocupado/a."
        eventos.append(
            {
                "fecha": agenda.fecha,
                "titulo": agenda.titulo,
                "hora_inicio": agenda.hora_inicio,
                "hora_fin": agenda.hora_fin,
                "tipo": "personal",
                "juntada_id": None,
                "agenda_id": agenda.id,
                "categoria": categoria,
                "color": color,
                "detalle": que_ven,
                "ubicacion": agenda.ubicacion,
            }
        )

    # obtener_organizadas devuelve una fila por invitado: se agrupan por juntada
    organizadas = {}
    for juntada, nombre_invitado, estado, categoria, color, invitado_id in juntada_acciones.obtener_organizadas(
        usuario_id, desde, hasta
    ):
        invitados = organizadas.setdefault(juntada.id, (juntada, [], categoria, color))[1]
        if nombre_invitado is not None:
            invitados.append((nombre_invitado, estado, invitado_id))

    for juntada, invitados, categoria, color in organizadas.values():
        confirmados = sum(1 for _, estado, _ in invitados if estado == "Si")
        eventos.append(
            {
                "fecha": juntada.fecha,
                "titulo": juntada.titulo,
                "hora_inicio": juntada.hora_inicio,
                "hora_fin": juntada.hora_fin,
                "tipo": "organizo",
                "detalle": f"Organizás · {confirmados} de {len(invitados)} confirmaron" + texto_repeticion(juntada)+ texto_descripcion(juntada),
                "juntada_id": juntada.id,
                "serie_id": juntada.serie_id,
                "categoria": categoria,
                "color": color,
                "personas": [persona(g.usuario.nombre, "organiza", usuario_id, es_vos=True)]
                + [persona(nombre, estado, invitado_id) for nombre, estado, invitado_id in invitados],
                "ubicacion": juntada.ubicacion,
                "descripcion": juntada.descripcion,
                "cantidad": juntada.cantidad_elemento,
            }
        )

    invitaciones = [fila for fila in invitaciones_del_usuario(desde, hasta) if desde <= fila[1].fecha <= hasta]
    invitados_por_juntada = {}
    for juntada_id, invitado_id, nombre, estado in juntada_acciones.obtener_invitados_de_juntadas(
        [fila[1].id for fila in invitaciones]
    ):
        invitados_por_juntada.setdefault(juntada_id, []).append(
            persona(nombre, estado, invitado_id, es_vos=invitado_id == usuario_id)
        )

    for invitacion, juntada, organizador, categoria, color in invitaciones:
        respuesta = {"Si": "Confirmaste", "Tal vez": "Dijiste tal vez"}.get(invitacion.estado, "Todavía no respondiste")
        eventos.append(
            {
                "fecha": juntada.fecha,
                "titulo": juntada.titulo,
                "hora_inicio": juntada.hora_inicio,
                "hora_fin": juntada.hora_fin,
                "tipo": {"Si": "confirmada", "Tal vez": "tal_vez"}.get(invitacion.estado, "pendiente"),
                "detalle": f"Te invitó {organizador} · {respuesta}" + texto_repeticion(juntada) + texto_descripcion(juntada),
                "juntada_id": juntada.id,
                "categoria": categoria,
                "color": color,
                "personas": [persona(organizador, "organiza", juntada.organizador_id)]
                + invitados_por_juntada.get(juntada.id, []),
                "ubicacion": juntada.ubicacion,
                "descripcion": juntada.descripcion,
                "cantidad": juntada.cantidad_elemento,
            }
        )
    agregar_estilos(eventos)
    return eventos


def agregar_estilos(eventos):
    personas = [item for evento in eventos for item in evento.get("personas", [])]
    estilos = estilos_visibles([item["id"] for item in personas])
    for item in personas:
        item["estilo"] = estilos[item["id"]]


# ======================================================================================================
# INICIO
# ======================================================================================================


@app.route("/", methods=["GET"])
@login_requerido
def mostrar_inicio():
    usuario_id = g.usuario.id
    ahora = datetime.now()
    hoy = ahora.date()
    lunes = hoy - timedelta(days=hoy.weekday())
    hasta = max(lunes + timedelta(days=6), hoy + timedelta(days=60))
    eventos = eventos_del_usuario(usuario_id, lunes - timedelta(days=1), hasta)
    return render_template(
        "inicio.html",
        hoy=nombre_del_dia(hoy),
        checkins=checkins_abiertos(eventos, ahora),
        proximas=proximas_juntadas(eventos, ahora),
        semana=mi_semana(lunes, eventos, ahora),
        titulo_semana=titulo_semana(lunes),
        encuestas=[resumen_de_encuesta(encuesta) for encuesta in encuesta_acciones.obtener_de_usuario(usuario_id)],
    )


def asignar_carriles(bloques):
    """Agrupa los bloques que se superponen y reparte cada grupo en columnas ("carriles") lado a lado."""
    grupo = []
    fin_del_grupo = None
    for bloque in sorted(bloques, key=lambda bloque: (bloque["inicio"], bloque["fin"])):
        if grupo and bloque["inicio"] >= fin_del_grupo:
            repartir_carriles(grupo)
            grupo = []
        grupo.append(bloque)
        if fin_del_grupo is None or len(grupo) == 1:
            fin_del_grupo = bloque["fin"]
        else:
            fin_del_grupo = max(fin_del_grupo, bloque["fin"])
    if grupo:
        repartir_carriles(grupo)


def repartir_carriles(grupo):
    finales = []
    for bloque in grupo:
        carril = next((indice for indice, fin in enumerate(finales) if fin <= bloque["inicio"]), len(finales))
        if carril == len(finales):
            finales.append(bloque["fin"])
        else:
            finales[carril] = bloque["fin"]
        bloque["carril"] = carril
    for bloque in grupo:
        bloque["izquierda"] = round(bloque["carril"] / len(finales) * 100, 2)
        bloque["ancho"] = round(100 / len(finales), 2)


def mi_semana(lunes, eventos, ahora):
    """Datos para la mini grilla semanal del inicio. Las posiciones van en porcentajes para usarlas en el CSS."""
    dias = dias_de_la_semana(lunes)
    por_dia = {dia: [] for dia in dias}
    for evento in eventos:
        inicio, fin = rango_del_evento(evento["fecha"], evento["hora_inicio"], evento["hora_fin"])
        for dia in dias:
            inicio_dia = datetime.combine(dia, time(0))
            desde, hasta = max(inicio, inicio_dia), min(fin, inicio_dia + timedelta(days=1))
            if desde < hasta:
                por_dia[dia].append({"inicio": desde, "fin": hasta, "evento": evento, "sigue": inicio < inicio_dia})

    primera_hora = min(
        [HORA_INICIO_SEMANA]
        + [bloque["inicio"].hour for bloques in por_dia.values() for bloque in bloques if not bloque["sigue"]]
    )
    minutos_visibles = (24 - primera_hora) * 60

    def porcentaje(minutos):
        return round(minutos / minutos_visibles * 100, 2)

    def datos_del_bloque(bloque, inicio_visible):
        evento = bloque["evento"]
        return {
            "arriba": porcentaje((bloque["inicio"] - inicio_visible).total_seconds() / 60),
            "alto": porcentaje((bloque["fin"] - bloque["inicio"]).total_seconds() / 60),
            "izquierda": bloque["izquierda"],
            "ancho": bloque["ancho"],
            "tipo": evento["tipo"],
            "color": evento.get("color"),
            "titulo": evento["titulo"],
            "hora": f"{bloque['inicio']:%H:%M}",
            "juntada_id": evento["juntada_id"],
            "detalle": f"{evento['titulo']} · {texto_horario(evento['fecha'], evento['hora_inicio'], evento['hora_fin'])}",
        }

    semana = []
    for dia in dias:
        inicio_visible = datetime.combine(dia, time(primera_hora))
        bloques = []
        for bloque in por_dia[dia]:
            if bloque["fin"] > inicio_visible:
                bloques.append({**bloque, "inicio": max(bloque["inicio"], inicio_visible)})
        asignar_carriles(bloques)
        semana.append(
            {
                "fecha": dia,
                "titulo": DIAS_SEMANA[dia.weekday()].capitalize(),
                "numero": dia.day,
                "es_hoy": dia == ahora.date(),
                "nombre": nombre_del_dia(dia),
                "bloques": [datos_del_bloque(bloque, inicio_visible) for bloque in bloques],
            }
        )
    minutos_ahora = (ahora - datetime.combine(ahora.date(), time(primera_hora))).total_seconds() / 60
    return {
        "dias": semana,
        "primera_hora": primera_hora,
        "horas": [
            {"texto": f"{hora:02d}", "arriba": porcentaje((hora - primera_hora) * 60)}
            for hora in range(primera_hora, 24, 2)
        ],
        "ahora": porcentaje(minutos_ahora) if 0 <= minutos_ahora <= minutos_visibles else None,
    }


def proximas_juntadas(eventos, ahora):
    proximas = []
    for evento in eventos:
        if evento["tipo"] not in ("organizo", "confirmada", "tal_vez"):
            continue
        inicio, fin = rango_del_evento(evento["fecha"], evento["hora_inicio"], evento["hora_fin"])
        if fin <= ahora:
            continue
        proximas.append((inicio, evento))
    proximas.sort(key=lambda par: par[0])
    return [
        {
            **evento,
            "dia": "Hoy" if evento["fecha"] == ahora.date() else DIAS_SEMANA[evento["fecha"].weekday()].capitalize(),
            "numero": evento["fecha"].day,
            "horario": texto_horario(evento["fecha"], evento["hora_inicio"], evento["hora_fin"]),
            "van": [persona for persona in evento["personas"] if persona["estado"] in ("organiza", "Si")],
            "lugar": Ubicacion(evento.get("ubicacion")).texto,
        }
        for _, evento in proximas[:MAXIMO_PROXIMAS]
    ]


def checkins_abiertos(eventos, ahora):
    abiertos = [
        evento
        for evento in eventos
        if evento["juntada_id"]
        and se_puede_hacer_checkin(evento["fecha"], evento["hora_inicio"], evento["hora_fin"], ahora)
    ]
    asistidas = gamificacion_acciones.juntadas_con_asistencia(
        g.usuario.id, [evento["juntada_id"] for evento in abiertos]
    )
    return [
        {
            "titulo": evento["titulo"],
            "empezo": ya_empezo(evento["fecha"], evento["hora_inicio"], ahora),
            "hora": f"{evento['hora_inicio']:%H:%M}",
            "organiza": evento["tipo"] == "organizo",
            "url": url_for("mostrar_checkin", juntada_id=evento["juntada_id"]),
        }
        for evento in abiertos
        if evento["juntada_id"] not in asistidas
    ]


def resumen_de_encuesta(encuesta):
    encuesta["opciones_lideres"] = [
        texto_cuando(opcion["fecha"], opcion["hora_inicio"], opcion["hora_fin"], fecha_corta)
        for opcion in encuesta["ganadoras"]
    ]
    juntada = encuesta["juntada"]
    encuesta["cuando_se_juntan"] = (
        texto_cuando(juntada.fecha, juntada.hora_inicio, juntada.hora_fin, fecha_corta) if juntada else None
    )
    encuesta["repite"] = (
        texto_de_repeticion(juntada.repeticion, juntada.fecha) if juntada and juntada.repeticion else None
    )
    encuesta["progreso"] = (
        round(encuesta["votaron"] / encuesta["participantes"] * 100) if encuesta["participantes"] else 0
    )
    return encuesta


# ======================================================================================================
# CALENDARIO
# Arma un JSON con los eventos de la semana elegida; static/calendario.js lo lee y dibuja la grilla.
# ======================================================================================================


@app.route("/calendario", methods=["GET"])
@login_requerido
def mostrar_calendario():
    usuario_id = g.usuario.id
    fecha_parametro = request.args.get("fecha")
    try:
        fecha_seleccionada = date.fromisoformat(fecha_parametro) if fecha_parametro else date.today()
    except ValueError:
        fecha_seleccionada = date.today()

    semanas = modulo_calendario.Calendar(firstweekday=0).monthdatescalendar(
        fecha_seleccionada.year, fecha_seleccionada.month
    )
    lunes = fecha_seleccionada - timedelta(days=fecha_seleccionada.weekday())
    eventos = eventos_del_usuario(usuario_id, semanas[0][0] - timedelta(days=1), semanas[-1][-1])

    ahora = datetime.now()
    inicio_semana = datetime.combine(lunes, time(0))
    fin_semana = inicio_semana + timedelta(days=7)
    juntadas_ids = [evento["juntada_id"] for evento in eventos if evento["juntada_id"]]
    extras = {
        "comentarios": comentarios_por_juntada(juntadas_ids),
        "gastos": gastos_por_juntada(juntadas_ids),
        "personas": gasto_acciones.personas_de_juntadas(juntadas_ids),
        "saldos": gasto_acciones.saldos_de_juntadas(juntadas_ids),
        "asistidas": gamificacion_acciones.juntadas_con_asistencia(usuario_id, juntadas_ids),
    }

    dias_con_eventos = set()
    eventos_de_la_semana = []
    for evento in eventos:
        inicio, fin = rango_del_evento(evento["fecha"], evento["hora_inicio"], evento["hora_fin"])
        dias_con_eventos.add(evento["fecha"])
        if termina_al_dia_siguiente(evento["fecha"], evento["hora_inicio"], evento["hora_fin"]):
            dias_con_eventos.add(fin.date())
        if inicio < fin_semana and fin > inicio_semana:
            eventos_de_la_semana.append(evento_del_calendario(evento, inicio, fin, extras, ahora))

    datos = {
        "fecha": fecha_seleccionada.isoformat(),
        "dias": [dia_de_la_grilla(dia) for dia in dias_de_la_semana(lunes)],
        "eventos": eventos_de_la_semana,
        "usuario_id": usuario_id,
        "error_gasto": request.args.get("error_gasto"),
        "urls": {"nuevo_evento": url_for("mostrar_nueva_agenda"), "nueva_juntada": url_for("mostrar_nueva_juntada")},
    }

    inicio_mes = fecha_seleccionada.replace(day=1)
    return render_template(
        "calendario.html",
        datos=datos,
        fecha_seleccionada=fecha_seleccionada,
        titulo=titulo_semana(lunes),
        semana_anterior=lunes - timedelta(days=7),
        semana_siguiente=lunes + timedelta(days=7),
        dias_semana_elegida=dias_de_la_semana(lunes),
        dias_con_eventos=dias_con_eventos,
        semanas=semanas,
        hoy=date.today(),
        mes_anterior=(inicio_mes - timedelta(days=1)).replace(day=1),
        mes_siguiente=(inicio_mes + timedelta(days=31)).replace(day=1),
        nombre_mes=NOMBRES_MES[fecha_seleccionada.month],
        dias_semana=DIAS_SEMANA,
    )


def evento_del_calendario(evento, inicio, fin, extras, ahora):
    """Un evento con todo lo que necesita el detalle del calendario (comentarios, gastos, saldos y acciones)."""
    juntada_id = evento["juntada_id"]
    saldos = extras["saldos"].get(juntada_id, {})
    return {
        "inicio": a_texto(inicio),
        "fin": a_texto(fin),
        "titulo": evento["titulo"],
        "tipo": evento["tipo"],
        "detalle": evento["detalle"],
        "personas": evento.get("personas", []),
        "categoria": evento.get("categoria"),
        "color": evento.get("color"),
        "cuando": texto_cuando(evento["fecha"], evento["hora_inicio"], evento["hora_fin"]),
        "juntada_id": juntada_id,
        "comentarios": extras["comentarios"].get(juntada_id, []),
        "lugar": datos_de_lugar(evento["ubicacion"]),
        "gastos": extras["gastos"].get(juntada_id, []),
        "saldos": [saldo_pendiente(saldo) for saldo in saldos.get("pendientes", [])],
        "saldadas": [texto_de_pago(pago) for pago in saldos.get("saldadas", [])],
        "saldar": url_for("saldar_deuda", juntada_id=juntada_id) if juntada_id else None,
        "personas_gasto": [
            {"id": persona_gasto["id"], "nombre": nombre_visible(persona_gasto["id"], persona_gasto["nombre"])}
            for persona_gasto in extras["personas"].get(juntada_id, [])
        ],
        "asistio": juntada_id in extras["asistidas"],
        **acciones_del_evento(evento, ahora),
    }


def comentarios_por_juntada(juntadas_ids):
    comentarios = comentario_acciones.obtener_de_juntadas(juntadas_ids)
    estilos = estilos_visibles([comentario.usuario_id for comentario, _ in comentarios])
    por_juntada = {}
    for comentario, nombre in comentarios:
        por_juntada.setdefault(comentario.juntada_id, []).append(
            {
                "nombre": nombre_visible(comentario.usuario_id, nombre),
                "iniciales": iniciales(nombre),
                "estilo": estilos[comentario.usuario_id],
                "texto": comentario.texto,
                "cuando": f"{comentario.fecha_hora:%d/%m %H:%M}",
            }
        )
    return por_juntada


def gastos_por_juntada(juntadas_ids):
    por_juntada = {}
    for gasto in gasto_acciones.obtener_de_juntadas(juntadas_ids):
        por_juntada.setdefault(gasto["juntada_id"], []).append(
            {
                "descripcion": gasto["descripcion"],
                "monto": texto_monto(gasto["monto"]),
                "pagador": nombre_visible(gasto["pagador_id"], gasto["pagador"]),
                "partes": [
                    {
                        "nombre": nombre_visible(parte["usuario_id"], parte["nombre"]),
                        "monto": texto_monto(parte["monto"]),
                    }
                    for parte in gasto["partes"]
                ],
                "borrar": (
                    url_for("borrar_gasto_propio", gasto_id=gasto["id"])
                    if gasto["creador_id"] == g.usuario.id
                    else None
                ),
            }
        )
    return por_juntada


def saldo_pendiente(saldo):
    """Una deuda pendiente. Solo el deudor o el acreedor la pueden marcar como saldada."""
    participa = g.usuario.id in (saldo["deudor_id"], saldo["acreedor_id"])
    return {
        "deudor": nombre_visible(saldo["deudor_id"], saldo["deudor"]),
        "acreedor": nombre_visible(saldo["acreedor_id"], saldo["acreedor"]),
        "monto": texto_monto(saldo["monto"]),
        "saldar": (
            {"deudor_id": saldo["deudor_id"], "acreedor_id": saldo["acreedor_id"], "monto": str(saldo["monto"])}
            if participa
            else None
        ),
    }


def texto_de_pago(pago):
    monto = texto_monto(pago["monto"])
    if pago["deudor_id"] == g.usuario.id:
        return f"Le pagaste {monto} a {pago['acreedor']}"
    if pago["acreedor_id"] == g.usuario.id:
        return f"{pago['deudor']} me pagó {monto}"
    return f"{pago['deudor']} le pagó {monto} a {pago['acreedor']}"


def acciones_del_evento(evento, ahora):
    """URLs de las acciones que puede hacer el usuario sobre el evento (None = no puede)."""
    tipo = evento["tipo"]
    juntada_id = evento["juntada_id"]
    todavia_no_empezo = not ya_empezo(evento["fecha"], evento["hora_inicio"], ahora)
    organiza_y_no_empezo = tipo == "organizo" and todavia_no_empezo
    horario = (evento["fecha"], evento["hora_inicio"], evento["hora_fin"], ahora)
    return {
        "responder": url_for("responder_juntada", juntada_id=juntada_id) if tipo in ("pendiente", "tal_vez") else None,
        "cancelar": url_for("cancelar_juntada", juntada_id=juntada_id) if organiza_y_no_empezo else None,
        "cancelar_serie": (
            url_for("cancelar_serie_de_juntadas", juntada_id=juntada_id)
            if organiza_y_no_empezo and evento.get("serie_id")
            else None
        ),
        "reprogramar": url_for("mostrar_reprogramar_juntada", juntada_id=juntada_id) if organiza_y_no_empezo else None,
        "abandonar": (
            url_for("abandonar_juntada", juntada_id=juntada_id) if tipo == "confirmada" and todavia_no_empezo else None
        ),
        "comentar": url_for("comentar_juntada", juntada_id=juntada_id) if juntada_id else None,
        "cargar_gasto": url_for("cargar_gasto", juntada_id=juntada_id) if juntada_id else None,
        "checkin": (
            url_for("mostrar_checkin", juntada_id=juntada_id) if juntada_id and se_puede_habilitar(*horario) else None
        ),
        "checkin_anticipado": bool(juntada_id) and not se_puede_hacer_checkin(*horario),
        "borrar": url_for("borrar_evento_propio", evento_id=evento["agenda_id"]) if tipo == "personal" else None,
    }


# ======================================================================================================
# FORMULARIOS CON HORARIO (EVENTO Y JUNTADA)
# Nuevo evento, nueva juntada y reprogramar usan la misma parte del formulario (_horario_con_disponibilidad.html).
# ======================================================================================================


def fecha_pedida():
    """Fecha que viene en la URL (?fecha=...), pero nunca antes de hoy."""
    return max(request.args.get("fecha", ""), date.today().isoformat())


def horario_sugerido(minutos):
    """Si la URL trae ?hora=HH:MM, propone ese inicio y un fin `minutos` después."""
    try:
        inicio = datetime.strptime(request.args.get("hora", ""), "%H:%M")
    except ValueError:
        return "", ""
    return f"{inicio:%H:%M}", f"{inicio + timedelta(minutes=minutos):%H:%M}"


def formulario_con_horario(
    plantilla, fecha_sugerida, duracion_inicial, error=None, hora_desde="", hora_hasta="", **datos
):
    return render_template(
        plantilla,
        fecha_sugerida=fecha_sugerida,
        error=error,
        duraciones=DURACIONES_JUNTADA,
        duracion_inicial=duracion_inicial,
        hora_desde=hora_desde,
        hora_hasta=hora_hasta,
        hoy=date.today().isoformat(),
        comparte_detalles=g.usuario.compartir_disponibilidad,
        **datos,
    )


def formulario_evento(fecha_sugerida, error=None, hora_desde="", hora_hasta=""):
    return formulario_con_horario(
        "agenda_nueva.html",
        fecha_sugerida,
        60,
        error,
        hora_desde,
        hora_hasta,
        categorias=categoria_acciones.obtener_categorias(g.usuario.id),
        colores=COLORES,
    )


def formulario_juntada(amigos, fecha_sugerida, seleccionados, error=None, hora_desde="", hora_hasta=""):
    return formulario_con_horario(
        "juntada_nueva.html",
        fecha_sugerida,
        120,
        error,
        hora_desde,
        hora_hasta,
        amigos=amigos,
        seleccionados=seleccionados,
        categorias=categoria_acciones.obtener_categorias(g.usuario.id),
        colores=COLORES,
        grupos=[(grupo, miembros) for grupo, miembros in grupo_acciones.obtener_de_usuario(g.usuario.id) if miembros],
    )


def recurrencia_del_formulario(fecha):
    """fecha en formato "DD/MM/AAAA". Si se marcó "repetir", la juntada se repite cada semana durante un año."""
    if request.form.get("repetir") != "semanal":
        return None
    return Recurrencia("semanal", un_anio_despues(parsear_fecha(fecha)).strftime("%d/%m/%Y"))


@app.route("/agenda/nueva", methods=["GET"])
@login_requerido
def mostrar_nueva_agenda():
    hora_desde, hora_hasta = horario_sugerido(60)
    return formulario_evento(fecha_pedida(), hora_desde=hora_desde, hora_hasta=hora_hasta)


@app.route("/agenda/nueva", methods=["POST"])
@login_requerido
def crear_agenda():
    usuario_id = g.usuario.id
    fecha_parametro = request.form.get("fecha", "")
    try:
        categoria_id = categoria_del_formulario(usuario_id)
        agenda = Agenda(
            usuario_id=usuario_id,
            fecha=fecha_del_formulario(fecha_parametro),
            titulo=request.form.get("titulo"),
            hora_inicio=request.form.get("hora_inicio"),
            hora_fin=request.form.get("hora_fin"),
            categoria_id=categoria_id,
            visibilidad=request.form.get("visibilidad", "ocupado"),
            comparte_detalles=g.usuario.compartir_disponibilidad,
            ubicacion=request.form.get("ubicacion", ""),
        )
    except ValueError as error:
        return formulario_evento(fecha_parametro, error=str(error)), 400

    agenda_acciones.guardar(agenda)
    return redirect(url_for("mostrar_calendario", fecha=fecha_parametro))


@app.route("/agenda/<int:evento_id>/borrar", methods=["POST"])
@login_requerido
def borrar_evento_propio(evento_id):
    if not agenda_acciones.borrar_evento(evento_id, g.usuario.id):
        return "No se puede borrar este evento.", 400
    return volver_al_calendario()


@app.route("/juntada/nueva", methods=["GET"])
@login_requerido
def mostrar_nueva_juntada():
    usuario_id = g.usuario.id
    amigos = solicitud_acciones.obtener_amigos(usuario_id)
    invitado_id = request.args.get("invitado", type=int)
    grupo_id = request.args.get("grupo", type=int)
    miembros_ids = []
    for grupo, miembros in grupo_acciones.obtener_de_usuario(usuario_id):
        if grupo.id == grupo_id:
            miembros_ids = [miembro.id for miembro in miembros]
    seleccionados = [amigo.id for amigo in amigos if amigo.id == invitado_id or amigo.id in miembros_ids]
    hora_desde, hora_hasta = horario_sugerido(120)
    return formulario_juntada(amigos, fecha_pedida(), seleccionados, hora_desde=hora_desde, hora_hasta=hora_hasta)


@app.route("/juntada/nueva", methods=["POST"])
@login_requerido
def crear_juntada():
    usuario_id = g.usuario.id
    fecha_parametro = request.form.get("fecha", "")
    invitados_ids = ids_del_formulario("invitados")
    amigos = solicitud_acciones.obtener_amigos(usuario_id)
    

    if not son_todos_amigos(invitados_ids, amigos):
        seleccionados = solo_amigos(invitados_ids, amigos)
        return formulario_juntada(amigos, fecha_parametro, seleccionados, "Solo podés invitar a tus amigos."), 400

    try:
        categoria_id = categoria_del_formulario(usuario_id)
        fecha = fecha_del_formulario(fecha_parametro)
        juntada = Juntada(
            organizador_id=usuario_id,
            fecha=fecha,
            titulo=request.form.get("titulo"),
            hora_inicio=request.form.get("hora_inicio"),
            hora_fin=request.form.get("hora_fin"),
            invitados_ids=invitados_ids,
            categoria_id=categoria_id,
            visibilidad=request.form.get("visibilidad", "ocupado"),
            comparte_detalles=g.usuario.compartir_disponibilidad,
            recurrencia=recurrencia_del_formulario(fecha),
            ubicacion=request.form.get("ubicacion", ""),
            descripcion=request.form.get("descripcion",""),
            cantidad_elemento=request.form.get("cantidad_elemento", type=int),
        )
    except ValueError as error:
        return formulario_juntada(amigos, fecha_parametro, invitados_ids, str(error)), 400

    juntada_acciones.guardar(juntada)
    return redirect(url_for("mostrar_calendario", fecha=fecha_parametro))


# ======================================================================================================
# ACCIONES SOBRE JUNTADAS (responder, cancelar, reprogramar, darse de baja)
# ======================================================================================================


@app.route("/juntada/<int:juntada_id>/responder", methods=["POST"])
@login_requerido
def responder_juntada(juntada_id):
    juntada_acciones.responder_invitacion(
        juntada_id, g.usuario.id, request.form.get("respuesta"), datetime.now(), request.form.get("serie") == "1"
    )
    return volver_al_calendario()


@app.route("/juntada/<int:juntada_id>/cancelar", methods=["POST"])
@login_requerido
def cancelar_juntada(juntada_id):
    if not juntada_acciones.cancelar_juntada(juntada_id, g.usuario.id, datetime.now()):
        return "No se puede cancelar esta juntada.", 400
    return volver_al_calendario()


@app.route("/juntada/<int:juntada_id>/cancelar-serie", methods=["POST"])
@login_requerido
def cancelar_serie_de_juntadas(juntada_id):
    if not juntada_acciones.cancelar_serie(juntada_id, g.usuario.id, datetime.now()):
        return "No se puede cancelar esta serie.", 400
    return volver_al_calendario()


@app.route("/juntada/<int:juntada_id>/abandonar", methods=["POST"])
@login_requerido
def abandonar_juntada(juntada_id):
    if not juntada_acciones.darse_de_baja(juntada_id, g.usuario.id, datetime.now()):
        return "No te podés dar de baja de esta juntada.", 400
    return volver_al_calendario()


def juntada_para_reprogramar(juntada_id):
    """La juntada si la organiza el usuario y todavía no empezó; si no, None."""
    juntada = juntada_acciones.obtener_por_id(juntada_id)
    if (
        juntada is None
        or juntada.organizador_id != g.usuario.id
        or ya_empezo(juntada.fecha, juntada.hora_inicio, datetime.now())
    ):
        return None
    return juntada


def formulario_reprogramar(juntada, fecha_sugerida, hora_desde, hora_hasta, error=None):
    invitados = [
        (invitado_id, nombre)
        for _, invitado_id, nombre, estado in juntada_acciones.obtener_invitados_de_juntadas([juntada.id])
        if estado != "No"
    ]
    inicio, fin = rango_del_evento(juntada.fecha, juntada.hora_inicio, juntada.hora_fin)
    minutos = int((fin - inicio).total_seconds() // 60)
    duracion = min((opcion for opcion, _ in DURACIONES_JUNTADA), key=lambda opcion: abs(opcion - minutos))
    return formulario_con_horario(
        "juntada_reprogramar.html",
        fecha_sugerida,
        duracion,
        error,
        hora_desde,
        hora_hasta,
        juntada=juntada,
        invitados=invitados,
        cuando_actual=texto_cuando(juntada.fecha, juntada.hora_inicio, juntada.hora_fin),
    )


@app.route("/juntada/<int:juntada_id>/reprogramar", methods=["GET"])
@login_requerido
def mostrar_reprogramar_juntada(juntada_id):
    juntada = juntada_para_reprogramar(juntada_id)
    if juntada is None:
        return "No se puede reprogramar esta juntada.", 400
    return formulario_reprogramar(
        juntada, juntada.fecha.isoformat(), f"{juntada.hora_inicio:%H:%M}", f"{juntada.hora_fin:%H:%M}"
    )


@app.route("/juntada/<int:juntada_id>/reprogramar", methods=["POST"])
@login_requerido
def reprogramar(juntada_id):
    juntada = juntada_para_reprogramar(juntada_id)
    if juntada is None:
        return "No se puede reprogramar esta juntada.", 400
    fecha_parametro = request.form.get("fecha", "")
    ahora = datetime.now()
    try:
        reprogramacion = Reprogramacion(
            fecha_del_formulario(fecha_parametro), request.form.get("hora_inicio"), request.form.get("hora_fin"), ahora
        )
        reprogramacion.validar_que_cambie(juntada.fecha, juntada.hora_inicio, juntada.hora_fin)
    except ValueError as error:
        return formulario_reprogramar(juntada, fecha_parametro, "", "", str(error)), 400

    if not juntada_acciones.reprogramar_juntada(juntada_id, g.usuario.id, reprogramacion, ahora):
        return "No se puede reprogramar esta juntada.", 400
    return redirect(url_for("mostrar_calendario", fecha=fecha_parametro, juntada=juntada_id))


# ======================================================================================================
# ENCUESTAS
# ======================================================================================================


def formulario_encuesta(amigos, seleccionados, error=None, opciones=None):
    return render_template(
        "encuesta_nueva.html",
        amigos=amigos,
        seleccionados=seleccionados,
        error=error,
        opciones=opciones or [("", "", ""), ("", "", "")],
        hoy=date.today().isoformat(),
        minimo=MINIMO_OPCIONES,
        maximo=MAXIMO_OPCIONES,
    )


def pagina_encuesta(encuesta_id, error=None, estado=200):
    encuesta = encuesta_acciones.obtener_detalle(encuesta_id, g.usuario.id)
    if encuesta is None:
        return "No encontramos esa encuesta.", 404
    for opcion in encuesta["opciones"]:
        opcion["dia"] = nombre_del_dia(opcion["fecha"])
        opcion["repite"] = (
            texto_de_repeticion(encuesta["repeticion"], opcion["fecha"]) if encuesta["repeticion"] else None
        )
    encuesta["lugar"] = datos_de_lugar(encuesta["ubicacion"])
    juntada = juntada_acciones.obtener_por_id(encuesta["juntada_id"]) if encuesta["juntada_id"] else None
    return render_template("encuesta.html", encuesta=encuesta, juntada=juntada, error=error), estado


@app.route("/encuesta/nueva", methods=["GET"])
@login_requerido
def mostrar_nueva_encuesta():
    return formulario_encuesta(solicitud_acciones.obtener_amigos(g.usuario.id), [])


@app.route("/encuesta/nueva", methods=["POST"])
@login_requerido
def crear_encuesta():
    usuario_id = g.usuario.id
    invitados_ids = ids_del_formulario("invitados")
    amigos = solicitud_acciones.obtener_amigos(usuario_id)
    opciones_formulario = list(
        zip(request.form.getlist("fecha"), request.form.getlist("hora_inicio"), request.form.getlist("hora_fin"))
    )

    if not son_todos_amigos(invitados_ids, amigos):
        seleccionados = solo_amigos(invitados_ids, amigos)
        return formulario_encuesta(amigos, seleccionados, "Solo podés invitar a tus amigos.", opciones_formulario), 400

    try:
        if any(not fecha for fecha, _, _ in opciones_formulario):
            raise ValueError("Elegí la fecha de cada opción")
        encuesta = Encuesta(
            usuario_id,
            request.form.get("titulo", ""),
            [(fecha_del_formulario(fecha), inicio, fin) for fecha, inicio, fin in opciones_formulario],
            invitados_ids,
            ubicacion=request.form.get("ubicacion", ""),
            repeticion="semanal" if request.form.get("repetir") == "semanal" else None,
        )
    except ValueError as error:
        return formulario_encuesta(amigos, invitados_ids, str(error), opciones_formulario), 400

    encuesta_id = encuesta_acciones.crear(encuesta, datetime.now())
    return redirect(url_for("mostrar_encuesta", encuesta_id=encuesta_id))


@app.route("/encuesta/<int:encuesta_id>", methods=["GET"])
@login_requerido
def mostrar_encuesta(encuesta_id):
    return pagina_encuesta(encuesta_id)


@app.route("/encuesta/<int:encuesta_id>/votar", methods=["POST"])
@login_requerido
def votar_encuesta(encuesta_id):
    try:
        opciones_ids = ids_del_formulario("opciones")
        encuesta_acciones.votar(encuesta_id, g.usuario.id, opciones_ids, datetime.now())
    except ValueError as error:
        return pagina_encuesta(encuesta_id, str(error), 400)
    flash("Guardamos tu voto. Te avisamos cuando se confirme la fecha.")
    return redirect(url_for("mostrar_inicio"))


@app.route("/encuesta/<int:encuesta_id>/cerrar", methods=["POST"])
@login_requerido
def cerrar_encuesta(encuesta_id):
    try:
        encuesta_acciones.cerrar(encuesta_id, g.usuario.id, datetime.now())
    except ValueError as error:
        return pagina_encuesta(encuesta_id, str(error), 400)
    return redirect(url_for("mostrar_encuesta", encuesta_id=encuesta_id))


@app.route("/encuesta/<int:encuesta_id>/confirmar", methods=["POST"])
@login_requerido
def confirmar_encuesta(encuesta_id):
    try:
        encuesta_acciones.confirmar(encuesta_id, g.usuario.id, request.form.get("opcion", type=int), datetime.now())
    except ValueError as error:
        return pagina_encuesta(encuesta_id, str(error), 400)
    return redirect(url_for("mostrar_encuesta", encuesta_id=encuesta_id))


@app.route("/encuesta/<int:encuesta_id>/borrar", methods=["POST"])
@login_requerido
def borrar_encuesta_del_inicio(encuesta_id):
    try:
        encuesta_acciones.ocultar(encuesta_id, g.usuario.id)
    except ValueError as error:
        return str(error), 400
    return redirect(url_for("mostrar_inicio"))


# ======================================================================================================
# CHECK-IN
# Quien organiza muestra un QR que cambia cada pocos segundos y lleva su ubicación firmada;
# el invitado lo escanea y el servidor verifica que el código sea válido y que estén cerca.
# ======================================================================================================


def esta_en_la_lista(juntada, usuario_id):
    """True si organiza la juntada o está invitado y no dijo que no."""
    if juntada.organizador_id == usuario_id:
        return True
    return any(
        invitado_id == usuario_id and estado != "No"
        for _, invitado_id, _, estado in juntada_acciones.obtener_invitados_de_juntadas([juntada.id])
    )


def presentes_sin_mi(juntada_id):
    return [
        nombre for presente_id, nombre in gamificacion_acciones.presentes(juntada_id) if presente_id != g.usuario.id
    ]


@app.route("/juntada/<int:juntada_id>/checkin", methods=["GET"])
@login_requerido
def mostrar_checkin(juntada_id):
    usuario_id = g.usuario.id
    juntada = juntada_acciones.obtener_por_id(juntada_id)
    if juntada is None:
        return "No encontramos esa juntada.", 404
    if not esta_en_la_lista(juntada, usuario_id):
        return "No estás en la lista de esta juntada.", 403
    organiza = juntada.organizador_id == usuario_id
    ahora = datetime.now()
    horario = (juntada.fecha, juntada.hora_inicio, juntada.hora_fin, ahora)
    return render_template(
        "checkin.html",
        juntada=juntada,
        organiza=organiza,
        abierto=se_puede_habilitar(*horario) if organiza else not checkin_cerrado(*horario),
        anticipado=not se_puede_hacer_checkin(*horario),
        cerrado=checkin_cerrado(*horario),
        ya_hizo=juntada_id in gamificacion_acciones.juntadas_con_asistencia(usuario_id, [juntada_id]),
        cuando=texto_cuando(juntada.fecha, juntada.hora_inicio, juntada.hora_fin),
        presentes=presentes_sin_mi(juntada_id),
        modo_local=not USA_AIVEN,
    )


def posicion_del_pedido(datos):
    return Posicion(datos.get("latitud"), datos.get("longitud"), datos.get("precision"))


@app.route("/juntada/<int:juntada_id>/qr", methods=["POST"])
@login_requerido
def codigo_de_checkin(juntada_id):
    juntada = juntada_acciones.obtener_por_id(juntada_id)
    ahora = datetime.now()
    if juntada is None or juntada.organizador_id != g.usuario.id:
        return {"error": "Solo quien organiza puede mostrar el QR"}, 403
    if not se_puede_habilitar(juntada.fecha, juntada.hora_inicio, juntada.hora_fin, ahora):
        return {"error": "El check-in de esta juntada no está disponible ahora"}, 400
    try:
        posicion = posicion_del_pedido(request.get_json(silent=True) or {})
    except ValueError as error:
        return {"error": str(error)}, 400
    return {
        "codigo": generar_codigo(app.config["SECRET_KEY"], juntada_id, posicion, ahora),
        "segundos": SEGUNDOS_POR_CODIGO,
        "presentes": presentes_sin_mi(juntada_id),
    }


@app.route("/checkin", methods=["POST"])
@login_requerido
def hacer_checkin():
    usuario_id = g.usuario.id
    datos = request.get_json(silent=True) or {}
    ahora = datetime.now()
    try:
        juntada_id, posicion_organizador = leer_codigo(app.config["SECRET_KEY"], datos.get("codigo"), ahora)
        if not posicion_del_pedido(datos).esta_cerca_de(posicion_organizador):
            raise ValueError("Parece que no estás en el mismo lugar que quien organiza. Acercate y probá de nuevo")
        titulo = gamificacion_acciones.registrar_checkin(juntada_id, usuario_id, ahora)
    except ValueError as error:
        return {"error": str(error)}, 400
    logros = logros_de([usuario_id])[usuario_id]
    return {
        "mensaje": f"¡Listo! Estás en «{titulo}»",
        "racha": logros.racha_actual,
        "perfil": url_for("mostrar_perfil"),
    }


# ======================================================================================================
# COMENTARIOS Y GASTOS
# Se envían desde el detalle de una juntada en el calendario y vuelven al calendario con ?juntada=<id>
# para que se abra de nuevo el mismo detalle.
# ======================================================================================================


def volver_al_gasto(juntada_id, error=None):
    return redirect(
        url_for("mostrar_calendario", fecha=request.form.get("fecha"), juntada=juntada_id, error_gasto=error)
    )


@app.route("/juntada/<int:juntada_id>/comentar", methods=["POST"])
@login_requerido
def comentar_juntada(juntada_id):
    try:
        comentario = Comentario(juntada_id, g.usuario.id, request.form.get("texto"))
    except ValueError as error:
        return str(error), 400
    if not comentario_acciones.guardar(comentario, datetime.now()):
        return "No podes comentar en esta juntada", 400
    return redirect(url_for("mostrar_calendario", fecha=request.form.get("fecha"), juntada=juntada_id))


@app.route("/juntada/<int:juntada_id>/gasto", methods=["POST"])
@login_requerido
def cargar_gasto(juntada_id):
    usuario_id = g.usuario.id
    participantes_ids = ids_del_formulario("participantes")
    partes = None
    if request.form.get("division") == "personalizado":
        partes = {
            participante_id: request.form.get(f"parte_{participante_id}", "") for participante_id in participantes_ids
        }
    try:
        gasto = Gasto(
            juntada_id,
            usuario_id,
            request.form.get("pagador", usuario_id, type=int),
            request.form.get("descripcion"),
            request.form.get("monto", ""),
            participantes_ids,
            partes,
        )
    except ValueError as error:
        return volver_al_gasto(juntada_id, str(error))
    if gasto_acciones.guardar(gasto, datetime.now()) is None:
        return volver_al_gasto(juntada_id, "Solo los que participan de la juntada pueden estar en un gasto")
    return volver_al_gasto(juntada_id)


@app.route("/juntada/<int:juntada_id>/saldar", methods=["POST"])
@login_requerido
def saldar_deuda(juntada_id):
    try:
        monto = leer_monto(request.form.get("monto", ""))
    except ValueError as error:
        return volver_al_gasto(juntada_id, str(error))
    motivo = gasto_acciones.saldar_deuda(
        juntada_id,
        g.usuario.id,
        request.form.get("deudor_id", type=int),
        request.form.get("acreedor_id", type=int),
        monto,
        datetime.now(),
    )
    return volver_al_gasto(juntada_id, motivo)


@app.route("/gasto/<int:gasto_id>/borrar", methods=["POST"])
@login_requerido
def borrar_gasto_propio(gasto_id):
    juntada_id = request.form.get("juntada", type=int)
    if not gasto_acciones.borrar(gasto_id, g.usuario.id):
        return volver_al_gasto(juntada_id, "Solo podes borrar los gastos que cargaste vos")
    return volver_al_gasto(juntada_id)


# ======================================================================================================
# AMISTADES
# ======================================================================================================


@app.route("/amistad", methods=["GET"])
@login_requerido
def mostrar_amistad():
    usuario_id = g.usuario.id
    nombre = request.args.get("nombre", "")
    usuarios = usuario_acciones.obtener_todos()
    buscado = sin_acentos(nombre.strip())
    amigos = solicitud_acciones.obtener_amigos(usuario_id)
    return render_template(
        "amistad.html",
        personas=[usuario for usuario in usuarios if buscado and buscado in sin_acentos(usuario.nombre)],
        nombre=nombre,
        recibidas=solicitudes_recibidas(),
        sugerencias=[usuario for usuario in usuarios if usuario.id != usuario_id],
        amigos=amigos,
        amigos_ids={amigo.id for amigo in amigos},
        grupos=grupo_acciones.obtener_de_usuario(usuario_id),
    )


@app.route("/amistad/enviar/<int:receptor_id>", methods=["POST"])
@login_requerido
def enviar_solicitud(receptor_id):
    receptor = usuario_acciones.buscar_por_id(receptor_id)
    if receptor is None or not receptor.activo:
        return "Ese usuario no está disponible.", 400
    if solicitud_acciones.enviar_solicitud(g.usuario.id, receptor_id) is None:
        return "No se puede enviar esta solicitud.", 400
    return redirect(url_for("mostrar_amistad"))


@app.route("/amistad/aceptar/<int:solicitud_id>", methods=["POST"])
@login_requerido
def aceptar_solicitud(solicitud_id):
    if not solicitud_acciones.aceptar_solicitud(solicitud_id, g.usuario.id):
        return "No se puede aceptar esta solicitud.", 400
    return volver_a(url_for("mostrar_amistad"))


@app.route("/amistad/rechazar/<int:solicitud_id>", methods=["POST"])
@login_requerido
def rechazar_solicitud(solicitud_id):
    if not solicitud_acciones.rechazar_solicitud(solicitud_id, g.usuario.id):
        return "No se puede rechazar esta solicitud.", 400
    return volver_a(url_for("mostrar_amistad"))


@app.route("/amistad/eliminar/<int:amigo_id>", methods=["POST"])
@login_requerido
def eliminar_amigo(amigo_id):
    if not solicitud_acciones.eliminar_amigo(g.usuario.id, amigo_id):
        return "No se puede eliminar esta amistad.", 400
    return redirect(url_for("mostrar_amistad"))


# ======================================================================================================
# GRUPOS
# ======================================================================================================


@app.route("/grupo/nuevo", methods=["GET"])
@login_requerido
def mostrar_nuevo_grupo():
    amigos = solicitud_acciones.obtener_amigos(g.usuario.id)
    return render_template("grupo_nuevo.html", amigos=amigos, nombre="", seleccionados=[], error=None)


@app.route("/grupo/nuevo", methods=["POST"])
@login_requerido
def crear_grupo():
    usuario_id = g.usuario.id
    nombre = request.form.get("nombre", "")
    miembros_ids = ids_del_formulario("miembros")
    amigos = solicitud_acciones.obtener_amigos(usuario_id)
    try:
        grupo = Grupo(usuario_id, nombre, miembros_ids)
        if not son_todos_amigos(miembros_ids, amigos):
            raise ValueError("Solo podes agregar a tus amigos")
    except ValueError as error:
        return (
            render_template(
                "grupo_nuevo.html", amigos=amigos, nombre=nombre, seleccionados=miembros_ids, error=str(error)
            ),
            400,
        )
    grupo_acciones.guardar(grupo)
    return redirect(url_for("mostrar_amistad"))


@app.route("/grupo/<int:grupo_id>/borrar", methods=["POST"])
@login_requerido
def borrar_grupo_propio(grupo_id):
    if not grupo_acciones.borrar(grupo_id, g.usuario.id):
        return "No se puede borrar este grupo", 400
    return redirect(url_for("mostrar_amistad"))


# ======================================================================================================
# CATEGORÍAS
# ======================================================================================================


@app.route("/categorias", methods=["POST"])
@login_requerido
def crear_categoria_propia():
    """Responde JSON porque se llama desde static/categorias.js."""
    try:
        categoria = Categoria(request.form.get("nombre"), request.form.get("color"))
        return categoria_acciones.crear_categoria(g.usuario.id, categoria)
    except ValueError as error:
        return {"error": str(error)}, 400


@app.route("/categorias/<int:categoria_id>/borrar", methods=["POST"])
@login_requerido
def borrar_categoria_propia(categoria_id):
    if not categoria_acciones.borrar_categoria(categoria_id, g.usuario.id):
        return "No se puede borrar esta categoría.", 400
    return redirect(url_for("mostrar_perfil"))


# ======================================================================================================
# NOTIFICACIONES
# ======================================================================================================


@app.route("/notificaciones", methods=["GET"])
@login_requerido
def mostrar_notificaciones():
    """Solo el panel de notificaciones: static/comun.js lo pide cada 10 segundos para actualizarlo."""
    return render_template("_notificaciones.html")


@app.route("/notificaciones/leidas", methods=["POST"])
@login_requerido
def marcar_notificaciones_leidas():
    notificacion_acciones.marcar_leidas(g.usuario.id)
    return "", 204


# ======================================================================================================
# DISPONIBILIDAD
# Responde JSON para static/disponibilidad.js: qué horarios tiene ocupados cada uno y qué huecos libres
# hay en común durante la semana de la fecha pedida.
# ======================================================================================================


@app.route("/disponibilidad", methods=["GET"])
@login_requerido
def consultar_disponibilidad():
    usuario_id = g.usuario.id
    try:
        fecha = date.fromisoformat(request.args.get("fecha", ""))
    except ValueError:
        return {"error": "Elegí una fecha válida."}, 400
    minutos = request.args.get("duracion", type=int)
    if minutos is None or not 0 < minutos <= 24 * 60:
        return {"error": "Elegí una duración válida."}, 400

    duracion = timedelta(minutes=minutos)
    lunes = fecha - timedelta(days=fecha.weekday())
    inicio = datetime.combine(lunes, time(0))
    fin = inicio + timedelta(days=7) + duracion
    try:
        ocupados = disponibilidad_amigo_acciones.obtener_disponibilidad(
            usuario_id,
            request.args.getlist("amigos", type=int),
            lunes,
            fin.date(),
            request.args.get("excluir", type=int),
        )
    except ValueError as error:
        return {"error": str(error)}, 403

    todos = [(bloque["inicio"], bloque["fin"]) for bloques in ocupados.values() for bloque in bloques]
    desde = max(inicio, proxima_media_hora(datetime.now()))
    huecos = buscar_huecos(todos, desde, fin, duracion)

    return {
        "yo": usuario_id,
        "titulo": titulo_semana(lunes),
        "desde": a_texto(desde),
        "ocupados": {
            ocupado_id: [
                [a_texto(bloque["inicio"]), a_texto(bloque["fin"]), bloque.get("titulo")] for bloque in bloques
            ]
            for ocupado_id, bloques in ocupados.items()
        },
        "dias": [
            {
                **dia_de_la_grilla(dia),
                "huecos": [
                    {"inicio": a_texto(hueco_inicio), "fin": a_texto(hueco_fin)}
                    for hueco_inicio, hueco_fin in huecos_del_dia(huecos, dia, duracion)
                ],
            }
            for dia in dias_de_la_semana(lunes)
        ],
    }


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5001)
