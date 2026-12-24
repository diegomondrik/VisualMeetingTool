"""Todo lo que dice el programa, en castellano: el idioma de la aplicación si
nadie lo cambia. Ver meetingtool/texts/__init__.py: cómo un texto nombra sus
datos y qué va entre [[ ]]."""

TEXTS = {
    # ── Imágenes de la grabación (meetingtool.frames) ───────────────────────
    "frames.inside_repository": "la carpeta de salida {folder} está dentro del repositorio git {work_tree}; las "
                                "imágenes de una reunión tienen que quedar fuera de cualquier repositorio",
    "frames.budget_too_small": "el cupo de imágenes tiene que ser al menos 1",
    "frames.not_local": "la grabación {path} no es un archivo de esta máquina",
    "frames.cannot_open": "no se puede abrir la grabación {path}: fijate que sea un video completo[[: {detail}]]",
    "frames.cannot_decode": "no se puede leer la grabación {path} hasta el final: puede estar dañada o cortada"
                            "[[: {detail}]]",
    "transcript.word_unreadable": "no se puede leer la transcripción de Word {path}: fijate que sea el .docx que "
                                  "baja Teams[[: {detail}]]",
    "transcript.word_too_big": "no se puede leer la transcripción de Word {path}: {reason}",
    "transcript.unreadable": "no se puede leer la transcripción {path}: tiene que ser un texto (UTF-8, UTF-16 o el de Windows)[[: {detail}]]",
    "transcript.not_a_file": "la transcripción {path} no es un archivo",
    "transcript.no_timed_line": "la transcripción {path} no tiene ninguna línea con su minuto (la de Teams, «Nombre   "
                                "M:SS», la hora sola en su renglón, o «[HH:MM:SS]»)",

    # ── Proyectos (meetingtool.projects) ────────────────────────────────────
    "projects.inside_repository": "la carpeta de datos {folder} está dentro del repositorio git {work_tree}; los "
                                  "datos de las reuniones tienen que quedar fuera de cualquier repositorio",
    "projects.bad_identifier": "{project!r} no es el identificador de un proyecto",
    "projects.missing": "el proyecto {project} no existe en {folder}",
    "projects.needs_name": "un proyecto necesita un nombre",
    "projects.exists": "ya existe el proyecto {project} en {folder}",
    "projects.context_too_long": "el contexto tiene {length} caracteres, más que los {limit} que se guardan",
    "projects.needs_title": "una reunión necesita un título",
    "projects.unreadable": "no se puede leer el registro {file}[[: {detail}]]; no se cambió nada: arreglalo "
                           "o sacalo del proyecto",
    "projects.busy": "otro MeetingTool (la aplicación o un comando) tiene la carpeta de datos {folder} hace "
                     "más de {seconds:.0f} s; no se cambió nada: probá de nuevo cuando termine",
    "meeting.bad_date": "la fecha de la reunión {date!r} no es una fecha AAAA-MM-DD válida",

    # ── La clave de Gemini y la lectura de las imágenes (meetingtool.reading)
    "credentials.not_windows": "las claves se guardan en el Administrador de credenciales de Windows; este "
                               "sistema no es Windows",
    "credentials.unreadable": "no se pudo leer el Administrador de credenciales de Windows (error {code})",
    "credentials.empty": "la clave está vacía; no se guardó nada",
    "credentials.refused": "el Administrador de credenciales de Windows no dejó guardar la clave (error {code})",
    "credentials.cannot_delete": "el Administrador de credenciales de Windows no dejó borrar la clave (error {code})",
    "gemini.no_text": "la respuesta del servicio de IA no trae texto ({kind})",
    "gemini.unfinished": "la respuesta de la IA no terminó bien (finishReason {finish})",
    "gemini.blocks": "la respuesta de la IA no trae un bloque por imagen, de la {first} a la {last}: faltan "
                     "{missing}, repetidas {repeated}, no mandadas {extra}",
    "gemini.reason.not_json": "la respuesta no es JSON",
    "gemini.reason.no_answer": "sin respuesta ({kind})",
    "gemini.over_budget": "se frenó antes de mandar {what}: ese pedido podía costar hasta US${worst:.2f}, y con unos "
                          "US${spent:.2f} ya gastados podía pasar el tope de US${budget:.2f}; no se escribió nada"
                          "{refused}",
    "gemini.estimate_short": "se frenó{unsent}: la respuesta a {after} usó más tokens de los que se estimaba que usaría "
                             "su pedido, y costó US${cost:.4f} contra los US${estimated:.4f} estimados, así que la "
                             "estimación no es confiable y en esta corrida no se manda nada más. Lo que ya se "
                             "respondió queda guardado{refused}",
    "gemini.estimate_short.before": " antes de mandar {what}",
    "gemini.estimate_short.end": " al terminar la corrida, antes de escribir nada",
    "gemini.before.no_answer": " (el intento anterior no tuvo respuesta[[: {reason}]])",
    "gemini.before.refused": " (la respuesta anterior se rechazó: {error})",
    "gemini.refused": "el servicio de IA rechazó el pedido (HTTP {status}); si dice que la clave no sirve, guardala de nuevo en "
                      "Ajustes[[: {reason}]]",
    "gemini.no_answer": "el servicio de IA no respondió {what} después de {retries} reintentos ({label}[[: {reason}]]); no se "
                        "escribió nada: probá de nuevo en unos minutos",
    "gemini.bad_key": "la clave guardada tiene caracteres que una clave nunca tiene; guardala de nuevo",
    "gemini.inside_repository": "la carpeta {folder} está dentro del repositorio git {work_tree}; las imágenes y lo "
                                "que muestran tienen que quedar fuera de cualquier repositorio",
    "gemini.what.frames": "las imágenes {first} a {last}",
    "gemini.no_frames": "no hay ninguna frame_*.jpg en {folder}",
    "gemini.chunk_too_small": "el tamaño de cada tanda tiene que ser al menos 1",

    # ── El resumen (meetingtool.summary.writer) ─────────────────────────────
    "language.es": "castellano",
    "language.en": "inglés",
    "summary.what": "el resumen",
    "summary.subject": "el resumen",
    "summary.retired.discovery": "tanto la preventa como el relevamiento",
    "summary.wrong_language": "{subject} no está en {language} ({wanted} palabras comunes de ese idioma, {other} del "
                              "otro, sin contar citas ni código)",
    "summary.section_wrong_language": "la sección «{heading}» no está en {language} ({wanted} palabras comunes de ese "
                                      "idioma, {other} del otro, sin contar citas, código ni tablas)",
    "summary.frames_missing": "el resumen nombra imágenes que no están en la carpeta: {names}",
    "summary.frame_range": "el resumen nombra un rango de imágenes en vez de cada imagen por separado: {text}",
    "summary.frame_unbracketed": "el resumen menciona una imagen sin su nombre de archivo entre corchetes: {text}",
    "summary.unfinished": "el resumen no terminó bien (finishReason {finish})",
    "summary.section_count": "el resumen tiene la sección «{heading}» {count} veces, no una",
    "summary.order": "las secciones del resumen no están en el orden pedido",
    "summary.no_key_points": "la sección «{heading}» del resumen no tiene ningún punto",
    "summary.empty_sections": "el resumen no tiene nada bajo estas secciones: {headings}",
    "summary.not_read": "las imágenes de {folder} todavía no se leyeron: corré python -m meetingtool.reading read "
                        "--frames <carpeta> antes",
    "summary.retired_type": "el tipo de reunión {meeting_type!r} ya no se usa: cubría {covered}; usá {use}",
    "summary.unknown_type": "no hay un tipo de reunión {meeting_type!r}; puede ser {options}",
    "summary.unknown_language": "no hay un idioma {language!r}; puede ser {options}",
    "summary.needs_title_and_date": "una reunión que se agrega a un proyecto necesita --title y --date",
    "summary.project": "no se pudo leer lo que sabe el proyecto {project}[[: {error}]]",
    "summary.not_added": "se escribió {output}, pero la reunión no se pudo agregar al proyecto {project}[[: {error}]]",
    "summary.recording_line": "el resumen no empezó con una línea RECORDING antes del primer título (empezó: {found})",
    "summary.unknown_model": "no hay un modelo {model!r} para el resumen; los que hay: {options}",
    "summary.selling": "el resumen elogia nuestro producto con palabras propias, fuera de una cita: {text}",
    "summary.demo_listed": "el resumen enumera lo que mostraron pantallas de la demo que nadie comentó: {text}",
    "summary.notes.someone": "un participante",
    "summary.notes_unreadable": "las notas no se pudieron leer[[: {detail}]]",
    "summary.notes_empty": "las notas no tienen texto",
    "summary.notes_too_long": "las notas tienen {length} caracteres, más que los {limit} que se pueden mandar",
    "summary.notice.starts": "La grabación empieza con la reunión ya empezada: lo que se dijo antes no está en este "
                             "resumen.",
    "summary.notice.ends": "La grabación termina antes que la reunión: lo que se dijo después no está en este resumen.",
    "summary.notice.both": "La grabación empieza con la reunión ya empezada y termina antes que ella: lo que se dijo "
                           "antes y después no está en este resumen.",
    "summary.notice.notes": "Salvo lo que traen las notas.",

    # ── Preguntas y respuestas (meetingtool.summary.qa) ─────────────────────
    "qa.what.register": "registro",
    "qa.what.screen_reading": "lectura de la pantalla",
    "qa.what.register_part": "el registro (parte {part} de {parts})",
    "qa.subject.register": "el registro",
    "qa.where.question": "la pregunta {number}",
    "qa.where.knowledge": "el conocimiento «{group}»",
    "qa.where.seen": "lo que se vio en pantalla",
    "qa.unfinished": "{what}: la respuesta de la IA no terminó bien (finishReason {finish})",
    "qa.not_json": "{what}: la respuesta de la IA no es JSON",
    "qa.not_object": "{what}: la respuesta de la IA no es un objeto JSON",
    "qa.not_text": "{where}: «{key}» no es texto",
    "qa.mentions_frame": "{where} menciona una imagen",
    "qa.invented_date": "{where} escribe una fecha que la transcripción no dice ({dates})",
    "qa.invented_year": "{where} escribe un año que la transcripción no dice ({years})",
    "qa.question_not_object": "{where} no es un objeto JSON",
    "qa.no_question": "{where} no tiene la pregunta",
    "qa.bad_status": "{where}: el estado {status!r} no es uno de {options}",
    "qa.bad_minutes": "{where}: sus minutos no son H:MM:SS",
    "qa.ends_before": "{where}: su respuesta termina ({end}) antes de empezar ({start})",
    "qa.after_end": "{where}: el minuto {end} es posterior al último turno de la reunión ({last})",
    "qa.answers_not_list": "{where}: «answers» no es una lista",
    "qa.answer_not_object": "{where}: una respuesta no es un objeto JSON",
    "qa.answer_no_text": "{where}: una respuesta no tiene texto",
    "qa.answer_stranger": "{where}: la respuesta se le da a {speaker!r}, que no habló en la reunión",
    "qa.no_answer_status": "{where}: no tiene respuesta, y sin embargo su estado es {status}",
    "qa.asker_stranger": "{where}: la plantea {speaker!r}, que no habló en la reunión",
    "qa.quote_missing": "{where}: su fragmento textual no está en la transcripción entre {start} y {end} (o tiene "
                        "menos de {words} palabras)",
    "qa.screen_not_bool": "{where}: «screen» no es verdadero ni falso",
    "qa.screen_quote_missing": "{where} está marcada en pantalla, pero las palabras que lo muestran no están en la "
                               "transcripción entre {start} y {end}",
    "qa.no_questions_list": "el registro no trae la lista de preguntas",
    "qa.refused": "{count} pregunta(s) rechazada(s): {refusals}{more}",
    "qa.no_knowledge": "el registro no trae «knowledge»",
    "qa.knowledge_not_list": "el conocimiento «{group}» del registro no es una lista de textos",
    "qa.seen_no_list": "lo que se vio en pantalla no trae la lista de respuestas",
    "qa.seen_not_object": "lo que se vio en pantalla: una respuesta no es un objeto JSON",
    "qa.seen_stranger": "lo que se vio en pantalla se le da a {identifier!r}, que no es una respuesta en pantalla con "
                        "imágenes",
    "qa.seen_twice": "lo que se vio en pantalla se le da dos veces a {identifier}",
    "qa.seen_empty": "{identifier}: no se dice nada de lo que se vio",
    "qa.seen_names_frame": "{identifier}: lo que se vio nombra una imagen en su texto",
    "qa.seen_frames_not_list": "{identifier}: «frames» no es una lista de nombres de archivo",
    "qa.seen_frames_outside": "{identifier}: imágenes fuera de su tramo o no leídas: {names}",
    "qa.seen_missing": "falta lo que se vio en pantalla para {identifiers}",
    "qa.stage.register": "registro {part}/{parts}",
    "qa.stage.kept": "{stage} (guardado de una corrida anterior)",
    "qa.stage.frames": "imágenes",
    "qa.stage.seen": "lo visto en pantalla",
    "qa.stage_cost": "{stage} US${cost:.3f}",
    "qa.stopped": "{error}{before} [se frenó en {stage} después de {attempts} intento(s); unos US${spent:.3f} "
                  "gastados en total{done}; el registro no se escribió]",
    "qa.stopped.before": "; la respuesta anterior también se rechazó: {refusal:.300}",
    "qa.stopped.done": ", de los cuales {stages}",
    "qa.no_folder": "la carpeta {folder} no existe",
    "qa.needs_speakers": "la transcripción {path} no dice quién habla, y el registro de preguntas y respuestas "
                         "necesita saber quién preguntó y quién respondió: escribí el resumen en su lugar (formato "
                         "resumen)",

    # ── Paquetes de Word (meetingtool.word_package) ─────────────────────────
    "package.too_many_entries": "el archivo trae {count} partes, y uno de Word puede traer {limit} como máximo",
    "package.part_too_big": "la parte {part} ocupa más de {limit} MB una vez expandida, el máximo para una parte",
    "package.total_too_big": "las partes juntas ocupan más de {limit} MB una vez expandidas, el máximo para un "
                             "archivo de Word (se pasó en {part})",
    "package.unreadable_part": "la parte {part} está comprimida de una manera que los archivos de Word no usan, o "
                               "está cifrada, y el programa no la lee",

    # ── El informe en Word (meetingtool.report) ─────────────────────────────
    "layout.marker_not_alone": "{{informe}} tiene que estar solo en su línea, sin nada más",
    "layout.toc_unreadable": "el índice no se puede leer: insertalo de nuevo en Word (Referencias, Tabla de "
                             "contenido) y guardá la plantilla",
    "layout.marker_misplaced": "{{informe}} tiene que estar solo en su línea en el cuerpo, no en una tabla, un "
                               "encabezado o un pie",
    "layout.unknown_fields": "la plantilla tiene {unknown}, que no es un dato que conozca; los datos son {{cliente}} "
                             "{{proyecto}} {{reunion}} {{fecha}} {{tipo}} (o {{client}} {{project}} {{meeting}} "
                             "{{date}} {{type}})",
    "layout.toc_no_result": "el índice no se puede leer: su campo no tiene resultado",
    "report.active.unreadable": "{part}: no es XML legible, así que no se sabe qué contiene[[ ({detail})]]",
    "report.active.external": "{part}: un {kind} externo ({target})",
    "report.active.embedded": "{part}: un {kind} ({target})",
    "report.active.field": "{part}: un campo {field}",
    "report.active.unnamed_field": "{part}: un campo cuyo nombre no está escrito completo en el archivo (lo arma otro campo), así que no se sabe qué es",
    "report.active.compat_unknown": "{part}: {name}, que no es una parte conocida de Markup Compatibility, así que no se sabe qué leería Word",
    "report.active.compat_structure": "{part}: {name} no está armado como Markup Compatibility lo define (una lista de alternativas, cada una con los espacios de nombres que requiere, y un solo respaldo al final), así que no se sabe qué leería Word",
    "report.active.compat_prefix": "{part}: Markup Compatibility nombra {name}, que no es un prefijo declarado en el archivo o es uno que Word entiende, así que no se sabe qué leería Word",
    "report.active.hyperlink": "{part}: un hipervínculo a {target}, que no es una página web (http, https), una dirección de correo ni un lugar del documento",
    "report.active.macros": "un tipo de contenido con macros, o un proyecto de macros",
    "report.macro_extension": "la plantilla {name} puede llevar macros ({suffix}); guardala en Word como .docx o .dotx",
    "report.not_word": "la plantilla {name} no es un documento ni una plantilla de Word (.docx o .dotx)",
    "report.cannot_open": "la plantilla {name} no se puede abrir: fijate que sea un archivo de Word[[: {detail}]]",
    "report.macros": "la plantilla {name} lleva macros; guardala en Word como .docx o .dotx",
    "report.active": "la plantilla {name} tiene contenido que Word cargaría o ejecutaría desde afuera al abrir un "
                     "informe, o un campo que una plantilla no puede tener, y cada informe se lo llevaría al "
                     "cliente:\n  {items}\nSacalo en Word y guardá la plantilla de nuevo (adjuntá la plantilla "
                     "Normal, insertá las imágenes en vez de vincularlas, borrá los campos vinculados y los objetos "
                     "incrustados). Los únicos campos que una plantilla puede tener son {allowed}.",
    "report.active_in_report": "no se escribió el informe: llevaría contenido que Word cargaría o ejecutaría desde "
                               "afuera cuando el cliente lo abra, o un campo que una plantilla no puede tener:\n"
                               "  {items}\nHay que corregir la plantilla que lo dio. Los únicos campos que una "
                               "plantilla puede tener son {allowed}.",
    "report.not_a_document": "la plantilla {name} no se puede abrir como documento de Word[[: {detail}]]",
    "report.template_too_big": "la plantilla {name} no se puede usar: {reason}",
    "report.too_big": "no se escribió el informe: {reason}",
    "report.template_unusable": "la plantilla {name} no se puede usar: {error}",
    "report.problem.range": "línea {line}: un rango de imágenes; nombrá cada imagen por separado: {text}",
    "report.problem.missing": "línea {line}: {name} no está en {folder}",
    "report.problem.unnamed": "línea {line}: una mención de imagen que no nombra ningún archivo (se espera "
                              "[frame_NNN_tHH-MM-SS.jpg]): {text}",
    "report.not_built": "el informe no se armó:\n  {problems}",
    "report.missing_sections": "al documento de Word le faltan las secciones {missing}; no se entregó",
    "report.toc_mismatch": "el índice del documento de Word no lista exactamente sus secciones; no se entregó",
    "report.fields_left": "el documento de Word todavía tiene {fields} sin llenar; no se entregó",
    "report.images_mismatch": "al documento de Word le faltan {lacking} imagen(es) y le sobran {extra}; no se entregó",
    "report.inside_repository": "la carpeta {folder} está dentro del repositorio git {work_tree}; el informe es un "
                                "dato del cliente y tiene que quedar fuera de cualquier repositorio",
    "report.no_summary": "no hay un {summary} en {folder}: escribí el resumen antes con python -m meetingtool.summary",
    "report.no_heading": "{path} no tiene ningún título de sección; no parece un resumen",
    "report.unread_headings": "las líneas {lines} de {path} empiezan con # pero no son títulos que el informe pueda "
                              "leer (un título empieza la línea con 1 a 6 # y tiene texto); el informe no se armó",
    "report.frame_unembeddable": "la imagen {name} no se puede poner en el informe[[ ({detail})]]; el informe no se "
                                 "armó",
    "report.cannot_write": "el informe no se pudo escribir en {folder}[[: {detail}]]",
    "report.cannot_replace": "{path} no se pudo reemplazar[[ ({detail})]]{hint}",
    "report.close_word": "; si está abierto en Word, cerralo y probá de nuevo",
    "report.no_project": "no hay un proyecto {project!r}; la lista sale con python -m meetingtool.projects",
    "report.example_exists": "{path} ya existe; poné otro nombre",

    # ── La aplicación (meetingtool.app): sus pantallas ──────────────────────
    "app.nav.projects": "Proyectos",
    "app.nav.settings": "Ajustes",
    "app.footer": "Esta página la sirve tu propia máquina: nada de lo que ves sale de ella, salvo lo que se manda al "
                  "procesar a la IA elegida en Ajustes.",
    "app.detail": "Detalle: {detail}",
    "app.day": "{day}/{month}/{year}",
    "app.error.cannot_show": "No se puede mostrar",
    "app.col.project": "Proyecto",
    "app.col.client": "Cliente",
    "app.col.folder": "Carpeta",
    "app.col.format": "Formato",
    "app.col.cost": "Costo",
    "app.col.date": "Fecha",
    "app.col.meeting": "Reunión",
    "app.col.type": "Tipo",
    "app.col.stage": "Etapa",
    "app.col.time": "Tiempo",
    "app.col.paid": "Pagado",
    "app.projects.title": "Proyectos",
    "app.projects.none": "Todavía no hay proyectos.",
    "app.projects.new": "Proyecto nuevo",
    "app.projects.name": "Nombre",
    "app.projects.client": "Cliente",
    "app.projects.create": "Crear el proyecto",
    "app.loose.title": "Resultados sin proyecto",
    "app.loose.hint": "Carpetas de tu carpeta de datos con un resumen hecho desde la terminal, fuera de un proyecto. "
                      "Se muestran como están; la aplicación no las cambia.",
    "app.project.client": "Cliente: {client}",
    "app.project.new_meeting": "Reunión nueva",
    "app.project.meetings": "Reuniones",
    "app.project.no_meetings": "Todavía no hay reuniones.",
    "app.project.knowledge": "Lo que el proyecto ya sabe",
    "app.project.knowledge_hint": "Lo que cada reunión deja y la próxima lee.",
    "app.project.context": "Contexto del proyecto",
    "app.project.context_hint": "Lo que cada resumen de este proyecto lee primero. Escribí quiénes somos y quién es el cliente, qué se busca vender o hacer, y lo que hay que saber para leer bien las reuniones (por ejemplo, que nuestras demos usan datos inventados).",
    "app.project.context_save": "Guardar el contexto",
    "app.kept.title": "Guardado de corridas que fallaron",
    "app.kept.hint": "Lo que se pagó en una corrida que falló queda acá, para que procesar de nuevo la misma "
                     "reunión (la misma transcripción, el mismo formato y la misma elección de usar o no la pantalla) no lo vuelva a pagar. Descartarlo no "
                     "se puede deshacer.",
    "app.kept.discard": "Descartar",
    "app.kept.confirm": "¿Descartar lo guardado de «{title}»? Procesarla de nuevo lo volvería a pagar.",
    "app.type.presale": "Preventa",
    "app.type.negotiation": "Venta o negociación",
    "app.type.requirements": "Relevamiento",
    "app.type.kickoff": "Inicio de proyecto",
    "app.type.status": "Seguimiento",
    "app.type.technical": "Técnica",
    "app.type.training": "Capacitación",
    "app.type.discovery": "Descubrimiento (tipo anterior)",
    "app.format.summary": "Resumen",
    "app.format.qa": "Preguntas y respuestas",
    "app.language.es": "Castellano",
    "app.language.en": "Inglés",
    "app.stage.frames": "Imágenes del video",
    "app.stage.reading": "Lectura de las imágenes",
    "app.stage.summary": "Resumen",
    "app.stage.qa": "Preguntas y respuestas",
    "app.stage.report": "Informe en Word",
    "app.stage.preparing": "Preparación",
    "app.stage.saving": "Guardar la reunión en el proyecto",
    "app.state.pending": "en espera",
    "app.state.running": "en curso",
    "app.state.done": "listo",
    "app.state.skipped": "no hace falta",
    "app.state.failed": "falló",
    "app.cost.title": "Lo que costó",
    "app.cost.total_html": "<strong>{spent}</strong> de un tope estimado de {ceiling} (con precios de lista; un pedido "
                           "ya mandado se paga aunque se rechace su respuesta), en {seconds} s.",
    "app.frame.mention": "imagen {clock}",
    "app.frame.caption": "Minuto {clock}",
    "app.result.open_word": "Abrir el Word",
    "app.result.download_word": "Descargar el Word",
    "app.result.images": "{shown} imágenes en el informe, de {total} que quedaron del video.",
    "app.result.from_terminal": "Esta reunión se cargó desde la terminal: su carpeta no quedó registrada en el "
                                "proyecto, así que acá se ve lo que el proyecto guardó de ella.",
    "app.result.no_summary": "(sin resumen)",
    "app.result.key_points": "Puntos clave",
    "app.new.title": "Reunión nueva",
    "app.new.meeting_title": "Título",
    "app.new.date": "Fecha",
    "app.new.transcript": "Transcripción",
    "app.new.transcript_hint": "(el .docx de Teams, o un .txt con líneas [HH:MM:SS])",
    "app.new.recording": "Video",
    "app.new.optional": "Opcional",
    "app.new.notes": "Notas de un participante",
    "app.new.notes_hint": "(un .docx o .txt: el resumen las usa como segunda fuente y muestra dónde no coinciden con la grabación)",
    "app.new.notes_by": "Quién las tomó",
    "app.new.type": "Tipo de reunión",
    "app.new.no_type": "Sin tipo",
    "app.new.language": "Idioma del resultado",
    "app.new.meeting_language": "El de la reunión",
    "app.new.qa_hint": "(cada pregunta con su respuesta completa)",
    "app.new.ceiling": "Tope estimado de esta reunión, en dólares",
    "app.new.ceiling_hint": "(es una estimación con precios de lista: un pedido ya mandado se paga aunque se rechace "
                            "su respuesta, y la corrida se frena si una respuesta costó más de lo estimado)",
    "app.new.process": "Procesar",
    "app.job.title": "Procesando",
    "app.job.loading": "Cargando…",
    "app.job.hint": "Podés dejar esta página abierta; si la cerrás, el trabajo sigue mientras la ventana de "
                    "MeetingTool siga abierta.",
    "app.settings.title": "Ajustes",
    "app.settings.language": "Idioma de la aplicación",
    "app.settings.language_hint": "Cambia todo lo que dice la aplicación. El idioma de cada resumen se elige aparte, "
                                  "al procesar la reunión.",
    "app.settings.language_save": "Guardar el idioma",
    "app.company.title": "Empresa",
    "app.company.hint": "El nombre y el logo aparecen arriba en todas las pantallas y en el nombre de la pestaña. El "
                        "logo: PNG o JPG, hasta 1 MB (un SVG no se acepta: puede llevar código).",
    "app.company.name": "Nombre de la empresa",
    "app.company.name_hint": "(dejalo vacío para no mostrar ninguno)",
    "app.company.save_name": "Guardar el nombre",
    "app.company.logo": "Logo",
    "app.company.logo_current": "El logo actual:",
    "app.company.no_logo": "Sin logo.",
    "app.company.use_logo": "Usar este logo",
    "app.company.remove_logo": "Quitar el logo",
    "app.key.title": "Claves",
    "app.key.of": "Clave de {provider}",
    "app.key.saved": "Hay una clave guardada ({length} caracteres). No se muestra nunca.",
    "app.key.none": "No hay una clave guardada.",
    "app.key.hint.gemini": "Tiene que ser de un proyecto de Google Cloud con facturación activa: en el nivel gratuito "
                           "Google puede usar lo que se le manda, y las reuniones son datos del cliente.",
    "app.key.hint.openai": "Una clave de la API de OpenAI (platform.openai.com), que se paga por uso, aparte "
                           "de una suscripción de ChatGPT. Según OpenAI, lo que llega por la API no se usa para entrenar.",
    "app.key.hint.anthropic": "Una clave de la API de Anthropic (platform.claude.com), que se paga por uso: una "
                              "suscripción de Claude no sirve.",
    "app.key.new": "Clave nueva",
    "app.key.save": "Guardar la clave",
    "app.key.delete_confirm_of": "¿Borrar la clave de {provider} guardada?",
    "app.key.delete": "Borrar la clave",
    "app.template.title": "Plantilla de Word de la empresa",
    "app.template.unusable": "La plantilla guardada ya no se puede usar: {problem}",
    "app.template.unusable_hint": "Cargá otra, o dejá de usarla para que los informes salgan con el diseño neutro.",
    "app.template.none": "Sin plantilla: los informes salen con un diseño neutro.",
    "app.template.named_html": "La empresa usa la plantilla <strong>{name}</strong>, cargada el {day}.",
    "app.template.unnamed": "La empresa usa una plantilla cargada antes de que se guardara su nombre: para verlo acá, "
                            "cargala de nuevo.",
    "app.field.client": "el cliente",
    "app.field.project": "el proyecto",
    "app.field.meeting": "el título de la reunión",
    "app.field.date": "la fecha",
    "app.field.type": "el tipo de reunión",
    "app.template.fields": "En la portada va a poner: {fields}.",
    "app.template.no_fields": "No tiene datos para llenar en la portada (se escriben entre llaves, por ejemplo "
                              "{{cliente}}).",
    "app.template.toc": "Tiene índice: cada informe pone ahí sus secciones, sin números de página (en Word, clic "
                        "derecho sobre el índice y «Actualizar campos» los agrega).",
    "app.template.no_toc": "No tiene índice.",
    "app.template.dropped_index_one": "Lo que tiene después del índice es un modelo y no entra en los informes: 1 "
                                      "párrafo con texto.",
    "app.template.dropped_index": "Lo que tiene después del índice es un modelo y no entra en los informes: {count} "
                                  "párrafos con texto.",
    "app.template.dropped_marker_one": "Lo que tiene después de {{informe}} es un modelo y no entra en los informes: 1 "
                                       "párrafo con texto.",
    "app.template.dropped_marker": "Lo que tiene después de {{informe}} es un modelo y no entra en los informes: "
                                   "{count} párrafos con texto.",
    "app.template.all_cover": "Todo lo que tiene escrito en la hoja sale como portada de cada informe.",
    "app.template.after_break_one": "Atención: después del salto de página tiene 1 párrafo con texto, y no tiene {{informe}} ni índice: ese texto se va a copiar en cada informe. Poné {{informe}} solo en una línea donde empieza el informe.",
    "app.template.after_break": "Atención: después del salto de página tiene {count} párrafos con texto, y no tiene {{informe}} ni índice: ese texto se va a copiar en cada informe. Poné {{informe}} solo en una línea donde empieza el informe.",
    "app.version": "VisualMeetingTool {version}",
    "app.template.hint": "Un .docx o .dotx (nunca uno con macros) con el logo, el encabezado, los colores y las letras "
                         "de la empresa. Lo que tenga escrito en su hoja es la portada de cada informe; donde escriba "
                         "{{cliente}}, {{proyecto}}, {{reunion}}, {{fecha}} o {{tipo}}, entre llaves, va ese dato de "
                         "la reunión. Si tiene un índice de Word, se llena con las secciones de cada informe, y lo que "
                         "esté después del índice (o de {{informe}}, sola en su línea) es un modelo que no entra.",
    "app.template.example": "Bajar una plantilla de ejemplo",
    "app.template.example_after": " para empezar.",
    "app.template.example_file": "plantilla-de-ejemplo.docx",
    "app.template.file": "Plantilla",
    "app.template.use": "Usar esta plantilla",
    "app.template.remove": "Dejar de usar la plantilla",

    # ── La aplicación: lo que rechaza o avisa ───────────────────────────────
    "app.not_found": "no hay nada en esta dirección",
    "app.unexpected": "falló algo inesperado[[: {detail}]]",
    "app.refused.not_local": "sólo se atienden pedidos de esta misma máquina",
    "app.refused.not_this_app": "el pedido no es para esta aplicación",
    "app.refused.other_site": "un pedido de otro sitio no se atiende",
    "app.refused.session": "abrí la aplicación desde MeetingTool (la sesión no es válida)",
    "app.refused.change_page": "un cambio sólo se acepta desde la página de la aplicación",
    "app.refused.json_only": "un cambio sólo se acepta en JSON",
    "app.refused.method": "método no admitido",
    "app.refused.stale_link": "esta dirección ya no es válida: abrí la aplicación de nuevo desde MeetingTool",
    "app.refused.no_length": "falta el largo del pedido",
    "app.refused.too_big": "el pedido es demasiado grande",
    "app.refused.not_json": "el pedido no es JSON válido",
    "app.refused.not_object": "el pedido no es un objeto JSON",
    "app.refused.bad_file": "ese archivo no sirve: se acepta {kinds}",
    "app.refused.no_file_length": "falta el largo del archivo",
    "app.refused.empty_or_big": "el archivo está vacío o es demasiado grande",
    "app.refused.cut": "el archivo llegó cortado",
    "app.request.bad_date": "la fecha {value!r} no es una fecha AAAA-MM-DD válida",
    "app.request.not_text": "el campo {name} no es texto",
    "app.request.no_project": "no hay un proyecto {project!r}",
    "app.request.needs_title": "la reunión necesita un título",
    "app.request.no_type": "no hay un tipo de reunión {value!r}",
    "app.request.no_language": "no hay un idioma {value!r}",
    "app.request.no_format": "no hay un formato {value!r}",
    "app.request.no_transcript": "falta la transcripción (un .docx de Teams o un .txt con líneas [HH:MM:SS])",
    "app.request.notes_gone": "las notas subidas ya no están: subilas de nuevo",
    "app.request.notes_only_summary": "las notas van con el resumen: el registro de preguntas no las usa",
    "app.request.notes_by_too_long": "quién tomó las notas tiene más de {limit} caracteres",
    "app.request.context_not_text": "el proyecto y el contexto son texto",
    "app.request.qa_needs_speakers": "el registro de preguntas y respuestas necesita saber quién preguntó y quién "
                                     "respondió, y esta transcripción no dice quién habla (cada hora está sola en "
                                     "su renglón): elegí el formato resumen",
    "app.request.bad_ceiling": "el tope de la reunión tiene que ser un número de dólares mayor que 0 y hasta 5",
    "app.request.project_not_text": "el nombre y el cliente son texto",
    "app.run.no_key": "no hay una clave de Gemini guardada: guardala en Ajustes",
    "app.run.busy": "ya hay una reunión procesándose: esperá a que termine",
    "app.run.folder_taken": "ya hay una carpeta {folder} en el proyecto",
    "app.run.closed": "MeetingTool se cerró mientras la reunión se procesaba: no se agregó al proyecto",
    "app.key.paste": "pegá la clave antes de guardarla",
    "app.open.windows_only": "abrir el Word desde acá sólo funciona en Windows: descargalo",
    "app.data_folder_in_use": "MeetingTool ya está abierto sobre {folder}: usá esa ventana",
    "app.settings.unknown_language": "no hay un idioma {value!r} para la aplicación",
    "app.key.unknown_provider": "no hay un proveedor {value!r}",
    "app.company.name_not_text": "el nombre de la empresa es texto",
    "app.company.name_too_long": "el nombre de la empresa puede tener hasta {limit} caracteres",
    "app.company.name_unprintable": "el nombre de la empresa tiene caracteres que no se pueden mostrar",
    "app.logo.svg": "un logo SVG no se acepta, porque puede llevar código que se ejecutaría dentro de la aplicación: "
                    "guardalo como PNG o JPG",
    "app.logo.kind": "el logo tiene que ser un PNG o un JPG",
    "app.logo.too_big": "el logo pesa más de 1 MB: achicalo o guardalo como JPG",
    "app.logo.too_many_pixels": "el logo es demasiado grande: hasta {limit} píxeles de lado",
    "app.logo.not_image": "el archivo no es una imagen PNG o JPG que se pueda leer[[: {detail}]]",
    "app.console.open": "MeetingTool está abierto en tu navegador ({url}); sólo esta máquina puede entrar.",
    "app.console.paste": "Si no se abrió, pegá esta dirección en el navegador: {url}",
    "app.console.keep": "Dejá esta ventana abierta mientras lo uses; para cerrarlo, cerrá esta ventana o apretá "
                        "Ctrl+C.",
    "app.console.error": "error: {error}",
    "app.window.closing_title": "Cerrar MeetingTool",
    "app.window.closing_running": "Hay una reunión procesándose. Si cerrás ahora, no se agrega al proyecto, y lo que "
                                  "ya se pagó queda guardado para no pagarlo de nuevo (después podés "
                                  "descartarlo). Si justo se estaba guardando, se guarda entera. ¿Cerrar igual?",
    "app.window.no_webview2": "Falta el componente de Windows que muestra las pantallas de MeetingTool "
                              "(Microsoft Edge WebView2). Instalalo desde la página de Microsoft y volvé a abrir "
                              "MeetingTool.",
    "app.window.failed": "MeetingTool no pudo abrirse[[: {error}]]",
    "app.window.webview2_failed": "El componente de Windows que muestra las pantallas de MeetingTool (Microsoft "
                                  "Edge WebView2) no pudo arrancar. Instalalo o reparalo desde la página de "
                                  "Microsoft («Microsoft Edge WebView2 Runtime») y volvé a abrir MeetingTool. Lo "
                                  "que pasó está en {log}",
    "app.window.not_shown": "La ventana de MeetingTool no pudo mostrar sus pantallas. Cerrala y volvé a "
                            "abrirla; si sigue igual, el detalle de lo que pasó está en {log}",

    # ── El script de la página (static/app.js), que pone él mismo los {datos}
    "js.unreadable": "la respuesta no se pudo leer",
    "js.failed": "no se pudo",
    "js.upload_failed": "no se pudo subir",
    "js.connection_lost": "se cortó la conexión con MeetingTool",
    "js.wait": "Un momento…",
    "js.opening": "Abriendo el Word…",
    "js.choose_template": "Elegí la plantilla.",
    "js.checking_template": "Revisando la plantilla…",
    "js.choose_logo": "Elegí el logo.",
    "js.checking_logo": "Revisando el logo…",
    "js.missing_transcript": "Falta la transcripción.",
    "js.uploading_transcript": "Subiendo la transcripción…",
    "js.uploading_notes": "Subiendo las notas…",
    "js.starting": "Empezando…",
    "js.col.stage": "Etapa",
    "js.col.state": "Estado",
    "js.col.time": "Tiempo",
    "js.col.cost": "Costo",
    "js.state.pending": "en espera",
    "js.state.running": "en curso…",
    "js.state.done": "listo",
    "js.state.skipped": "no hace falta",
    "js.state.failed": "falló",
    "js.spent": "Gastado: {spent} de un tope estimado de {ceiling} · {seconds} s",
    "js.spent_before": "Además, intentos anteriores de esta reunión usaron {before} de ese tope.",
    "js.see_meeting": "Ver la reunión",
    "js.failed_at": "Falló en «{stage}»: {error}. La reunión no se agregó al proyecto y no quedó nada a medias.",
    "js.detail": "Detalle: {detail}",
    "js.retry": "Volver a intentar",
    "js.connection_job": "Se cortó la conexión con MeetingTool: fijate que su ventana siga abierta.",
    "js.running": "Se está procesando «{title}»: ver el avance",
    "js.kept": "Lo que ya se respondió para esta reunión quedó guardado (lleva pagado {paid}): procesarla "
               "de nuevo con la misma transcripción no lo vuelve a pagar. Hasta entonces, figura en el proyecto.",
    "js.discard": "Descartar lo guardado",
    "js.discard_confirm": "¿Descartar lo guardado? Procesar de nuevo esta reunión lo volvería a pagar.",
    "js.discarded": "Descartado.",
    # WI-3.0.0-2: how the AI is paid, and the person's ChatGPT subscription.
    "chatgpt.unavailable": "Codex no respondió o rechazó el pedido[[: {reason}]]",
    "chatgpt.quota": "se agotó el cupo de tu plan de ChatGPT",
    "chatgpt.not_ready.missing": "No se encontró la aplicación Codex, de OpenAI, en esta computadora.",
    "chatgpt.not_ready.old": "La versión de Codex instalada no sirve para esto: actualizala.",
    "chatgpt.not_ready.signed_out": "Codex está instalado, pero no tiene la sesión iniciada.",
    "chatgpt.not_ready.key": (
        "Codex está usando una clave paga, no tu suscripción: cerrá esa sesión e iniciala con ChatGPT."),
    "app.payment.title": "Cómo se paga la IA",
    "app.payment.combined": "Google + mi ChatGPT",
    "app.payment.combined.what": (
        "Tu clave de Google lee las imágenes y escribe el registro de preguntas. Tu suscripción de ChatGPT "
        "escribe el resumen."),
    "app.payment.combined.cost": "Pagás solo lo de Google. El resumen usa el cupo de tu plan.",
    "app.payment.chatgpt": "Solo ChatGPT",
    "app.payment.chatgpt.what": "Tu suscripción hace todo: lee las imágenes y escribe el resumen o el registro.",
    "app.payment.chatgpt.cost": (
        "No se paga aparte, pero usa más cupo y tarda más: una reunión con muchas imágenes puede llevar más "
        "de media hora."),
    "app.payment.save": "Guardar",
    "app.settings.unknown_payment": "no hay una forma de pago {value!r}",
    "app.chatgpt.title": "Tu suscripción de ChatGPT",
    "app.chatgpt.ready": "Lista para usar",
    "app.chatgpt.ready_detail": "Codex {version} · sesión iniciada",
    "app.chatgpt.not_ready": "Todavía no está lista",
    "app.chatgpt.step1": "Instalá la aplicación Codex, de OpenAI, o actualizala.",
    "app.chatgpt.step2": "Abrila e iniciá sesión con tu cuenta de ChatGPT.",
    "app.chatgpt.step3": "Volvé acá y tocá Comprobar.",
    "app.chatgpt.check": "Comprobar",
    "app.chatgpt.training_title": "Antes de usarla con reuniones de clientes",
    "app.chatgpt.training": (
        "En los planes Free, Plus y Pro, OpenAI puede usar lo que se le envía para entrenar sus modelos, "
        "salvo que lo desactives en ChatGPT: Configuración → Controles de datos → «Mejorar el modelo para "
        "todos»."),
    "app.chatgpt.training_off": "Ya lo desactivé, o mi plan es de empresa",
    "app.chatgpt.save": "Guardar",
    "app.chatgpt.training_why": (
        "La aplicación no puede ver esa opción: por eso te lo pregunta. Sin esta confirmación no envía "
        "reuniones por la suscripción."),
    "app.key.intro.chatgpt": "Con la forma de pago elegida no hace falta ninguna clave.",
    "app.key.spare": "Otras claves, que no hacen falta con lo que elegiste",
    "app.key.spare_hint": (
        "La de OpenAI permite terminar un resumen si se agota el cupo de ChatGPT, solo si vos lo pedís."),
    "app.request.training": (
        "falta confirmar en Ajustes que OpenAI no entrena con lo que enviás por tu suscripción de ChatGPT"),
    "app.run.not_paused": "esa pregunta ya no está pendiente: recargá la página para ver cómo sigue la reunión",
    "app.run.stopped": "la dejaste para después cuando se agotó el cupo de ChatGPT",
    "js.state.paused": "en pausa",
    "js.with_chatgpt": "con tu ChatGPT",
    "js.pause.title": "Se agotó el cupo de tu ChatGPT.",
    "js.pause.failed": "Tu ChatGPT no pudo seguir: {error}.",
    "js.pause.until": "OpenAI dice que se renueva: {until}.",
    "js.pause.kept": "Lo que ya se hizo queda guardado y no se vuelve a pagar.",
    "js.pause.again": "Seguir",
    "js.pause.key": "Terminar con mi clave de OpenAI (unos {cost})",
    "js.pause.stop": "Dejarla para después",
    "js.pause.never": "La aplicación nunca pasa sola a una clave paga: solo si tocás el botón de la clave.",
    # WI-3.0.0-3: the conversation alone, where the video is, and the images to delete.
    "app.request.video_gone": "no se encuentra el video: elegilo de nuevo",
    "app.request.screen_needs_video": (
        "para usar la pantalla hace falta el video: elegilo, o elegí «Solo conversación»"),
    "js.screen_needs_video": "Para usar la pantalla hace falta el video. Elegilo, o elegí «Solo conversación».",
    "summary.notice.conversation": "Este resumen se hizo solo con la conversación: no se miró la pantalla.",
    "projects.no_meeting": "el proyecto no tiene una reunión {meeting!r}",
    "app.request.no_use": "no se puede usar {value!r} de la reunión",
    "app.use.title": "¿Qué se usa de la reunión?",
    "app.use.screen": "Conversación y pantalla",
    "app.use.screen_what": "Se eligen imágenes del video y la IA las lee. Necesita el video.",
    "app.use.conversation": "Solo conversación",
    "app.use.conversation_what": "No se saca ni se envía ninguna imagen, aunque haya video. Cuesta menos.",
    "app.use.unverified": (
        "Cuando alguien diga «este valor de acá» sin nombrarlo, el resultado va a avisar que ese dato no se pudo "
        "verificar porque no se miró la pantalla."),
    "app.new.recording_optional": "(opcional)",
    "app.new.recording_read": "Se lee desde donde está, sin copiarlo. La aplicación recuerda el lugar.",
    "app.new.recording_unopened": (
        "El video no se abre: solo se guarda dónde está, por si después querés revisar una parte."),
    "app.new.sent_screen_html": (
        "<strong>Se envía a la IA:</strong> la transcripción, las notas si las agregás, lo que el proyecto ya "
        "sabe y hasta 150 imágenes del video."),
    "app.new.sent_conversation_html": (
        "<strong>Se envía a la IA:</strong> la transcripción, las notas si las agregás y lo que el proyecto "
        "ya sabe. <strong>Ninguna imagen.</strong>"),
    "app.video.choose": "Elegir…",
    "app.video.choose_title": "Elegí el video de la reunión",
    "app.video.change": "Cambiar…",
    "app.video.clear": "Quitar",
    "qa.notice.conversation": "Este registro se hizo solo con la conversación: no se miró la pantalla.",
    "app.video.not_chosen": "ninguno elegido",
    "app.video.dialog_open": "ya hay una ventana abierta para elegir el video: elegilo ahí o cerrala",
    "app.video.working_folder": (
        "ese video está en una carpeta de trabajo de la aplicación, que se vacía sola: movelo a otra carpeta y elegilo ahí"),
    "app.video.dialog_failed": "no se pudo abrir la ventana de Windows para elegir el video (código {code})",
    "app.video.windows_only": "elegir el video sólo funciona en Windows",
    "app.media.title": "Video e imágenes",
    "app.video.unknown": "La aplicación no sabe dónde está el video de esta reunión.",
    "app.video.there": "Está en su lugar",
    "app.video.missing": "No se encuentra en",
    "app.video.missing_hint": "Se movió, se borró o el disco no está conectado. El informe no cambia.",
    "app.video.changed": "El archivo cambió",
    "app.video.changed_hint": "No es igual al que se eligió para esta reunión (tiene otro tamaño o fecha).",
    "app.video.same": "Es el mismo, usarlo",
    "app.video.search": "Buscar el video…",
    "app.images.title": "Imágenes",
    "app.images.count": "{count} imágenes · {mb} MB",
    "app.images.mb": "{mb} MB",
    "app.images.none": "Esta reunión no guardó imágenes.",
    "app.images.deleted": "Borradas el {day}. El Word conserva las suyas.",
    "app.images.delete": "Borrar las imágenes",
    "app.images.cancel": "Cancelar",
    "app.images.ask": "¿Borrar las {count} imágenes de «{title}»?",
    "app.images.ask_frees": (
        "Se liberan {mb} MB. No se pueden recuperar sin volver a procesar la reunión, y eso puede volver a pagarse."),
    "app.images.ask_stays": (
        "Queda igual: el Word, con sus imágenes adentro, el resumen, la transcripción y tu video."),
    "app.images.ask_changes": "Cambia: en esta pantalla el resumen se ve sin imágenes.",
    "app.images.none_chosen": "elegí al menos una reunión",
    "app.images.not_all": (
        "no se pudieron borrar {left} imágenes, quizás porque otro programa las tiene abiertas: cerralo y "
        "probá de nuevo"),
    "app.images.space": "Espacio que ocupan las imágenes",
    "app.images.total_one": "1 reunión con imágenes · {mb} MB en total",
    "app.images.total": "{count} reuniones con imágenes · {mb} MB en total",
    "app.images.space_hint": "Pregunta antes de borrar. Nunca borra sola. El Word conserva las suyas.",
    "app.col.space": "Espacio",
    "js.images.choose": "Elegí reuniones para borrar sus imágenes",
    "js.images.delete_one": "Borrar las imágenes de 1 reunión ({mb} MB)",
    "js.images.delete": "Borrar las imágenes de {count} reuniones ({mb} MB)",
    "js.images.confirm_one": (
        "¿Borrar las imágenes de 1 reunión? Se liberan {mb} MB y no se pueden recuperar sin volver a "
        "procesarla. El Word, el resumen, la transcripción y el video quedan igual."),
    "js.images.confirm": (
        "¿Borrar las imágenes de {count} reuniones? Se liberan {mb} MB y no se pueden recuperar sin volver a "
        "procesarlas. Los Word, los resúmenes, las transcripciones y los videos quedan igual."),
    # WI-3.0.0-4: the spending caps, what the month spent, and the question when a request could go over one.
    "spending.bad_cap": "«{cap}» tiene que ser un número de dólares entre {least:.2f} y {top:.2f}",
    "spending.unreadable": (
        "no se puede leer el registro de lo gastado ({path}): sin él no se sabe cuánto queda de los "
        "topes, así que no se envía nada pago[[: {detail}]]"),
    "app.caps.title": "Topes de gasto",
    "app.caps.hint": (
        "Cuando algo podría pasar un tope, la aplicación frena y te pregunta. Valen para lo que se paga con "
        "claves; tu suscripción de ChatGPT no suma."),
    "app.caps.unreadable": (
        "no se pueden leer los ajustes guardados ({path}): sin ellos no se sabe qué topes pusiste, así que no se "
        "envía nada pago hasta que guardes los topes de nuevo en Ajustes. Al guardarlos, los demás ajustes vuelven "
        "a su valor inicial, también cómo se paga la IA: revisalos antes de procesar"),
    "app.caps.meeting": "Procesar una reunión",
    "app.caps.meeting_hint": "Leer las imágenes y escribir el resumen.",
    "app.caps.reviews": "Revisiones automáticas de una reunión",
    "app.caps.reviews_hint": "Volver a mirar una parte del video sin preguntarte cada vez.",
    "app.caps.project": "Un proyecto, por mes",
    "app.caps.project_hint": "Todas sus reuniones, del día 1 al último.",
    "app.caps.month": "Toda la aplicación, por mes",
    "app.caps.month_hint": "Todos los proyectos juntos.",
    "app.caps.save": "Guardar los topes",
    "app.month.1": "enero",
    "app.month.2": "febrero",
    "app.month.3": "marzo",
    "app.month.4": "abril",
    "app.month.5": "mayo",
    "app.month.6": "junio",
    "app.month.7": "julio",
    "app.month.8": "agosto",
    "app.month.9": "septiembre",
    "app.month.10": "octubre",
    "app.month.11": "noviembre",
    "app.month.12": "diciembre",
    "app.month.title": "Gasto de {month} de {year}",
    "app.month.total_html": "<strong>{spent}</strong> de {limit}",
    "app.month.unknown": (
        "De ese total, hasta {unknown} son pedidos que se enviaron y no se sabe si se cobraron: cuentan por lo "
        "máximo que podían costar."),
    "app.month.none": "Este mes todavía no se procesó ninguna reunión.",
    "app.month.hint": (
        "Una reunión que falla o que se descarta también cuenta: ya se pagó. Son estimaciones con precios de "
        "lista; la factura del proveedor es la que vale."),
    "app.month.col.project": "Proyecto",
    "app.month.col.paid": "Reuniones pagas",
    "app.month.col.subscription": "Solo ChatGPT",
    "app.month.col.left": "Queda de su tope",
    "app.month.over": "tope superado",
    "app.month.all": "Total",
    "app.new.spent_html": "En lo que va del mes, este proyecto gastó <strong>{spent}</strong> de {limit}.",
    "app.cost.col.images": "Imágenes enviadas",
    "app.cost.col.requests": "Pedidos",
    "app.cost.free": "sin costo",
    "js.cost.unknown": "desconocido",
    "js.cost.and_unknown": "{known} + desconocido",
    "app.cost.unknown_hint": (
        "De los pedidos sin respuesta no se sabe si se cobraron. Para los topes cuentan lo máximo que podían "
        "costar, {unknown}, para no pasarte sin saberlo."),
    "app.cost.refused_hint": "Un pedido cuya respuesta se rechaza también se paga: por eso figura.",
    "app.cost.before": "Además, intentos anteriores de esta reunión costaron {paid}.",
    "app.cost.unknown_before": "De esos intentos, no se sabe si se cobraron hasta {unknown}.",
    "app.cost.allowed": "Autorizaste gastar hasta {allowed}.",
    "app.cost.refused": "rechazados: {count}",
    "app.cost.unanswered": "sin respuesta: {count}",
    "app.cost.failed": "con error: {count}",
    "app.run.stopped_at_cap": "la dejaste para después cuando un pedido podía pasar un tope de gasto",
    "js.cap.refused": "El intento anterior no sirvió y otro podría pasar el tope.",
    "js.cap.next": "El próximo pedido a la IA podría pasar el tope.",
    "js.cap.why": "Qué pasó con el anterior: {error}.",
    "js.cap.spent.meeting": "Gastado en esta reunión",
    "js.cap.spent.project": "Gastado este mes en el proyecto",
    "js.cap.spent.month": "Gastado este mes en toda la aplicación",
    "js.cap.limit.meeting": "Tope de esta reunión",
    "js.cap.limit.project": "Tope del proyecto por mes",
    "js.cap.limit.month": "Tope de toda la aplicación por mes",
    "js.cap.worst": "Este pedido, como máximo",
    "js.cap.worst_run": "Lo máximo que puede costar esta reunión",
    "js.cap.total": "Sumaría hasta",
    "js.cap.allow": "Autorizar este pedido (hasta {cost})",
    "js.cap.waits": (
        "Lo que la IA ya respondió bien queda guardado y no se vuelve a pagar. Si no contestás, espera: nunca "
        "sigue sola."),
    "js.cap.before": "Esta reunión podría pasar un tope del mes.",
    "js.cap.nothing": "Todavía no se envió nada a la IA ni se gastó nada.",
    "js.cap.allow_run": "Autorizar solo esta reunión",
    "js.cap.lower": "Bajar el tope de esta reunión",
    "js.cap.cancel": "Cancelar",
    "js.cap.once": "Autorizar no cambia el tope: la próxima reunión vuelve a preguntar.",
    "app.model.title": "Modelos de IA",
    "app.model.hint": "Aparecen los que sirven para la forma de pago elegida. El costo es el de un resumen de una reunión "
                      "como la de prueba, en un intento.",
    "app.model.task.summary": "Escribir el resumen",
    "app.model.task.reading": "Leer las imágenes",
    "app.model.task.register": "Escribir el registro de preguntas",
    "app.model.tested": "Probados",
    "app.model.untested": "Sin probar en la aplicación",
    "app.model.with_cost": "{model} · ~{cost}",
    "app.model.with_quota": "{model} · usa tu cupo",
    "app.model.recommended": "Recomendado: {model}",
    "app.model.save": "Guardar los modelos",
    "app.model.back": "Volver a los recomendados",
    "app.model.new_title": "Modelos nuevos",
    "app.model.never": "Todavía no buscaste modelos nuevos.",
    "app.model.searched": "Última búsqueda: {day}",
    "app.model.find": "Buscar modelos nuevos",
    "app.model.news": "Ya se pueden usar ({count})",
    "app.model.news.best": "Es el recomendado: ganó en las pruebas.",
    "app.model.news.tested": "Está probado.",
    "app.model.use": "Usar este",
    "app.model.unreviewed": "Existen, pero todavía no se probaron ({count})",
    "app.model.unreviewed.hint": "No se pueden elegir: falta comprobar su calidad y su precio.",
    "app.model.nothing": "No hay nada nuevo.",
    "app.model.asked": "Se les preguntó qué modelos tienen a: {names}.",
    "app.model.failed": "No contestaron: {names}. Probá de nuevo más tarde.",
    "app.model.new_hint": "Buscar no gasta ni envía datos de tus reuniones. Tus modelos no cambian hasta que elegís "
                          "otro. Si uno se retira de la lista, acá se avisa cuál ocupa su lugar.",
    "app.model.replaced": "{old} se retiró de la lista. Ahora se usa {new}.",
    "app.model.lost": "el modelo que elegiste ({model}) ya no está en la lista: elegí otro en Ajustes, dentro de Modelos de IA, antes de "
                      "procesar una reunión",
    "app.model.payment_lost": "la forma de pago que elegiste ya no está disponible: elegí otra en Ajustes antes de "
                              "procesar una reunión",
    "app.run.models_changed": "la lista de modelos cambió recién: volvé a empezar",
    "app.model.way_gone": "la lista nueva no permite tu forma de pago: seguís con la lista y los modelos de antes",
    "app.model.search_again": "otra búsqueda terminó antes: buscá de nuevo",
    "models.invalid": "la lista de modelos no se puede usar: está mal {what}",
    "models.newer": "la lista de modelos es de una versión más nueva de MeetingTool: actualizá la aplicación",
    "models.not_fetched": "no se pudo buscar la lista de modelos: comprobá la conexión a internet",
    "app.key.intro": "Las claves se guardan en el Administrador de credenciales de Windows. Con lo que elegiste hace "
                     "falta: {names}.",
    "app.key.spare_hint_keys": "Hacen falta solo si elegís un modelo de esa empresa.",
    "app.run.no_key_for": "elegiste un modelo de {provider} y no hay una clave de {provider} guardada: guardala en Ajustes "
                          "o elegí otro modelo",
    "app.settings.unknown_model": "el modelo {value!r} no sirve para esa tarea con la forma de pago elegida",
    "app.payment.recommended": "recomendado",
    "app.payment.keys": "Varias claves",
    "app.payment.keys.what": "Cada tarea se paga por uso, con la clave de la empresa que elijas.",
    "app.payment.keys.cost": "Para quien no tiene ChatGPT o prefiere combinar empresas.",
    "app.payment.claude": "Solo Claude",
    "app.payment.claude.what": "Una clave de Anthropic hace todo: lee las imágenes y escribe el resumen o el registro.",
    "app.payment.claude.cost": "Se paga por uso. El plan Claude Pro o Max no sirve para esto: la clave se saca aparte.",
}
