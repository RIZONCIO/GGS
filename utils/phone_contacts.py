"""Compatibility and file-format helpers for KeePass-backed phone contacts."""

import csv
import io
import json
import re
import unicodedata

from utils.contact_import import parse_vcards as _parse_basic_vcards


PHONE_TYPES = {
    "mobile": "Celular",
    "home": "Residencial",
    "work": "Comercial",
    "other": "Outro",
}
_PHONE_TYPE_ALIASES = {
    "cell": "mobile",
    "cellular": "mobile",
    "mobile": "mobile",
    "celular": "mobile",
    "home": "home",
    "residential": "home",
    "residencial": "home",
    "work": "work",
    "office": "work",
    "business": "work",
    "comercial": "work",
    "outro": "other",
}
_CSV_ALIASES = {
    "first name": "first_name",
    "first_name": "first_name",
    "firstname": "first_name",
    "nome": "first_name",
    "last name": "last_name",
    "last_name": "last_name",
    "lastname": "last_name",
    "sobrenome": "last_name",
    "name": "name",
    "full name": "name",
    "nome completo": "name",
    "phone": "phone",
    "telephone": "phone",
    "tel": "phone",
    "telefone": "phone",
    "celular": "phone",
    "mobile": "phone",
    "email": "email",
    "e-mail": "email",
    "company": "company",
    "empresa": "company",
    "category": "category",
    "categoria": "category",
    "group": "category",
    "grupo": "category",
    "notes": "notes",
    "note": "notes",
    "observacoes": "notes",
}


def _normalized_header(value):
    value = unicodedata.normalize("NFKD", (value or "").strip().lower())
    return "".join(character for character in value if not unicodedata.combining(character))


def _split_name(value):
    parts = (value or "").strip().split(None, 1)
    return (parts[0], parts[1] if len(parts) > 1 else "") if parts else ("", "")


def _clean_phones(phones):
    cleaned = []
    for phone in phones or []:
        if isinstance(phone, dict):
            number = str(phone.get("number", "")).strip()
            phone_type = str(phone.get("type", "other")).strip().lower()
        else:
            number = str(phone).strip()
            phone_type = "other"
        if number:
            cleaned.append(
                {
                    "number": number,
                    "type": phone_type if phone_type in PHONE_TYPES else "other",
                }
            )
    return cleaned


def normalize_contact(contact):
    """Normalize both legacy one-phone records and the current multi-phone shape."""
    first_name = str(contact.get("first_name") or "").strip()
    last_name = str(contact.get("last_name") or "").strip()
    if not first_name and not last_name:
        first_name, last_name = _split_name(contact.get("name", ""))
    phones = contact.get("phones")
    if isinstance(phones, str):
        try:
            phones = json.loads(phones)
        except json.JSONDecodeError:
            phones = []
    phones = _clean_phones(phones)
    if not phones and str(contact.get("phone") or "").strip():
        # Older catalog entries stored one phone in a protected custom property.
        phones = _clean_phones([contact["phone"]])
    return {
        "first_name": first_name,
        "last_name": last_name,
        "phones": phones,
        "email": str(contact.get("email") or "").strip(),
        "company": str(contact.get("company") or "").strip(),
        "category": str(contact.get("category") or "").strip(),
        "notes": str(contact.get("notes") or "").strip(),
    }


def contact_properties(contact, contact_id):
    """Return string-valued KeePass custom properties for a contact."""
    normalized = normalize_contact(contact)
    full_name = " ".join(
        part for part in (normalized["first_name"], normalized["last_name"]) if part
    )
    first_phone = normalized["phones"][0]["number"] if normalized["phones"] else ""
    return {
        "forticore_kind": "contact",
        "contact_id": contact_id,
        "first_name": normalized["first_name"],
        "last_name": normalized["last_name"],
        "phones": json.dumps(normalized["phones"], ensure_ascii=False),
        "email": normalized["email"],
        "company": normalized["company"],
        "category": normalized["category"],
        "notes": normalized["notes"],
        # Retain the old keys so older catalog readers can still display new records.
        "name": full_name,
        "phone": first_phone,
        "address": "",
    }


def protected_contact_properties():
    return [
        "first_name",
        "last_name",
        "phones",
        "email",
        "company",
        "category",
        "notes",
        "name",
        "phone",
        "address",
    ]


def contact_name(contact):
    normalized = normalize_contact(contact)
    return " ".join(
        part for part in (normalized["first_name"], normalized["last_name"]) if part
    )


def phone_key(phone):
    return re.sub(r"\D", "", phone or "")


def duplicate_keys(contact):
    normalized = normalize_contact(contact)
    keys = {
        "phone:" + phone_key(phone["number"])
        for phone in normalized["phones"]
        if phone_key(phone["number"])
    }
    name = _normalized_header(contact_name(normalized))
    company = _normalized_header(normalized["company"])
    if name:
        keys.add(f"name:{name}|company:{company}")
    return keys


def parse_vcard_contacts(text):
    """Parse common vCard fields while retaining multiple typed phone numbers."""
    basic = _parse_basic_vcards(text)
    unfolded = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line.startswith((" ", "\t")) and unfolded:
            unfolded[-1] += line[1:]
        else:
            unfolded.append(line)
    cards = []
    current = None
    for line in unfolded:
        marker = line.strip().upper()
        if marker == "BEGIN:VCARD":
            current = []
        elif marker == "END:VCARD":
            if current is not None:
                cards.append(current)
            current = None
        elif current is not None:
            current.append(line)

    contacts = []
    for index, base in enumerate(basic):
        phones = []
        first_name = ""
        last_name = ""
        company = ""
        category = ""
        if index < len(cards):
            for line in cards[index]:
                if ":" not in line:
                    continue
                key, raw_value = line.split(":", 1)
                upper_key = key.upper()
                value = (
                    raw_value.replace("\\n", "\n")
                    .replace("\\N", "\n")
                    .replace("\\,", ",")
                    .replace("\\;", ";")
                    .replace("\\\\", "\\")
                )
                if upper_key == "N" or upper_key.startswith("N;"):
                    parts = value.split(";")
                    last_name = parts[0].strip() if parts else ""
                    first_name = parts[1].strip() if len(parts) > 1 else ""
                elif upper_key.startswith("TEL"):
                    type_value = "other"
                    for parameter in key.split(";")[1:]:
                        for item in parameter.upper().replace("TYPE=", "").split(","):
                            type_value = _PHONE_TYPE_ALIASES.get(item.lower(), type_value)
                    phones.append({"number": value.strip(), "type": type_value})
                elif upper_key.startswith("ORG"):
                    company = value.replace(";", " ").strip()
                elif upper_key.startswith("CATEGORIES"):
                    category = value.replace(",", "; ").strip()
        if not first_name and not last_name:
            first_name, last_name = _split_name(base["name"])
        contacts.append(
            {
                "first_name": first_name,
                "last_name": last_name,
                "phones": _clean_phones(phones) or _clean_phones([base["phone"]]),
                "email": base["email"],
                "company": company,
                "category": category,
                "notes": base["notes"],
            }
        )
    return contacts


def parse_contact_csv(text):
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        raise ValueError("O CSV precisa conter uma linha de cabeçalho.")
    headers = {
        header: _CSV_ALIASES.get(_normalized_header(header))
        for header in reader.fieldnames
    }
    numbered_phones = {}
    for header in reader.fieldnames:
        match = re.fullmatch(r"(?:phone|telefone)\s*(\d+)(?:\s*(type|tipo))?", _normalized_header(header))
        if match:
            numbered_phones.setdefault(int(match.group(1)), {})[
                "type" if match.group(2) in {"type", "tipo"} else "number"
            ] = header
    if not any(value in {"name", "first_name", "phone"} for value in headers.values()) and not numbered_phones:
        raise ValueError("O CSV precisa ter uma coluna de nome ou telefone.")

    contacts = []
    for row in reader:
        values = {field: (row.get(header) or "").strip() for header, field in headers.items() if field}
        first_name, last_name = _split_name(values.get("name", ""))
        first_name = values.get("first_name", "") or first_name
        last_name = values.get("last_name", "") or last_name
        phones = []
        for columns in (
            numbered_phones[index] for index in sorted(numbered_phones)
        ):
            number = (row.get(columns.get("number", "")) or "").strip()
            if number:
                raw_type = (row.get(columns.get("type", "")) or "other").strip().lower()
                phones.append(
                    {
                        "number": number,
                        "type": _PHONE_TYPE_ALIASES.get(raw_type, raw_type),
                    }
                )
        if not phones and values.get("phone"):
            phones = [{"number": values["phone"], "type": "other"}]
        contact = {
            "first_name": first_name,
            "last_name": last_name,
            "phones": _clean_phones(phones),
            "email": values.get("email", ""),
            "company": values.get("company", ""),
            "category": values.get("category", ""),
            "notes": values.get("notes", ""),
        }
        if any((contact["first_name"], contact["last_name"], contact["phones"])):
            if not contact_name(contact) and not contact["phones"]:
                raise ValueError("Cada contato precisa ter nome ou telefone.")
            contacts.append(contact)
    return contacts


def _escape_vcard(value):
    return (
        str(value or "")
        .replace("\\", "\\\\")
        .replace("\n", "\\n")
        .replace(";", "\\;")
        .replace(",", "\\,")
    )


def export_contact_vcards(contacts):
    cards = []
    for contact in contacts:
        item = normalize_contact(contact)
        name = contact_name(item)
        lines = [
            "BEGIN:VCARD",
            "VERSION:3.0",
            f"FN:{_escape_vcard(name)}",
            f"N:{_escape_vcard(item['last_name'])};{_escape_vcard(item['first_name'])};;;",
        ]
        if item["company"]:
            lines.append(f"ORG:{_escape_vcard(item['company'])}")
        for phone in item["phones"]:
            kind = {
                "mobile": "CELL",
                "home": "HOME",
                "work": "WORK",
                "other": "VOICE",
            }[phone["type"]]
            lines.append(f"TEL;TYPE={kind}:{_escape_vcard(phone['number'])}")
        for field in ("email", "category", "notes"):
            if item[field]:
                key = {"email": "EMAIL", "category": "CATEGORIES", "notes": "NOTE"}[field]
                lines.append(f"{key}:{_escape_vcard(item[field])}")
        lines.append("END:VCARD")
        cards.append("\r\n".join(lines))
    return "\r\n".join(cards) + ("\r\n" if cards else "")


def export_contact_csv(contacts):
    max_phones = max(
        (len(normalize_contact(contact)["phones"]) for contact in contacts), default=0
    )
    fields = ["first_name", "last_name"]
    for index in range(1, max_phones + 1):
        fields.extend((f"phone {index}", f"phone {index} type"))
    fields.extend(("email", "company", "category", "notes"))
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    for contact in contacts:
        item = normalize_contact(contact)
        row = {field: item[field] for field in ("first_name", "last_name", "email", "company", "category", "notes")}
        for index, phone in enumerate(item["phones"], 1):
            row[f"phone {index}"] = phone["number"]
            row[f"phone {index} type"] = phone["type"]
        writer.writerow(row)
    return output.getvalue()
