pypdf._writer.PdfWriter.generate_file_identifiers
  1. newly calls: secrets.token_bytes
  2. no longer calls: pypdf._writer.PdfWriter._compute_document_identifier
  3. no longer: changes an unknown object; changes field pypdf._crypt_providers._cryptography.CryptRC4._fallback; changes field pypdf._crypt_providers._cryptography.CryptRC4._is_rc4_supported; changes field pypdf.generic._data_structures.ContentStream._data; changes interpreter; changes pypdf._codecs.adobe_glyphs.adobe_glyphs; changes something held by an unknown object; changes something held by argument self; and 57 more
