"""Localized user-facing templates for backend-generated notifications."""

from __future__ import annotations

_SUPPORTED = ("ca", "en", "es", "fr")

_MESSAGES: dict[str, dict[str, str]] = {
    "scheduler.finished.title": {
        "ca": "Tasca finalitzada: {task}",
        "en": "Task finished: {task}",
        "es": "Tarea finalizada: {task}",
        "fr": "Tâche terminée : {task}",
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


def notification_text(key: str, *, language: str | None = None, **kwargs: object) -> str:
    """Format a localized notification string with safe fallback to English."""
    lang = resolve_language(language)
    variants = _MESSAGES.get(key, {})
    template = variants.get(lang) or variants.get("en") or key
    try:
        return template.format(**kwargs)
    except (KeyError, ValueError):
        return template
