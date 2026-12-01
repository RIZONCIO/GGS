from utils.phone_contacts import (
    contact_properties,
    duplicate_keys,
    export_contact_csv,
    export_contact_vcards,
    normalize_contact,
    parse_contact_csv,
    parse_vcard_contacts,
    protected_contact_properties,
)


def test_legacy_contact_is_read_as_a_single_other_phone():
    contact = normalize_contact(
        {
            "name": "Pessoa Fictícia",
            "phone": "+1 555 0100",
            "category": "Teste",
        }
    )

    assert contact["first_name"] == "Pessoa"
    assert contact["last_name"] == "Fictícia"
    assert contact["phones"] == [{"number": "+1 555 0100", "type": "other"}]


def test_contact_properties_keep_all_personal_fields_protected():
    values = {
        "first_name": "Ana",
        "last_name": "Exemplo",
        "phones": [
            {"number": "+55 11 1234-5678", "type": "mobile"},
            {"number": "+55 11 7654-3210", "type": "home"},
        ],
        "email": "ana@example.test",
        "company": "Empresa de Teste",
        "category": "Fictícios",
        "notes": "Sem dados reais.",
    }

    properties = contact_properties(values, "synthetic-id")

    assert properties["name"] == "Ana Exemplo"
    assert properties["phone"] == "+55 11 1234-5678"
    assert normalize_contact(properties) == values
    assert {
        "first_name",
        "last_name",
        "phones",
        "email",
        "company",
        "category",
        "notes",
        "name",
        "phone",
    }.issubset(protected_contact_properties())


def test_vcard_round_trip_preserves_names_company_and_typed_phones():
    source = (
        "BEGIN:VCARD\r\n"
        "VERSION:3.0\r\n"
        "FN:Ana Exemplo\r\n"
        "N:Exemplo;Ana;;;\r\n"
        "ORG:Empresa de Teste\r\n"
        "CATEGORIES:Favoritos\r\n"
        "TEL;TYPE=CELL:+55 11 1234-5678\r\n"
        "TEL;TYPE=HOME:+55 11 7654-3210\r\n"
        "EMAIL:ana@example.test\r\n"
        "NOTE:Contato fictício\r\n"
        "END:VCARD\r\n"
    )

    contacts = parse_vcard_contacts(source)
    restored = parse_vcard_contacts(export_contact_vcards(contacts))

    assert restored == contacts
    assert contacts[0]["phones"] == [
        {"number": "+55 11 1234-5678", "type": "mobile"},
        {"number": "+55 11 7654-3210", "type": "home"},
    ]
    assert contacts[0]["company"] == "Empresa de Teste"
    assert contacts[0]["category"] == "Favoritos"


def test_csv_round_trip_supports_multiple_typed_phones():
    source = (
        "first_name,last_name,phone 1,phone 1 type,phone 2,phone 2 type,"
        "email,company,category,notes\n"
        "Ana,Exemplo,+55 11 1234-5678,mobile,+55 11 7654-3210,home,"
        "ana@example.test,Teste,Fictícios,Contato fictício\n"
    )

    contacts = parse_contact_csv(source)
    restored = parse_contact_csv(export_contact_csv(contacts))

    assert restored == contacts
    assert len(contacts[0]["phones"]) == 2
    assert contacts[0]["phones"][1]["type"] == "home"


def test_duplicate_detection_uses_phone_and_normalized_name_company():
    original = {
        "first_name": "Ana",
        "last_name": "Exemplo",
        "phones": [{"number": "+55 (11) 1234-5678", "type": "mobile"}],
        "company": "Empresa de Teste",
    }
    duplicate_phone = {
        "first_name": "Outra",
        "phones": [{"number": "551112345678", "type": "other"}],
    }
    duplicate_name = {
        "first_name": "Ana",
        "last_name": "Exemplo",
        "company": "Empresa de Teste",
    }

    assert duplicate_keys(original) & duplicate_keys(duplicate_phone)
    assert duplicate_keys(original) & duplicate_keys(duplicate_name)
