# Use mail, calendar and contacts

Connect the accounts you need and keep track of which source owns each message, event or contact.

## Before you begin {#before-you-begin}

Activate Mail, Calendar and Contacts as needed. External accounts need configured credentials or authorization; local events and contacts do not require a cloud account.

## Steps {#steps}

1. In integration settings, add the appropriate account and test the connection. Mail uses IMAP/SMTP; calendars support Google Calendar or CalDAV; contacts support Google or CardDAV alongside local entries.

2. Open Mail and choose the account and folder. Open a message; compose a draft, check recipients and attachments, and send only when it is ready.

3. Open Calendar and select the calendars to display. Create an example event in the intended local or external calendar; check time zone, start, end and recurrence before saving.

4. Open Contacts and create a fictional local contact or synchronize an authorized source. Check the source before editing provider-owned details.

5. Use a contact suggestion in a draft or attendee field and verify the chosen address. A similar display name does not guarantee the same recipient.

6. For meeting recording, enable the relevant feature and grant the required device permissions. Transcription and generated meeting notes need their configured services.

## Read and react to a message {#read-and-react}

The adaptive toolbar, reactions and improved newsletter layout depend on your version of Gnosi. If you don’t see the reaction picker, you can draft a reply instead.

Hide an account in the sidebar to filter the mailbox. It keeps syncing and remains available for sending. Use ↑ and ↓ to browse. Press Enter or click the message body to scroll with the arrow keys. ⌘Enter opens the message in a new window. Esc closes the reader and returns focus to the list. Manage external images and trusted senders in mail settings. In Appearance, choose whether HTML messages follow the app theme or always use a light or dark background.

To give a newsletter more room, widen the Gnosi window or hide the mailbox sidebar. Tables and images adapt to the available width while small logos retain the sender’s size limit.

In a narrow window, look under **More** for actions that do not fit. Open the reaction picker on the specific message in the thread. **Choosing an emoji sends it immediately to that message’s sender.** They may receive an email. Close the picker without choosing to cancel. If you cannot identify a single sender, use a draft and verify the address.

## Before sending again {#delivery}

If only some addresses were refused, Gnosi keeps the draft and attachments. Check the accepted and rejected recipients. Retry only the rejected addresses. If delivery is uncertain, including when Gmail could not confirm a sent copy, inspect **Sent** for the sending account and wait for any active submission to finish. Sending again can create duplicates.

## Reminders and travel time {#reminders-travel}

New appointments start with reminders 120 and 10 minutes beforehand. Change or disable the defaults in **Settings → Accounts → Calendar**. Existing events keep their settings. Edit a particular appointment to set up to five alerts or remove them all. Local reminders need the scheduler to be running.

For Vault and Google appointments enter separate travel times before and after the event. On new timed, non-recurring Google events, these can appear in Google as two private busy blocks without guests. Gnosi shows one appointment. Update it in Gnosi to adjust the blocks.

## Multiple contact details {#contact-fields}

Edit a contact and add a separate row for each phone number, email or address. Label the entries and check the primary address before sending. Use tags to group contacts. Check the source before syncing. Local details are retained when the provider does not supply them.

## Expected result {#expected-result}

You can find an account’s mail, an event in the intended calendar and a contact with a known source.

## If something goes wrong {#troubleshooting}

If data is absent, check account authorization and source filters. Hiding a calendar event does not delete it at the provider. Do not reconnect accounts repeatedly or resend mail while its previous operation is still unresolved.

## Related guides {#related-guides}

- [Enable plugins, connect services and automate](integrations-automations.md)
- [Frequently asked questions and recovery](troubleshooting.md)

## CalDAV writes and video calls {#caldav-writes-and-video-calls}

Writable CalDAV calendars, including iCloud, support creating, editing and deleting individual events. Updates preserve the resource UID, time zones, all-day dates and untouched iCalendar properties. The provider's ETag prevents overwriting a concurrent change; refresh a conflicting event before editing again. Recurring CalDAV resources remain read-only in Gnosi.

When a provider supplies a video link, open the appointment and choose **Join video call**. The link opens in your browser.

## Availability and public bookings {#availability-and-public-bookings}

Open **Availability** in the calendar side panel. Select every calendar that should block bookings, including local Gnosi events and calendars from multiple accounts. Set the time zone, working days and hours, duration, buffer, notice and booking horizon. Check availability, then choose a destination among the selected calendars and create a booking link. You can copy and revoke published links.

Visitors choose an available slot and enter their name and email. Gnosi checks availability again before creating the event. If a selected calendar cannot be checked, bookings stop until it is available. If a provider write has an uncertain result, the slot stays reserved and the visitor sees a pending result; verify the destination calendar before making another reservation. External accounts are available for public booking only to the personal workspace owner.

A public link requires your Gnosi web server to be reachable by its recipients. A localhost or desktop address only works on that device; creating a link does not host or expose your installation.
