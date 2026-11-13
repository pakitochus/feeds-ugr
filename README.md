# Feeds RSS para webs sin RSS (GitHub Actions + Pages)

Cada 6 horas un workflow descarga las webs de `feeds.yml`, genera un `<name>.xml` por web
y lo publica en GitHub Pages. En Thunderbird te suscribes a
`https://TU_USUARIO.github.io/TU_REPO/secretaria-general-ugr.xml`.

## Puesta en marcha
1. Crea un repo **público** en GitHub y sube estos ficheros a la rama `main`.
2. Settings -> Pages -> Source: **GitHub Actions**.
3. Pestaña Actions -> "Generar feeds" -> **Run workflow** (o espera al push inicial).
4. Si va bien, la URL del feed aparece en el job *deploy* y en `https://TU_USUARIO.github.io/TU_REPO/`.
5. Thunderbird: cuenta de Feeds -> Gestionar suscripciones -> Añadir -> pega la URL del XML.

## Si el primer run falla con "0 items"
Los selectores de `feeds.yml` están ajustados al HTML de la página (Drupal Views), pero la web puede cambiar. El job sube un artefacto `debug-html` con el HTML
descargado: ábrelo, mira las clases reales de cada noticia y ajusta `selectors` (con las
herramientas del navegador, clic derecho -> Inspeccionar).
Si falla, **no se despliega** y se conserva el feed anterior.

## Probar en local
    pip install -r requirements.txt
    python scrape.py                       # descarga y genera en ./site
    python scrape.py --html pagina.html    # usa un HTML guardado

## Añadir otra web
Copia el bloque de `feeds:` en `feeds.yml` con otro `name`, `url` y `selectors`.

## Notas
- GitHub desactiva los workflows programados de repos sin actividad durante ~60 días; reactívalo
  desde Actions o haz un commit.
- Los feeds quedan públicos. No sirve para webs privadas.
- Si una web carga el listado con JavaScript, este script no lo verá.
