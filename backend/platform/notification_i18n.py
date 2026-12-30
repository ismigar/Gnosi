"""Localized user-facing templates for backend-generated notifications."""

from __future__ import annotations

_SUPPORTED = ("ca", "en", "es", "fr")

_MESSAGES: dict[str, dict[str, str]] = {
    "scheduler.started.title": {
        "ca": "En curs: {task}",
        "en": "Running: {task}",
        "es": "En curso: {task}",
        "fr": "En cours : {task}",
    },
    "scheduler.started.body": {
        "ca": "S'ha iniciat aquesta tasca automàtica.",
        "en": "This automatic task has started.",
        "es": "Se ha iniciado esta tarea automática.",
        "fr": "Cette tâche automatique a démarré.",
    },
    "scheduler.finished.title": {
        "ca": "Tasca completada: {task}",
        "en": "Task finished: {task}",
        "es": "Tarea completada: {task}",
        "fr": "Tâche terminée : {task}",
    },
    "scheduler.finished.body": {
        "ca": "Ha acabat correctament.",
        "en": "Finished successfully.",
        "es": "Ha finalizado correctamente.",
        "fr": "S'est terminée correctement.",
    },
    "scheduler.finished.subtasks_all": {
        "ca": "S'han completat {successful} de {total} passos correctament.",
        "en": "Completed {successful} of {total} steps successfully.",
        "es": "Se han completado {successful} de {total} pasos correctamente.",
        "fr": "{successful} étapes sur {total} terminées avec succès.",
    },
    "scheduler.finished.subtasks_partial": {
        "ca": "S'han completat {successful} de {total} passos.",
        "en": "Completed {successful} of {total} steps.",
        "es": "Se han completado {successful} de {total} pasos.",
        "fr": "{successful} étapes sur {total} terminées.",
    },
    "scheduler.error.title": {
        "ca": "Error a la tasca: {task}",
        "en": "Task error: {task}",
        "es": "Error en la tarea: {task}",
        "fr": "Erreur de tâche : {task}",
    },
    "scheduler.error.body": {
        "ca": "S'ha produït un error durant l'execució: {error}",
        "en": "An execution error occurred: {error}",
        "es": "Se ha producido un error durante la ejecución: {error}",
        "fr": "Une erreur d'exécution s'est produite : {error}",
    },
    "meeting.reminder.now": {
        "ca": "Reunió ara: {title}",
        "en": "Meeting now: {title}",
        "es": "Reunión ahora: {title}",
        "fr": "Réunion maintenant : {title}",
    },
    "meeting.reminder.in_minutes": {
        "ca": "Reunió en {minutes} min: {title}",
        "en": "Meeting in {minutes} min: {title}",
        "es": "Reunión en {minutes} min: {title}",
        "fr": "Réunion dans {minutes} min : {title}",
    },
    "meeting.reminder.agenda_header": {
        "ca": "Ordre del dia:",
        "en": "Agenda:",
        "es": "Orden del día:",
        "fr": "Ordre du jour :",
    },
    "meeting.reminder.fallback_body": {
        "ca": "Tens una reunió a punt de començar.",
        "en": "You have a meeting about to start.",
        "es": "Tienes una reunión a punto de empezar.",
        "fr": "Vous avez une réunion sur le point de commencer.",
    },
    "calendar.appointment_reminder.title": {
        "ca": "Recordatori de cita: {title}",
        "en": "Appointment reminder: {title}",
        "es": "Recordatorio de cita: {title}",
        "fr": "Rappel de rendez-vous : {title}",
    },
    "calendar.appointment_reminder.body": {
        "ca": "Inici: {when}",
        "en": "Starts: {when}",
        "es": "Inicio: {when}",
        "fr": "Début : {when}",
    },
    "task.reminder.due_title": {
        "ca": "Recordatori de tasca: {title}",
        "en": "Task reminder: {title}",
        "es": "Recordatorio de tarea: {title}",
        "fr": "Rappel de tâche : {title}",
    },
    "task.reminder.due_body": {
        "ca": "Venciment previst: {due}",
        "en": "Scheduled due: {due}",
        "es": "Vencimiento previsto: {due}",
        "fr": "Échéance prévue : {due}",
    },
    "agent.finished.title": {
        "ca": "L'agent ha acabat la tasca",
        "en": "The agent finished the task",
        "es": "El agente ha terminado la tarea",
        "fr": "L'agent a terminé la tâche",
    },
    "agent.approval.title": {
        "ca": "L'agent necessita la teva confirmació",
        "en": "The agent needs your confirmation",
        "es": "El agente necesita tu confirmación",
        "fr": "L'agent attend votre confirmation",
    },
    "agent.approval.body": {
        "ca": "Hi ha una acció pendent d'aprovació: {summary}",
        "en": "An action is waiting for your approval: {summary}",
        "es": "Hay una acción pendiente de aprobación: {summary}",
        "fr": "Une action attend votre approbation : {summary}",
    },
    "mail.no_subject": {
        "ca": "(Sense assumpte)", "en": "(No subject)", "es": "(Sin asunto)", "fr": "(Sans objet)",
    },
    "mail.new.title": {
        "ca": "Nou correu a {account}",
        "en": "New email in {account}",
        "es": "Nuevo correo en {account}",
        "fr": "Nouvel e-mail dans {account}",
    },
    "mail.new.body": {
        "ca": "Has rebut un missatge nou a la safata d'entrada.",
        "en": "You received a new message in your inbox.",
        "es": "Has recibido un mensaje nuevo en tu bandeja de entrada.",
        "fr": "Vous avez reçu un nouveau message dans votre boîte de réception.",
    },
    "test.title": {
        "ca": "Notificació de prova de Gnosi",
        "en": "Gnosi test notification",
        "es": "Notificación de prueba de Gnosi",
        "fr": "Notification de test Gnosi",
    },
    "test.body": {
        "ca": "Les notificacions natives funcionen correctament en aquest dispositiu.",
        "en": "Native notifications are working properly on this device.",
        "es": "Las notificaciones nativas funcionan correctamente en este dispositivo.",
        "fr": "Les notifications natives fonctionnent correctement sur cet appareil.",
    },
    "llm_wiki.default_resource": {
        "ca": "Recurs",
        "en": "Resource",
        "es": "Recurso",
        "fr": "Ressource",
    },
    "llm_wiki.done.title": {
        "ca": "Processament completat: {title}",
        "en": "Processing completed: {title}",
        "es": "Procesamiento completado: {title}",
        "fr": "Traitement terminé : {title}",
    },
    "llm_wiki.done.body": {
        "ca": "Les notes del recurs ja s'han desat al cervell.",
        "en": "The resource notes have been saved to the Brain.",
        "es": "Las notas del recurso ya se han guardado en el cerebro.",
        "fr": "Les notes de la ressource ont été enregistrées dans le cerveau.",
    },
    "llm_wiki.warnings.title": {
        "ca": "Processament amb observacions: {title}",
        "en": "Processing finished with observations: {title}",
        "es": "Procesamiento con observaciones: {title}",
        "fr": "Traitement avec observations : {title}",
    },
    "llm_wiki.warnings.body": {
        "ca": "El recurs ha acabat, però requereix revisió.",
        "en": "The resource finished, but requires review.",
        "es": "El recurso ha terminado, pero requiere revisión.",
        "fr": "La ressource est terminée, mais nécessite une vérification.",
    },
    "llm_wiki.budget_paused.title": {
        "ca": "Processament en pausa: {title}",
        "en": "Processing paused: {title}",
        "es": "Procesamiento en pausa: {title}",
        "fr": "Traitement en pause : {title}",
    },
    "llm_wiki.budget_paused.body": {
        "ca": "Cal revisar el pressupost per continuar processant aquest recurs.",
        "en": "Review the budget to continue processing this resource.",
        "es": "Es necesario revisar el presupuesto para continuar procesando este recurso.",
        "fr": "Vérifiez le budget pour continuer le traitement de cette ressource.",
    },
    "llm_wiki.attention.title": {
        "ca": "El processament requereix atenció: {title}",
        "en": "Processing needs attention: {title}",
        "es": "El procesamiento requiere atención: {title}",
        "fr": "Le traitement nécessite votre attention : {title}",
    },
    "llm_wiki.attention.body": {
        "ca": "S'ha aturat el processament del recurs. Obre'l per revisar-lo.",
        "en": "Resource processing stopped. Open it to review.",
        "es": "Se ha detenido el procesamiento del recurso. Ábrelo para revisarlo.",
        "fr": "Le traitement de la ressource s'est arrêté. Ouvrez-la pour la vérifier.",
    },
}


def resolve_language(language: str | None = None) -> str:
    """Resolve a 2-letter supported UI language code."""
    if language:
        code = language.strip().lower()[:2]
        if code in _SUPPORTED:
            return code
    try:
        from backend.config.app_config import load_params

        cfg = load_params(strict_env=False)
        settings = getattr(cfg, "settings", None)
        raw_lang = settings.get("language") if isinstance(settings, dict) else None
        configured = str(raw_lang or "ca")
        code = configured.strip().lower()[:2]
        if code in _SUPPORTED:
            return code
    except Exception:  # noqa: BLE001 - config lookup never breaks notifications
        pass
    return "ca"


_SCHEDULER_TASK_LABELS: dict[str, dict[str, str]] = {
    "refresh_model_parameters": {
        "ca": "Actualització de models d'IA",
        "en": "AI model metadata refresh",
        "es": "Actualización de modelos de IA",
        "fr": "Mise à jour des modèles d'IA",
    },
    "fetch_feeds": {
        "ca": "Actualització de feeds",
        "en": "Feed refresh",
        "es": "Actualización de feeds",
        "fr": "Mise à jour des flux",
    },
    "fetch_newsletters": {
        "ca": "Butlletins de correu",
        "en": "Newsletters",
        "es": "Boletines de correo",
        "fr": "Newsletters",
    },
    "generate_podcast": {
        "ca": "Generació del podcast",
        "en": "Podcast generation",
        "es": "Generación del pódcast",
        "fr": "Génération du podcast",
    },
    "system_maintenance": {
        "ca": "Manteniment del sistema",
        "en": "System maintenance",
        "es": "Mantenimiento del sistema",
        "fr": "Maintenance du système",
    },
    "llm_wiki_maintenance": {
        "ca": "Manteniment del cervell",
        "en": "Brain maintenance",
        "es": "Mantenimiento del cerebro",
        "fr": "Maintenance du cerveau",
    },
    "academic_repository_sync": {
        "ca": "Sincronització acadèmica",
        "en": "Academic sync",
        "es": "Sincronización académica",
        "fr": "Synchronisation académique",
    },
    "academic_review_updates": {
        "ca": "Actualització de revisions",
        "en": "Review updates",
        "es": "Actualización de revisiones",
        "fr": "Mise à jour des revues",
    },
    "update_analytics": {
        "ca": "Actualització d'estadístiques",
        "en": "Statistics update",
        "es": "Actualización de estadísticas",
        "fr": "Mise à jour des statistiques",
    },
    "suggest_connections": {
        "ca": "Suggeriments de connexions",
        "en": "Connection suggestions",
        "es": "Sugerencias de conexiones",
        "fr": "Suggestions de connexions",
    },
    "fetch_calendar": {
        "ca": "Sincronització del calendari",
        "en": "Calendar sync",
        "es": "Sincronización del calendario",
        "fr": "Synchronisation du calendrier",
    },
    "fetch_mail": {
        "ca": "Sincronització del correu",
        "en": "Mail sync",
        "es": "Sincronización del correo",
        "fr": "Synchronisation de la messagerie",
    },
    "fetch_contacts": {
        "ca": "Sincronització de contactes",
        "en": "Contacts sync",
        "es": "Sincronización de contactos",
        "fr": "Synchronisation des contacts",
    },
    "update_memories": {
        "ca": "Actualització de memòria",
        "en": "Memory update",
        "es": "Actualización de memoria",
        "fr": "Mise à jour de la mémoire",
    },
    "purge_trash": {
        "ca": "Neteja de la paperera",
        "en": "Trash cleanup",
        "es": "Limpieza de la papelera",
        "fr": "Nettoyage de la corbeille",
    },
    "publish_scheduled_social": {
        "ca": "Publicacions programades",
        "en": "Scheduled posts",
        "es": "Publicaciones programadas",
        "fr": "Publications programmées",
    },
    "materialize_view_snapshots": {
        "ca": "Còpia de vistes",
        "en": "View snapshots",
        "es": "Copia de vistas",
        "fr": "Instantanés de vues",
    },
    "meeting_reminders": {
        "ca": "Recordatoris de reunions",
        "en": "Meeting reminders",
        "es": "Recordatorios de reuniones",
        "fr": "Rappels de réunions",
    },
    "calendar_appointment_alerts": {
        "ca": "Recordatoris de cites",
        "en": "Appointment reminders",
        "es": "Recordatorios de citas",
        "fr": "Rappels de rendez-vous",
    },
    "task_reminders": {
        "ca": "Recordatoris de tasques",
        "en": "Task reminders",
        "es": "Recordatorios de tareas",
        "fr": "Rappels de tâches",
    },
    "run_capability_automations": {
        "ca": "Automatitzacions",
        "en": "Automations",
        "es": "Automatizaciones",
        "fr": "Automatisations",
    },
}


def scheduler_task_label(task_name: str, *, language: str | None = None) -> str:
    """Return a clear, localized user-facing label for a scheduled task."""
    lang = resolve_language(language)
    variants = _SCHEDULER_TASK_LABELS.get(task_name)
    if variants:
        return variants.get(lang) or variants.get("en") or task_name.replace("_", " ").capitalize()
    return task_name.replace("_", " ").capitalize()


def notification_text(key: str, *, language: str | None = None, **kwargs: object) -> str:
    """Format a localized notification string with safe fallback to English."""
    lang = resolve_language(language)
    variants = _MESSAGES.get(key, {})
    template = variants.get(lang) or variants.get("en") or key
    try:
        return template.format(**kwargs)
    except (KeyError, ValueError):
        return template
