# Limitations

- Gdańsk GTFS expires quickly; refresh is mandatory before demos.
- GTFS-RT is Gdańsk-only; other operators have no realtime flags.
- MOTIS bike routing is beta: permissive surface weighting, no elevation/turn-by-turn, conservative ETAs.
- Known bad bike case: Gdańsk Główny → Brzeźno loops through sand/unpaved.
- MEVO availability may fall back to a snapshot; it must be labelled as sample data.
- Delay model is shadow/limited rollout: gate `131`, `N16`, and `|ZTM| > 1200 s`.
- Status checks use short timeouts and a 30 s cache; they show the latest probe, not a history.
- No accounts, car mode, turn-by-turn navigation, or e-scooter support.
- Hosted routing/prediction backends are external dependencies.
