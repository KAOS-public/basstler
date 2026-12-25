sqlalchemy.orm.mapper.Mapper._insert_orm_defaults (new function)
  1. newly, here: reads field _default_scalar_value [maybe]; reads field default [maybe]; reads field key [maybe]; reads field name [maybe]; reads field sqlalchemy.orm.mapper.Mapper._cols_by_table; reads field sqlalchemy.orm.mapper.Mapper._columntoproperty; reads field table [maybe]
  2. newly, through what it calls: raises sqlalchemy.orm.exc.UnmappedColumnError [through __missing__]
  3. newly calls: sqlalchemy.orm.mapper._ColumnMapping.__missing__
sqlalchemy.orm.persistence._set_insert_value (new function)
  4. newly, here: changes argument params; changes argument value_params; raises builtins.IndexError or a subclass [maybe]; reads field __clause_element__ [maybe]; reads field key [maybe]
  5. newly calls: builtins.hasattr
sqlalchemy.orm.persistence._collect_insert_commands
  6. newly, here: reads field _insert_orm_defaults [maybe]
  7. newly calls: sqlalchemy.orm.persistence._set_insert_value
  8. no longer calls: builtins.hasattr; builtins.isinstance
sqlalchemy.orm.persistence._postfetch
  9. newly, here: reads field _insert_orm_defaults [maybe]
sqlalchemy.sql.schema.ColumnDefault.compare (new function)
  10. newly, here: reads field __class__ [maybe]; reads field sqlalchemy.sql.schema.DefaultGenerator.for_update; reads field sqlalchemy.sql.schema._InsertSentinelColumnDefault.for_update
  11. newly, through what it calls: raises builtins.NotImplementedError [through compare_argument]
  12. newly calls: sqlalchemy.sql.schema.CallableColumnDefault._given_arg; sqlalchemy.sql.schema.CallableColumnDefault.compare_argument; sqlalchemy.sql.schema.ColumnDefault._given_arg; sqlalchemy.sql.schema.ColumnDefault.compare_argument; sqlalchemy.sql.schema.ColumnElementColumnDefault.compare_argument; sqlalchemy.sql.schema.ScalarElementColumnDefault.compare_argument; sqlalchemy.sql.schema._InsertSentinelColumnDefault.compare_argument
sqlalchemy.sql.schema.ColumnDefault.compare_argument (new function)
  13. newly, here: raises builtins.NotImplementedError
  14. newly calls: builtins.NotImplementedError
sqlalchemy.sql.schema.ColumnDefault._given_arg (new function)
  15. newly, here: reads field sqlalchemy.sql.schema.ColumnDefault.arg; reads field sqlalchemy.sql.schema._InsertSentinelColumnDefault.arg
sqlalchemy.sql.schema.ScalarElementColumnDefault.compare_argument (new function)
  16. newly, here: reads field sqlalchemy.sql.schema.ScalarElementColumnDefault.arg
  17. newly calls: builtins.bool; builtins.callable
sqlalchemy.sql.schema._InsertSentinelColumnDefault.compare_argument (new function)
sqlalchemy.sql.schema.ColumnElementColumnDefault.compare_argument (new function)
  18. newly, here: reads field sqlalchemy.sql.schema.ColumnElementColumnDefault.arg
sqlalchemy.sql.schema.CallableColumnDefault.__init__
  19. newly, here: changes field sqlalchemy.sql.schema.CallableColumnDefault._fn
sqlalchemy.sql.schema.CallableColumnDefault._copy
  20. newly, here: reads field sqlalchemy.sql.schema.CallableColumnDefault._fn
  21. no longer: reads field sqlalchemy.sql.schema.CallableColumnDefault.arg
sqlalchemy.sql.schema.CallableColumnDefault.compare_argument (new function)
  22. newly, here: reads field sqlalchemy.sql.schema.CallableColumnDefault._fn
sqlalchemy.sql.schema.CallableColumnDefault._given_arg (new function)
  23. newly, here: reads field sqlalchemy.sql.schema.CallableColumnDefault._fn
