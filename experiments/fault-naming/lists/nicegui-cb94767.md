nicegui.elements.range.Range._ClampedValueProperty.__set__ (new function)
  1. newly, here: reads field __class__ [maybe]; reads field _previous_values [maybe]; reads field _props [maybe]; reads field max [maybe]; reads field min [maybe]
  2. newly, through what it calls: changes argument owner [through __set__]; changes field nicegui.observables.ObservableCollection._observer_refs [through __set__]; changes field nicegui.observables.ObservableCollection.last_modified [through __set__]; changes field nicegui.props.Props._suspend_count [through __set__]; changes nicegui.background_tasks._await_tasks_on_shutdown [through __set__]; changes nicegui.background_tasks._deferred_awaitables [through __set__]; changes nicegui.background_tasks.running_tasks [through __set__]; changes nicegui.helpers.warnings._shown_warnings [through __set__]; changes something held by nicegui.binding.bindings [through __set__]; changes something held by n
  3. newly calls: nicegui.binding.BindableProperty.__set__
nicegui.elements.range.Range.__init__
  4. newly calls: nicegui.elements.range.Range._clamped
nicegui.elements.range.Range.min
  5. no longer calls: nicegui.elements.range.Range._clamp_value
nicegui.elements.range.Range.max
  6. no longer calls: nicegui.elements.range.Range._clamp_value
nicegui.elements.range.Range._clamped (new function)
  7. newly, here: raises builtins.ValueError or a subclass [maybe]
  8. newly calls: builtins.max; builtins.min
