# Minerva

Minerva es una asistente de inteligencia artificial integrada directamente en `minerva_shell_v2` con [Quickshell](https://github.com/quickshell-mirror/quickshell). Combina un frontend QML nativo de Wayland con un backend Python basado en Gemini y herramientas del sistema operativo: ejecución de comandos asíncronos, sistema de archivos, búsqueda web, generación de imágenes, control de Hyprland, control de Spotify, captura de pantalla, gestión proactiva de tareas y memoria persistente a largo plazo.

El nombre viene de la diosa romana de la sabiduría.

---

## Uso en minerva_shell_v2

- El orbe de Minerva vive en la isla. Al pulsarlo abre el chat de `600 × 560`.
- El panel también se alterna con `qs ipc call shell toggleMinerva` (añade `-p /ruta/al/shell` si la configuración no es la predeterminada).
- `Esc` o el botón de cerrar devuelven la isla al estado compacto.
- El engranaje del encabezado —o `Ctrl+,`— abre los selectores de personalidad, modelo y voz.
- El backend es único para todas las pantallas y conserva conversación, tareas y estado de voz al cambiar de monitor.
- Todos los comandos de shell abren automáticamente el chat para pedir confirmación; los privilegiados se autentican mediante `pkexec`.

Los ajustes privados se leen de `~/.config/minerva/settings.json`. Si todavía no existe, durante la migración se importan en memoria desde `~/.config/minerva_shell/plugin_settings.json`; ninguna clave se copia al repositorio. Usa `settings.example.json` como plantilla.

La primera ejecución reutiliza el entorno virtual y los modelos de voz del shell anterior, si existen. Para hacer el módulo completamente independiente:

```bash
./Minerva/install.sh
```

Después reinicia Quickshell. El instalador conserva un entorno local existente y descarga los modelos sólo si faltan.

---

## Características principales

- **Gemini con streaming:** Motor de texto en la nube con streaming de tokens, visión y tool calls.
- **Agentic loop:** La IA puede invocar herramientas de forma iterativa (hasta 12 turnos) para completar tareas complejas.
- **Ejecución de comandos asíncrona:** Coordinada vía `JobManager` thread-safe con rastreo por `job_id`, turnos multi-comando, streaming de salida en tiempo real e inspección de estado con `check_job_status` — no se congela mientras espera.
- **Personalidades intercambiables:** Perfiles Minerva y JARVIS con identidad, trato, system prompt, voz y wake word propios, seleccionables y persistentes desde la UI.
- **Sistema de voz completo:** Wake word dependiente del perfil ("Minerva" o "Jarvis"), STT (Whisper), TTS triple (**Piper** local, **Fish Audio** en la nube con **Emotion Tags** y **Google Gemini TTS** con ~30 voces) y detección de silencio.
- **Generación de imágenes:** Integración nativa con Gemini (`gemini-3.1-flash-image`) para generar imágenes a partir de descripciones de texto en resoluciones 1K (previsualizable en el chat) y 2K (guardado directo en disco en `~/Pictures/minerva`).
- **Control de entorno de escritorio (Hyprland):** Navegación entre workspaces (1-10), reubicación de ventanas entre workspaces por clase o título y listado de ventanas activas vía `hyprctl`.
- **Herramientas de documentos y RAG Efímero:** Creación de documentos Word (`.docx`) en hoja tamaño Carta desde Markdown con `pandoc` y una plantilla editorial propia (tipografía, texto justificado, espaciado, tablas y paginación), ampliación de Word conservando el estilo del original y consulta semántica puntual (`query_document`) en PDF, DOCX y PPTX con `MarkItDown` + `ChromaDB` sin necesidad de leer todo el archivo.
- **Minerva_waveform:** Visualización animada por GPU (fragment shader) que reacciona al audio en tiempo real con RMS y 4 bandas FFT.
- **Memoria a largo plazo:** Archivos Markdown (`user_profile.md` y `preferences.md`) para almacenar el perfil del usuario y sus preferencias entre sesiones, actualizables proactivamente con `update_memory`.
- **Proactividad (Tareas):** Conexión a PostgreSQL para gestionar tareas con alertas visuales sutiles en el Minerva_waveform. Soporta **tareas recurrentes** (diaria, semanal, mensual, anual con `recurrence_month`) con auto-renovación en segundo plano.
- **Soporte de servidores MCP (Model Context Protocol):** Conexión a servidores MCP remotos o locales mediante transporte HTTP / Server-Sent Events (SSE) y JSON-RPC con soporte para **OAuth 2.1 Auto-Discovery (RFC 8414 / RFC 9728)**, **Dynamic Client Registration (RFC 7591)** con PKCE para autenticación en 1 solo clic en el navegador (ej. LucidChart, Linear, etc.), tokens Bearer y servidores públicos. Permite usar herramientas expuestas por servicios externos directamente en el loop agentic. Gestionable desde la pestaña dedicada en `SettingsPanel.qml` con switches individuales para activar/desactivar servidores en caliente.
- **Tool Search & Carga Diferida (search_tools):** En lugar de forzar búsquedas semánticas sobre el mensaje crudo del usuario, Minerva cuenta con herramientas Core seguras y la meta-herramienta `search_tools`. La IA busca y activa al vuelo capacidades especializadas (comandos bash con `run_command`, Spotify, Hyprland, Word, imágenes) y servidores MCP enteros bajo demanda, ahorrando tokens de entrada y evitando ejecuciones no deseadas.
- **Seguridad:** Todos los comandos requieren confirmación; la clasificación `safe / destructive / sudo` solo ajusta la advertencia y el canal de privilegios.
- **Captura de pantalla:** Visión multimodal — Minerva puede ver tu pantalla y analizarla.
- **Spotify:** Control completo vía OAuth2 PKCE; solo abre un callback loopback temporal durante la autenticación.
- **Directorio de configuración unificado:** Centralización de variables de entorno (`.env`), credenciales, servidores MCP (`mcp_servers.json`) y tokens de caché en `~/.config/minerva/`.

---

## Estructura del proyecto

```text
Minerva/
│
│  ── Frontend (QML) ──────────────────────────────────────────────────
│
├── qmldir                       # Registro de los componentes QML del módulo
├── Theme.qml                    # Paleta local desacoplada del estilo del shell anterior
├── Main.qml                     # Servicio compartido:
│                                #   - Inicia el proceso Python como subproceso
│                                #   - IPC bidireccional JSON Lines por stdin/stdout
│                                #   - Estado global: configuración IA, grabación, transcripción
├── ChatWidget.qml               # Interfaz de chat completa:
│                                #   - Burbujas de usuario e IA con streaming de tokens
│                                #   - Tarjetas de comando (pending / running / success / error)
│                                #   - Streaming de salida de comandos en tiempo real
│                                #   - Previsualización de imágenes generadas por IA
│                                #   - Input con micrófono, adjuntar imagen, placeholder dinámico
├── CommandApprovalDialog.qml    # Cola y diálogo de aprobación para todo comando shell
├── SettingsPanel.qml            # Selector persistente de personalidad, modelo y TTS
├── Minerva_waveform.qml             # Visualizador waveform animado (GPU ShaderEffect):
│                                #   - Estados: idle, recording, transcribing, thinking, speaking
│                                #   - Recibe audioRms + 4 bandas FFT como uniforms
│                                #   - Acumulador de fase continuo (~60fps) para evitar saltos
│
├── shaders/
│   ├── waveform.frag            # Fragment shader GLSL: Simplex Noise + 4 ondas de color
│   └── waveform.frag.qsb       # Shader precompilado (Qt Shader Baker)
│
├── voice/                       # Modelos locales de voz (creados por install.sh)
│   ├── es_MX-claude-high.onnx   # Modelo Piper TTS (español México, calidad alta)
│   ├── es_MX-claude-high.onnx.json
│   └── vosk-model-es/           # Modelo Vosk STT para wake word
│
│  ── Backend (Python) ────────────────────────────────────────────────
│
├── main.py                      # Punto de entrada del backend:
│                                #   - Coordinador JSONL sin servidor ni puerto local
│                                #   - Bucle principal: despacha mensajes (chat, run_confirmed,
│                                #     run_sudo, toggle_voice, cancel, ping, stop_tts)
│                                #   - Pools y colas acotados para chat, comandos, voz y transcripción
│                                #   - Transcripción de voz (Whisper)
├── requirements.txt             # Dependencias pip del entorno virtual
├── settings.example.json        # Plantilla sin secretos para ~/.config/minerva
├── run-backend.sh               # Selección segura del entorno Python y assets
├── install.sh                   # Instalación autocontenida, idempotente
├── .venv/                       # Entorno virtual local opcional (generado)
│
└── backend/
    ├── __init__.py
    ├── core/                    # Lógica central y motores de IA
    │   ├── config.py            # Constantes globales y directorio ~/.config/minerva/:
    │   │                        #   - MODEL, HOME, MAX_FILE, MAX_DIR
    │   │                        #   - Paths de Spotify, voz y .env unificado
    │   │                        #   - Flags de disponibilidad (VOICE_AVAILABLE, FISH_AUDIO_AVAILABLE, GEMINI_TTS_AVAILABLE, etc.)
    │   ├── io.py                # Comunicación con QML:
    │   │                        #   - emit() / emit_error() → JSON Lines a stdout
    │   │                        #   - is_safe_path() → verificación $HOME
    │   │                        #   - classify_cmd() → safe / destructive / sudo
    │   ├── job_manager.py       # JobManager (singleton job_mgr):
    │   │                        #   - CommandJob con UUID, salida acotada y cancelación real
    │   │                        #   - Turnos multi-comando aislados por request_id
    │   ├── gemini_engine.py     # Engine de chat con Gemini (API OpenAI-compatible / GenAI):
    │   │                        #   - SSE streaming, tool calls incrementales (delta chunks)
    │   │                        #   - Soporte multimodal (imágenes en base64) y desconcatenación de calls
    │   ├── voice.py             # VoiceManager (singleton voice_mgr):
    │   │                        #   - TTS triple: Piper (local ONNX), Fish Audio (nube con Emotion Tags)
    │   │                        #     o Google Gemini TTS (~30 voces neurales)
    │   │                        #   - STT: Whisper (faster-whisper)
    │   │                        #   - Wake word: Vosk con stream de audio continuo
    │   │                        #   - StreamEmotionStripper para limpiar tags en tiempo real
    │   ├── audio_analyzer.py    # AudioAnalyzer: RMS + FFT de 4 bandas
    │   │                        #   - Suavizado exponencial
    │   │                        #   - Ventana Hann para reducir spectral leakage
    │   │                        #   - Alimenta los uniforms del shader Minerva_waveform
    │   ├── memory.py            # Lectura y actualización de archivos Markdown (user_profile.md / preferences.md)
    │   │                        #   - get_memory_context() para inyección en el system prompt
    │   │                        #   - update_memory_section() para guardado quirúrgico de secciones
    │   ├── mcp_manager.py       # MCPManager (singleton mcp_mgr):
    │   │                        #   - Protocolo MCP HTTP/SSE y JSON-RPC con loopback para OAuth 2.0 PKCE
    │   │                        #   - Descubrimiento ('tools/list'), ejecución ('tools/call') y persistencia en mcp_servers.json
    │   └── tasks_db.py          # Conexión a PostgreSQL (CRUD de tareas + recurrencia):
    │                            #   - init_db(): crea tabla y columnas de recurrencia
    │                            #   - renew_recurring_tasks(): renueva tareas vencidas en segundo plano
    │
    └── tools/                   # Herramientas que la IA puede invocar
        ├── __init__.py          # Exporta dispatch_tool() (despachador centralizado),
        │                        # TOOL_DEFINITIONS, SYSTEM_PROMPT, get_initial_tools()
        ├── tool_search.py       # search_tools: Búsqueda y activación semántica y por palabras clave
        │                        # de herramientas diferidas y servidores MCP bajo demanda
        ├── definitions.py       # Prompts Minerva/JARVIS, reglas comunes, contexto y Emotion Tags
        │                        # TOOL_DEFINITIONS (esquemas JSON de todas las herramientas)
        ├── registry.py          # Registro de handlers y validación de JSON Schema
        ├── filesystem.py        # list_dir, file_info, read_file, write_file, replace_lines,
        │                        # read_pdf, read_docx, read_pptx, read_excel (vía MarkItDown),
        │                        # create_docx, modify_docx, query_document (RAG efímero)
        ├── system.py            # web_search (DuckDuckGo), launch_app (busca .desktop),
        │                        # hyprland_control (workspaces/ventanas), check_job_status
        ├── imagen.py            # tool_generate_image: Gemini 3.1 Flash Image (1K/2K) en ~/Pictures/minerva
        ├── spotify.py           # spotify_music: OAuth2 completo, control de reproducción
        ├── screen.py            # capture_screen: grim → base64 → visión multimodal
        ├── memory_tool.py       # update_memory: modifica secciones en user_profile.md y preferences.md
        └── tasks.py             # manage_tasks: Gestiona tareas en PostgreSQL (add, complete, list, edit, delete, clear_completed)
                                 #   - Soporte de recurrence ('daily','weekly','monthly','yearly'),
                                 #     recurrence_day, recurrence_month, confirmación previa de borrado
                                 #     y protección contra borrado accidental de tareas recurrentes
```

---

## Flujo de comunicación

El frontend y el backend se comunican por el mismo subproceso, sin abrir un puerto:

```
┌──────────────────────┐       stdin (JSON Lines)      ┌──────────────────────┐
│      QML (Main.qml)  │  ──────────────────────────▶  │   Python (main.py)   │
│                      │  ◀──────────────────────────  │                      │
└──────────────────────┘       stdout (JSON Lines)     └──────────────────────┘
```

**QML → Python (peticiones):** La interfaz escribe un objeto JSON por línea en stdin. Los tipos de mensaje incluyen:

| Tipo              | Descripción                                          |
|-------------------|------------------------------------------------------|
| `chat`            | Mensaje del usuario con historial, imagen y settings |
| `run_confirmed`   | Confirmación para ejecutar un comando normal (pasa `job_id`) |
| `run_sudo`        | Confirmación para ejecutar un comando con pkexec (pasa `job_id`) |
| `job_cancelled`   | Notifica que un comando fue cancelado por el usuario (pasa `job_id`) |
| `toggle_voice`    | Iniciar/detener grabación de voz                     |
| `cancel`          | Cancelar operación en curso                          |
| `stop_tts`        | Detener la síntesis de voz                           |
| `ping`            | Health check (retorna `ready`)                       |
| `save_settings`   | Guardado atómico de ajustes privados                 |
| `set_personality` | Aplica en caliente el wake word del perfil activo       |
| `mcp_get_servers` | Solicita la lista de servidores MCP configurados     |
| `mcp_save_server` | Guarda o actualiza un servidor MCP (`server`)         |
| `mcp_delete_server` | Elimina un servidor MCP (`server_id`)               |
| `mcp_toggle_server` | Activa o desactiva un servidor MCP (`server_id`, `enabled`) |
| `mcp_test_server` | Prueba conexión y sincroniza herramientas (`server_id`) |
| `mcp_oauth_start` | Inicia flujo de autenticación OAuth 2.0 PKCE en navegador (`server_id`) |

**Python → QML (eventos):** El backend escribe una línea JSON por evento a stdout, que QML lee vía `SplitParser`. Los tipos de evento incluyen:

| Tipo                     | Descripción                                            |
|--------------------------|--------------------------------------------------------|
| `tasks_pending`          | Señal silenciosa: hay tareas pendientes (incluye `urgent: bool`, `urgency: string`) |
| `tasks_cleared`          | Señal silenciosa: no hay tareas pendientes             |
| `ready`                  | Backend inicializado, modelo y home disponibles        |
| `mcp_servers_updated`    | Lista actualizada de servidores MCP y sus herramientas descubiertas |
| `mcp_oauth_started`      | Flujo OAuth 2.0 iniciado en navegador con URL de autorización |
| `mcp_oauth_success`      | Flujo OAuth 2.0 completado y tokens almacenados con éxito |
| `mcp_oauth_error`        | Error durante el flujo de autorización OAuth 2.0       |
| `token`                  | Token de texto generado por la IA (streaming)          |
| `done`                   | Respuesta completa de la IA                            |
| `tool_start`             | La IA comienza a usar una herramienta                  |
| `tool_result`            | Resultado de la herramienta (interno)                  |
| `command_start`          | Inicio de ejecución asíncrona de un comando (`job_id`) |
| `command_output`         | Línea de salida parcial del comando en ejecución (`job_id`) |
| `command_result`         | Resultado final del comando (`job_id`, output, returncode) |
| `confirm_required`       | Comando normal que necesita confirmación (`job_id`)    |
| `sudo_required`          | Comando que necesita privilegios elevados (`job_id`)   |
| `voice_recording_started`| Grabación de micrófono iniciada                        |
| `voice_recording_stopped`| Grabación detenida                                     |
| `voice_transcribing`     | Transcribiendo audio con Whisper                       |
| `voice_recognized`       | Texto transcrito listo                                 |
| `wake_word_detected`     | Se detectó el wake word activo mediante Vosk           |
| `personality_changed`    | Confirma el cambio en caliente de personalidad            |
| `silence_detected`       | Silencio detectado, fin de dictado                     |
| `voice_speaking_started` | TTS comienza a hablar                                  |
| `voice_speaking_stopped` | TTS terminó de hablar                                  |
| `audio_data`             | Métricas de audio en tiempo real (rms + 4 bandas FFT)  |
| `error`                  | Error genérico                                         |

---

## Flujo de un mensaje de chat

```
Usuario escribe → QML escribe JSONL {"type":"chat"} → main.py recibe
    │
    ├── Selecciona el system prompt de Minerva o JARVIS e inyecta la fecha
    ├── Inyecta memoria (user_profile.md y preferences.md) al prompt
    ├── Inyecta tareas pendientes proactivamente (si aplican)
    ├── Construye historial [system, ...history, user]
    │
    └── pool de chat → do_chat_gemini() con streaming y tool calls
            │
            ├── Emite tokens → QML los muestra en la burbuja de IA
            │
            ├── Si la IA decide usar tool_calls:
            │       ├── dispatch_tool() ejecuta la herramienta
            │       ├── Si es run_command:
            │       │       ├── Crea CommandJob y registra en JobManager
            │       │       ├── normal/destructivo → emite "confirm_required"
            │       │       ├── sudo → emite "sudo_required"
            │       │       └── Aísla el turno por request_id y retoma cuando TODOS terminan
            │       ├── Si es otra tool → ejecuta, inyecta resultado, reitera
            │       └── Máximo 12 iteraciones
            │
            └── Sin tool calls → emite "done" → fin del turno
```

---

## Sistema de voz

Minerva tiene un pipeline de voz completo con tres subsistemas independientes:

**Wake word (siempre activo):** Un hilo dedicado escucha el micrófono continuamente usando Vosk con un modelo de español. Usa "minerva" con el perfil Minerva y "jarvis" con el perfil JARVIS (también tolera la transcripción "yarvis"). El cambio se aplica en caliente y al detectar la palabra emite `wake_word_detected` para que la UI active la grabación automáticamente.

**STT (Speech-to-Text):** Al activar la grabación (botón de micrófono o wake word), el audio del micrófono se acumula en un búfer. Cuando se detiene la grabación (manual o por detección de silencio), el audio se transcribe con Whisper (faster-whisper, modelo small con int8 y VAD) y el texto resultante se envía como si el usuario lo hubiera escrito.

**TTS (Text-to-Speech):** Motor triple configurable desde la UI:
- **Piper (local ONNX):** Síntesis offline rápida con modelo ONNX en español (`es_MX-claude-high`).
- **Fish Audio (API en la nube):** Síntesis neural de alta calidad con soporte de **Emotion Tags** (`[happy]`, `[sad]`, `[excited]`, `[confident]`, `[neutral]`, etc.). Un procesador en streaming (`StreamEmotionStripper`) limpia los tags en tiempo real antes de emitir los tokens a la UI, asegurando que la voz exprese entonación sin mostrar símbolos en el chat.
- **Google Gemini TTS (API en la nube):** Síntesis neural multilingüe con la API oficial de Google (`google-genai`). Admite modelos `gemini-2.5-flash-tts` y `gemini-2.5-pro-tts` con ~30 voces preconstruidas (ej: `Kore`, `Aoede`, `Puck`, `Charon`, `Zephyr`, etc.) convertidas directamente a audio PCM 24kHz.

Durante la reproducción de cualquier motor, un `AudioAnalyzer` calcula métricas (RMS + FFT) que se envían al frontend para animar el Minerva_waveform en sincronía con la voz.

### Perfiles de personalidad

- **Minerva:** conserva el comportamiento original y el proveedor/voz TTS configurado por el usuario.
- **JARVIS:** usa un system prompt propio de tono sereno, formal, preciso y con humor británico sutil; fuerza Fish Audio y el Voice ID dedicado `ae74d1059517440aa6e5d2d50598d179`. Requiere una API key de Fish Audio válida. La configuración de voz de Minerva se conserva para restaurarla al volver a ese perfil.

El nombre visible del chat también sigue el perfil activo. La selección se guarda en `settings.json` y se sincroniza con Vosk cada vez que arranca el backend.

---

## Herramientas disponibles para la IA

| Herramienta       | Archivo                | Descripción                                                      |
|-------------------|------------------------|------------------------------------------------------------------|
| `list_dir`        | `tools/filesystem.py`  | Lista el contenido de un directorio (dentro de $HOME)            |
| `directory_tree`  | `tools/filesystem.py`  | Vista jerárquica en árbol (`tree`) de estructuras de proyectos    |
| `find_files`      | `tools/filesystem.py`  | Búsqueda ultrarrápida de archivos/carpetas por nombre (`fd`/`find`)|
| `grep_search`     | `tools/filesystem.py`  | Búsqueda de contenido (texto/regex) en archivos con ripgrep (`rg`)|
| `file_info`       | `tools/filesystem.py`  | Devuelve metadatos del archivo (total de líneas y tamaño)        |
| `read_file`       | `tools/filesystem.py`  | Lee un archivo por rangos de líneas (`start_line`, `end_line`)   |
| `write_file`      | `tools/filesystem.py`  | Crea o sobreescribe un archivo de forma directa (`overwrite`)    |
| `replace_lines`   | `tools/filesystem.py`  | Edición quirúrgica con búsqueda difusa (fuzzy match) o por líneas |
| `read_pdf`        | `tools/filesystem.py`  | Extrae texto de un PDF a Markdown (vía MarkItDown)              |
| `read_docx`       | `tools/filesystem.py`  | Extrae contenido de un archivo Word (.docx) a Markdown           |
| `read_pptx`       | `tools/filesystem.py`  | Extrae texto de presentaciones PowerPoint (.pptx) a Markdown     |
| `read_excel`      | `tools/filesystem.py`  | Extrae contenido de hojas Excel (.xlsx) y CSV a Markdown         |
| `create_docx`     | `tools/filesystem.py`  | Crea Word desde Markdown con una plantilla editorial propia      |
| `modify_docx`     | `tools/filesystem.py`  | Añade Markdown conservando el estilo visual del Word original    |
| `query_document`  | `tools/filesystem.py`  | Búsqueda semántica (RAG efímero) en PDF, DOCX, PPTX con ChromaDB |
| `run_command`     | `tools/__init__.py`    | Ejecuta un comando bash (asíncrono, rastreado por `job_id`)      |
| `check_job_status`| `tools/system.py`      | Consulta el estado y salida de comandos en segundo plano         |
| `web_search`      | `tools/system.py`      | Busca en internet via DuckDuckGo (ddgs)                          |
| `launch_app`      | `tools/system.py`      | Busca y abre una app gráfica por nombre o sinónimo               |
| `hyprland_control`| `tools/system.py`      | Controla workspaces y mueve ventanas en Hyprland vía `hyprctl`   |
| `generate_image`  | `tools/imagen.py`      | Genera imágenes con Gemini 3.1 Flash Image (1K/2K) en ~/Pictures |
| `spotify_music`   | `tools/spotify.py`     | Control de Spotify (play, pause, search, queue, get_queue, volume, etc.)    |
| `capture_screen`  | `tools/screen.py`      | Captura la pantalla con grim → base64 → visión multimodal       |
| `update_memory`   | `tools/memory_tool.py` | Modifica quirúrgicamente `user_profile.md` o `preferences.md`    |
| `manage_tasks`    | `tools/tasks.py`       | Gestiona tareas en PostgreSQL (`add`, `complete`, `list`, `edit`, `delete`, `clear_completed`) con protección de recurrencia y confirmación de borrado |

---

## Proactividad y Tareas (PostgreSQL)

Minerva puede gestionar tus pendientes usando una base de datos PostgreSQL remota o local (configurada en `~/.config/minerva/.env`). Esto le permite funcionar como un asistente proactivo real:

1. **Inyección de Contexto**: Al chatear, Minerva lee tus tareas pendientes y las inyecta en su `SYSTEM_PROMPT` para conocerlas y recordártelas de forma natural.
2. **Worker en Segundo Plano**: Un hilo en `main.py` sondea la BD cada 10 minutos. Antes de consultar pendientes, llama a `renew_recurring_tasks()` para renovar automáticamente cualquier tarea recurrente vencida. Además, ejecuta periódicamente `clear_completed_tasks()` para depurar tareas completadas no recurrentes del historial sin riesgo.
3. **Indicador Visual Silencioso**: QML captura el evento y muestra el Minerva_waveform en el centro de tu pantalla por 20 segundos y deja un aviso en el widget. El orbe reacciona visualmente según el nivel de urgencia máximo con tinte de color en GPU y una animación de respiración/pulso: **Verde esmeralda** (baja urgencia, > 3 días), **Amarillo/Ámbar** (media urgencia, 1 a 3 días) o **Rojo vibrante parpadeante** (alta urgencia / vencida, < 24 horas).
4. **Herramienta IA**: Minerva tiene la tool `manage_tasks` para añadir nuevas tareas, ponerles fecha de vencimiento (`due_date`), marcarlas como completadas, editarlas (`edit`), eliminarlas con confirmación previa del usuario (`delete`) o purgar completadas (`clear_completed`). `manage_tasks` está **siempre disponible** en el Tool RAG para garantizar que la IA la use ante cualquier pregunta sobre fechas o cobros.

### Tareas recurrentes

Las tareas pueden repetirse automáticamente configurando campos adicionales:

| Campo            | Tipo        | Descripción                                                                                  |
|------------------|-------------|----------------------------------------------------------------------------------------------|
| `recurrence`     | `VARCHAR(10)` | Frecuencia: `'daily'`, `'weekly'`, `'monthly'`, `'yearly'`. `NULL` = tarea única.          |
| `recurrence_day` | `INTEGER`   | Día de anclaje. Para `monthly`/`yearly`: día del mes (1-31). Para `weekly`: día de semana (0=lun…6=dom). |
| `recurrence_month` | `INTEGER` | Mes de anclaje (1-12). Solo usado para recurrencia `'yearly'` (ej. cumpleaños). |

---

## Seguridad de comandos y JobManager

El módulo `io.py` clasifica cada comando para escoger la advertencia y el canal de ejecución. Esa clasificación no concede permiso para ejecutar:

- **safe**: Requiere confirmación explícita igual que cualquier otro comando libre.
- **destructive** (rm, dd, mkfs, shred, etc.): Muestra una advertencia reforzada antes de confirmar.
- **sudo** (sudo, pkexec, pacman -S, systemctl start/stop, etc.): Se ejecuta via `pkexec` (polkit) tras confirmación.

Cada comando emitido se registra en el singleton **`JobManager`** (`job_mgr`) como un **`CommandJob`** con un UUID hexadecimal completo.
- **Estados del job:** `queued` → `running` → `completed` / `failed` / `cancelled` (si el usuario cancela en la UI).
- **Gestión por turnos:** Cada conjunto se abre y sella de forma atómica bajo su `request_id`. El backend espera a que todos sus jobs alcancen un estado terminal antes de reanudar solo esa conversación.
- **Recursos acotados:** Los pools tienen límites de workers y pendientes; la salida retenida, las colas IPC/TTS y el historial también tienen topes explícitos.

---

## Memoria y RAG

Minerva usa almacenamiento estructurado y ChromaDB para dos propósitos:

1. **Memoria a largo plazo** (`user_profile.md` y `preferences.md`): Almacena hechos, datos personales y preferencias del usuario. Al inicio de cada chat, se inyectan en el system prompt. La IA usa `update_memory` para guardar o actualizar secciones proactivamente.

2. **Tool RAG** (colección efímera `minerva_tools`): Evita enviar todas las definiciones en cada request. Usa embeddings para seleccionar las herramientas relevantes; `manage_tasks`, `run_command` y `check_job_status` permanecen siempre disponibles.

3. **RAG Efímero de Documentos** (`query_document`): Permite consultar información puntual en PDF, DOCX y PPTX dividiendo el texto en chunks y creando una colección ChromaDB temporal en memoria.

Directorio de configuración e historias: `~/.config/minerva/`

---

## Servidores MCP (Model Context Protocol)

Minerva puede conectarse a cualquier servidor MCP remoto o local que utilice transporte HTTP (SSE o Streamable HTTP/JSON-RPC):

1. **Gestión en `SettingsPanel.qml`:**
   - La pestaña dedicada **"Servidores MCP"** permite ver el estado de cada conexión (🟢 Conectado, 🔴 Error, ⚪ Desactivado), la cantidad de herramientas expuestas, un switch para activar o desactivar cada servidor individualmente, y un visor desplegable para inspeccionar las funciones y esquemas que expone cada servicio.
   - Botón `+ Conectar servidor` para agregar o editar servidores con nombre descriptivo y URL del endpoint.

2. **Autenticación:**
   - **Sin autenticación:** Servidores locales o en redes privadas.
   - **Token Bearer / API Key:** Para servidores protegidos con cabecera `Authorization: Bearer <token>`.
   - **OAuth 2.0 (PKCE):** Para servicios que requieren autorización basada en usuario como Google Drive, Gmail o GitHub. Minerva incluye un servidor loopback temporal en `http://127.0.0.1:8889/callback`, abre el navegador con `xdg-open` para iniciar sesión y autorizar, recibe el código, lo canjea por `access_token` y `refresh_token`, y renueva el token automáticamente al expirar.

3. **Loop Agentic y Tool RAG:**
   - Cada herramienta de un servidor MCP activo se registra automáticamente en el espacio de nombres `mcp__{server_id}__{tool_name}`.
   - Se indexan en ChromaDB para Tool RAG y se ponen a disposición de Gemini en su bucle de hasta 12 turnos.
   - Las herramientas de servidores MCP se ejecutan directamente retornando su contenido a la IA sin interrumpir la experiencia.

4. **Almacenamiento persistente:**
   - La configuración de servidores y tokens se guarda de forma atómica con permisos seguros `0600` en `~/.config/minerva/mcp_servers.json`.

---

## Dependencias opcionales

El backend detecta automáticamente qué dependencias están instaladas y desactiva funcionalidades que no estén disponibles:

| Flag                     | Dependencias requeridas                  | Funcionalidad             |
|--------------------------|------------------------------------------|---------------------------|
| `VOICE_AVAILABLE`        | sounddevice, soundfile, faster-whisper     | Grabación y transcripción (STT) |
| `VOSK_AVAILABLE`         | vosk                                     | Wake word del perfil ("Minerva"/"Jarvis") |
| `FISH_AUDIO_AVAILABLE`   | fish_audio_sdk                           | TTS en la nube con Emotion Tags |
| `GEMINI_TTS_AVAILABLE`   | google-genai                             | TTS en la nube con Google Gemini (~30 voces) |
| `WEB_SEARCH_AVAILABLE`   | ddgs                                     | Búsqueda web              |
| `CHROMADB_AVAILABLE`     | chromadb                                 | RAG efímero y Tool RAG    |
| *(Google GenAI)*         | google-genai                             | Generación de imágenes (`generate_image`) y Gemini TTS |
| *(Documentos Word)*      | pandoc (sistema), python-docx | Conversión y plantilla editorial para `create_docx`/`modify_docx` |
| *(MarkItDown opcional)*  | markitdown                               | Extracción de texto de PDF, DOCX, PPTX y Excel/CSV |

Piper TTS se carga bajo demanda (lazy-load) al primer uso de voz local.

---

## Configuración

Los ajustes de IA, voz e imágenes se cargan desde `~/.config/minerva/settings.json` y se pasan al backend en cada petición. La base de datos y la integración de Spotify continúan usando `~/.config/minerva/.env` y los archivos de ese mismo directorio:

| Ajuste            | Propiedad QML   | Descripción                                     |
|-------------------|-----------------|--------------------------------------------------|
| API Key Gemini    | `geminiApiKey`  | Clave de API para Google Generative AI (Chat, Visión, Imágenes y TTS) |
| Modelo Gemini     | `geminiModel`   | Ej: `gemini-2.5-flash`                           |
| Temperatura       | `aiTemperature` | Creatividad del modelo (0.0 – 1.0)              |
| Personalidad      | `personality`   | `"minerva"` o `"jarvis"`; cambia prompt, trato, voz y wake word |
| Proveedor TTS     | `ttsProvider`   | `"piper"` (local), `"fish"` (Fish Audio) o `"gemini"` (Google Gemini TTS) |
| Voz Gemini TTS    | `geminiTtsVoice`| Voz preconstruida de Google (ej: `Kore`, `Aoede`, `Puck`, `Charon`) |
| Modelo Gemini TTS | `geminiTtsModel`| Modelo de TTS (ej: `gemini-2.5-flash-tts`, `gemini-2.5-pro-tts`) |
| API Key Fish      | `fishApiKey`    | API Key de Fish Audio                            |
| Voice ID Fish     | `fishVoiceId`   | ID de voz de referencia en Fish Audio            |
| Modelo Fish       | `fishModel`     | Ej: `s2-pro`, `speech-1.6`, etc.                 |
