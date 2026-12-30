# Utiliser courrier, calendrier et contacts

Connectez les comptes nécessaires et identifiez la source propriétaire de chaque message, événement ou contact.

## Avant de commencer {#before-you-begin}

Activez Courrier, Calendrier et Contacts selon vos besoins. Les comptes externes nécessitent des identifiants ou une autorisation ; événements et contacts locaux ne nécessitent pas de cloud.

## Étapes {#steps}

1. Dans les intégrations, ajoutez le compte et testez la connexion. Le courrier utilise IMAP/SMTP ; les calendriers Google Calendar ou CalDAV ; les contacts Google ou CardDAV, en plus des entrées locales.

2. Ouvrez Courrier et choisissez compte et dossier. Lisez un message et préparez un brouillon ; vérifiez destinataires et pièces jointes avant l’envoi.

3. Ouvrez Calendrier et sélectionnez les sources visibles. Créez un événement dans le calendrier local ou externe prévu et vérifiez fuseau horaire, début, fin et récurrence.

4. Ouvrez Contacts et créez un contact local fictif ou synchronisez une source autorisée. Vérifiez l’origine avant de modifier les données du fournisseur.

5. Utilisez une suggestion de contact dans un brouillon ou un champ de participants et vérifiez l’adresse : des noms similaires peuvent désigner des personnes différentes.

6. Pour enregistrer des réunions, activez la fonction correspondante et accordez les permissions du dispositif. Transcription et notes générées nécessitent leurs services configurés.

## Lire un message et réagir {#read-and-react}

La barre adaptative, les réactions et le nouvel affichage des lettres d’information dépendent de la version de Gnosi installée. Si le sélecteur de réactions ne s’affiche pas, vous pouvez rédiger une réponse au message.

Masquez un compte dans la barre latérale pour filtrer la boîte de réception. Il reste synchronisé et disponible pour l’envoi. Naviguez avec ↑ et ↓. Appuyez sur Entrée ou cliquez dans le corps du message pour le faire défiler avec les flèches. ⌘Entrée ouvre le message dans une nouvelle fenêtre. Échap ferme le lecteur et replace le focus sur la liste. Gérez les images externes et les expéditeurs autorisés dans les réglages du courrier. Dans Apparence, choisissez pour les messages HTML le thème de l’application ou un fond toujours clair ou sombre.

Pour agrandir l’espace de lecture d’une lettre d’information, élargissez la fenêtre de Gnosi ou masquez la barre latérale des boîtes aux lettres. Les tableaux et les images s’adaptent à l’espace disponible et les petits logos conservent la limite de taille définie par l’expéditeur.

Dans une fenêtre étroite, ouvrez **Plus** pour accéder aux actions restantes. Ouvrez le sélecteur de réactions sur le message voulu dans la conversation. **Choisir un emoji l’envoie immédiatement à l’expéditeur de ce message.** La réaction peut lui parvenir par courriel. Fermez le sélecteur sans rien choisir pour annuler. En cas de doute sur l’expéditeur, préparez un brouillon et vérifiez l’adresse.

## Avant de renvoyer {#delivery}

Si seules certaines adresses ont été refusées, Gnosi conserve le brouillon et les pièces jointes. Vérifiez les destinataires acceptés et refusés. Réessayez uniquement pour les adresses refusées. En cas de doute, notamment si Gmail n’a pas pu confirmer la copie, consultez les **Messages envoyés** du compte utilisé et attendez la fin de l’envoi en cours. Un nouvel envoi peut créer des doublons.

## Rappels et temps de trajet {#reminders-travel}

Les nouveaux rendez-vous comportent des rappels 120 et 10 minutes à l’avance. Modifiez-les ou désactivez-les dans **Paramètres → Comptes → Calendrier**. Les rendez-vous existants conservent leurs réglages. Modifiez un rendez-vous pour ajouter jusqu’à cinq alertes ou toutes les retirer. Les alertes locales nécessitent un planificateur actif.

Pour les rendez-vous du Vault et de Google, indiquez séparément les temps de trajet aller et retour. Pour les nouveaux rendez-vous Google avec horaires et sans répétition, Google peut afficher deux créneaux privés occupés, sans invités. Gnosi affiche un seul rendez-vous. Modifiez-le dans Gnosi pour ajuster les créneaux.

## Coordonnées multiples {#contact-fields}

Modifiez le contact et ajoutez une ligne par téléphone, courriel ou adresse. Identifiez les entrées et vérifiez l’adresse principale avant l’envoi. Regroupez les contacts par étiquette. Vérifiez la source avant la synchronisation. Les données locales absentes chez le fournisseur sont conservées.

## Résultat attendu {#expected-result}

Vous retrouvez le courrier d’un compte, un événement dans le calendrier prévu et un contact d’origine connue.

## En cas de problème {#troubleshooting}

Si des données manquent, vérifiez autorisation et filtres. Masquer un événement ne le supprime pas chez le fournisseur. Évitez de reconnecter les comptes ou de renvoyer un message tant que l’opération précédente reste incertaine.

## Guides associés {#related-guides}

- [Activer les extensions, connecter et automatiser](integrations-automations.md)
- [Questions fréquentes et récupération](troubleshooting.md)

## Écriture CalDAV et visioconférences <span id="ecriture-caldav-et-visioconferences" data-learn-alias=""></span> {#caldav-writes-and-video-calls}

Les calendriers CalDAV modifiables, dont iCloud, permettent de créer, modifier et supprimer des événements individuels. Les modifications conservent l'UID, les fuseaux horaires, les dates de journée entière et les propriétés iCalendar non modifiées. L'ETag du fournisseur évite d'écraser une modification simultanée ; actualisez l'événement en cas de conflit. Les séries récurrentes CalDAV restent en lecture seule dans Gnosi.

Si le fournisseur transmet un lien vidéo, ouvrez le rendez-vous et choisissez **Rejoindre la visioconférence**. Le lien s'ouvre dans le navigateur.

## Disponibilité et réservations publiques <span id="disponibilite-et-reservations-publiques" data-learn-alias=""></span> {#availability-and-public-bookings}

Ouvrez **Disponibilité** dans le panneau latéral du calendrier. Sélectionnez tous les calendriers qui doivent bloquer les réservations, y compris les événements locaux et les calendriers de plusieurs comptes. Configurez le fuseau horaire, les jours et heures ouvrés, la durée, la marge, le préavis et l'horizon. Consultez les créneaux, choisissez un calendrier de destination parmi ceux sélectionnés et créez un lien. Vous pouvez copier et révoquer les liens publiés.

Les visiteurs choisissent un créneau et saisissent leur nom et leur courriel. Gnosi vérifie à nouveau la disponibilité avant de créer le rendez-vous. Si un calendrier ne peut pas être consulté, les réservations sont suspendues. Si le résultat d'une écriture est incertain, le créneau reste bloqué et la réservation est en attente ; vérifiez le calendrier de destination avant d'en créer une autre. Les comptes externes sont réservés au propriétaire de l'espace personnel pour les réservations publiques.

Les destinataires doivent pouvoir accéder au serveur web de Gnosi. Une adresse localhost ou de bureau fonctionne seulement sur cet appareil ; créer un lien ne publie ni n'expose l'installation.
