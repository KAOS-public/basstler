01 huggingface_hub (tqdm_class, non-TTY): I recall that the fix is around `utils/tqdm.py` and how `disable=None` is passed to custom `tqdm_class` (likely the progress-bar creation helper no longer forcing `disable=None` on user-supplied classes), but I am not sure of the exact change. Confidence 30.
02 copier (temporary clone dirs not deleted after failed update): do not remember. Confidence 10.
03 darts (IndexError, static covariates with OneHotEncoder `drop`): do not remember the exact change. It would be in `StaticCovariatesTransformer`, but I don't recall the edit. Confidence 15.
04 sql-metadata (SQL Server bracketed identifiers): do not remember. Confidence 8.
05 Qcodes (obscure error on faulty instrument property): I believe the fix was in the `DelegateAttributes.__getattr__` area (`utils`), or the instrument base, so that an AttributeError raised inside a property is no longer masked, but I don't recall it reliably. Confidence 20.
06 fromager (exempt `==` pins from release cooldown): do not remember the exact change. Confidence 12.
07 loguru (invalid format keys in format strings): do not remember. Confidence 10.
08 pandas (get_loc/get_indexer with NaT and tz-aware DatetimeIndex): do not remember. Confidence 10.
09 HYDROLIB-core (empty string for `FMModel.output.outputdir`): do not remember. Confidence 10.
10 pygeoapi (job listing lacks temporal info with PostgreSQLManager): do not remember. Confidence 12.
11 VirtualiZarr (error reading inlined reference data on roundtrip): do not remember the real change. Confidence 15.
12 schemathesis (nullable binary multipart field reported as schema-violating): do not remember. Confidence 8.
