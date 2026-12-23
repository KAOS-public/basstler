With PostgreSQLManager returning datetime objects (with a +02:00 timezone or without one), the HTML job list at /jobs shows each finished job's start date and time and its duration; a running job with timezone-aware times also shows both.
The JSON listing still gives the timestamps, and string timestamps (as from TinyDB) still display as before.
