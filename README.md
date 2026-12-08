# MiParking

Aplicación web para reservar estacionamientos en el campus universitario. Proyecto del curso CCOM4030.

Repositorio: <https://github.com/GabrielRom1/mi-parking>

## Propósito

MiParking deja que estudiantes y empleados reserven un espacio de estacionamiento con anticipación, en lugar de dar vueltas buscando dónde estacionarse. Los administradores gestionan los lotes y sus pisos, revisan reportes de uso y atienden incidentes.

Funcionalidades principales:

- **Cuentas y roles:** registro, inicio de sesión y perfil. Los roles son `estudiante`, `empleado` y `admin`. Cada piso de un lote puede estar reservado para un rol.
- **Reservaciones:** bloques de 30 minutos entre 7:00 a.m. y 10:00 p.m. (hora de Puerto Rico), con hasta 48 horas de anticipación. Incluyen check-in, checkout, recordatorios por correo, un archivo `.ics` para el calendario y la cancelación automática cuando no se hace checkout.
- **Espacios accesibles:** los usuarios que lo necesitan pueden reservar espacios accesibles.
- **Administración:** crear, editar, activar o desactivar y eliminar lotes (en `/admin/lots`), ver reportes de uso (en `/admin/reports`) y manejar incidentes.

## Tecnologías

| Parte | Herramienta |
|---|---|
| Backend | Python 3, Flask 3, Flask-SQLAlchemy (SQLAlchemy 2) |
| Base de datos | SQLite (archivo en `instance/app.sqlite`) |
| Formularios y seguridad | Flask-WTF (CSRF), Flask-Bcrypt |
| Correo | Flask-Mailman |
| Tareas programadas | Flask-APScheduler |
| Frontend | Plantillas Jinja2, JavaScript sin frameworks, Tailwind CSS 4 |
| HTTPS | Certificado SSL/TLS autofirmado creado con `cryptography` (`app/certificate.py`) |

## Requisitos

Instala lo siguiente antes de empezar:

1. **Python 3.12 o superios.**
   - Linux (Debian/Ubuntu): `sudo apt install python3 python3-venv python3-pip`
   - macOS: `brew install python`
   - Windows: descárgalo siguiendo las instrucciones de <https://www.python.org/downloads/>
2. **Node.js 20 o más nuevo, con npm.** Solo hace falta para compilar el CSS de Tailwind. Si no se harán cambios a la interfaz y solo se va a probar no es necesario instalar `Node.js`
   - Se puede instalar siguiendo las instrucciones de  <https://nodejs.org/>.
3. **Git**, si se desea acceder al proyecto clonando el repositorio puede instalar git siguiendo las instrucciones de <https://git-scm.com/downloads>. Si accedió al proyecto por un zip file no tiene que instalar git para probarlo.

Comprueba que todo quedó instalado:

```bash
python3 --version
node --version
npm --version
git --version
```

## Instalación

### 1. Clonar el repositorio (de ser necesario)

```bash
git clone https://github.com/GabrielRom1/mi-parking.git
cd mi-parking
```

### 2. Crear y activar un entorno virtual de Python

```bash
python3 -m venv .venv
source .venv/bin/activate        # Linux / macOS
# .venv\Scripts\activate         # Windows (PowerShell o cmd)
```

Si el entorno está activo, la terminal muestra `(.venv)` al principio de la línea. Tienes que activarlo cada vez que abras una terminal nueva para trabajar en el proyecto.

Ejemplo:
```bash
(.venv) username@hostname:~/path/al/proyecto$
```

### 3. Instalar las dependencias de Python

```bash
pip install -r requirements.txt
```

### 4. Instalar las dependencias de Node (Tailwind) (Solamente si se quieren hacer cambios a la interfaz)

```bash
npm install
```

### 5. Configurar las variables de entorno

Copia el archivo de ejemplo:

```bash
cp .env.example .env
```

Todas las variables son opcionales. Si dejas una vacía, se usa el valor por defecto de `config.py`.

**NOTA: SI RECIBIÓ EL PROYECTO EN UN ZIP FILE, PUEDE MANTENER LAS VARIABLES DE ENTORNO TAL CUAL SE ENTREGARON EN EL ARCHIVO `.env`. SI CAMBIA ALGUNAS VARIABLES PUEDE QUE LA APLICACIÓN DEJE DE FUNCIONAR. PARA LAS VARIABLES RELACIONADAS AL ENVÍO DE EMAIL LE EXHORTAMOS QUE MANTENGA LOS VALORES PREESTABLECIDOS PARA QUE NO TENGA QUE PASAR POR NINGÚN PROCESO EN SU CORREO ELECTRÓNICO**

| Variable | Para qué sirve | Valor por defecto |
|---|---|---|
| `SECRET_KEY` | Llave de las sesiones y de la protección CSRF. | `dev-secret-key-change-in-production` |
| `FLASK_DEBUG` | Modo debug (`1` o `0`) | `1` |
| `FLASK_PORT` | Puerto del servidor | `4030` |
| `DATABASE_URL` | URI de la base de datos | `sqlite:///instance/app.sqlite` |
| `PUBLIC_BASE_URL` | URL base que aparece en los enlaces de los correos | `https://localhost:4030` |
| `USE_HTTPS` | Servir la aplicación por HTTPS (`true` o `false`) | `true` |
| `SSL_CERT_FILE`, `SSL_KEY_FILE` | Certificado y llave privada para HTTPS | `certs/cert.pem`, `certs/key.pem` |
| `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_USE_TLS`, `MAIL_DEFAULT_SENDER` | Servidor SMTP. Si `MAIL_SERVER` está vacío, los correos se imprimen en la consola en vez de enviarse. | consola |
| `RESERVATION_CHECK_IN_GRACE_MINUTES` | Minutos de gracia para hacer check-in | `15` |
| `RESERVATION_CHECKOUT_REMINDER_MINUTES` | Cuántos minutos antes de que termine la reservación se envía el recordatorio de checkout | ver `config.py` |
| `RESERVATION_CHECKOUT_GRACE_MINUTES` | Minutos de gracia antes de cancelar una reservación sin checkout | ver `config.py` |

**Nota sobre `PUBLIC_BASE_URL`:** los enlaces de los correos (check-in, checkout, cancelaciones…) usan esta URL. Con el valor por defecto, `https://localhost:4030`, el enlace solo funciona en la misma computadora donde corre la aplicación, porque `localhost` siempre apunta al aparato en que se abre. Si abres el correo en otro aparato, como tu celular, el enlace no carga.

Para abrir los enlaces desde otro aparato, cambia `PUBLIC_BASE_URL` a la IP local de la computadora donde corre la aplicación, por ejemplo `PUBLIC_BASE_URL=https://192.168.1.25:4030`. En ese caso, el otro aparato tiene que estar conectado a la misma red (el mismo Wi-Fi) que esa computadora.

Para saber la IP local:
- Linux: `hostname -I`
- macOS: `ipconfig getifaddr en0`
- Windows: `ipconfig` (busca «Dirección IPv4»)

La aplicación ya acepta conexiones desde otros aparatos de la red (`app.py` corre con `host='0.0.0.0'`). Si aun así no carga, revisa que el firewall deje pasar conexiones al puerto `4030`. Después de cambiar `.env`, reinicia la aplicación.

### 6. Compilar el CSS (Si se quieren hacer cambios a la interfaz)

```bash
npm run build:css
```

Mientras estés editando clases de Tailwind en el HTML, se puede dejar este otro comando corriendo en una terminal aparte para que el CSS se recompile solo:

```bash
npm run watch:css
```

El CSS se genera a partir de `app/static/app.css` y se guarda en `app/static/css/tailwind.css`.

## Cómo correr la aplicación

Con el entorno virtual activo:

```bash
python3 app.py
```

Después abre <https://localhost:4030> en el navegador.

La primera vez que corre, la aplicación crea sola la base de datos en `instance/app.sqlite` y le añade los datos de prueba de abajo (`app/database.py`). Para empezar con una base de datos limpia, detén el servidor, borra `instance/app.sqlite` y vuelve a correr la aplicación.

### HTTPS

La aplicación solo acepta HTTPS: <http://localhost:4030> no carga. La primera vez que corre, crea sola un certificado autofirmado en `certs/` y lo reutiliza las próximas veces. Funciona igual en Linux, macOS y Windows. La carpeta `certs/` no se sube a git: cada computadora crea el suyo. El certificado dura 365 días; para crear uno nuevo, borra la carpeta `certs/` y vuelve a correr la aplicación.

Como el certificado es autofirmado y no lo emitió una autoridad certificadora, el navegador muestra «La conexión no es privada» la primera vez. La conexión sí está cifrada. Haz clic en «Configuración avanzada» y luego en «Acceder a localhost (sitio no seguro)». El navegador recuerda esa decisión.

Para trabajar sin HTTPS, pon `USE_HTTPS=false` en `.env`.

### Datos que se crean con la base de datos

Cada vez que arranca, la aplicación revisa los datos de prueba:

- **Roles:** crea los que falten.
- **Usuarios:** crea los que falten, buscándolos por correo. Si borras uno, vuelve a aparecer al reiniciar.
- **Lotes:** solo los crea si la base de datos no tiene ningún lote.

#### Roles

| Rol | Descripción |
|---|---|
| `admin` | Tiene acceso a la administración del sistema y puede reservar en todos los lotes. |
| `estudiante` | Usuario con rol de estudiante. |
| `empleado` | Usuario con rol de empleado. |

#### Usuarios de prueba

Todos usan la misma contraseña: **`Example4030!`**

| Correo | Contraseña | Nombre | Rol | Espacio accesible | Página después de iniciar sesión |
|---|---|---|---|---|---|
| `admin@example.demo` | `Example4030!` | Administrador Demo | `admin` | No | Gestión de lotes (`/admin/lots`) |
| `estudiante@example.demo` | `Example4030!` | Estudiante Demo | `estudiante` | No | Reservar (`/reservations`) |
| `empleado@example.demo` | `Example4030!` | Empleado Demo | `empleado` | No | Reservar (`/reservations`) |
| `estudiante.accesible@example.demo` | `Example4030!` | Estudiante Accesible | `estudiante` | Sí | Reservar (`/reservations`) |
| `sin.rol.demo@example.demo` | `Example4030!` | Persona Sin rol | sin rol | No | Reservar (`/reservations`) |
| `gabriel.romero5@upr.edu` | `Example4030!` | Gabriel Romero | `empleado` | No | Reservar (`/reservations`) |
| `pablo.torres7@upr.edu` | `Example4030!` | Pablo Torres | `estudiante` | Sí | Reservar (`/reservations`) |
| `uriel.fuentes@upr.edu` | `Example4030!` | Uriel Fuentes | `estudiante` | No | Reservar (`/reservations`) |
| `nestor.martinez5@upr.edu` | `Example4030!` | Néstor Martínez | `empleado` | Sí | Reservar (`/reservations`) |
| `yaira.rivera7@upr.edu` | `Example4030!` | Yaira Rivera | `admin` | No | Gestión de lotes (`/admin/lots`) |

Estas cuentas son solo para desarrollo. No las dejes en una base de datos de producción.

#### Lotes de ejemplo

Cada lote se crea con sus pisos, y cada piso con sus espacios. Los primeros espacios de cada piso son los accesibles: por ejemplo, en un piso de 12 espacios con 2 accesibles, los espacios 1 y 2 son los accesibles.

| Lote | Ubicación | Pagado | Activo | Pisos (rol · espacios · accesibles) |
|---|---|---|---|---|
| Estudios Generales | Detrás del edificio de Estudios Generales | No | Sí | Piso 1: `estudiante` · 12 · 2 |
| Torre Norte | Calle Amapola, Residencias Torre Norte | Sí | Sí | Piso 1: `estudiante` · 10 · 1<br>Piso 2: `empleado` · 10 · 1 |
| Facultad de Ciencias | Ave. Universidad, frente a Ciencias Naturales | No | Sí | Piso 1: `empleado` · 8 · 1 |
| Plaza Universitaria | Av. Ponce de León, frente a Plaza Universitaria | Sí | Sí | Piso 1: cualquier rol · 8 · 2 |
| Teatro UPR | Ave. Universidad, junto al Teatro UPR | No | **No** | Piso 1: cualquier rol · 6 · 1 |

Los pisos se llaman `<lote> · Piso N`, por ejemplo «Torre Norte · Piso 2». Teatro UPR está desactivado: en Reservar aparece al final de la lista como inactivo, y sirve para probar cómo se activan los lotes en `/admin/lots`.

No se crean reservaciones ni reportes de incidentes de prueba. La base de datos empieza sin ninguno.

## Estructura del proyecto

```
mi-parking/
├── app.py               # Punto de entrada (python3 app.py)
├── config.py            # Configuración de Flask y reglas de las reservaciones
├── requirements.txt     # Dependencias de Python
├── package.json         # Tailwind y los scripts build:css / watch:css
├── app/
│   ├── __init__.py      # create_app(): extensiones y blueprints
│   ├── database.py      # Conexión a la base de datos y datos de prueba
│   ├── jobs.py          # Tareas programadas (recordatorios, cancelaciones)
│   ├── models/          # Modelos de SQLAlchemy
│   ├── routes/          # Blueprints: auth, lots, reservations, reports, profile, incidents…
│   ├── services/        # Lógica de negocio
│   ├── forms/           # Formularios de WTForms
│   ├── validations/     # Validaciones
│   ├── templates/       # Plantillas Jinja2
│   └── static/          # CSS (Tailwind) y JavaScript
├── docs/                # Diagrama de la base de datos, diagrama de clases y create.sql
└── instance/            # Base de datos SQLite (se crea sola, no va en git)
```

## Notas de la gestión de lotes

Desde `/admin/lots`, las cuentas con rol `admin` pueden ver, crear y editar los lotes padre y sus pisos.

- `GET /admin/lots/<id>` devuelve los datos editables de un lote. Para editarlo se envía `PUT` o `PATCH` con JSON a esa misma ruta. El servidor no deja eliminar pisos ni reducir capacidades si eso afecta espacios que tienen reservaciones.
- `POST /admin/lots/<id>/delete` elimina el lote y sus registros, siempre que no tenga reservaciones.
- `POST /admin/lots/<id>/schedule-deletion` programa la eliminación de un lote cuyos pisos tienen reservaciones.
- `POST /admin/lots/<id>/deactivate` y `POST /admin/lots/<id>/activate` desactivan o activan el lote sin borrar sus datos.

`date_to_be_deleted` (en lotes, pisos y espacios) es de tipo `DateTime`, así que la eliminación se programa para una hora exacta. Como mínimo, es 48 horas (`RESERVATION_WINDOW_HOURS`) más un bloque de reservación de 30 minutos (`RESERVATION_SLOT_MINUTES`) después de la solicitud. Así terminan antes todas las reservaciones que todavía se pueden hacer.

## Referencias

- Flask: <https://flask.palletsprojects.com/>
- Tailwind con Flask: <https://www.codewithharry.com/blogpost/using-tailwind-with-flask>
- SQLite con Flask: <https://oneuptime.com/blog/post/2026-02-02-sqlite-flask/view>
