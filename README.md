## Predicción - Instrucciones de desarrollo

Este README explica cómo configurar y ejecutar este proyecto Django localmente usando el entorno virtual obligatorio llamado `baseenv` (el proyecto ya contiene una carpeta `baseenv`). Incluye comandos para macOS (zsh), Linux y Windows (PowerShell y CMD).

IMPORTANTE: El nombre del entorno virtual debe ser exactamente `baseenv`. Si no existe, las instrucciones muestran cómo crear uno con ese nombre.

## Requisitos previos

- Python 3.8+ instalado (se recomienda la misma versión usada para crear `baseenv`; el repositorio incluye un `baseenv` con Python 3.13).
- Git (opcional).
- SQLite (ya incluido en Python estándar). Si usas otra base de datos, ajusta `base/settings.py`.

## 1) Crear o usar el entorno virtual `baseenv`

Si ya existe la carpeta `baseenv` en la raíz del proyecto, actívala. Si no, créala con el nombre `baseenv` (no uses otro nombre).

macOS / Linux (zsh, bash):

```bash
# Crear (si no existe)
python3 -m venv baseenv

# Activar
source baseenv/bin/activate

# Usar el python del entorno directamente (opcional y recomendado)
baseenv/bin/python -m pip install --upgrade pip
```

Windows (PowerShell):

```powershell
# Crear (si no existe)
python -m venv baseenv

# Activar (PowerShell)
.\baseenv\Scripts\Activate.ps1

# En CMD
.\baseenv\Scripts\activate.bat

# Usar el python del entorno directamente (opcional y recomendado)
.\baseenv\Scripts\python.exe -m pip install --upgrade pip
```

Nota: si estás en macOS y tu shell es `zsh`, el comando `source baseenv/bin/activate` funciona bien. También puedes usar `./baseenv/bin/python` para ejecutar directamente sin activar.

## 2) Instalar dependencias

Con el entorno activado (o usando la ruta al python dentro de `baseenv`):

```bash
# Con el entorno activado
pip install --upgrade pip
pip install -r requirements.txt

# Si prefieres invocar explícito el python del venv (sin activar)
baseenv/bin/python -m pip install --upgrade pip
baseenv/bin/python -m pip install -r requirements.txt
```

Windows (PowerShell / CMD):

```powershell
pip install --upgrade pip
pip install -r requirements.txt

# o explícito
.\baseenv\Scripts\python.exe -m pip install --upgrade pip
.\baseenv\Scripts\python.exe -m pip install -r requirements.txt
```

## 3) Variables sensibles / `secrets.json`

Este repositorio usa un archivo `secrets.json` (ya presente en la raíz).

## 4) Migraciones y datos iniciales

```bash
# Crear migraciones (si cambias modelos)
python manage.py makemigrations

# Aplicar migraciones
python manage.py migrate

# Cargar fixtures si existen (ejemplo)
# python manage.py loaddata fixtures/initial_data.json
```

Si prefieres usar el python dentro de `baseenv` sin activar:

```bash
baseenv/bin/python manage.py migrate
```

## 5) Crear superusuario

```bash
python manage.py createsuperuser

# O explícito
baseenv/bin/python manage.py createsuperuser
```

Sigue las instrucciones interactivas para nombre de usuario, email y contraseña.

## 6) Collect static

```bash
python manage.py collectstatic --noinput

# explícito
baseenv/bin/python manage.py collectstatic --noinput
```

Esto coloca los archivos estáticos en la carpeta configurada en `settings.py` (usualmente `staticfiles/`).

## 7) Ejecutar servidor de desarrollo

```bash
python manage.py runserver

# Escuchar en todas las interfaces (útil para pruebas en VM/contendores)
python manage.py runserver 0.0.0.0:8000

# explícito con venv
baseenv/bin/python manage.py runserver
```

## 8) Ejecutar tests

```bash
python manage.py test

# explícito
baseenv/bin/python manage.py test
```

## 9) Notas sobre rutas con caracteres especiales

El nombre del directorio del proyecto incluye caracteres acentuados (`Predicción`). Algunas herramientas o bibliotecas pueden tener problemas con rutas que contienen caracteres Unicode. Si encuentras errores raros relacionados con rutas, considera clonar el proyecto en una ruta sin caracteres especiales (por ejemplo `/Users/tuusuario/Projects/Prediccion`).

## 10) Buenas prácticas

- Nunca subas `secrets.json` con claves reales a Git.
- Mantén `requirements.txt` actualizado (`pip freeze > requirements.txt`) cuando añadas dependencias.
- Usa el `python` dentro de `baseenv` para ejecutar comandos en scripts/CI si deseas reproducibilidad exacta.

## 11) Problemas comunes y soluciones rápidas

- Errores de dependencias nativas: instala las bibliotecas del sistema que faltan (por ejemplo `libpq-dev` para Postgres) según tu sistema operativo.
- `ModuleNotFoundError`: asegúrate de tener el entorno activado o usa la ruta `baseenv/bin/python`.
- Permisos en macOS: si `Activate.ps1` está bloqueado en PowerShell, habilita la ejecución con permisos adecuados o usa `activate.bat` en CMD.

---

Si quieres, puedo:

- Añadir un `secrets.example.json` de ejemplo (sin valores reales).
- Añadir un pequeño script `scripts/activate_and_run.sh` para activar el venv y correr comandos comunes.
- Crear un `Makefile` con tareas comunes (setup, migrate, run, test).

Di cuál de esos extras prefieres y lo agrego.

## Resumen de comandos rápidos (copiar/pegar)

macOS / Linux (crear + activar + instalar):

```bash
python3 -m venv baseenv
source baseenv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Windows (PowerShell):

```powershell
python -m venv baseenv
.\baseenv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```
