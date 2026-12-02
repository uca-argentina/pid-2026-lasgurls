---
title: "JuntApp — Documentación del proyecto"
subtitle: "Arquitectura, estructura y convenciones"
lang: es
---

# Qué es JuntApp

JuntApp es una aplicación web para organizar juntadas entre amigos. Cada usuario tiene un calendario con sus eventos personales y las juntadas que organiza o a las que lo invitaron. Además puede gestionar amistades y grupos, votar fechas en encuestas, comentar, cargar gastos y ver quién le debe a quién, y hacer check-in en las juntadas para sumar logros.

Está hecha con **Flask** (servidor), **SQLAlchemy** (base de datos), plantillas **Jinja** (HTML) y **JavaScript** sin frameworks.

# Cómo levantar el proyecto

En Windows, desde la carpeta del proyecto (PowerShell):

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python -m base_datos.preparar_local
python app.py
```

- `preparar_local` borra la base local (`juntapp.db`, SQLite) y la crea de nuevo con datos de ejemplo. Funciona sin conexión a internet.
- Usuarios de ejemplo: `marina@juntapp.com`, `juana@juntapp.com`, `pedro@juntapp.com` y `caro@juntapp.com`, todos con la contraseña `Juntapp1!`.
- La app queda en `http://127.0.0.1:5000`.
- Los tests se corren con `python -m pytest`.

# Estructura de carpetas

| Carpeta o archivo | Qué contiene |
|---|---|
| `app.py` | Las rutas de Flask y las funciones que preparan los datos para cada pantalla |
| `dominio/` | Las reglas del negocio, en Python puro (sin base de datos ni Flask) |
| `base_datos/` | Las tablas (`*_tabla.py`), las operaciones sobre la base (`*_acciones.py`), la configuración y los scripts de preparación |
| `templates/` | Las pantallas (Jinja). Los archivos que empiezan con `_` son partes reutilizables |
| `static/` | JavaScript, CSS, íconos y fuentes |
| `tests/` | Los tests automáticos (pytest) |
| `CAMBIOS_REFACTOR.md` | La lista de cambios de nombres y formato de la reorganización del código |

# Las capas y cómo viaja un pedido

El código está separado en capas, y cada una solo habla con la de al lado:

1. **Pantalla** (`templates/` + `static/`): el usuario completa un formulario o toca un botón.
2. **Rutas** (`app.py`): reciben el pedido, leen el formulario, arman el objeto del dominio y llaman a las acciones.
3. **Dominio** (`dominio/`): valida las reglas. Si algo no se cumple, lanza `ValueError` con el mensaje para el usuario.
4. **Acciones** (`base_datos/*_acciones.py`): verifican permisos que dependen de la base (por ejemplo, quién organiza una juntada), leen y guardan datos.
5. **Tablas** (`base_datos/*_tabla.py`): definen cómo se guarda cada cosa.

El camino de vuelta, para mostrar datos: las acciones devuelven filas, `app.py` las convierte en diccionarios con lo que necesita la pantalla, y el template (o el JavaScript) los dibuja.

En el **calendario**, los datos de la semana viajan como JSON dentro de la página, en un `<script type="application/json" data-datos-calendario>`, y `static/calendario.js` los lee para dibujar la grilla y el panel de cada evento.

# Base de datos

## Tablas

| Tabla | Qué guarda |
|---|---|
| `usuarios` | Cuentas: email, contraseña (hasheada con bcrypt), nombre, preferencias |
| `solicitudes` | Solicitudes de amistad y su estado |
| `grupos`, `grupo_miembros` | Grupos de amigos y sus integrantes |
| `categorias` | Categorías de eventos (de fábrica o propias de cada usuario) |
| `agendas` | Eventos personales del calendario |
| `juntadas` | Juntadas: una fila por fecha (si se repite, las fechas comparten `serie_id`) |
| `juntada_invitados` | Una fila por invitado y juntada, con su respuesta |
| `comentarios` | Comentarios de cada juntada |
| `gastos`, `gasto_partes`, `pagos_deuda` | Gastos compartidos, cuánto le toca a cada uno y deudas saldadas |
| `encuestas`, `encuesta_opciones`, `encuesta_invitados`, `encuesta_votos`, `encuestas_ocultas` | Encuestas para elegir la fecha de una juntada |
| `asistencias` | Check-ins realizados |
| `estilos_perfil` | Personalización del avatar desbloqueada con logros |
| `notificaciones` | Avisos para cada usuario |

## Configuración

- `base_datos/configuracion.py` decide a qué base conectarse. Sin conexión configurada, usa la base local SQLite (`juntapp.db`).
- Al arrancar, `app.py` crea las tablas que falten en la base local.
- Cada tabla nueva tiene que importarse en `base_datos/preparar_local.py` y en `base_datos/crear_tabla.py` para que se cree: `create_all` solo crea las tablas que fueron importadas.
- Las columnas nuevas no se agregan solas a una base existente: hay que volver a correr `python -m base_datos.preparar_local` (o una migración, para la base compartida).

## Forma de las acciones

Todas las acciones abren una sesión, hacen su trabajo y confirman al final:

```python
def ejemplo(...):
    with Session() as sesion:
        # verificar permisos; si no se cumple, return False
        # crear (sesion.add), modificar (fila.columna = valor) o borrar (sesion.delete)
        sesion.commit()
        return True
```

Las funciones que empiezan con `_` (por ejemplo `_juntada_editable`) reciben una sesión abierta y se usan dentro de otras acciones.

# Dominio

Cada concepto tiene su archivo en `dominio/`: `usuario.py`, `grupo.py`, `comentario.py`, `gasto.py`, `encuesta.py`, `ubicacion.py`, `categoria.py`, `saldos.py`, `amistad.py`, y las carpetas `juntada/` (juntada, recurrencia, reprogramación), `agenda/`, `gamificacion/` (check-in, logros), `disponibilidad/` y `modulo_utilidades/` (fechas y horarios compartidos).

Las clases validan en su constructor. Si algo no cumple las reglas, lanzan `ValueError`, y la ruta muestra ese mensaje en el formulario. Por eso los tests de `tests/` son, en su mayoría, tests del dominio.

# app.py

El archivo está dividido en secciones con títulos (`# ===`):

| Sección | Qué contiene |
|---|---|
| Configuración | Flask, zona horaria, filtros de Jinja |
| Ayudas para las rutas | `login_requerido`, lectura de formularios, redirecciones |
| Textos y fechas | Funciones que arman textos para mostrar (montos, horarios, repeticiones) |
| Header, Registro y login, Perfil | Pantallas de cuenta |
| Eventos del usuario | `eventos_del_usuario`: convierte las filas de la base en los eventos del calendario |
| Inicio, Calendario | Las pantallas principales. `acciones_del_evento` decide qué botones ve cada usuario |
| Formularios con horario | Crear eventos y juntadas, reprogramar |
| Acciones sobre juntadas | Responder, cancelar, reprogramar, darse de baja |
| Encuestas, Check-in, Comentarios y gastos | Cada funcionalidad con sus rutas |
| Amistades, Grupos, Categorías, Notificaciones, Disponibilidad | El resto de las pantallas y rutas |

Las rutas `GET` muestran pantallas y nunca modifican la base. Las rutas `POST` reciben formularios y guardan.

# Frontend

- **Templates:** todas las pantallas extienden `base.html`. Las partes que se repiten están en archivos que empiezan con `_` (por ejemplo `_elegir_lugar.html`) y se incluyen con `{% include %}`.
- **JavaScript:** cada archivo de `static/` encuentra los elementos del HTML por sus atributos `data-...` (por ejemplo `data-formulario-con-disponibilidad`), así el JS no depende de las clases de estilo.
- **Validación en el navegador:** `validacion.js` muestra los errores de los campos (`required`, `min`, `maxlength`). Es solo una comodidad: todas las reglas se validan también en el servidor.
- **Actualización sin recargar:** en el panel del calendario, los formularios con `data-en-lugar` se envían por detrás y el panel se vuelve a dibujar sin cerrarse.

# Convenciones de nombres

- Python en `snake_case`; clases en `PascalCase`; constantes en `MAYUSCULAS`.
- Los ids terminan en `_id` (o `_ids` si son listas).
- JavaScript en `camelCase`. Las claves que vienen del servidor mantienen el `snake_case`.
- Algunas columnas conservan su nombre original en la base (por ejemplo `Column("juntadaID", ...)`) para no tener que migrar datos existentes.
- Mensajes de error en castellano, pensados para el usuario.

# Tests

```powershell
python -m pytest
```

Los tests están en `tests/` y cubren el dominio de cada funcionalidad (registro, amistades, juntadas, recurrencia, reprogramación, encuestas, gastos, saldos, check-in, logros, etc.). Antes de subir cambios, tienen que pasar todos.
