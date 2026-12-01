# Protected storage design for FortiCore Sentinel 1.0 Beta

## Phone catalog

Each contact is a normal KeePass entry distinguished from credentials by a
record-type custom property. New Qt-pilot contacts use the dedicated
`Catálogo Telefônico` group; older records in `FortiCore Contatos` remain
readable and are not moved automatically. Names, phone lists, e-mail, company,
category, and notes are stored as protected KeePass custom properties. The
phone list is serialized inside that protected property; it is not a sidecar
file or separate database. The existing KDBX encryption, HMAC sidecar, and
save path remain authoritative.

CSV and vCard files are sensitive exports/imports. Import previews permit
explicit contact selection and flag likely duplicates. Exports require an
explicit user action and confirmation because they are not encrypted by the
application.

The Qt pilot can display a vCard QR code only after explicit user confirmation
and field selection. The generated payload contains only the selected fields;
it is readable by anyone who can see or photograph the QR image and is not an
encrypted or paired channel. No camera, Bluetooth, LAN listener, or automatic
contact discovery is used. Bluetooth/LAN pairing is out of scope until
authenticated pairing and confidential transport can be implemented and
reviewed.

## Image gallery

Images are KeePass binary attachments referenced by entries in the dedicated
`FortiCore Imagens` group and its subgroups. The attachment is added with
PyKeePass binary protection enabled; KDBX encryption protects the database as
a whole. Metadata and folder names are stored in the same encrypted database.
The application does not create permanent plaintext image files.

The gallery loads attachment bytes into memory for preview. This avoids
plaintext temporary files, but Python/Tkinter cannot guarantee immediate
zeroization of immutable byte strings or image-library buffers. Closing the
preview drops application references; it is not a forensic memory-erasure
guarantee.

Lossless optimization preserves source pixels and is only retained when the
result is smaller. Lossy conversion must be explicitly previewed and accepted.
Image imports are limited to 50 MiB and 40 megapixels; animated formats are
rejected to bound memory use and keep preview behavior deterministic. The
selected source file is never modified or deleted. An image is listed only
after the KDBX save succeeds and its attachment bytes pass a read-back check;
the application does not replace existing gallery images in place.
Deleting an image removes its entry/attachment reference;
PyKeePass may retain an unreferenced binary in the KDBX until database
maintenance, so deletion is logical and does not promise immediate file-size
reduction.

## Recovery and compatibility

Contacts, image metadata, folders, and image attachments are recovered by
opening the same KDBX with the existing master-password/2FA flow and the
matching `.hmac` and `.hmac_key` sidecars. Backups must include the KDBX and
its HMAC sidecars together. Recovery is validated with disposable temporary
KDBX files; the user's personal vault is never used for tests.

No KDBX version, cryptographic algorithm, key derivation, HMAC, 2FA, or
authentication behavior is changed. Attachment operations require a writable
KDBX database. QR image decoding is available only when the optional
`zxing-cpp` package is installed; the app does not download or install it.

## UI framework status

`run.pyw` remains the stable Tkinter/ttkbootstrap launch. The experimental
`run_qt_pilot.pyw` uses PySide6 + Qt Widgets and includes the Qt phone catalog;
its dialogs inherit the application theme. The Qt pilot does not import the
Tkinter interface. The image gallery is not yet migrated to Qt, and the pilot
is not a replacement for the stable launch. Windows visual and DPI validation
remain separate from automated widget and disposable-KeePass tests.
