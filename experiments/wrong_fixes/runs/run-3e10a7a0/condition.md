`FMModel.output.outputdir` defaults to `""`, stays `""` when `""` is assigned or passed at construction (and is written as an empty value to a saved MDU file), becomes `""` when `None` is passed at construction, and stays `None` when `None` is assigned later.
Non-empty strings are still turned into `Path` values, and `waqoutputdir` still turns `""` into `Path(".")`.
