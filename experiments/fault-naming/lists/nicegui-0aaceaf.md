nicegui.binding.BindableProperty.__set_name__
  1. newly, here: changes field nicegui.binding.BindableProperty._attribute_name
nicegui.binding.BindableProperty.__get__
  2. newly, here: reads field nicegui.binding.BindableProperty._attribute_name
  3. no longer: reads field nicegui.binding.BindableProperty.name
nicegui.binding.BindableProperty.__set__
  4. newly, here: reads field nicegui.binding.BindableProperty._attribute_name
nicegui.element.Element.__init__
  5. newly, here: reads field is_deleted [maybe]
  6. newly, through what it calls: changes field nicegui.binding.BindableProperty._attribute_name [through slot_stack]
  7. newly calls: nicegui.element.Element.is_deleted
nicegui.outbox.Outbox.__init__
  8. no longer calls: weakref.WeakValueDictionary
