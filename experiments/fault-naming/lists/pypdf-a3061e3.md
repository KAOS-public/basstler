pypdf._reader.PdfReader._read_standard_xref_table__handle_size (new function)
  1. newly, here: raises pypdf.errors.LimitReachedError; reads field getbuffer [maybe]
  2. newly, through what it calls: changes field pypdf._reader.PdfReader.xref [through _rebuild_xref_table]; changes field pypdf.generic._data_structures.ContentStream._data [through _rebuild_xref_table]; changes field pypdf.generic._data_structures.EncodedStreamObject.decoded_self [through _rebuild_xref_table]; changes files [through _rebuild_xref_table]; changes interpreter [through read_object]; changes processes [through _rebuild_xref_table]; changes pypdf._codecs.adobe_glyphs.adobe_glyphs [through _rebuild_xref_table]; changes streams [through read_object]; raises builtins.AssertionError [through read_object]; raises builtins.TypeError [through read_object]; raises builtins.ValueError [thr
  3. newly calls: pypdf._reader.PdfReader._rebuild_xref_table; pypdf._utils.get_stream_size; pypdf._utils.logger_warning; pypdf.generic._data_structures.read_object; typing.cast
pypdf._reader.PdfReader._read_standard_xref_table
  4. newly calls: pypdf._reader.PdfReader._read_standard_xref_table__handle_size
  5. no longer calls: builtins.isinstance; pypdf._reader.PdfReader._rebuild_xref_table
pypdf._utils.get_stream_size (new function)
  6. newly, here: reads field getbuffer [maybe]; reads field nbytes [maybe]
  7. newly calls: builtins.hasattr; typing.cast
