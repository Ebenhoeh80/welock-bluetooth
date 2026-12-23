# WeLock Smart Lock BLE — Integración HACS para Home Assistant y herramientas de diagnóstico BLE

[![Patrocinar en GitHub](https://img.shields.io/badge/%E2%9D%A4%20Patrocinar%20en%20GitHub-EA4AAA?style=for-the-badge&logo=githubsponsors&logoColor=white)](https://github.com/sponsors/Ebenhoeh80)
[![Donar por PayPal](https://img.shields.io/badge/%E2%9D%A4%20Donar-PayPal-00457C.svg?style=for-the-badge&logo=paypal&logoColor=white)](https://www.paypal.com/pool/9p84qTHCFr?sr=wccr)
[![Buy Me a Coffee](https://img.shields.io/badge/%E2%98%95%20Buy%20me%20a%20coffee-FFDD00.svg?style=for-the-badge&logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/daneben)

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg?style=for-the-badge)](https://github.com/hacs/default)

[![GitHub Release](https://img.shields.io/github/v/release/Ebenhoeh80/welock-bluetooth?style=for-the-badge&color=blue)](https://github.com/Ebenhoeh80/welock-bluetooth/releases)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2025.7+-41BDF5.svg?style=for-the-badge&logo=home-assistant)](https://www.home-assistant.io)
[![Languages](https://img.shields.io/badge/languages-DE%20%7C%20EN%20%7C%20ES%20%7C%20FR-success.svg?style=for-the-badge)](#-idiomas--languages)
[![Python](https://img.shields.io/badge/Python-3.10+-3776AB.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green.svg?style=for-the-badge)](LICENSE)

**🌍 Idioma:** [🇬🇧 English](README.md) · [🇩🇪 Deutsch](README.de.md) · [🇫🇷 Français](README.fr.md) · **🇪🇸 Español**

Una suite para **cerraduras de puerta inteligentes WeLock** (p. ej. Touch41, SECBN51, PCB41, SECBREBL01):

1. 🏠 **Integración HACS para Home Assistant** (`custom_components/welock_ble`): desbloqueo por Bluetooth a través de la pila Bluetooth de Home Assistant (adaptador local o proxy Bluetooth de ESPHome). La nube de WeLock solo proporciona el comando de desbloqueo de un solo uso. Incluye configuración guiada, descubrimiento por Bluetooth y sensores de batería, señal y alcance.
2. 🔬 **Herramientas de diagnóstico BLE y de nube** ([`tools/`](tools/README.md)): utilidades en Python para escaneo BLE, lectura de batería y challenge, inspección GATT, inicio de sesión en la nube y pruebas de desbloqueo.

---

## 📑 Índice

- [Funcionamiento](#-funcionamiento)
- [Requisitos](#-requisitos)
- [Instalación](#-instalación)
- [Configuración en Home Assistant](#-configuración-en-home-assistant)
- [Entidades](#-entidades)
- [Opciones](#-opciones)
- [Desbloqueo offline local](#-desbloqueo-offline-local)
- [Registro de accesos (servicio)](#-registro-de-accesos-servicio)
- [Permisos de la nube (servicio para administradores)](#-permisos-de-la-nube-servicio-para-administradores)
- [Funcionamiento y comportamiento](#-funcionamiento-y-comportamiento)
- [Solución de problemas](#-solución-de-problemas)
- [Privacidad y seguridad](#-privacidad-y-seguridad)
- [Herramientas de diagnóstico (`tools/`)](#-herramientas-de-diagnóstico-tools)
- [Desarrollo y pruebas](#-desarrollo-y-pruebas)
- [Ejemplos de Lovelace y automatizaciones](#-ejemplos-de-lovelace-y-automatizaciones)
- [Arquitectura del repositorio](#-arquitectura-del-repositorio)

---

## 🔐 Funcionamiento

Los cilindros WeLock se accionan localmente mediante **Bluetooth Low Energy** (Nordic UART Service). El comando de desbloqueo lo calcula la **nube de WeLock** para un challenge nuevo de la cerradura:

```text
Home Assistant                          Cerradura (BLE)            Nube de WeLock
     │  1. solicitud de estado 55 30 00…  ──▶│                            │
     │◀─────── 55 30 <random> <batería>  ────│                            │
     │  2. login + /Command/UnLock (deviceNumber, deviceName, random, batería) ─▶│
     │◀──────────────────────────── comando de 15 bytes "U1…" ─────────────────│
     │  3. escribir el comando  ────────────▶│  el pomo se acopla ~10 s   │
```

* La nube se contacta durante la configuración, la nueva autenticación, el desbloqueo y las consultas opcionales del registro o de permisos bajo demanda. **No hay sondeo** de la nube.
* La accesibilidad y la intensidad de señal proceden de la pila Bluetooth de Home Assistant; el nivel de batería se lee directamente de la cerradura.
* Cada comando de desbloqueo está ligado al challenge de un byte de la cerradura (`randomFactor`), que solo tiene **256** valores posibles; por eso, un comando capturado puede volver a funcionar siempre que reaparezca el mismo valor de challenge: el tráfico BLE **no** es resistente a repeticiones (replay). Los comandos aprendidos también se guardan en caché localmente, en el almacenamiento de Home Assistant.

---

## 📋 Requisitos

### Para la integración de Home Assistant
* **Home Assistant 2025.7.0** o posterior, con **HACS** o acceso a archivos de `/config/custom_components/`.
* **Bluetooth al alcance de la puerta:** un adaptador Bluetooth en el host de HA o un **proxy Bluetooth de ESPHome** con conexiones activas (`bluetooth_proxy: active: true`). La integración necesita una ruta *conectable* hasta la cerradura; la escucha pasiva no es suficiente.
* **Cuenta de WeLock:** el correo electrónico y la contraseña de la aplicación WeLock (iOS/Android). **No** se necesita un ID de cliente aparte ni una WiFiBox.
* La cerradura debe estar configurada en la aplicación WeLock. La integración lee el número de cerradura (`deviceNumber`) y el módulo BLE (`ble[].deviceName`, `ble[].deviceMac`) de la cuenta.

### Para las herramientas de diagnóstico
* Python **3.10+**, un adaptador Bluetooth 4.0 LE y el paquete `bleak` (`pip install -r tools/requirements-ble.txt`).
* Permisos del sistema operativo: Linux con BlueZ (`rfkill list`, grupo `bluetooth`), macOS 12+ con acceso Bluetooth concedido al terminal, Windows 10 (1809+) u 11 con Bluetooth activado.

### Radio y hardware
* Procure estar a **menos de 3–5 m** entre la cerradura y el adaptador o proxy. Las puertas metálicas, los herrajes y los muros gruesos atenúan mucho los 2,4 GHz.
* La cerradura acepta **solo una conexión BLE a la vez**. Si la aplicación WeLock está conectada en primer plano, rechaza otras conexiones.
* Con baterías débiles (< 20 %), el firmware a menudo rechaza los comandos de radio. Use pilas AAA nuevas.

---

## 📦 Instalación

### Mediante HACS (recomendado)
1. Abra **HACS** → **Integraciones** → **Explorar y descargar repositorios** (o el botón **+**).
2. Busque **WeLock Smart Lock BLE** → **Descargar** → **reinicie** Home Assistant.

Si todavía no se ofrece la integración, añádala una vez como repositorio personalizado: **HACS** → menú de tres puntos → **Repositorios personalizados**, URL `https://github.com/Ebenhoeh80/welock-bluetooth`, categoría **Integración**, y después repita el paso 2.

### Manualmente
1. Descargue la [versión](https://github.com/Ebenhoeh80/welock-bluetooth/releases) más reciente.
2. Copie la carpeta `custom_components/welock_ble` en `/config/custom_components/welock_ble/`.
3. Reinicie Home Assistant.

> ⚠️ **Actualización desde la 2.x:** el dominio de la integración cambió de `welock` a `welock_ble`, para que ya no sobrescriba la integración WeLock de la nube/WIFIBOX en HACS. Elimine la entrada antigua de la integración (y la carpeta antigua `custom_components/welock`) y añada de nuevo **WeLock Smart Lock BLE**. Los ID de entidades y los servicios ahora empiezan por `welock_ble`; una tabla de comandos aprendida debe volver a importarse con `welock_ble.import_commands` si quiere seguir usando el desbloqueo offline.

---

## 🚀 Configuración en Home Assistant

La configuración sigue el flujo de WeLock y **valida cada paso antes de avanzar**. Una entrada corresponde a un módulo BLE de una cerradura. Para varias cerraduras, cree varias entradas.

| Paso | Qué ocurre | Condición para continuar |
| :--- | :--- | :--- |
| **0. Inicio** | HA descubre módulos `WeLock*` por Bluetooth y los muestra en *Descubiertos*. Alternativa: **Ajustes → Dispositivos y servicios → Añadir integración → WeLock Smart Lock BLE**. | – |
| **1. Inicio de sesión en la nube** | Correo electrónico y contraseña de la aplicación WeLock. ⚠️ El inicio de sesión **cierra otras sesiones** de la cuenta, p. ej. la de la aplicación. No use la aplicación durante la configuración. | El inicio de sesión se realiza correctamente y la cuenta contiene al menos una cerradura con módulo BLE. En el descubrimiento: el módulo encontrado pertenece a la cuenta. |
| **2. Seleccionar cerradura** | Lista de la nube: nombre BLE, dirección MAC, número de cerradura, batería según la nube y si HA tiene el módulo **al alcance** en este momento. Un módulo al alcance aparece preseleccionado. | El módulo todavía no está configurado. |
| **3. Comprobación Bluetooth** | HA se conecta a la cerradura y lee la batería y el challenge (`55 30`). **No se envía ningún desbloqueo.** | Un adaptador o un proxy llega a la cerradura **y** la cerradura responde. Si no, aparece un error y puede volver a intentarlo. |

Tras el paso 3, HA crea el dispositivo con todas sus entidades.

**Nueva autenticación:** si la nube rechaza más adelante la contraseña (p. ej. tras cambiarla), HA inicia automáticamente la nueva autenticación. Allí solo introduce la contraseña. HA también comprueba que la cerradura sigue perteneciendo a la cuenta.

---

## 🧩 Entidades

| Entidad | Tipo | Descripción |
| :--- | :--- | :--- |
| `lock.<name>` | Cerradura | Desbloqueo por BLE + comando de la nube. El estado es *supuesto* (véase más abajo). No disponible cuando ningún adaptador o proxy llega a la cerradura. |
| `sensor.<name>_battery` | Sensor (diagnóstico) | Nivel de batería en %, leído directamente de la cerradura. En las TOUCAEBL51 procede del byte 2 de la respuesta de estado (comparado con el valor de la nube en la incidencia #34). |
| `sensor.<name>_signal_strength` | Sensor (diagnóstico, desactivado por defecto) | RSSI de los últimos anuncios Bluetooth en dBm. |
| `binary_sensor.<name>_bluetooth_reachable` | Sensor binario (diagnóstico) | Activo mientras un adaptador o proxy conectable ve la cerradura. |
| `sensor.<name>_learned_offline_commands` | Sensor (diagnóstico, desactivado por defecto) | Número de comandos de desbloqueo aprendidos localmente (de 256) y cobertura. Los comandos solo se aprenden mientras el desbloqueo offline está activado o al importar una tabla. Véase [Desbloqueo offline local](#-desbloqueo-offline-local). |
| `switch.<name>_offline_unlock` | Interruptor (configuración) | Activa o desactiva el [desbloqueo offline](#-desbloqueo-offline-local) con efecto inmediato; el ajuste se conserva tras los reinicios. Desactivado por defecto. |
| `sensor.<name>_unlocks_via_cloud` | Sensor | Número de desbloqueos cuyo comando procedió de la nube de WeLock. Atributos: `confirmed`, `unconfirmed`, `failed`, `average_duration_ms`. |
| `sensor.<name>_unlocks_offline` | Sensor | Número de desbloqueos cuyo comando procedió de la caché local (sin contacto con la nube). Mismos atributos. |
| `event.<name>_unlock_history` | Evento | Un evento por intento de desbloqueo (`unlock_cloud`, `unlock_offline`, `unlock_failed`) con ruta, resultado, duración y valor de challenge. Aparece en el registro de actividad y en el historial. |
| `sensor.<name>_last_unlock_attempt` | Sensor (diagnóstico) | Momento del último intento de desbloqueo; los atributos contienen su resultado y los diez intentos más recientes. |
| `sensor.<name>_connection_quality` | Sensor (diagnóstico) | Calidad con la que Home Assistant llega a la cerradura: `good`, `fair`, `poor` o `unknown` hasta que existan tres intentos de desbloqueo. Se evalúa a partir de los diez últimos intentos (tiempo de conexión, fallos) y de la intensidad de señal; los atributos muestran los detalles y una sugerencia (acercar el adaptador o el proxy Bluetooth cuando la señal es débil). Véase [Desbloqueos lentos o fallidos](#-solución-de-problemas). |
| `sensor.<name>_last_access` | Sensor (diagnóstico, desactivado por defecto) | Última entrada del registro de accesos (quién, cuándo, cómo). Permanece en `unknown` hasta que se ejecute una vez el servicio `welock_ble.fetch_access_log`; las últimas entradas descargadas se conservan tras los reinicios. |

Los ID de entidad exactos dependen del nombre BLE y del idioma de HA.

El diagnóstico **Última lectura de batería** indica la antigüedad de la última lectura útil
aceptada por la integración. El atributo `source` del sensor de batería es `bluetooth` tras
una lectura. El valor se conserva ante lecturas fallidas o no decodificables; no es una
medición en directo y puede estar desactualizado. El valor y la fecha son desconocidos tras
recargar la integración o reiniciar HA. Se usa el horario existente o un intento de desbloqueo;
el diagnóstico no añade conexiones BLE ni inicios de sesión en la nube. En la ruta experimental
de la app, la batería se registra solo cuando también está disponible la respuesta al challenge.

### Consejos de reparación y servicios

- **Avisos de reparación** (Ajustes → Sistema → Reparaciones) aparecen cuando la cerradura ha estado fuera del alcance Bluetooth durante más de 6 horas, cuando su batería está por debajo del 20 % (desaparecen por encima del 25 %) y cuando la conexión es claramente mala (al menos cinco intentos con un tiempo mediano de conexión de 15 s o más, o dos fallos). Desaparecen solos cuando cesa la causa.
- **`welock_ble.clear_commands`** olvida todos los comandos de desbloqueo guardados. La tabla se vuelve a llenar con las respuestas de la nube mientras el desbloqueo offline está activado (o tras una importación explícita); hasta entonces, el desbloqueo offline no tiene nada que usar.

---

## ⚙️ Opciones

**Ajustes → Dispositivos y servicios → WeLock → Configurar**

| Opción | Por defecto | Rango | Significado |
| :--- | :---: | :---: | :--- |
| Mostrar como desbloqueada durante | 10 s | 3–60 s | Tiempo durante el cual la cerradura muestra «desbloqueada» tras un desbloqueo. Después vuelve a «bloqueada». |
| Leer la batería por Bluetooth cada | 24 h | 0–168 h | Lectura periódica del estado por BLE. `0` = solo al desbloquear (preserva la batería de la cerradura). |
| Comprobar la accesibilidad Bluetooth cada | 60 s | 10–600 s | Con qué frecuencia se actualizan la accesibilidad y el RSSI desde la caché Bluetooth de HA. **No** genera tráfico de radio. |
| Crear y usar la caché local de comandos | desactivado | activado/desactivado | **Aprendido y verificado en una sola cerradura (45 de 45), desactivado por defecto.** Desbloquea localmente sin la nube cuando el valor de challenge ya es conocido. También disponible como entidad de interruptor. Véase abajo. |

---

## 🔓 Desbloqueo offline local

El comando de desbloqueo de la nube depende **solo del byte `randomFactor`** del challenge BLE (no del nivel de batería ni de la clave BLE). Por tanto, hay como máximo **256 comandos distintos** por cerradura. Mientras la opción de desbloqueo offline está activada, la integración **aprende** cada comando que devuelve la nube y lo guarda por entrada de configuración. Con la opción desactivada, no se aprende ni se guarda ningún comando.

* La tabla solo se llena **mientras la opción está activada** (o al importar una tabla explícitamente). Los desbloqueos offline no necesitan entonces ninguna petición a la nube; los valores desconocidos siguen yendo a la nube y se aprenden de su respuesta. El sensor *Comandos offline aprendidos* muestra el progreso (x/256).
* Con la opción activada, un valor de challenge **conocido** se responde **localmente, sin inicio de sesión en la nube**: más rápido y sin cerrar la sesión de la aplicación WeLock.
* Un comando guardado es **idéntico byte a byte** a lo que devolvería la nube (ninguna carga útil generada por nosotros) y se vuelve a validar antes de cada uso.

* **Interruptor:** `switch.<name>_offline_unlock` activa o desactiva la función en cualquier momento, desde la interfaz o una automatización. Surte efecto de inmediato (sin recargar), se conserva tras los reinicios y es el mismo ajuste que la opción del diálogo *Configurar* de la integración.
* **Estadísticas e historial:** cada desbloqueo realizado a través de Home Assistant se registra con la ruta que proporcionó el comando (`cloud` u `offline`), el resultado y la duración. Los contadores y los últimos 100 intentos sobreviven a los reinicios y aparecen en los sensores *Desbloqueos vía nube* / *Desbloqueos offline*, en la entidad de evento *Historial de desbloqueos* (registro de actividad) y en la descarga de diagnósticos. *Confirmado* significa que la cerradura respondió al comando con una notificación; *no confirmado* significa que el comando se escribió pero no se vio ninguna respuesta (la cerradura no siempre envía una); *fallido* significa un error antes o durante la escritura.
* **Red de seguridad:** si falla la escritura de un comando **guardado**, ese comando se elimina de la caché, de modo que el siguiente desbloqueo para ese valor de challenge vuelve a consultar la nube.

### Importar una tabla de comandos

Si ya dispone de los comandos de su cerradura (un archivo JSON con `device_number` y una `table` con randomFactor `"0"`..`"255"` asignados a comandos, tal como lo escribe `tools/welock_offline_oracle.py --harvest`), no tiene que esperar a que la integración los aprenda uno a uno:

1. Copie el archivo en la carpeta de configuración de Home Assistant, por ejemplo como `welock-oracle-table.json` (sirven el complemento Editor de archivos o Samba).
2. **Herramientas para desarrolladores → Acciones → WeLock: importar tabla de comandos**, indique el nombre del archivo (el valor por defecto es `welock-oracle-table.json`) y ejecútela. La respuesta muestra `added`, `unchanged`, `conflicts` y `known`.
3. Active el interruptor *Desbloqueo offline* cuando quiera usar los comandos.

El archivo se comprueba por completo antes de guardar nada: un formato incorrecto, un comando no válido o la tabla de otra cerradura (el `device_number` debe coincidir con la cerradura) lo rechazan. Un comando que ya está guardado nunca se sobrescribe; si el archivo difiere de un comando aprendido de la nube, el randomFactor aparece en `conflicts` y el comando aprendido se conserva. El servicio no activa el desbloqueo offline ni escribe nada en la cerradura.

> ⚠️ Una tabla de comandos es **sensible desde el punto de vista de la seguridad**: junto con el alcance Bluetooth, puede bastar para abrir su puerta si la cerradura vuelve a aceptar los comandos. Mantenga el archivo privado, no lo suba nunca a un repositorio ni lo comparta, y bórrelo de la carpeta de configuración tras la importación si ya no lo necesita.

### Probar el desbloqueo offline en su propia cerradura

Para comprobar (y documentar) que el desbloqueo offline funciona de verdad, realice una serie de desbloqueos y lea los contadores:

1. Active el interruptor y compruebe `learned_commands` en el interruptor. Cada respuesta de la nube a un valor de challenge desconocido se aprende ahora, de modo que la tabla se llena con el tiempo. También puede importar una tabla (véase arriba).
2. Desbloquee la puerta varias veces, con al menos 12 s entre cada una, y anote a ojo cada vez si el cilindro realmente soltó el cierre.
3. Compare *Desbloqueos offline* con sus notas: `confirmed` + `unconfirmed` es lo que se envió a la cerradura; su observación es la verdad de referencia. Los valores de challenge que aún no están guardados los responde la nube y aparecen en *Desbloqueos vía nube*.
4. Para demostrar que **no hace falta la nube**, bloquee el acceso a Internet de Home Assistant (o del host de la nube de WeLock) y repita el paso 2. Los desbloqueos offline siguen contándose; los eventos `unlock_failed` con `path: cloud` muestran que la nube es inaccesible.
5. Opcionalmente, ejecute después `welock_ble.fetch_access_log`. El registro propio de la cerradura debería listar los mismos desbloqueos (esto cierra la sesión de la aplicación WeLock una vez).

> ✅ **Verificado en la cerradura del mantenedor (2026-11-20):** en una serie de 30 desbloqueos offline, cada uno con un comando de la tabla local y sin petición a la nube, el cilindro soltó el cierre en todos los casos (comprobado a ojo), y la cerradura confirmó todos ellos (45 desbloqueos offline contados en total, ninguno fallido). Se trata de una sola cerradura con un firmware. Queda por documentar una prueba con la nube bloqueada. La opción sigue **desactivada** por defecto y la nube sigue siendo la vía predeterminada; actívela cuando la haya probado en su propia cerradura (véase arriba).

> 📚 **Funcionamiento:** una breve descripción del intercambio Bluetooth y de la petición a la nube está en [`docs/PROTOCOL.md`](docs/PROTOCOL.md) (Deutsch: [`docs/PROTOCOL.de.md`](docs/PROTOCOL.de.md)).

## 📜 Registro de accesos (servicio)

El servicio **`welock_ble.fetch_access_log`** descarga el registro de accesos (quién, cuándo, con qué método) desde la nube y lo escribe en el sensor *Último acceso* (los atributos incluyen las entradas más recientes).

Por eso el sensor muestra `unknown` hasta que ejecute el servicio una vez. Nunca se actualiza solo, pero las últimas entradas descargadas se **restauran tras un reinicio o una recarga**. Ejecute de nuevo el servicio siempre que quiera datos actualizados, por ejemplo desde un script o una automatización que usted mismo dispare.

> ⚠️ Cada descarga **cierra las demás sesiones de la cuenta** (p. ej. la aplicación WeLock), porque se necesita un inicio de sesión en la nube. Por eso se carga **solo bajo demanda**, no automáticamente. El número de teléfono del registro original **no** se guarda a propósito.

Seleccione un dispositivo con `device_id`; sin selección se consultan como antes **todas** las cerraduras cargadas (un inicio de sesión por cerradura). `page_no` (1 por defecto, 1–1000) y `page_size` (20 por defecto, 1–100) solicitan una página por llamada. La página 1 inicia una nueva instantánea y se pueden añadir páginas posteriores. Se guardan como máximo 100 registros por configuración, deduplicados solo por `id` válida; los registros sin ID no se fusionan. El sensor muestra hasta 20. `last_attempt`, `last_success` (UTC, cualquier página), `last_error` (clase de excepción o null) y `source` permiten identificar datos antiguos o errores; los estados antiguos restaurados no tienen fecha de consulta conocida.

El evento de bus HA `welock_ble_access` es independiente de los intentos de apertura de HA. La primera consulta correcta de la página 1 establece una línea base sin eventos. Después solo generan eventos las ID nuevas **anteriores a una ID de la línea base compartida** en la página 1. ID ausentes o duplicadas, falta de coincidencia, páginas antiguas o ID fuera de la ventana limitada pueden impedir la detección. Se presuponen ID de nube tipadas, estables y únicas y orden de más reciente a más antiguo; no es una auditoría completa ni de entrega exactamente una vez. La línea base se guarda antes de emitir, por lo que una interrupción puede perder eventos. Campos: `config_entry_id`, `source`, `time`, `method`, `method_detail`, `success`, `position`; sin nombre, teléfono ni ID. `method` conserva `local`/`app`/`unknown`. La app clasifica el estado 1 como `FP1`, expuesto además como `method_detail: fingerprint`; es una clasificación de la app, no una prueba física independiente. No se adivinan códigos desconocidos.

Los nombres y horarios son sensibles: el almacenamiento local limitado y el recorder de HA, si el sensor está activo, pueden conservarlos. Restrinja acceso y retención; al eliminar la configuración se borra el almacenamiento de la integración, no el historial del recorder. No se añaden llamadas automáticas a la nube.

---

## 🔐 Permisos de la nube (servicio para administradores)

Un administrador puede ejecutar `welock_ble.fetch_permissions` en Herramientas de desarrollador → Acciones y seleccionar exactamente un dispositivo WeLock configurado. La respuesta contiene `cloud_permissions` con los campos seleccionados `nickname`, `account`, `role_id` numérico, `begin_time` y `end_time` (los ausentes son `null`). Los significados de roles y vigencia no están completamente establecidos y no se interpretan. La respuesta de la nube puede ser incompleta; una lista vacía solo describe la lista recibida. `local_profiles` siempre es `null` (desconocido), no una prueba de ausencia de usuarios locales, huellas, PIN o tarjetas. Los formatos incompatibles o incorrectos producen un error, no una lista vacía.

La consulta es de solo lectura y nunca es automática. Cada llamada inicia sesión y puede cerrar la aplicación WeLock u otras sesiones. El servicio no crea sensores, estados de entidad ni historial en Recorder; la respuesta contiene datos personales visibles para quien la solicita. Las trazas de automatización de HA, scripts, notificaciones u otros consumidores aún podrían guardarla o divulgarla: evite copiarla en estados, registros, notificaciones u otro almacenamiento persistente.

---

## 🔄 Funcionamiento y comportamiento

* **Desbloquear a través de la nube cierra la sesión de la aplicación WeLock.** Para el comando se necesita entonces un nuevo inicio de sesión en la nube, una propiedad de la nube de WeLock. Si hay un acierto en la [caché local de comandos](#-desbloqueo-offline-local), se omite el inicio de sesión en la nube (y, con ello, el cierre de sesión).
* **Al menos 12 s entre dos desbloqueos.** El pomo permanece acoplado 10 s y la cerradura no acepta ningún otro comando mientras tanto; un intento anterior se rechaza con un mensaje.
* **Estado supuesto:** la cerradura no informa de su estado. El cilindro acopla el pomo exterior durante 10 s (medido) y después vuelve a bloquearse mecánicamente por sí solo. «Bloquear» en HA solo restablece la visualización.
* **Sin alcance Bluetooth** la cerradura está *no disponible*. La nube por sí sola no puede desbloquear.
* Todos los accesos BLE a una misma cerradura se serializan para que las lecturas de batería y los desbloqueos no colisionen.

### ¿Cuánto tiempo queda libre el cilindro?

En la cerradura del mantenedor, el pomo exterior permanece acoplado **10 segundos** tras llegar el comando de desbloqueo y después vuelve a bloquearse mecánicamente por sí solo (la cerradura no informa de ningún estado; este valor se determinó probando: a los 10 s el pomo todavía giraba). Por eso *Mostrar como desbloqueada durante* vale 10 s por defecto, y por eso la cerradura **no acepta un segundo comando** durante ese tiempo (véase el mínimo de 12 s entre dos desbloqueos más arriba). *Mostrar como desbloqueada durante* solo controla cuánto tiempo Home Assistant *muestra* «desbloqueada»; no cambia la cerradura.

Otros modelos de cerradura o firmware pueden ser diferentes. Para comprobar el suyo: desbloquee a través de Home Assistant, ponga en marcha un cronómetro en cuanto la puerta pase a *desbloqueada* e intente girar el cilindro a los 5, 10 y 15 s (un desbloqueo nuevo para cada intento, con al menos 12 s entre ellos). Después ajuste *Mostrar como desbloqueada durante* un poco por debajo del punto en que deja de funcionar.

El evento *Historial de desbloqueos* y el sensor *Último intento de desbloqueo* registran cuándo se escribió el comando, lo que ayuda a comparar el momento de varios intentos.

---

## 🩺 Solución de problemas

| Mensaje / síntoma | Causa y solución |
| :--- | :--- |
| *Desbloqueos lentos o fallidos* | La cerradura anuncia solo cada 3 s aproximadamente, y una señal débil hace que Home Assistant espere más anuncios; por eso conectar tarda de 3 a 20 s o más. En las pruebas, un adaptador a 20 cm de la cerradura se conectó en unos 7 s de media; a 50 cm con señal débil tardó unos 17 s. Acerque lo máximo posible el adaptador Bluetooth o el proxy Bluetooth de ESPHome a la cerradura (y aléjelo del metal y de los puertos USB 3); véase el sensor *Calidad de conexión*. `tools/welock_bench.py` mide esto desde un PC. |
| *La dirección de correo o la contraseña no son correctas* | Compruebe las credenciales de la aplicación WeLock. Contraste con las [herramientas](#-herramientas-de-diagnóstico-tools): `tools/run_cloud_login.*`. |
| *No se encontró ninguna cerradura con módulo Bluetooth en esta cuenta* | La cerradura no está configurada en la aplicación o no tiene módulo BLE. |
| *La cerradura descubierta no pertenece a esta cuenta de WeLock* | El descubrimiento encontró un módulo ajeno o asignado de otra forma. Inicie sesión con la cuenta correcta o empiece la configuración manualmente. |
| *Ningún adaptador o proxy Bluetooth llega a la cerradura* | Acerque el proxy a la puerta, ponga `active: true` en el proxy de ESPHome y cierre la aplicación (solo una conexión BLE a la vez). |
| *La cerradura no respondió a la solicitud de estado* | Despierte la cerradura (toque el pomo), revise las pilas y vuelva a intentarlo. |
| Cerradura *no disponible* de forma permanente | Compruebe el sensor binario «Bluetooth accesible». HA no ve la cerradura; las causas son las de arriba. |
| *Espere … s, por favor* | El bloqueo de 12 segundos entre dos desbloqueos sigue activo. |

**Registros de depuración** (`configuration.yaml`):
```yaml
logger:
  logs:
    custom_components.welock_ble: debug
```
Los **diagnósticos** (Dispositivo → Descargar diagnósticos) no contienen ni la cuenta ni la contraseña.

---

## 🔌 Dispositivos compatibles y funciones

| Dispositivo | Compatible |
| :--- | :--- |
| Cerradura inteligente WeLock con módulo Bluetooth (nombre BLE `WeLock*`) | sí, una entrada por cerradura |
| Cerraduras WeLock sin módulo Bluetooth | no |
| Cerraduras de otros fabricantes | no |

**Funciones:** desbloqueo (BLE, con el comando de la nube de WeLock o, opcionalmente, de la tabla local), visualización del estado «desbloqueada» durante el retardo de rebloqueo, nivel de batería, accesibilidad y calidad de conexión, intensidad de señal, estadísticas e historial de desbloqueos, registro de accesos y permisos de la nube de solo lectura (servicios). **No compatible:** bloquear desde Home Assistant (la cerradura se bloquea sola), cambiar ajustes de la cerradura, gestionar usuarios o llaves, cerraduras de otros fabricantes.

## 🔄 Actualización de datos

Home Assistant no mantiene una conexión Bluetooth permanente (agotaría la batería). La cerradura se lee bajo demanda y según un calendario: batería cada 24 horas por defecto y comprobación de accesibilidad cada 60 segundos (esta última usa solo la caché Bluetooth y no genera tráfico de radio; véase [Opciones](#-opciones)). Un desbloqueo se conecta, lee el challenge de la cerradura, pide a la nube el comando (o usa el guardado), lo envía y se desconecta. La nube de WeLock se consulta para el desbloqueo, la configuración, la nueva autenticación y los servicios opcionales del registro de accesos y de permisos bajo demanda.

## ⚠️ Limitaciones conocidas

- El estado de la cerradura es *supuesto*: la cerradura no informa de si está abierta, así que la entidad muestra *desbloqueada* durante el tiempo configurado (10 s por defecto, el tiempo que el pomo permanece acoplado) tras un desbloqueo, y *bloqueada* en los demás casos.
- Desbloquear necesita un adaptador Bluetooth o un proxy Bluetooth de ESPHome a pocos metros; una señal débil es el motivo habitual de los desbloqueos lentos (véase [Solución de problemas](#-solución-de-problemas)).
- Cada inicio de sesión en la nube cierra las demás sesiones de la cuenta (por ejemplo, la aplicación WeLock).
- El desbloqueo offline se ha verificado en una sola cerradura (un firmware) y solo funciona para los valores de challenge que la integración ha aprendido.
- TOUCAEBL51 mantiene bloqueado el desbloqueo para el marco de estado de 19 bytes `55 30`. No usa caché local y solo puede enviar el marco completo como `randomFactorData` para pruebas de captura y correlación. No se ha confirmado ningún desbloqueo físico de TOUCAEBL51.

## 🗑️ Eliminación

**Ajustes → Dispositivos y servicios → WeLock Smart Lock BLE → ⋮ → Eliminar.** La cerradura, sus entidades y la tabla de comandos guardada de esta entrada se eliminan de Home Assistant. No se cambia nada en la cerradura. Después, si lo desea, elimine la integración en HACS y cambie su contraseña de WeLock si la compartió durante la depuración.

---

## 🛡 Privacidad y seguridad

* El correo electrónico y la contraseña solo se guardan en la entrada de configuración de Home Assistant. El token de la nube se mantiene solo en memoria y se descarta tras cada petición.
* Los registros y los mensajes de error no contienen ni la contraseña ni el token. Los diagnósticos ocultan la cuenta y la contraseña.
* La comunicación con la nube se realiza exclusivamente por HTTPS a `clientapi.welock.com.cn`, sin redirecciones.
* Los comandos de desbloqueo aprendidos (hasta 256) se guardan en `.storage` y, por tanto, en cada copia de seguridad de Home Assistant. Quien los tenga y esté al alcance Bluetooth de la cerradura puede abrirla: cifre sus copias de seguridad y borre el archivo de importación `welock-oracle-table.json` tras importarlo. Detalles en el [modelo de amenazas](SECURITY.md#threat-model) (en inglés).
* Comunique las vulnerabilidades de seguridad de forma confidencial, véase [SECURITY.md](SECURITY.md).

---

## 🛠 Herramientas de diagnóstico (`tools/`)

Para análisis y solución de problemas fuera de Home Assistant:

```bash
pip install -r tools/requirements-ble.txt

./tools/welock_tools.sh                    # Menú interactivo (Windows: .\tools\welock_tools.ps1)
./tools/run_ble_scan.sh                    # Buscar dispositivos BLE y cerraduras
./tools/run_ble_battery.sh "AA:BB:CC:..."  # Leer batería y challenge
./tools/run_ble_probe.sh --address "AA:BB:..." --connect
./tools/run_cloud_login.sh                 # Comprobar cuenta de la nube y dispositivos
./tools/run_command_probe.sh               # Challenge + comando de la nube, sin desbloquear
./tools/run_unlock.sh                      # Prueba de desbloqueo autorizada
```

Cada `.sh` tiene un `.ps1` con el mismo nombre para Windows. Todos los parámetros, los detalles del protocolo y los flujos de trabajo están en [**tools/README.md**](tools/README.md).

**Análisis para propietarios de nuevos modelos:** [`tools/welock_owner_analysis.py`](tools/welock_owner_analysis.py) lee tu cerradura y escribe un único archivo JSON, que puedes enviar con el formulario de issue. Empieza con `--explain` para ver todos los pasos. Guía (en inglés): [docs/OWNER_ANALYSIS.md](docs/OWNER_ANALYSIS.md).

---

## 🧪 Desarrollo y pruebas

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .\.venv\Scripts\Activate.ps1
pip install pytest aiohttp ruff black
pytest                       # Tests unitarios; el test en directo se omite
ruff check custom_components/ tools/ tests/
black --check custom_components/ tools/ tests/
```

### Prueba de humo opcional en directo contra la nube real
`tests/test_live_smoke.py` (marcador `live`) comprueba **solo en lectura** el inicio de sesión en la nube y la lista de cerraduras, y opcionalmente la caché Bluetooth de HA. Las rutas de escritura BLE y de desbloqueo están bloqueadas activamente en el test. **Nunca** se ejecuta en CI y solo con una activación explícita:

```powershell
# Defina las variables solo en el shell actual; ¡no cree un archivo .env!
$env:WELOCK_LIVE_TEST = "1"
$env:WELOCK_USER      = "<account>"
$env:WELOCK_PASSWORD  = Read-Host -MaskAsPlainText "WELOCK password"
# opcional: $env:WELOCK_LOCK_ID, $env:WELOCK_HA_BT_CACHE = "<config>\.storage\bluetooth.remote_scanners"
pytest -m live -s
Remove-Item Env:WELOCK_PASSWORD
```

⚠️ El inicio de sesión cierra la sesión de la aplicación WeLock. No use la aplicación durante la prueba. La salida no contiene ni la contraseña ni el token.

Encontrará más notas en [CONTRIBUTING.md](CONTRIBUTING.md).

---

## 💡 Ejemplos de Lovelace y automatizaciones

### Tarjeta de tipo tile
```yaml
type: tile
entity: lock.welock_front_door
name: Puerta principal
features:
  - type: lock-commands
```

### Aviso de batería baja (< 20 %)
```yaml
alias: "WeLock: batería baja"
triggers:
  - trigger: numeric_state
    entity_id: sensor.welock_front_door_battery
    below: 20
actions:
  - action: notify.notify
    data:
      title: "⚠️ Batería de WeLock casi agotada"
      message: "Nivel de batería: {{ states('sensor.welock_front_door_battery') }} %. Cambie las pilas AAA."
mode: single
```

### Abrir la puerta principal con una etiqueta NFC
```yaml
alias: "WeLock: desbloquear la puerta principal por NFC"
triggers:
  - trigger: tag
    tag_id: front-door-nfc
actions:
  - action: lock.unlock
    target:
      entity_id: lock.welock_front_door
mode: single
```

> Cada desbloqueo cierra la sesión de la aplicación WeLock, y entre dos desbloqueos debe haber al menos 12 s.

---

## 🌍 Idiomas / Languages

La configuración, las opciones y las entidades están localizadas: 🇩🇪 Deutsch · 🇬🇧 English · 🇪🇸 Español · 🇫🇷 Français.

La documentación del proyecto está disponible en **[English](README.md)**, **[Deutsch](README.de.md)**, **[Français](README.fr.md)** y **[Español](README.es.md)**.

Notas técnicas: [architecture (EN)](docs/ARCHITECTURE.md) · [API (EN)](docs/API.md) · [operations (EN)](docs/OPERATIONS.md) ·
[protocol (EN)](docs/PROTOCOL.md) · [engineering (EN)](docs/ENGINEERING.md) ·
[changelog (EN)](CHANGELOG.md) · [Deutsch](README.de.md).

---

## 🏗 Arquitectura del repositorio

```text
welock-bluetooth/
├── custom_components/welock_ble/      # Integración HACS para Home Assistant
│   ├── __init__.py                # Configuración y descarga
│   ├── manifest.json              # Manifiesto con el detector Bluetooth "WeLock*"
│   ├── config_flow.py             # Configuración: descubrimiento → inicio de sesión → selección → comprobación BLE; nueva autenticación; opciones
│   ├── api.py                     # Cliente de la nube de WeLock (inicio de sesión, lista de dispositivos, comando de desbloqueo)
│   ├── ble.py                     # Transporte BLE mediante el Bluetooth de HA (challenge, escritura del comando)
│   ├── protocol.py                # UUID de Nordic UART, formatos de estado y de comando (sin E/S)
│   ├── coordinator.py             # Accesibilidad, RSSI, batería; serializa los accesos BLE
│   ├── entity.py                  # Información común del dispositivo
│   ├── lock.py                    # Entidad de cerradura (estado supuesto, indicación de rebloqueo automático)
│   ├── sensor.py                  # Batería, intensidad de señal
│   ├── binary_sensor.py           # Bluetooth accesible
│   ├── diagnostics.py             # Diagnósticos (ocultos)
│   ├── strings.json               # Textos base (EN)
│   └── translations/              # de, en, es, fr
├── docs/                          # Notas de protocolo e ingeniería (EN/DE)
├── tools/                         # Herramientas de diagnóstico BLE y de nube (véase tools/README.md)
├── tests/                         # Tests unitarios + prueba de humo opcional en directo (marcador "live")
├── src/, index.html, package.json # Aplicación web complementaria (AI Studio)
├── hacs.json · info.md            # Metadatos de HACS y descripción de la tienda
├── CHANGELOG.md · CHANGELOG.de.md · CONTRIBUTING.md · SECURITY.md
└── LICENSE                        # MIT
```

---

## 🗺️ Hoja de ruta e ideas

Planeado y en estudio — **dé un 👍 a lo que le importe**, y aporte sus propias ideas:

- 🔜 Actualización automática opcional del registro de accesos tras cada desbloqueo
- 💡 Conexión anticipada al llegar (espera más corta para un desbloqueo)
- 💡 Guía para un proxy Bluetooth junto a la puerta
- ✅ Desbloqueo offline verificado en una cerradura real (2.3.0)

➡️ Todas las ideas y votaciones: **[Discussions → Ideas](https://github.com/Ebenhoeh80/welock-bluetooth/discussions/categories/ideas)**

---

## 📄 Licencia

MIT © 2026 Daniel Ebenhöh — véase [LICENSE](LICENSE).

---

## ❤️ Apoya este proyecto

<div align="center">

**Desarrollo y mantengo esta integración en mi tiempo libre y pago de mi bolsillo los costes corrientes: mi tiempo, la electricidad y las herramientas y el equipo informático que utilizo.**

Si le ahorra tiempo o problemas, una pequeña propina voluntaria ayuda a mantener el proyecto en marcha. Cualquier aportación, por pequeña que sea, se agradece muchísimo. ¡Gracias! 🙏

El patrocinio es voluntario y no da derecho a soporte, funciones ni tiempos de respuesta.

  <img src="https://img.shields.io/badge/%E2%9D%A4%20Patrocinar%20en%20GitHub-EA4AAA?style=for-the-badge&logo=githubsponsors&logoColor=white" alt="Patrocinar en GitHub" height="42">
</a>
  <img src="https://img.shields.io/badge/%E2%9D%A4%20Donar-PayPal-00457C?style=for-the-badge&logo=paypal&logoColor=white" alt="Donar por PayPal" height="42">
</a>
  <img src="https://img.shields.io/badge/%E2%98%95%20Buy%20me%20a%20coffee-FFDD00?style=for-the-badge&logo=buymeacoffee&logoColor=black" alt="Buy Me a Coffee" height="42">
</a>

</div>
