# Recorrido de la demostración (parte B)

Guion de 10 a 15 minutos para el coloquio. Cubre mi parte: **presupuesto**, **cobertura por obra social**, **pago con Mercado Pago en cuotas**, **cupón de descuento**, **turno de extracción**, **notificación de la muestra de sangre** y **remuestreo**. Usa los datos que carga `make seed` en Supabase, con el vocabulario del LEL.

## Cómo correr la demo

La demostración se corre con la versión de producción del frontend (`npm run demo`), no con `make up`: el servidor de desarrollo de `make up` muestra bajo cada título la referencia interna del escenario («Escenario 11 · M4-RF1») y una página de componentes que no deben verse. La versión de producción no tiene ninguna de las dos.

Comandos en PowerShell, desde la raíz del repositorio. Usar tres terminales.

**1. `.env` de la demostración** (el `.env` propio, nunca el de `.env.example`). Definir al menos:

```
INTEGRACION_MERCADOPAGO=simulador
INTEGRACION_CUPONES=simulador
INTEGRACION_OBRAS_SOCIALES=simulador
MERCADOPAGO_USD_RATE=1000
DEV_AUTH=false
```

Con `MERCADOPAGO_USD_RATE=1` (el valor por defecto) los pesos se ven igual que los dólares. Con 1000, USD 472 se muestra como ARS 472.000,00.

**2. Datos de ejemplo** (una sola vez, o con `--reset` para repetir):

```powershell
cd backend
$env:SEED_JOEL_EMAIL = "<mail de la cuenta de Joel>"
$env:SEED_ADMIN_EMAIL = "<mail de un administrativo real>"
python -m scripts.seed
```

**3. Backend:**

```powershell
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

**4. Frontend** (otra terminal). `VITE_API_URL` se fija al **compilar**: si cambia, hay que volver a correr el comando.

```powershell
cd frontend
$env:VITE_API_URL = "http://localhost:8000"
npm run demo
```

`npm run demo` compila y sirve la versión de producción en <http://localhost:5173> con `--strictPort`: si el puerto 5173 está ocupado, falla en vez de cambiar de puerto (el backend solo acepta ese origen por defecto, `CORS_ORIGINS`).

**5. Antes de empezar**, 10 minutos antes:

- Calentar el CDSS (módulo externo del alta del paciente, de A): si se usa en modo `real`, el primer pedido puede tardar. Hacer una consulta de prueba antes de empezar, para que la primera de la demostración no sea la lenta.
- Ingresar una vez como Joel y como administrativo desde el navegador de la demostración (código por mail), para que el dispositivo quede de confianza.
- Revisar que no se vean las referencias de escenario bajo los títulos.

## 1. Antes de empezar (preparación, fuera de los 15 minutos)

1. En Supabase (SQL Editor) tiene que estar ejecutado el bloque «MIGRACIÓN N2» de `supabase/schema.sql`. Carga los 100 laboratorios de extracción. Sin eso, el seed se detiene y lo avisa.
2. Cargar los datos de ejemplo, desde la raíz del repositorio:

   ```
   make seed
   ```

   Para borrar lo cargado por el seed y volver a cargarlo (no vacía ninguna tabla, solo toca las filas del seed):

   ```
   make seed ARGS=--reset
   ```

   **Datos para el tablero de gerencia.** El seed también carga 30 estudios de relleno (cuentas `seed.relleno.*`, con su propio médico y sus propios pacientes). No terminan en ningún estado que muestre una bandeja de los usuarios de la demostración y no tienen turno, así que no ocupan ninguna franja del recorrido. Con `--retime` se les da fechas repartidas en unos siete meses, y lo mismo a los estudios de Paula, Diego, Carla y Hernán; los de Joel, Lucía, Sofía y Martín, y todos los turnos, no se tocan. El paso se puede repetir: el mismo día deja las mismas fechas.

   ```
   make seed ARGS="--reset --retime"
   ```

   **Una copia de datos por integrante (`--owner`).** Los datos de la demostración son comunes a todo el equipo. Para que cada integrante cargue y borre los suyos sin tocar los de los demás, el seed acepta `--owner <nombre>` (por defecto `shared`, que es el comportamiento de siempre):

   ```
   make seed ARGS="--owner santi"                 # carga la copia de santi
   make seed ARGS="--owner santi --reset"         # borra solo lo de santi y lo vuelve a cargar
   make seed ARGS="--owner santi --reset --retime"
   make seed ARGS="--owner santi --reset --dry-run"   # muestra qué borraría y qué crearía, sin escribir nada
   ```

   Con `--owner santi`:

   | Qué | Cómo queda |
   |---|---|
   | Cuentas | `seed.santi.<nombre>@example.com`; el médico es `seed.santi.medico@example.com` y el administrativo `seed.santi.administrativo@example.com` (o el de `SEED_ADMIN_EMAIL`). |
   | Estudios y pacientes | Todos los estudios los pide ese médico y todos los pacientes los registra ese médico, también los de relleno. Los pacientes tienen DNI propios (`10 000 000 + 1000 × n.º de integrante + orden`), para no chocar con los del resto. Joel es el paciente real que todos reutilizan: cada integrante le agrega sus estudios, pedidos por su médico. |
   | Cupones | Códigos propios, `CUP-S<n.º de integrante><1 o 2>` (por ejemplo `CUP-S9281`), en lugar de `CUP-0901` y `CUP-0902`. El segundo es el que usa el pago con Mercado Pago. |
   | Contraseña | La misma `SEED_PASSWORD` para todas las cuentas del integrante. |

   El nombre del integrante son entre 2 y 20 letras minúsculas o números. No valen `relleno`, `medico`, `administrativo` ni el nombre de pila de ningún paciente del seed (chocarían con las cuentas de `shared`). El n.º de integrante sale del nombre, siempre el mismo; si dos nombres dieran el mismo número, el seed se detiene antes de escribir nada y pide otro nombre.

   **Joel y su médico con cuentas reales.** Para grabar la demostración hace falta que Joel y el médico puedan ingresar, y las cuentas `seed.*@example.com` no tienen casilla. Con `SEED_JOEL_EMAIL` y `SEED_DOCTOR_EMAIL` (tabla de variables) los estudios de Joel quedan en la cuenta del paciente real y pedidos por el médico real. Como esos estudios no cuelgan del médico del owner, el seed deja en cada uno una **marca** en `audit_log` (entidad `estudio`, acción `seed`, escrita por el médico del owner). Con esa marca el seed no vuelve a crearlos y `--reset --owner santi` los borra sin tocar los demás estudios de ese médico ni sus pacientes ni su cuenta. La marca se ve en el historial de auditoría del estudio.

   **Reanálisis (4.º estudio de Joel).** Es el único estudio del seed que pasa por el módulo de bioinformática: el seed adjunta los datos crudos, toma el análisis y lo completa sin variantes (resultado Negativo) con los **servicios reales** (`attach_raw_data`, `assign_analysis`, `complete_analysis`). El servicio genera el PDF del informe y lo guarda en el storage (`study-results`), y el estado pasa a Resultado disponible por `change_study_state`. Los genes del estudio son GBA, GAA, IDUA, IDS y NPC1: **no incluyen GLA**. Al completar el análisis la base marca como analizados los genes del estudio, y el reanálisis ofrece los genes de **otra** patología que todavía no se analizaron. Con el simulador de APIGen cualquier patología distinta de Fabry (por ejemplo Gaucher) trae el gen GLA, que queda **pendiente**: el médico puede pedir el reanálisis. Con `INTEGRACION_APIGEN=real` los genes pendientes dependen de la patología que se elija; la pantalla de reanálisis muestra cuáles son antes de pedirlo. El seed no avisa a los bioinformáticos (anula los dos avisos del módulo mientras trabaja) y usa un bioinformático propio, `seed.<owner>.bioinformatico@example.com`.

   **Qué borra `--reset`.** Solo las filas de ese integrante: los estudios que pidió su médico, lo que cuelga de ellos (historial, presupuestos, cobertura, pagos, **facturas**, turnos, muestras, remuestreos, datos crudos, análisis, **avisos**), las entradas de **auditoría** de esos estudios y de sus pacientes (y las que escribieron sus cuentas, que impedirían borrarlas), sus pacientes, sus cupones, los **archivos del storage** (datos crudos y PDF de resultado), las solicitudes de reanálisis, los estudios marcados de Joel y la lista exacta de sus cuentas (incluido el bioinformático). Nunca borra por el prefijo genérico `seed.`: `--reset` (sin `--owner`) tampoco toca la copia de ningún integrante, ni `--owner santi` toca la de `shared`.

   **`--dry-run`.** Imprime qué cuentas, cupones y estudios crearía y, junto con `--reset`, cuántas filas de cada tabla borraría. Solo lee: no escribe ninguna fila, no crea ni borra cuentas y no llama a ningún servicio.

   **`--retime`** ya existía y con `--owner` solo mueve las fechas de los estudios de ese integrante (los de relleno y los de Paula, Diego, Carla y Hernán de su copia); nunca los de `shared` ni los de otro integrante.

   **Lotes.** Los lotes son compartidos por todo el proyecto (hay un solo lote abierto a la vez) y el seed no los toca, con cualquier owner: lleva los estudios a los estados de logística con `change_study_state`, que no lee ni escribe `studies.batch_id`, y nunca llama a la entrega del laboratorio central, que es lo único que asigna un estudio al lote abierto y lo cierra al llegar a diez. Por eso un estudio del seed no se suma a un lote ni cierra el de otro. Una advertencia de uso, no del seed: si en la demostración se hace la entrega al laboratorio central desde la pantalla sobre un estudio «En camino al laboratorio central» de cualquier copia, ese estudio entra en el lote abierto del proyecto, como cualquier otro; hay que hacerlo con ese conocimiento si otro integrante está mirando los lotes.

   **Turnos.** Los turnos libres también son comunes: el seed reserva el primer horario libre desde mañana en el laboratorio 1, así que cada copia ocupa horarios distintos y no se pisan.

   Con `--without-filler` no se cargan los estudios de relleno. Lo único del relleno que se ve fuera del tablero es el registro financiero del administrativo, que lista todos los pagos.

   Variables opcionales (en el `.env` del backend, o delante del comando):

   | Variable | Para qué |
   |---|---|
   | `SEED_PASSWORD` | Contraseña de las cuentas nuevas del seed. Si no se define, se genera una y se muestra una sola vez al terminar. |
   | `SEED_JOEL_EMAIL` | Mail de la cuenta de **Joel Martínez**. Si está definido, el seed busca al paciente **a través de esa cuenta** (`patients.account_user_id`) y usa **ese** paciente para sus estudios y su cupón. La cuenta y su paciente tienen que existir: si no, el seed se detiene con un mensaje y no escribe nada. Nunca crea, revincula ni modifica una cuenta o un paciente que ya existen. Sin definir, busca al paciente por DNI (40123456) y, si no está, por `joel.martinez@example.com`, y lo crea si hace falta. |
   | `SEED_DOCTOR_EMAIL` | Mail de un **médico tratante** que ya existe (rol `medico_tratante`). Si está definido, figura como solicitante de los estudios de Joel, así los ve en su lista (un médico ve los estudios que él pidió). Los estudios de los demás pacientes los sigue pidiendo el médico del owner. Si la cuenta no existe o no es médico, el seed se detiene sin escribir nada. Sin definir, los pide el médico del owner. |
   | `SEED_ADMIN_EMAIL` | Mail de un **administrativo del laboratorio** real. Ver la nota de abajo. |

3. **Para ingresar a la demostración se necesitan dos cuentas con las que se pueda entrar**: la de Joel (paciente) y la de un administrativo del laboratorio. El ingreso desde un dispositivo nuevo envía un código por mail, y las cuentas `seed.*@example.com` no tienen casilla. Por eso: definir `SEED_ADMIN_EMAIL` con el mail de un administrativo real (el seed lo reutiliza y le atribuye lo que carga) y entrar como Joel con la cuenta que ya tiene. Ingresar antes una vez desde el navegador de la demostración, para que el dispositivo quede como de confianza.
4. Módulos externos: la demostración corre con los **simuladores** (cupones, obras sociales y Mercado Pago). Para ensayar, dejar `INTEGRACION_CUPONES`, `INTEGRACION_OBRAS_SOCIALES` e `INTEGRACION_MERCADOPAGO` sin definir o en `simulador` (secciones 4 y 5).
   `make seed` **se niega a correr** si `INTEGRACION_CUPONES` está en `real`, y lo dice: el módulo real de cupones da un cupón por paciente y por grupo en total, así que el seed gastaría cupones reales. Con `INTEGRACION_OBRAS_SOCIALES=real` **sí corre**: busca OSDE por su código RNOS (4-0080-0) con una sola lectura del listado real y guarda las coberturas directamente, sin crear ninguna solicitud en el módulo real (ver la sección 5).
5. Levantar el backend y el frontend como dice «Cómo correr la demo» (arriba) y abrir <http://localhost:5173>. `make up` sirve para ensayar, pero muestra las referencias de escenario. **No** usar `DEV_AUTH=true`: con ese modo las pantallas leen datos en memoria y no los del seed.
   No hay selector de rol: para cambiar de rol hay que cerrar la sesión («Cerrar sesión») e ingresar con la cuenta de ese rol (Joel como paciente, el administrativo, el médico, etc.).

Al terminar, el seed imprime una tabla (estudio, paciente, estado). Los números de estudio los asigna la base: **buscar cada estudio por paciente y estado**, como en la tabla de abajo.

## 2. Datos del seed usados en el recorrido

El seed deja al menos un estudio en cada uno de los 12 estados del ciclo de vida. Todos los cambios de estado pasan por `change_study_state` (quedan en el historial del estudio). Los estudios de Joel son los de la demostración en vivo; los demás muestran que el ciclo completo ya está cargado.

| Paciente | Estudio (por orden) | Estado al cargar el seed | Para qué se usa |
|---|---|---|---|
| **Joel Martínez** | 1.º | Creado, **sin presupuesto** (8 genes) | Paso 1: el administrativo emite el presupuesto (USD 590). |
| | 2.º | Creado, con presupuesto de USD 590 | Pasos 3 y 4: cupón y pago con Mercado Pago en cuotas. |
| | 3.º | En viaje a Corea | Pasos 7 y 8: remuestreo pedido por el administrativo. |
| | 4.º | **Resultado disponible**, con el PDF del informe (5 genes, sin GLA) | Demostrar el **reanálisis** (ver «Reanálisis» más abajo). |
| Lucía Fernández | 1.º | Creado, con la cobertura de OSDE (85 % en el módulo real, 80 % en el simulador) esperando la respuesta | Paso 2: el administrativo registra la autorización. |
| | 2.º | Rechazado (motivo cargado) | Muestra el rechazo y la demanda. |
| Sofía Ramírez | 1.º | Autorizado | Un estudio Autorizado se considera autorizado y pagado. |
| | 2.º | Pagado (pago particular) | Registro financiero. |
| Martín Gómez | 1.º | **Pagado con Mercado Pago, 3 cuotas** | Ya pagado: 3 cuotas, cupón del 10 % usado, id de pago `SEED-MP-…`. |
| | 2.º | Turno sacado (turno programado) | Orden de extracción y turno vigente. |
| Paula Ramos | 1.º | Turno sacado, con un **remuestreo pendiente** pedido por el administrativo | El paciente ve la nueva reserva habilitada. |
| | 2.º | Listo para retirar | |
| Diego Torres | 1.º y 2.º | En camino al laboratorio central, En laboratorio central | Estados de la logística. |
| Carla Núñez | 1.º y 2.º | En viaje a Corea, En el área de bioinformática | Estados de la logística. |
| Hernán Silva | 1.º y 2.º | En análisis por un bioinformático, Resultado disponible | Extremo final del ciclo. |

Cupones del seed: **CUP-0901** (20 %, Vigente) ya está asignado a Joel; **CUP-0902** (10 %) fue usado por el pago de Martín Gómez.

Cuentas del seed: `seed.medico@example.com` (médico tratante dueño de los estudios), `seed.administrativo@example.com` (o el de `SEED_ADMIN_EMAIL`) y una cuenta de paciente por cada paciente nuevo.

## 3. Recorrido paso a paso

Total estimado: 13 minutos. Los pasos 1 a 4 son la columna vertebral (presupuesto, cupón y pago); si falta tiempo, cortar el 2 y el 6.

### Paso 1 · Administrativo del laboratorio emite el presupuesto (1 min)

Ingresar como administrativo → **Emitir el presupuesto**.

1. En «Estudios sin presupuesto» aparece el 1.º estudio de Joel Martínez.
2. Abrir el detalle: 8 genes y el importe calculado con la tarifa fija: USD 500 hasta 5 genes y USD 30 por cada gen adicional, **USD 590**. El importe no se puede editar.
3. Emitir. El paciente recibe un aviso y el estudio sale de la bandeja.

*Se muestra:* M4-RF1 y RF2, escenario 11.

### Paso 2 · Administrativo registra la autorización de la obra social (1 min, opcional)

→ **Registrar la autorización de la obra social**.

1. Aparece el 1.º estudio de Lucía Fernández con OSDE al 85 % (80 % si el módulo es el simulador).
2. Elegir la respuesta (no viene ninguna preseleccionada; hasta entonces el botón explica por qué está deshabilitado) y **Registrar la respuesta**: se abre una confirmación que dice qué pasa. Confirmar con **Registrar la autorización**: el estudio pasa a **Autorizado**, que se considera autorizado y pagado, y se asienta en el registro financiero. La plataforma avisa primero al módulo de obras sociales y guarda el porcentaje que este responde. (Rechazar exige el motivo, de 3 caracteres como mínimo.)

*Se muestra:* M4-RF3, RF7 y RF9, escenarios 12 y 18. Consume ese estudio: para repetirlo, `make seed ARGS=--reset`.

### Paso 3 · Paciente aplica un cupón de descuento (2 min)

Ingresar como Joel → **Mis estudios** → 2.º estudio (presupuesto de USD 590) → **Pagar el estudio**.

1. En «Mis cupones de descuento» está **CUP-0901** (20 %).
2. Aplicar el cupón. El sistema consulta el módulo de cupones, confirma que está Vigente y muestra el nuevo importe: **USD 472** (590 con 20 % de descuento, redondeado a dólares enteros) y su equivalente en pesos (USD × `MERCADOPAGO_USD_RATE`), con el importe original tachado y el descuento. La pantalla avisa que, si se paga en cuotas, Mercado Pago puede sumar un costo de financiación.
3. *Variante:* adjuntar el PDF del cupón en lugar del código; o ingresar un código inexistente para ver que se mantiene el importe original.

*Se muestra:* M4-RF6, escenario 14. **El descuento se aplica sobre el total, antes de dividir en cuotas.**

### Paso 4 · Paciente paga con Mercado Pago en cuotas (3 min)

En la misma pantalla → **Pagar con Mercado Pago** (`/paciente/pagar-con-mercadopago`).

1. La pantalla muestra el importe con el cupón (USD 472), lo que Mercado Pago cobra en pesos, la nota de que **las cuotas pueden tener un costo de financiación** y que se puede pagar en hasta 6 cuotas con tarjeta. **Las cuotas las elige y las maneja Mercado Pago**.
2. Clic en **Pagar con Mercado Pago**.
   - **Simulador:** el pago se aprueba en el acto y se vuelve a la plataforma.
   - **Mercado Pago de prueba:** se abre el checkout; pagar con una tarjeta de prueba y 3 cuotas. Si Mercado Pago no devuelve al paciente (en desarrollo local las direcciones de retorno no son públicas), usar **Ya pagué, consultar mi pago**.
3. Resultado: el estudio pasa a **Pagado**, el cupón queda como usado y el paciente recibe un aviso. «Tu plan de pago» muestra el importe abonado en pesos, la cantidad de cuotas y el valor de cada una, y el **total pagado** (cuotas × valor de la cuota, que incluye la financiación). El mismo detalle queda en «Estudios pagados», al pie de **Pagar el estudio**. La acción principal es el botón **Sacar turno de extracción**. Si el pago se rechaza, **Reintentar el pago** crea el cobro y abre el checkout directamente (es la única acción principal). Si Mercado Pago vuelve sin identificador de pago, la pantalla dice «No recibimos el pago. Si pagaste, consultá tu pago» y ofrece **Ya pagué, consultar mi pago**.
4. El asiento del registro financiero guarda **las cuotas elegidas, el valor de cada cuota y el id del pago en Mercado Pago**. No hay un estado por cuota: es un solo pago aprobado (decisión del grupo, issue #88). Se ve en `GET /presupuesto_pago/registro-financiero` (Swagger en <http://localhost:8000/docs>, como administrativo); hoy no tiene pantalla propia.
5. *Variante, 30 s:* volver a abrir el resultado o usar «Ya pagué» otra vez: no se repite el pago (es idempotente).

*Se muestra:* M4-RF5 con Mercado Pago, escenario 13. El plan de cuotas con estado por cuota (M4-RF10 a RF12) no está implementado: ver la sección 6.

### Paso 5 · Paciente saca el turno de extracción (2 min)

→ **Sacar turno de extracción** (el estudio de Joel ahora está Pagado).

1. El mapa muestra los **100 laboratorios de extracción** con su próximo turno libre; filtrar por provincia.
2. Elegir un laboratorio y un día: los turnos son de 15 minutos, de lunes a viernes de 9 a 18, sin feriados.
3. Reservar. El estudio pasa a **Turno sacado**, se programa el recordatorio por mail y se publican la **orden de extracción** y el **consentimiento informado** (**Orden de extracción y consentimiento informado**: se descargan en PDF; el consentimiento firmado se entrega en papel).
4. *Variante, 30 s:* un turno es para una sola persona. Los primeros turnos del laboratorio 1 desde mañana ya los tomaron los estudios del seed, y no aparecen entre los libres. Si el turno se ocupa mientras el paciente lo elige, el sistema lo informa y muestra los turnos libres actualizados.
5. *Variante:* **Mis turnos** → cancelar el turno: se libera sin costo y el estudio vuelve a Pagado. Volver a reservar.

*Se muestra:* M6-RF1 a RF7, escenarios 20 a 22.

### Paso 6 · El laboratorio de extracción notifica la muestra de sangre (1 min)

Como administrativo → **Simuladores de actores externos** → notificación de la muestra.

1. Informar el estudio de Joel y un volumen **menor a 2 ml** (por ejemplo 1,5 ml).
2. El estudio pasa a **Listo para retirar** igual: el volumen solo se registra, **no hay umbral de 2 ml**. El turno queda Realizado.

*Se muestra:* M6-RF9, escenario 24.

### Paso 7 · Administrativo pide el remuestreo (2 min)

Como administrativo → **Pedir el remuestreo de un estudio**.

1. La lista muestra solo los estudios **En viaje a Corea** o **En el área de bioinformática**, con paciente y DNI. Elegir el 3.º estudio de Joel.
2. Motivo: «Mala calidad de la muestra» y un detalle (por ejemplo «Llegó hemolizada a Corea»). Pedir remuestreo y confirmar en el diálogo («Pedir el remuestreo»), que avisa que se notifica al médico y al paciente y que no se puede deshacer.
3. El estudio vuelve a **Turno sacado**, **sin costo y sin crear un estudio nuevo**; se avisa al médico y al paciente. El estudio sale de la lista y, mientras esté pendiente, no se puede pedir otro remuestreo.
4. Mostrar que el 1.º estudio de Paula Ramos ya tiene el remuestreo pendiente cargado por el seed.

*Se muestra:* M6-RF10, escenario 25.

### Paso 8 · Paciente vuelve a sacar turno, sin costo (1 min)

Como Joel → **Sacar turno de extracción**: el 3.º estudio figura con la **nueva reserva habilitada** por remuestreo. Reservar. El remuestreo queda resuelto y la muestra de sangre anterior se conserva.

*Se muestra:* M6-RF3 y RF10, escenarios 20 y 25.

## 4. Simulador o Mercado Pago de prueba

El modo se elige con una variable del `.env` del backend (reiniciar el backend después de cambiarla):

```
INTEGRACION_MERCADOPAGO=simulador   # o: real
```

| | `simulador` (por defecto) | `real` (ambiente de prueba) |
|---|---|---|
| Credenciales | Ninguna | `MERCADOPAGO_ACCESS_TOKEN` con el token de prueba de una cuenta vendedora de prueba |
| Pago | Se aprueba en el acto, en 3 cuotas | Se paga en el checkout de Mercado Pago, con tarjeta de prueba (con el titular `APRO` aprueba, con `OTHE` se rechaza) y las cuotas que elija el paciente |
| Pago simulado de «Pagar el estudio» | Disponible (lo decide el backend) | **No se ofrece** y `POST /presupuesto_pago/mis-estudios/{id}/pago` responde 409 `pago_simulado_no_disponible`; solo cierra el estudio que un cupón del 100 % deja en cero |
| Vuelta a la plataforma | Automática | Si la dirección de retorno no es https pública (desarrollo local), usar «Ya pagué, consultar mi pago» |
| Otras variables | | `MERCADOPAGO_CURRENCY_ID` (moneda del cobro, por defecto `ARS`), `MERCADOPAGO_USD_RATE` (cuánto vale 1 USD en esa moneda; el presupuesto está en USD), `MERCADOPAGO_MAX_INSTALLMENTS` (máximo de cuotas, 6), `FRONTEND_URL` |

- El token es un secreto del servidor: va solo en el `.env` propio, nunca se sube al repositorio ni se muestra en pantalla o logs.
- Con `real` y sin token, el pago responde un error de integración y no cambia nada.
- Para la demostración, **ensayar siempre con el simulador y dejar el modo real como plan B** (depende de la red y de la cuenta de prueba).
- Avisos queda siempre en `simulador`: no tiene cliente real. Cupones y obras sociales sí lo tienen, y se activan aparte (sección 5).

## 5. Cupones y obras sociales: simulador o módulo real

Los dos tienen cliente real, pero **la demostración usa los simuladores**. Cada uno se activa con una variable del `.env` del backend (después hay que reiniciar el backend). Las claves son secretos del servidor: van solo en el `.env` propio, no se suben al repositorio y no aparecen en pantalla ni en los logs.

| | Cupones (Exoma Care API v2) | Obras sociales (Grupo 9) |
|---|---|---|
| Modo | `INTEGRACION_CUPONES=simulador` (por defecto) o `real` | `INTEGRACION_OBRAS_SOCIALES=simulador` (por defecto) o `real` |
| Con `real` hace falta | `CUPONES_URL` (la base de la función, hasta `/functions/v1/cupones-api`) y `CUPONES_APIKEY` | `OBRAS_SOCIALES_URL` (hasta `/functions/v1/api`), `OBRAS_SOCIALES_APIKEY` y ejecutar en Supabase el bloque «MIGRACIÓN obras sociales (cliente real)» de `supabase/schema.sql` |
| Simulador | Códigos `CUP-0001`…, los emite en memoria | Obra social de ejemplo (70 %), OSDE (80 % en el simulador; 85 % en el módulo real), Swiss Medical (60 %) y Galeno (50 %); recuerda cada solicitud mientras el backend esté levantado |
| Módulo real | Códigos de 8 caracteres hexadecimales; **un cupón por paciente y por grupo en total, aunque ya lo haya usado**; un solo gerente médico por grupo; el cupón vence a los 30 días | Obras sociales con su id y su porcentaje; las respuestas se simulan llamando a las direcciones de la solicitud; la demanda es un PDF de hasta 5 MB |
| Si el módulo falla | Error 503 y no se registra nada | Error 503 y no se registra nada |

- **Con cupones reales, usar un paciente nuevo en cada prueba**: el paciente que ya recibió un cupón no puede recibir otro. Por eso `make seed` no corre con ese módulo en modo real, y los casos `CR-xx` de `Casos_de_prueba_B.md` indican cómo probarlo.
- **`make seed` con obras sociales reales:** las coberturas del seed quedan guardadas sin solicitud en el módulo (sin id externo ni direcciones). El administrativo registra la autorización o el rechazo y se resuelve solo en la plataforma; «actualizar estado» responde que el estudio no tiene una solicitud en el módulo, y la demanda de Lucía (2.º estudio) se adjunta y se responde sin llamar al módulo. No hay nada para borrar en el módulo real.
- Para pasar a real: definir las variables, reiniciar el backend y repetir el paso correspondiente (pasos 2 y 3 para cupones y obras sociales). Para volver, poner `simulador` o borrar la variable.
- Las direcciones con las que el módulo de obras sociales resuelve cada solicitud son credenciales: la plataforma las guarda y nunca las muestra.
- En real, el administrativo tiene además la acción de actualizar el estado de una solicitud (`POST /presupuesto_pago/estudios/{id}/autorizacion/actualizar-estado`) por si la obra social respondió afuera de la plataforma. La pantalla «Registrar la autorización de la obra social» tiene el botón para hacerlo.

## 6. Si algo falla durante la demostración

| Síntoma | Qué hacer |
|---|---|
| El mapa de laboratorios está vacío o el seed dice «there are no extraction labs» | Ejecutar el bloque «MIGRACIÓN N2» de `supabase/schema.sql`. |
| Se agotó un estudio de la demostración (ya pagado, ya reservado) | `make seed ARGS=--reset` y recargar. Es seguro: solo toca las filas del seed. |
| Mercado Pago no devuelve al paciente | **Ya pagué, consultar mi pago**; o pasar a `simulador`. |
| «El cupón no se puede aplicar» | El cupón ya se usó: tras `--reset`, CUP-0901 vuelve a estar Vigente. |
| `make seed` dice que `INTEGRACION_CUPONES` es real | Poner `INTEGRACION_CUPONES` en `simulador` (o borrarla) y volver a correrlo. |
| No llega el código por mail al ingresar | Usar una cuenta con casilla real (ver 1.3). |

## 7. Qué no se muestra, porque no está implementado

- **Historia clínica con médicos autorizados** y su **auditoría**: no existen en el sistema, así que el seed no carga nada de eso.
- **Plan de cuotas con estado por cuota (pagada, vencida, pendiente)**: se decidió con el grupo (issue #88) que las cuotas las maneja Mercado Pago; la plataforma guarda un único pago con la cantidad de cuotas.
- **Mercado Pago real para cobros que no sean con tarjeta de prueba**, **factura con ARCA** y **el cliente real de Avisos** (hoy simulador).
