django.template.base.Token.__init__
  1. newly, here: changes field django.template.base.Token.raw_contents
django.template.base.Lexer._raw_end_tag_re
django.template.base.Parser._multiline_block_tag_message (new function)
  2. newly, here: reads field lineno [maybe]; reads field raw_contents [maybe]
django.template.base.Parser.invalid_block_tag
  3. newly, here: reads field raw_contents [maybe]
  4. newly calls: django.template.base.Parser._multiline_block_tag_message
django.template.base.Parser.unclosed_block_tag
  5. newly, here: reads field raw_contents [maybe]
  6. newly calls: django.template.base.Parser._multiline_block_tag_message
django.template.defaulttags.partialdef_func
  7. no longer: reads field contents
django.template.loader_tags.do_block
