from sqlalchemy import select
from base_datos.configuracion import Session
from base_datos.usuario_tabla import UsuarioTabla
from dominio.usuario import Usuario


def guardar(usuario):
    if buscar_por_email(usuario.email) is not None:
        raise ValueError("Ya existe una cuenta registrada con ese email")
    with Session() as sesion:
        sesion.add(UsuarioTabla(email=usuario.email, password=usuario.password, nombre=usuario.nombre))
        sesion.commit()


def obtener_todos():
    """Usuarios activos, ordenados por nombre."""
    with Session() as sesion:
        consulta = select(UsuarioTabla).where(UsuarioTabla.activo.is_(True)).order_by(UsuarioTabla.nombre)
        return sesion.scalars(consulta).all()


def buscar_por_id(usuario_id):
    with Session() as sesion:
        return sesion.get(UsuarioTabla, usuario_id)


def buscar_por_email(email):
    with Session() as sesion:
        return sesion.scalars(select(UsuarioTabla).where(UsuarioTabla.email == email)).first()


def verificar_login(email, password):
    """Devuelve el usuario si el email y la contraseña son correctos y la cuenta está activa; si no, None."""
    usuario = buscar_por_email(email)
    if usuario is None or not usuario.activo:
        return None
    if not Usuario.verificar_password(password, usuario.password):
        return None
    return usuario


def _usuario_activo(sesion, usuario_id):
    usuario = sesion.get(UsuarioTabla, usuario_id)
    if usuario is None or not usuario.activo:
        raise ValueError("La cuenta no está activa")
    return usuario


def actualizar_perfil(usuario_id, nombre):
    nombre = (nombre or "").strip()
    Usuario.validar_nombre(nombre)
    if len(nombre) > 255:
        raise ValueError("El nombre debe tener hasta 255 caracteres")
    with Session() as sesion:
        _usuario_activo(sesion, usuario_id).nombre = nombre
        sesion.commit()


def actualizar_compartir_disponibilidad(usuario_id, valor):
    with Session() as sesion:
        _usuario_activo(sesion, usuario_id).compartir_disponibilidad = valor
        sesion.commit()


def dar_de_baja(usuario_id, password):
    with Session() as sesion:
        usuario = _usuario_activo(sesion, usuario_id)
        try:
            correcta = Usuario.verificar_password(password or "", usuario.password)
        except ValueError:
            correcta = False
        if not correcta:
            raise ValueError("La contraseña es incorrecta")
        usuario.activo = False
        sesion.commit()
