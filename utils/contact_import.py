"""Import/export helpers for explicitly selected phone-contact files."""

import csv
import io
import re
import unicodedata
from pathlib import Path


CONTACT_FIELDS = ("name", "phone", "email", "category", "address", "notes")
_HEADER_ALIASES = {
    "name": "name",
    "nome": "name",
    "full name": "name",
    "display name": "name",
    "phone": "phone",
    "telephone": "phone",
    "tel": "phone",
    "telefone": "phone",
    "celular": "phone",
    "mobile": "phone",
    "email": "email",
    "e-mail": "email",
    "categoria": "category",
    "category": "category",
    "group": "category",
    "grupo": "category",
    "address": "address",
    "endereco": "address",
    "endereço": "address",
    "notes": "notes",
    "note": "notes",
    "observacoes": "notes",
    "observações": "notes",
}


def _empty_contact():
    return {field: "" for field in CONTACT_FIELDS}


def _unescape_vcard(value):
    return (
        value.replace("\\n", "\n")
        .replace("\\N", "\n")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
    )


def parse_vcards(text):
    lines = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line.startswith((" ", "\t")) and lines:
            lines[-1] += line[1:]
        else:
            lines.append(line)

    contacts = []
    current = None
    for line in lines:
        if line.strip().upper() == "BEGIN:VCARD":
            current = _empty_contact()
            continue
        if line.strip().upper() == "END:VCARD":
            if current is not None:
                _validate_contact(current)
                contacts.append(current)
            current = None
            continue
        if current is None or ":" not in line:
            continue
        key, value = line.split(":", 1)
        name = key.split(";", 1)[0].upper()
        value = _unescape_vcard(value.strip())
        if name == "FN":
            current["name"] = value
        elif name == "N" and not current["name"]:
            parts = value.split(";")
            current["name"] = " ".join(
                piece for piece in (parts[1] if len(parts) > 1 else "", parts[0]) if piece
            )
        elif name == "TEL":
            current["phone"] = "; ".join(
                part for part in (current["phone"], value) if part
            )
        elif name == "EMAIL":
            current["email"] = "; ".join(
                part for part in (current["email"], value) if part
            )
        elif name == "ORG":
            current["category"] = value
        elif name == "CATEGORIES":
            current["category"] = value.replace(",", "; ")
        elif name == "ADR":
            current["address"] = ", ".join(part for part in value.split(";") if part)
        elif name == "NOTE":
            current["notes"] = value

    if current is not None:
        raise ValueError("O arquivo vCard termina antes de END:VCARD.")
    return contacts


def parse_csv_contacts(text):
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        raise ValueError("O CSV precisa conter uma linha de cabeçalho.")
    columns = {}
    for header in reader.fieldnames:
        normalized = unicodedata.normalize("NFKC", (header or "").strip()).lower()
        columns[header] = _HEADER_ALIASES.get(normalized)
    if "name" not in columns.values() and "phone" not in columns.values():
        raise ValueError("O CSV precisa ter uma coluna de nome ou telefone.")

    contacts = []
    for row in reader:
        contact = _empty_contact()
        for header, value in row.items():
            field = columns.get(header)
            if field and value:
                contact[field] = value.strip()
        if any(contact.values()):
            _validate_contact(contact)
            contacts.append(contact)
    return contacts


def _validate_contact(contact):
    if not contact["name"].strip() and not contact["phone"].strip():
        raise ValueError("Cada contato precisa ter nome ou telefone.")


def phone_key(phone):
    return re.sub(r"\D", "", phone or "")


def export_vcards(contacts):
    def escape(value):
        return (
            str(value or "")
            .replace("\\", "\\\\")
            .replace("\n", "\\n")
            .replace(";", "\\;")
            .replace(",", "\\,")
        )

    cards = []
    for contact in contacts:
        lines = [
            "BEGIN:VCARD",
            "VERSION:3.0",
            f"FN:{escape(contact.get('name'))}",
        ]
        if contact.get("phone"):
            lines.append(f"TEL;TYPE=CELL:{escape(contact['phone'])}")
        if contact.get("email"):
            lines.append(f"EMAIL:{escape(contact['email'])}")
        if contact.get("category"):
            lines.append(f"CATEGORIES:{escape(contact['category'])}")
        if contact.get("address"):
            lines.append(f"ADR:;;{escape(contact['address'])};;;;")
        if contact.get("notes"):
            lines.append(f"NOTE:{escape(contact['notes'])}")
        lines.append("END:VCARD")
        cards.append("\r\n".join(lines))
    return "\r\n".join(cards) + ("\r\n" if cards else "")


def decode_qr_vcard(image_path):
    """Decode only a user-selected still image containing a vCard QR payload."""
    import zxingcpp
    from PIL import Image

    with Image.open(Path(image_path)) as image:
        barcodes = zxingcpp.read_barcodes(image)
    payloads = [barcode.text for barcode in barcodes if barcode.text]
    vcards = [payload for payload in payloads if "BEGIN:VCARD" in payload.upper()]
    if not vcards:
        raise ValueError("A imagem selecionada não contém um QR Code vCard compatível.")
    contacts = []
    for payload in vcards:
        contacts.extend(parse_vcards(payload))
    return contacts
