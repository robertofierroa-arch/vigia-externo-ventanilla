#!/usr/bin/env python3
"""Vigía de la dirección pública de la ventanilla, DESDE FUERA del servidor (ATLAS, 14-dic-2026, fila 1174, condición 4; v0.1, PREPARADO, NO INSTALADO).
Solo biblioteca estándar de Python 3. Hace UNA ronda de comprobaciones contra la dirección pública y le avisa a Healthchecks:
  1. Conexión TLS al nombre público con el certificado VERIFICADO (cadena y nombre) y con al menos VIGIA_DIAS_CERT días de vida (14 por omisión).
  2. POST /mcp SIN clave -> 401 (la misma sonda que `abrir`).
  3. GET /salud -> 404 (solo /mcp está publicada).
Si todo está bien: pitido de éxito. Si algo falla (tras un segundo intento a los VIGIA_REINTENTO_S segundos, 20 por omisión, para no dar falsas alarmas):
pitido de falla (/fail) con un texto corto sin datos sensibles. Si Healthchecks no recibe NINGÚN pitido en su margen (este programa no corrió, GitHub se cayó, la clave
se venció), Healthchecks avisa por su cuenta: es el interruptor de hombre muerto. Sale 0 si todo bien, 1 si algo falló o no pudo avisar.
Entorno (nada de esto va en el vault): VIGIA_NOMBRE (nombre público, p. ej. ventanilla.<dominio>[:puerto]), VIGIA_PING (dirección de pitido https de Healthchecks; es SECRETA).
Opcionales: VIGIA_DIAS_CERT, VIGIA_REINTENTO_S, VIGIA_TIMEOUT_S (10), VIGIA_CA_PRUEBA (SOLO el banco de pruebas: otra cadena de confianza; en producción no se pone).
NUNCA imprime la dirección de pitido, claves ni cuerpos de respuesta: solo códigos y conteos de días."""
import datetime, http.client, os, socket, ssl, sys, time, urllib.parse, urllib.request

def contexto():
    ca = os.environ.get("VIGIA_CA_PRUEBA")
    return ssl.create_default_context(cafile=ca) if ca else ssl.create_default_context()

def partir(nombre):
    host, _, puerto = nombre.partition(":")
    return host, int(puerto) if puerto else 443

def comprobar(nombre, dias_min, timeout):
    """Una ronda. Devuelve lista de (ok, texto_corto)."""
    host, puerto = partir(nombre)
    res = []
    ctx = contexto()
    try:
        with socket.create_connection((host, puerto), timeout=timeout) as s:
            with ctx.wrap_socket(s, server_hostname=host) as t:
                cert = t.getpeercert()
        hasta = datetime.datetime.fromtimestamp(ssl.cert_time_to_seconds(cert["notAfter"]), datetime.timezone.utc)
        dias = (hasta - datetime.datetime.now(datetime.timezone.utc)).days
        res.append((dias >= dias_min, "certificado válido, %d días de vida%s" % (dias, "" if dias >= dias_min else " (menos de %d)" % dias_min)))
    except ssl.SSLCertVerificationError:
        res.append((False, "certificado NO válido para el nombre"))
    except ssl.SSLError as e:
        res.append((False, "falla TLS (%s)" % e.__class__.__name__))
    except (OSError, ValueError) as e:
        res.append((False, "no conecta (%s)" % e.__class__.__name__))
        return res
    for metodo, ruta, esperado in (("POST", "/mcp", 401), ("GET", "/salud", 404)):
        try:
            c = http.client.HTTPSConnection(host, puerto, timeout=timeout, context=ctx)
            c.request(metodo, ruta, body=b"{}" if metodo == "POST" else None, headers={"Content-Type": "application/json", "User-Agent": "agab-vigia/0.1"} if metodo == "POST" else {"User-Agent": "agab-vigia/0.1"})
            cod = c.getresponse().status
            c.close()
            res.append((cod == esperado, "%s %s%s contestó %d%s" % (metodo, "sin clave " if metodo == "POST" else "", ruta, cod, "" if cod == esperado else " (debía ser %d)" % esperado)))
        except Exception as e:  # noqa: BLE001
            res.append((False, "%s %s falló (%s)" % (metodo, ruta, e.__class__.__name__)))
    return res

def pitar(ping, falla=None, timeout=10):
    """Pitido a Healthchecks. falla=None: éxito; texto: /fail con ese texto. Devuelve True si Healthchecks contestó 2xx."""
    if not ping.startswith("https://"):
        return False
    try:
        url = ping.rstrip("/") + ("/fail" if falla is not None else "")
        ctx = contexto()
        req = urllib.request.Request(url, data=(falla or "").encode("utf-8")[:200] if falla is not None else None, method="POST" if falla is not None else "GET")
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            return 200 <= r.status < 300
    except Exception:  # noqa: BLE001
        return False

def main():
    nombre, ping = os.environ.get("VIGIA_NOMBRE", ""), os.environ.get("VIGIA_PING", "")
    if not nombre or "/" in nombre or not ping.startswith("https://"):
        print("== FALLA DE CONFIGURACIÓN: VIGIA_NOMBRE (solo el nombre) o VIGIA_PING (https) faltan o no sirven")
        sys.exit(1)
    dias = int(os.environ.get("VIGIA_DIAS_CERT", "14")); espera = float(os.environ.get("VIGIA_REINTENTO_S", "20")); timeout = float(os.environ.get("VIGIA_TIMEOUT_S", "10"))
    for intento in (1, 2):
        res = comprobar(nombre, dias, timeout)
        for ok, t in res:
            print("  [%s] %s" % ("sí" if ok else "NO", t))
        if all(ok for ok, _ in res):
            break
        if intento == 1:
            print("== algo falló; reintento en %.0f s para descartar una falsa alarma" % espera)
            time.sleep(espera)
    bien = all(ok for ok, _ in res)
    resumen = "; ".join(t for ok, t in res if not ok)[:180]
    avisado = pitar(ping, None if bien else "ventanilla: " + resumen, timeout)
    print("== VIGÍA DE LA VENTANILLA: %s%s" % ("BIEN" if bien else "FALLA", "" if avisado else " · NO PUDE avisar a Healthchecks"))
    sys.exit(0 if (bien and avisado) else 1)

if __name__ == "__main__":
    main()
