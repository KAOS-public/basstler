pypdf._page.PageObject.page_number
  1. no longer calls: builtins.enumerate; pypdf.generic._base.IndirectObject.__eq__
  2. no longer: raises builtins.ValueError or a subclass; reads field indirect_reference; reads field pages; reads field pypdf.generic._base.IndirectObject.generation; reads field pypdf.generic._base.IndirectObject.idnum
pypdf._reader.PdfReader._get_page_number_by_indirect
  3. newly calls: builtins.getattr; pypdf._page._VirtualList.__getitem__; pypdf._page._VirtualList.__len__; pypdf._reader.PdfReader._get_page_number_by_indirect
pypdf._writer.PdfWriter.__init__
  4. newly, here: changes field pypdf._writer.PdfWriter._page_id2num
pypdf._writer.PdfWriter._get_page_number_by_indirect
  5. newly, here: changes field pypdf._writer.PdfWriter._page_id2num; changes something held by argument self [maybe]; raises builtins.IndexError or a subclass [maybe]; reads field pypdf._writer.PdfWriter._page_id2num; reads field pypdf._writer.PdfWriter.flattened_pages
  6. newly calls: pypdf.generic._data_structures.DictionaryObject.setdefault; typing.cast
  7. no longer calls: pypdf._page.PageObject.page_number; pypdf.generic._base.IndirectObject.__init__; pypdf.generic._base.IndirectObject.get_object; pypdf.generic._base.PdfObject.get_object
  8. no longer: reads field pages; reads field pypdf._page.PageObject.indirect_reference; reads field pypdf.generic._base.IndirectObject.generation
