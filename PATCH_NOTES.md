# V1.6.1 overlay patches

The original ZIP remains the baseline source archive. The workflow applies versioned overlays after extracting it.

## JavaScript search overlay
- Normalize Japanese full-width forms, address separators and whitespace.
- Search across joined address components, aliases and brand names.
- Rank exact and prefix matches above generic substring matches.
- Bound results and ignore malformed index rows.

## Builder overlay
- Compile region-relevant road ways as OSM callbacks arrive rather than retaining all candidate way coordinate arrays.
- Use prepared Shapely geometry for containment checks.
- Preserve structured address components and POI aliases/brands without retaining the entire OSM tag dictionary.
- Stream JSON directly into gzip to avoid an extra full-size UTF-8 allocation.
- Add build report counters for ways, road candidates, compiled roads, POIs and addresses.

Synthetic tests do not replace a real Kanto PBF build or an iPhone Safari field test.
