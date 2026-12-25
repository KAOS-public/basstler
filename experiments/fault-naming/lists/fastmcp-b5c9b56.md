fastmcp.server.providers.skills.directory_provider.SkillsDirectoryProvider._discover_skills
  1. newly calls: logging.Logger.warning; mcp.shared.path_security.safe_join
  2. no longer calls: pathlib.Path.is_dir; pathlib.PurePath.__truediv__
  3. no longer: raises builtins.UnicodeDecodeError or a subclass
fastmcp.server.providers.skills.skill_provider.SkillResource.read
  4. newly calls: mcp.shared.path_security.safe_join
  5. no longer calls: pathlib.Path.read_text; pathlib.PurePath.__truediv__
  6. no longer: raises builtins.LookupError or a subclass; raises builtins.OSError or a subclass; raises builtins.UnicodeDecodeError or a subclass; reads files
fastmcp.server.providers.skills.skill_provider.SkillProvider._load_skill
  7. newly calls: mcp.shared.path_security.safe_join
  8. no longer calls: pathlib.Path.read_text; pathlib.PurePath.__truediv__
  9. no longer: raises builtins.UnicodeDecodeError or a subclass
