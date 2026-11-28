# Umbrella AIO

Fork de [Umbrella](https://github.com/umbrellaplug/umbrellaplug.github.io) para Kodi con **AIOStreams** (portado de POV) y comprobación de caché de AllDebrid.
Se instala con otro id (`plugin.video.umbrellaaio`), así que las actualizaciones del Umbrella oficial no lo sobrescriben.
Mantiene todo lo de Umbrella (incluido el scrobbling con Floppy).

## Cómo funciona

No se guarda una copia del código de Umbrella. El repositorio contiene solo lo que cambia:

| Carpeta | Contenido |
|---|---|
| `patches/aiostreams.patch` | Ediciones a archivos existentes de Umbrella (9 archivos) |
| `overlay/` | Archivos nuevos (cliente y scraper de AIOStreams, ayuda, icono) |
| `fork_assets/` | Cadenas nuevas (IDs 90001+) y entrada de changelog |
| `scripts/build.py` | Descarga → parche → archivos nuevos → cambio de nombre → zips |
| `scripts/verify.py`, `tests/` | Comprobaciones tras cada construcción |
| `zips/`, `addons.xml` | Repositorio de Kodi generado (lo sirve `raw.githubusercontent.com`) |

La acción `.github/workflows/sync-upstream.yml` se ejecuta cada día: baja el Umbrella oficial, reconstruye, comprueba y, si hay versión nueva, hace commit. Si no hay cambios, no hace nada.
La versión del fork es siempre la del Umbrella oficial.

## Puesta en marcha (una vez)

1. Crea un repositorio vacío en GitHub (por ejemplo `umbrella-aio`, público).
2. Desde esta carpeta:
   ```
   git remote add origin https://github.com/TU_USUARIO/umbrella-aio.git
   git push -u origin main
   ```
3. En GitHub: *Settings → Actions → General → Workflow permissions → Read and write permissions*.
4. En la pestaña *Actions*, ejecuta **Sync with upstream Umbrella** a mano (*Run workflow*). Esto regenera todo con tu usuario/repositorio real en las URLs.
5. Instalación en Kodi: descarga `zips/repository.umbrellaaio/repository.umbrellaaio-1.0.0.zip` e instálalo con *Instalar desde archivo zip*.
   Después: *Instalar desde repositorio → Umbrella AIO Repo → Complementos de vídeo → Umbrella AIO*. Así Kodi lo actualiza solo.
   (Alternativa sin repositorio: instala directamente `zips/plugin.video.umbrellaaio/*.zip`, sin actualizaciones automáticas.)

## Migrar tu configuración desde Umbrella

Kodi guarda ajustes y bases de datos por id. Con el id nuevo empezarías de cero. Para conservarlo, **antes de abrir Umbrella AIO por primera vez**:
copia la carpeta `userdata/addon_data/plugin.video.umbrella` a `userdata/addon_data/plugin.video.umbrellaaio`.

## Importante

- **Desinstala o desactiva el Umbrella original.** Comparten propiedades globales de la ventana de Kodi y los dos servicios a la vez se pisarían.
- Los widgets del skin, favoritos y archivos de la biblioteca que apunten a `plugin://plugin.video.umbrella/` hay que volver a crearlos con el id nuevo.
- Módulos externos que busquen el id `plugin.video.umbrella` (algunos scrapers externos) no encontrarán el fork.
- Para cambiar el nombre o el id, edita las dos constantes `NEW_ID` y `NEW_NAME` al principio de `scripts/build.py`.

## Si falla la sincronización

Pasa solo si Umbrella cambia líneas pegadas a las que modifica el parche. La acción abre un incidencia (*issue*) y el log muestra el trozo rechazado.
Hay que rehacer ese trozo del parche contra el código nuevo y regenerar `patches/aiostreams.patch`.

## Licencia

GPL-3.0, como Umbrella (ver `LICENSE`).
