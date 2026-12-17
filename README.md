# Evolución de la API de ServiceDesk

Aquí se pueden comparar seis copias de la API conservadas entre el 17 y el 19 de diciembre de 2026. La importación a Git se hizo el 21 de diciembre. La fecha del título de cada cambio identifica el archivo de origen. Varios se guardaban con nombres distintos y aquí todos se llaman `main.py` para poder ver las diferencias línea a línea.

Para seguir un cambio, abre el [historial de esta rama](https://github.com/mariorfdez97/ServiceDesk/commits/evolucion-api/) y pulsa en el título de la copia que te interesa. La última contiene los mismos cuatro módulos de Python que la [versión de entrega](https://github.com/mariorfdez97/ServiceDesk/tree/entrega-2026).

| Copia | Qué se ve en el código |
| --- | --- |
| 17 de diciembre | Rutas para las incidencias, sus comentarios y los usuarios |
| 17 de diciembre | Métricas de las peticiones para Prometheus |
| 17 de diciembre | Consulta a PostgreSQL desde `/health` |
| 17 de diciembre | Dirección de la base de datos configurable para Compose |
| 18 de diciembre | Modelos agrupados y lectura de la ruta de la petición |
| 19 de diciembre | División en `main.py`, `db.py`, `schemas.py` y `metrics.py` |

Esta rama sirve para leer las diferencias. Para arrancar la aplicación, la web y la base de datos, sigue las [instrucciones de la rama principal](https://github.com/mariorfdez97/ServiceDesk/blob/main/README.md).
