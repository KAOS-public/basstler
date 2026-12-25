django.core.management.ManagementUtility.__init__
  1. newly, here: changes field django.core.management.ManagementUtility.style
  2. newly calls: django.core.management.color.color_style
django.core.management.ManagementUtility.main_help_text
  3. newly, here: reads field django.core.management.ManagementUtility.style
  4. no longer calls: django.core.management.color.color_style
  5. no longer: reads django.core.management.color.HAS_COLORAMA; reads django.utils.termcolors.DEFAULT_PALETTE; reads django.utils.termcolors.NOCOLOR_PALETTE; reads django.utils.termcolors.PALETTES; reads django.utils.termcolors.color_names; reads django.utils.termcolors.opt_dict; reads field ERROR
django.core.management.ManagementUtility.fetch_command
  6. newly, here: reads field django.core.management.ManagementUtility.settings_exception; reads field django.core.management.ManagementUtility.style; reads field requires_settings [maybe]
django.core.management.ManagementUtility.execute
  7. no longer: reads django.core.management.color.HAS_COLORAMA; reads django.utils.termcolors.DEFAULT_PALETTE; reads django.utils.termcolors.NOCOLOR_PALETTE; reads django.utils.termcolors.PALETTES; reads django.utils.termcolors.color_names; reads django.utils.termcolors.opt_dict; reads field ERROR
