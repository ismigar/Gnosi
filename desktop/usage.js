const fs = require('node:fs');
const path = require('node:path');
const { randomUUID } = require('node:crypto');

const endpoint = 'https://gnosi-growth-dashboard.gnosi-ismigar-growth.workers.dev/api/usage/gnosi';
const copy = {
  ca: ['Estadístiques d’ús…', 'Vols compartir estadístiques d’ús?', 'Comparteix', 'Cancel·la',
    'Gnosi envia un identificador aleatori persistent d’aquesta instal·lació, la versió, el sistema operatiu i el tipus d’activitat (alta, ús diari o actualització). Les dades pseudònimes es conserven 90 dies. No s’envien documents. Pots desactivar-ho des d’aquest menú.',
    'Les estadístiques d’ús estan activades.', 'Desactiva', 'No s’ha pogut desar la preferència.'],
  en: ['Usage statistics…', 'Share usage statistics?', 'Share', 'Cancel',
    'Gnosi sends a persistent random installation ID, app version, operating system and activity type (opt-in, daily use or update). Pseudonymous data is kept for 90 days. No documents are sent. You can turn sharing off in this menu.',
    'Usage statistics are enabled.', 'Turn off', 'Could not save your preference.'],
  es: ['Estadísticas de uso…', '¿Compartir estadísticas de uso?', 'Compartir', 'Cancelar',
    'Gnosi envía un identificador aleatorio persistente de esta instalación, la versión, el sistema operativo y el tipo de actividad (alta, uso diario o actualización). Los datos seudónimos se conservan 90 días. No se envían documentos. Puedes desactivarlo en este menú.',
    'Las estadísticas de uso están activadas.', 'Desactivar', 'No se ha podido guardar la preferencia.'],
  fr: ['Statistiques d’utilisation…', 'Partager les statistiques d’utilisation ?', 'Partager', 'Annuler',
    'Gnosi envoie un identifiant aléatoire persistant de cette installation, la version, le système et le type d’activité (inscription, utilisation quotidienne ou mise à jour). Les données pseudonymisées sont conservées 90 jours. Aucun document n’est envoyé. Vous pouvez désactiver le partage dans ce menu.',
    'Les statistiques d’utilisation sont activées.', 'Désactiver', 'Impossible d’enregistrer la préférence.'],
};

function createUsage({ directory, version, platform, dialog, send = fetch, now = () => new Date() }) {
  const file = path.join(directory, 'usage-consent-v1.json');
  let state;
  try {
    const saved = JSON.parse(fs.readFileSync(file, 'utf8'));
    if (saved?.consent === true && typeof saved.id === 'string'
      && /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/.test(saved.id)) {
      state = saved;
    }
  } catch { /* Missing or unreadable preferences never imply consent. */ }

  function save(next) {
    const temp = file + '.' + randomUUID();
    try {
      fs.writeFileSync(temp, JSON.stringify(next), { mode: 0o600, flag: 'wx' });
      fs.renameSync(temp, file);
      state = next;
    } finally {
      fs.rmSync(temp, { force: true });
    }
  }

  let pending;
  let retryAfter = 0;
  async function report() {
    if (!state || pending) return;
    const timestamp = now();
    if (timestamp.getTime() < retryAfter) return;
    const day = timestamp.toISOString().slice(0, 10);
    if (state.day === day && state.version === version) return;
    const kind = !state.version ? 'start' : state.version === version ? 'active' : 'update';
    const current = new AbortController();
    pending = current;
    retryAfter = timestamp.getTime() + 15 * 60 * 1000;
    try {
      const result = await send(endpoint, {
        method: 'POST', credentials: 'omit', redirect: 'error',
        signal: AbortSignal.any([current.signal, AbortSignal.timeout(8000)]),
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: state.id, version, platform, kind }),
      });
      if (result.ok && pending === current) {
        save({ ...state, version, day });
        retryAfter = 0;
      }
    } catch { /* Retry on a subsequent foreground session. */ }
    finally { if (pending === current) pending = undefined; }
  }

  function menu(locale) {
    const language = String(locale).toLowerCase().split(/[-_]/)[0];
    const [label, ask, share, cancel, detail, enabled, stop, error] =
      Object.hasOwn(copy, language) ? copy[language] : copy.en;
    return { label, click() {
      const response = dialog.showMessageBoxSync({
        type: 'question', message: state ? enabled : ask, detail,
        buttons: [cancel, state ? stop : share], defaultId: 0, cancelId: 0,
      });
      if (response !== 1) return;
      try {
        if (state) {
          pending?.abort();
          pending = undefined;
          retryAfter = 0;
          fs.rmSync(file, { force: true });
          state = undefined;
        } else {
          save({ consent: true, id: randomUUID() });
          void report();
        }
      } catch { dialog.showErrorBox(label, error); }
    } };
  }
  return { menu, report };
}

module.exports = { createUsage };
