# vigia-externo-ventanilla

Sonda externa de disponibilidad. Solo un script de Python (biblioteca estándar) y un flujo programado de GitHub Actions cada 15 minutos. No guarda datos.

Los dos datos que necesita van como secretos del repositorio, nunca en archivos: `VIGIA_NOMBRE` y `VIGIA_PING`.
