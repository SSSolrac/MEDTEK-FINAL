# Product display names

The forecast and all API filters continue to use the original product IDs.
The optional display reference contains only product IDs, source names and
name status. It does not contain costs, prices, suppliers or inferred brands.
The reviewed workbook has no dedicated brand field. Names with conflicting
source values and IDs without a source name remain visible by ID.

The reviewed source has 705 unambiguous names, 17 conflicting names and
36 IDs without a source name across the 758 forecast products. Whitespace is
normalized. Capitalization and wording otherwise remain as supplied.

## Rebuild privately

Use `ops/build_product_display.py` with the reviewed ProductMaster workbook,
the pinned Scenario A forecast CSV and an output path outside the repository.
The script verifies both input hashes and creates a new output file. It requires
openpyxl. Keep the source and generated CSV out of Git.

## Hosted configuration

After obtaining authorization, upload the generated file to the private
`medtek-research-evidence` bucket at `sha256/<output-sha256>/0000`.
Grant SELECT access only to that exact object using the existing approved-user
and authenticated-download restrictions. Keep the bucket private. Configure
`MEDTEK_PRODUCT_DISPLAY_SHA256` and `MEDTEK_PRODUCT_DISPLAY_BYTES` with the
generated file's SHA-256 and byte count. Both are required together.
The API verifies the file and exact forecast cohort before returning names.
Without the configuration, the existing ID-only display remains available.
Do not mark a name or brand as verified without a source correction.
