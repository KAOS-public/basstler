fastmcp.utilities.json_schema_type._convert_normalized
  1. newly, through what it calls: changes field enclosing_class_name [through _object_schema_to_type]
  2. newly calls: fastmcp.utilities.json_schema_type._root_class_name
  3. no longer calls: builtins.isinstance; fastmcp.utilities.json_schema_type._sanitize_name
fastmcp.utilities.json_schema_type._root_class_name (new function)
  4. newly calls: collections.abc.Mapping.get; fastmcp.utilities.json_schema_type._sanitize_name; fastmcp.utilities.json_schema_type._schema_title
fastmcp.utilities.json_schema_type._object_schema_to_type
  5. newly, through what it calls: changes field enclosing_class_name [through _schema_to_type]
  6. newly calls: fastmcp.utilities.json_schema_type._schema_title
fastmcp.utilities.json_schema_type._convert_schema
  7. newly, here: reads field enclosing_class_name [maybe]
  8. newly, through what it calls: changes field enclosing_class_name [through _object_schema_to_type]
  9. newly calls: fastmcp.utilities.json_schema_type._sanitize_name; fastmcp.utilities.json_schema_type._schema_title
fastmcp.utilities.json_schema_type._schema_title (new function)
  10. newly calls: collections.abc.Mapping.get
fastmcp.utilities.json_schema_type._create_pydantic_model
  11. newly, here: changes field enclosing_class_name; reads field enclosing_class_name [maybe]
  12. newly calls: fastmcp.utilities.json_schema_type._schema_title
  13. no longer calls: collections.abc.Mapping.get
fastmcp.utilities.json_schema_type._build_pydantic_model
  14. newly, through what it calls: changes field enclosing_class_name [through _schema_to_type]
  15. newly calls: typing.ForwardRef
fastmcp.utilities.json_schema_type._create_dataclass
  16. newly, here: changes field enclosing_class_name; reads field enclosing_class_name [maybe]
  17. newly calls: fastmcp.utilities.json_schema_type._schema_title
  18. no longer calls: collections.abc.Mapping.get
fastmcp.utilities.json_schema_type._build_dataclass
  19. newly, through what it calls: changes field enclosing_class_name [through _schema_to_type]
