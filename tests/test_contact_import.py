import qrcode

from utils.contact_import import (
    decode_qr_vcard,
    export_vcards,
    parse_csv_contacts,
    parse_vcards,
    phone_key,
)


def test_vcard_round_trip_preserves_common_contact_fields():
    source = """BEGIN:VCARD
VERSION:3.0
FN:Ana Exemplo
TEL;TYPE=CELL:+55 11 1234-5678
EMAIL:ana@example.test
CATEGORIES:Família
NOTE:Contato de teste
END:VCARD
"""

    contacts = parse_vcards(source)
    restored = parse_vcards(export_vcards(contacts))

    assert restored == contacts
    assert phone_key(contacts[0]["phone"]) == "551112345678"


def test_csv_import_accepts_portuguese_headers_and_semicolon_delimiter():
    contacts = parse_csv_contacts(
        "Nome;Telefone;E-mail;Categoria\n"
        '"Pessoa de Teste";+1 555 0100;test@example.test;Pessoal\n'
    )

    assert contacts == [
        {
            "name": "Pessoa de Teste",
            "phone": "+1 555 0100",
            "email": "test@example.test",
            "category": "Pessoal",
            "address": "",
            "notes": "",
        }
    ]


def test_qr_import_requires_a_vcard_payload(tmp_path):
    image_path = tmp_path / "synthetic-contact.png"
    qrcode.make(
        "BEGIN:VCARD\nVERSION:3.0\nFN:QR Test\nTEL:+1 555 0101\nEND:VCARD"
    ).save(image_path)

    contacts = decode_qr_vcard(image_path)

    assert len(contacts) == 1
    assert contacts[0]["name"] == "QR Test"
    assert contacts[0]["phone"] == "+1 555 0101"
