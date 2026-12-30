"""IMAP server mutation operations."""

from __future__ import annotations

import email
import email.utils
import imaplib
import logging
import re
import time
from typing import Any, NamedTuple, Optional

from backend.domains.mail.sync.inbox_moves import transfer
from backend.domains.mail.sync.imap_core import ImapMailSyncCore
from backend.domains.mail.repositories.vault import resident_messages
from backend.utils.metadata_io import read_vault_text
from backend.domains.mail.sync.imap_protocol import (
    _TYPE_FOLDER_PREFERENCE,
    _decode_str,
    _discover_folders,
    _imap_name,
)

log = logging.getLogger(__name__)


class DraftAppendReceipt(NamedTuple):
    uid: str | None
    previous_retained: bool


def _confirmed_flag(data: Any, uid: str, is_read: bool) -> bool:
    # IMAP may supply unsolicited FETCH events for other UIDs.
    for item in reversed(data or []):
        if not isinstance(item, bytes):
            continue
        target = re.search(rb"\bUID\s+(\d+)\b", item, re.I)
        flags = re.search(rb"\bFLAGS\s+\(([^)]*)\)", item, re.I)
        if target and flags and target.group(1) == uid.encode("ascii"):
            return (b"\\seen" in flags.group(1).lower().split()) == is_read
    return False


def _remove_draft_copy(imap: Any, folder: str, uid: str, message_id: str) -> bool:
    """Only retire an exact Gnosi-created draft, never expunge a mailbox."""
    if not _supports_uid_expunge(imap) or not re.fullmatch(r"[1-9][0-9]{0,9}", uid):
        return False
    if not re.fullmatch(r"gnosi-draft-[a-f0-9]{32}@gnosi.invalid", message_id):
        return False
    status, _ = imap.select(_imap_name(folder))
    if status != "OK":
        return False
    raw_uid = uid.encode("ascii")
    status, data = imap.uid("fetch", raw_uid, "(UID FLAGS BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")
    if status != "OK" or not data:
        return False
    if data == [None]:
        return True  # Already gone.
    parts = [part for part in data if isinstance(part, tuple)]
    if len(parts) != 1:
        return False
    metadata, header = parts[0]
    # The server may put UID and FLAGS after the header literal.
    tail = data.index(parts[0]) + 1
    if tail < len(data) and isinstance(data[tail], bytes):
        metadata += b" " + data[tail]
    if not re.search(rb"\bUID " + raw_uid + rb"\b", metadata, re.I):
        return False
    if not re.search(rb"FLAGS \([^)]*\\Draft\b", metadata, re.I):
        return False
    if email.message_from_bytes(header).get("Message-ID") != f"<{message_id}>":
        return False
    status, _ = imap.uid("store", raw_uid, "+FLAGS", "\\Deleted")
    if status != "OK":
        return False
    status, _ = imap.uid("expunge", raw_uid)
    return bool(status == "OK")


def _append_uid(data: Any) -> str | None:
    if not data or not isinstance(data[0], bytes):
        return None
    match = re.search(
        r"\[APPENDUID\s+\d+\s+(\d+)\]",
        data[0].decode("utf-8", errors="replace"),
    )
    return match.group(1) if match else None


def _supports_uid_expunge(imap: Any) -> bool:
    capabilities = {
        value.decode().upper() if isinstance(value, bytes) else str(value).upper()
        for value in getattr(imap, "capabilities", ())
    }
    return not {"UIDPLUS", "IMAP4REV2"}.isdisjoint(capabilities)


class ImapMailMutationService(ImapMailSyncCore):
    def _move_on_server(self: Any, imap: Any, uid: str, from_folder: str, to_folder: str, account: str = "") -> bool:
        """Move one UID without expunging unrelated messages in its mailbox."""
        if not isinstance(uid, str) or not re.fullmatch(r"[0-9]{1,10}", uid) or not 0 < int(uid) <= 0xFFFFFFFF:
            return False
        try:
            status, _ = imap.select(_imap_name(from_folder))
            if status != "OK":
                return False
            uid_b = str(int(uid)).encode("ascii")

            # Try MOVE extension first (faster)
            try:
                status, _ = transfer(imap, "MOVE", uid_b, _imap_name(to_folder), account)
                if status == "OK":
                    return True
            except Exception:
                pass

            # A mailbox-wide EXPUNGE could delete messages flagged by another
            # client. Reject unsupported cleanup before copying anything.
            if not _supports_uid_expunge(imap):
                return False
            status, _ = transfer(imap, "copy", uid_b, _imap_name(to_folder), account)
            if status != "OK":
                log.error(f"[IMAP] COPY failed from {from_folder} to {to_folder} for UID {uid}")
                return False
            status, _ = imap.uid("store", uid_b, "+FLAGS", "\\Deleted")
            if status != "OK":
                return False
            status, _ = imap.uid("expunge", uid_b)
            return bool(status == "OK")
        except Exception as e:
            log.error(f"[IMAP] Error moving UID {uid} from {from_folder} to {to_folder}: {e}")
            return False

    def _find_server_folder(self: Any, imap: Any, target_type: str) -> Optional[str]:
        """Find the actual folder name for a given target type (Deleted/Archived)."""
        folders = _discover_folders(imap, strict=True)
        capabilities = {value.decode().upper() if isinstance(value, bytes) else str(value).upper() for value in getattr(imap, "capabilities", ())}
        if target_type == "Archived" and "X-GM-EXT-1" in capabilities:
            return next((name for name, kind in folders if kind == "All"), None)
        for name, ftype in folders:
            if ftype == target_type:
                return name
        if target_type == "Archived":
            all_mail = next((name for name, kind in folders if kind == "All"), None)
            if all_mail:
                return all_mail
        # Fallback: try preference list by name
        for candidate in _TYPE_FOLDER_PREFERENCE.get(target_type, []):
            try:
                st, _ = imap.select(_imap_name(candidate), readonly=True)
                if st == "OK":
                    return candidate
            except Exception:
                pass
        return None

    def list_folders(self: Any, email_account: str) -> list[dict[str, Any]]:
        """Return available folders for an account as [{name, type}]."""
        with self._connect(email_account) as imap:
            if imap is None:
                return []
            return [{"name": n, "type": t} for n, t in _discover_folders(imap)]

    def list_all_raw_folders(self: Any, email_account: str) -> list[str]:
        """Return ALL folder names from the IMAP server, without type filtering."""
        with self._connect(email_account) as imap:
            if imap is None:
                return []
            status, folder_list = imap.list()
            if status != "OK":
                return []
            names = []
            for raw in folder_list:
                line = raw.decode() if isinstance(raw, bytes) else raw
                parts = line.split('"')
                if len(parts) < 3:
                    continue
                name = parts[-2] if parts[-1].strip() == "" else parts[-1]
                name = name.strip().strip('"')
                if name:
                    names.append(name)
            log.info(f"[IMAP] All folders for {email_account}: {names}")
            return names

    def move_message(self: Any, email_account: str, message_id: str, target_folder: str) -> bool:
        """Move a message to any folder on the IMAP server and update vault."""
        vault_file = self._find_vault_file(message_id)
        if not vault_file:
            return False

        meta = self._parse_meta(read_vault_text(vault_file, root=self.mail_folder.parent))
        uid = meta.get("imap_uid")
        from_folder = meta.get("imap_folder")

        if not uid or not from_folder:
            log.warning(
                f"[IMAP] Message {message_id} has no UID or folder; cannot move it on the server"
            )
            return False

        if from_folder.lower() == target_folder.lower():
            return True

        with self._connect(email_account) as imap:
            if imap is None:
                return False

            # Verify target folder exists
            folders = _discover_folders(imap)
            folder_names = [n for n, _ in folders]
            if target_folder not in folder_names:
                log.error(f"[IMAP] Destination folder not found: {target_folder}")
                return False

            target_type = next((t for n, t in folders if n == target_folder), "Received")

            ok = self._move_on_server(imap, uid, from_folder, target_folder, email_account)
            if not ok:
                return False

            # Update vault metadata to reflect new folder/type
            type_map = {
                "Received": "Received",
                "Sent": "Sent",
                "Draft": "Draft",
                "Spam": "Spam",
                "Deleted": "Deleted",
                "Archived": "Received",
            }
            updates = {
                "imap_folder": target_folder,
                "type": type_map.get(target_type, "Received"),
                "archived": target_type in ("Archived", "Custom"),
                "spam": target_type == "Spam",
            }
            # After MOVE the destination server assigns a new UID. Recover it
            # by searching the destination folder with the original Message-ID.
            new_uid = self._lookup_uid_by_message_id(imap, target_folder, message_id)
            updates["imap_uid"] = new_uid if new_uid else ""
            if not new_uid:
                log.warning(
                    f"[IMAP] Could not recover the new UID in {target_folder} "
                    f"for Message-ID {message_id}; a later reconciliation will reassign it."
                )
            self._update_vault_file(vault_file, updates)
            log.info(f"[IMAP] Message {message_id} moved from {from_folder} to {target_folder}")
        return True

    def _lookup_uid_by_message_id(
        self: Any, imap: Any, folder_name: str, message_id: str
    ) -> Optional[str]:
        """Look up the IMAP UID of a message in a folder by its RFC822 Message-ID.

        Used after a MOVE to recover the new UID assigned by the destination
        server within the same IMAP transaction. Returns None on failure.
        """
        try:
            status, _ = imap.select(_imap_name(folder_name))
            if status != "OK":
                return None
            # Build the full <Message-ID> header value (with angle brackets if missing)
            mid = message_id
            if not mid.startswith("<"):
                mid = f"<{mid}>"
            status, data = imap.uid("search", None, "HEADER", "Message-ID", _imap_name(mid))
            if status != "OK" or not data or not data[0]:
                return None
            uids = data[0].split()
            if not uids:
                return None
            # Return the highest UID (most recent match) decoded as string
            last = uids[-1]
            return last.decode() if isinstance(last, bytes) else str(last)
        except Exception as e:
            log.debug(
                f"[IMAP] Error looking up UID by Message-ID {message_id} in {folder_name}: {e}"
            )
            return None

    def move_message_by_uid(
        self: Any, email_account: str, uid: str, from_folder: str, target_folder: str
    ) -> bool:
        """Move a message directly by UID and folder (no vault lookup required)."""
        if from_folder.lower() == target_folder.lower():
            return True
        with self._connect(email_account) as imap:
            if imap is None:
                return False
            folders = _discover_folders(imap)
            folder_names = [n for n, _ in folders]
            if target_folder not in folder_names:
                log.error(f"[IMAP] Destination folder not found: {target_folder}")
                return False
            ok = self._move_on_server(imap, uid, from_folder, target_folder, email_account)
            if ok:
                log.info(f"[IMAP] Message UID {uid} moved from {from_folder} to {target_folder}")
            return bool(ok)

    def trash_message(
        self: Any, email_account: str, message_id: str, imap_folder: Optional[str] | None = None
    ) -> bool:
        """Move message to Trash on server and update vault."""
        vault_file = self._find_vault_file(message_id, email_account=email_account)
        internet_message_id = message_id

        if vault_file:
            meta = self._parse_meta(read_vault_text(vault_file, root=self.mail_folder.parent))
            uid = meta.get("imap_uid")
            from_folder = meta.get("imap_folder") or imap_folder
            internet_message_id = meta.get("internet_message_id") or message_id
        else:
            # Hybrid message (not in the vault): extract UID from the imap_ prefix
            raw = message_id[5:] if message_id.startswith("imap_") else message_id
            if not re.fullmatch(r"[0-9]{1,10}", raw):
                return False
            uid = raw
            from_folder = imap_folder

        if not uid or not from_folder:
            log.warning(
                f"[IMAP] Message {message_id} has no UID or folder; cannot move it on the server"
            )
            return False

        with self._connect(email_account) as imap:
            if imap is None:
                return False
            to_folder = self._find_server_folder(imap, "Deleted")
            if not to_folder:
                log.warning(f"[IMAP] Trash folder not found for {email_account}")
                return False
            already_in_trash = from_folder == to_folder
            if not already_in_trash and not self._move_on_server(imap, str(uid), from_folder, to_folder):
                return False
            if vault_file:
                new_uid = str(uid) if already_in_trash else self._lookup_uid_by_message_id(imap, to_folder, internet_message_id)
                self._update_vault_file(vault_file, {
                    "type": "Deleted", "archived": True,
                    "imap_folder": to_folder, "imap_uid": new_uid or "",
                })
                log.info(f"[IMAP] Message {message_id} moved to {to_folder}")
        return True

    def archive_message(
        self: Any, email_account: str, message_id: str, imap_folder: Optional[str] | None = None
    ) -> bool:
        """Move message to Archive on server and update vault."""
        vault_file = self._find_vault_file(message_id, email_account=email_account)
        internet_message_id = message_id

        if vault_file:
            meta = self._parse_meta(read_vault_text(vault_file, root=self.mail_folder.parent))
            uid = meta.get("imap_uid")
            from_folder = meta.get("imap_folder") or imap_folder
            internet_message_id = meta.get("internet_message_id") or message_id
        else:
            raw = message_id[5:] if message_id.startswith("imap_") else message_id
            if not raw.isdigit():
                return False
            uid = raw
            from_folder = imap_folder

        if not uid or not from_folder:
            if vault_file:
                self._update_vault_file(vault_file, {"archived": True})
            return bool(vault_file)

        with self._connect(email_account) as imap:
            if imap is None:
                return False
            to_folder = self._find_server_folder(imap, "Archived")
            if not to_folder:
                log.warning(f"[IMAP] Archive folder not found for {email_account}")
                return False
            capabilities = {value.decode().upper() if isinstance(value, bytes) else str(value).upper() for value in getattr(imap, "capabilities", ())}
            if "X-GM-EXT-1" in capabilities:
                status, _ = imap.select(_imap_name(from_folder))
                if status != "OK":
                    return False
                status, _ = imap.uid("store", uid, "-X-GM-LABELS", "(\\Inbox)")
                ok = status == "OK"
            else:
                ok = from_folder == to_folder or self._move_on_server(imap, uid, from_folder, to_folder)
            if not ok:
                return False
            if vault_file:
                new_uid = self._lookup_uid_by_message_id(imap, to_folder, internet_message_id)
                self._update_vault_file(vault_file, {
                    "imap_folder": to_folder,
                    "imap_uid": new_uid or "",
                    "archived": True,
                })
                log.info(f"[IMAP] Message {message_id} archived in {to_folder}")
        return True

    def star_message(self: Any, email_account: str, message_id: str, starred: bool) -> bool:
        """Set/unset \\Flagged on server and update vault."""
        vault_file = self._find_vault_file(message_id)
        if not vault_file:
            return False

        meta = self._parse_meta(read_vault_text(vault_file, root=self.mail_folder.parent))
        uid = meta.get("imap_uid")
        folder = meta.get("imap_folder")

        self._update_vault_file(vault_file, {"is_starred": starred})

        if not uid or not folder:
            return True

        with self._connect(email_account) as imap:
            if imap is None:
                return True
            try:
                imap.select(_imap_name(folder))
                uid_b = uid.encode() if isinstance(uid, str) else uid
                flag_op = "+FLAGS" if starred else "-FLAGS"
                imap.uid("store", uid_b, flag_op, "\\Flagged")
                log.info(f"[IMAP] \\Flagged {'afegit' if starred else 'tret'} per UID {uid}")
            except Exception as e:
                log.error(f"[IMAP] Error updating \\Flagged: {e}")
        return True

    def mark_read(
        self: Any,
        email_account: str,
        message_id: str,
        is_read: bool,
        imap_uid: str | None = None,
        imap_folder: str | None = None,
    ) -> bool:
        """Publish the local read flag only after the addressed mailbox confirms STORE."""
        vault_file = self._find_vault_file(message_id, email_account=email_account)
        uid = imap_uid or (message_id[5:] if message_id.startswith("imap_") else None)
        folder = imap_folder
        if vault_file:
            meta = self._parse_meta(read_vault_text(vault_file, root=self.mail_folder.parent))
            stored_uid = str(meta.get("imap_uid") or "")
            stored_folder = meta.get("imap_folder")
            if (folder and stored_folder != folder) or (uid and stored_uid != uid):
                # UIDs are scoped to a single folder, even within an account.
                vault_file = None
            else:
                uid = uid or stored_uid
                folder = folder or stored_folder
        if not uid or not re.fullmatch(r"[0-9]{1,10}", uid) or not 0 < int(uid) <= 0xFFFFFFFF:
            return False
        with self._connect(email_account) as imap:
            if imap is None:
                return False
            try:
                status, _ = imap.select(_imap_name(folder or "INBOX"))
                if status != "OK":
                    return False
                status, flags = imap.uid(
                    "store", uid.encode("ascii"), "+FLAGS" if is_read else "-FLAGS", "\\Seen"
                )
                if status != "OK" or not _confirmed_flag(flags, uid, is_read):
                    return False
            except Exception:
                log.warning("Could not update IMAP read status")
                return False
        if vault_file:
            self._update_vault_file(vault_file, {"is_read": is_read})
        return True

    def empty_folder(
        self: Any, email_account: str, folder_name: str, permanent: bool = True
    ) -> bool:
        """Permanently delete all messages in a folder (if permanent=True) or move them to Trash."""
        with self._connect(email_account) as imap:
            if imap is None:
                return False
            try:
                imap.select(_imap_name(folder_name))
                st, data = imap.uid("search", None, "ALL")
                if st != "OK" or not data[0]:
                    return True

                uids = data[0].split()
                if not uids:
                    return True

                uids_str = b",".join(uids).decode()

                if permanent:
                    imap.uid("store", uids_str, "+FLAGS", "\\Deleted")
                    imap.expunge()
                else:
                    # Move to trash
                    to_folder = self._find_server_folder(imap, "Deleted")
                    if to_folder:
                        for uid in uids:
                            self._move_on_server(imap, uid, folder_name, to_folder)

                # Cleanup local vault files
                if self.mail_folder:
                    for f in resident_messages(self.mail_folder):
                        try:
                            content = f.read_text(encoding="utf-8")
                            if (
                                f"account: {email_account}" in content
                                and f"imap_folder: {folder_name}" in content
                            ):
                                f.unlink(missing_ok=True)
                                h = f.with_suffix(".html")
                                if h.exists():
                                    h.unlink(missing_ok=True)
                        except Exception as ex:
                            log.debug(f"[IMAP] Failed to clean local file {f}: {ex}")
                return True
            except Exception as e:
                log.error(f"[IMAP] Error emptying folder {folder_name}: {e}")
                return False

    def remove_draft_copy(self: Any, account: str, uid: str, message_id: str) -> bool:
        with self._connect(account) as imap:
            if imap is None:
                return False
            try:
                folder = self._find_server_folder(imap, "Draft")
                if not folder or not re.fullmatch(r"gnosi-draft-[a-f0-9]{32}@gnosi.invalid", message_id):
                    return False
                target = uid or self._lookup_uid_by_message_id(imap, folder, message_id)
                return bool(target and _remove_draft_copy(imap, folder, target, message_id))
            except Exception:
                log.warning("Could not verify or remove the server draft")
                return False

    def append_draft(
        self: Any,
        email_account: str,
        to: str,
        subject: str,
        body: str,
        cc: str = "",
        bcc: str = "",
        *,
        message_id: str,
        sender: str | None = None,
        replace_uid: str | None = None,
        previous_message_id: str | None = None,
    ) -> DraftAppendReceipt | None:
        """Append before retiring a verified prior revision. Fall back to the vault
        if the provider cannot safely replace individual draft messages.
        """
        from email.mime.multipart import MIMEMultipart
        from email.mime.text import MIMEText

        with self._connect(email_account) as imap:
            if imap is None or not _supports_uid_expunge(imap):
                return None

            drafts_folder = self._find_server_folder(imap, "Draft")
            if not drafts_folder:
                log.warning(f"[IMAP] Drafts folder not found for {email_account}")
                return None

            content_type = "html" if body.strip().startswith("<") else "plain"
            msg = (
                MIMEMultipart("alternative")
                if content_type == "html"
                else MIMEText(body, content_type, "utf-8")
            )
            if isinstance(msg, MIMEMultipart):
                msg.attach(MIMEText(body, "html", "utf-8"))
            msg["Message-ID"] = f"<{message_id}>"
            msg["From"] = sender or email_account
            msg["To"] = to or ""
            msg["Subject"] = subject or ""
            if cc:
                msg["Cc"] = cc
            if bcc:
                msg["Bcc"] = bcc
            msg["Date"] = email.utils.formatdate(localtime=True)

            raw_bytes = msg.as_bytes()

            try:
                date_time = imaplib.Time2Internaldate(time.time())
                status, data = imap.append(
                    _imap_name(drafts_folder),
                    "(\\Draft \\Seen)",
                    date_time,
                    raw_bytes,
                )
                if status != "OK":
                    log.error(f"[IMAP] APPEND draft fallit: {status} {data}")
                    return None

                new_uid = _append_uid(data)
                if not new_uid:
                    # Some providers omit APPENDUID. Resolve only our unique marker.
                    new_uid = self._lookup_uid_by_message_id(imap, drafts_folder, message_id)
                retained = bool(previous_message_id)
                if new_uid and replace_uid and previous_message_id and replace_uid != new_uid:
                    try:
                        retained = not _remove_draft_copy(imap, drafts_folder, replace_uid, previous_message_id)
                    except Exception:
                        log.warning("Previous draft could not be removed")
                # APPEND OK proves this revision exists even if the server
                # withholds the UID. Never count it again as local-only.
                return DraftAppendReceipt(new_uid, retained)
            except Exception as e:
                log.error(f"[IMAP] Error fent APPEND a {drafts_folder}: {e}")
                return None

    def fetch_thread_by_gm_thrid(
        self: Any, email_account: str, gm_thrid: str
    ) -> list[dict[str, Any]]:
        """Returns all messages in a Gmail thread (X-GM-THRID) via IMAP.

        Only works for Google accounts (Gmail IMAP supports X-GM-EXT-1
        with X-GM-MSGID, X-GM-THRID, X-GM-LABELS capabilities).

        Searches "All Mail" because it contains messages from all folders
        of the same thread (INBOX + SENT, e.g.).

        """
        if not gm_thrid.isascii() or not gm_thrid.isdigit() or len(gm_thrid) > 20 or not 0 < int(gm_thrid) < 2**64:
            raise RuntimeError("Invalid Gmail conversation identifier")
        try:
            with self._connect(email_account) as imap:
                if imap is None:
                    raise RuntimeError("Conversation connection is temporarily unavailable")
                status, caps_data = imap.capability()
                caps = b" ".join(caps_data).decode().upper() if caps_data else ""
                if status != "OK" or "X-GM-EXT-1" not in caps.split():
                    raise RuntimeError("Gmail conversation capability is unavailable")
                folders = _discover_folders(imap, strict=True)
                all_mail = next((name for name, kind in folders if kind == "All"), None)
                if not all_mail:
                    raise RuntimeError("The conversation mailbox is unavailable")
                from backend.domains.mail.providers.hybrid import _imap_list_item
                from backend.domains.mail.providers.imap_listing import list_all_mailboxes

                result = list_all_mailboxes(
                    imap, email_account, [(all_mail, "All")], f"X-GM-THRID {gm_thrid}",
                    0xFFFFFFFF, 0, _imap_list_item, gmail=True,
                )
                messages: list[dict[str, Any]] = result["messages"]
                messages.sort(key=lambda message: message["timestamp"])
                return messages
        except Exception as error:
            raise RuntimeError("Mail conversation is temporarily unavailable") from error
